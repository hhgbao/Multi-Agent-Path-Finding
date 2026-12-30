"""Capture or replay 9A without changing its dispatch and routing policies."""
import argparse
from dataclasses import asdict
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch


def canonical(value):
    return json.loads(json.dumps(value, default=str))


def run(source, spec, out, reference):
    sys.path.insert(0, str(source))
    from benchmarks import moc4
    from core.coordination.protocol import PlanResult
    from core.coordination.trajectory import Conflict
    from core.messages import VehicleStatus as S
    from sim import charging_routes, model

    moc4.setup_temp()
    case = spec["case"]
    lock = spec["lock"]
    expected = None
    if reference:
        with gzip.open(reference, "rt", encoding="utf-8") as file:
            expected = json.load(file)
    frames, actions, calls = [], [], []
    original_validate = charging_routes.validate_trajectories

    class ObservedModel(model.ChargingSimulationModel):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.service = []
            self.proposed = {}
            self.exit_ticks = {}
            self.last_tick = 0
            self.record_solver(self.route_coordinator)
            if expected is None:
                for station in self.grid.charging_stations:
                    self.record_dock(station)
                for v in self.vehicles.values():
                    self.record_vehicle(v)

        def record_dock(self, station):
            fn = station.occupy

            def occupy(vid):
                admitted = fn(vid)
                if admitted:
                    self.service.append(["dock", vid, station.station_id])
                return admitted
            station.occupy = occupy

        def record_vehicle(self, v):
            act = v._act
            finish = v._complete_charging

            def charge():
                charging = v.status == S.CHARGING
                station = v.target_station
                act()
                if charging:
                    self.service.append(["charge", v.unique_id, station, v.charge_target])

            def release():
                sessions_before = len(self.charging_sessions)
                finish()
                if len(self.charging_sessions) > sessions_before:
                    row = self.charging_sessions[-1]
                    self.service.append(["release", v.unique_id, row["station_id"], row["target"]])

            v._act = charge
            v._complete_charging = release

        def record_solver(self, coordinator):
            solve = coordinator.solve

            def tracked(problem):
                key = canonical([self.schedule.steps + 1, problem.grid.to_string(),
                                 [asdict(task) for task in problem.agents]])
                if expected is None:
                    result = solve(problem)
                else:
                    index = len(calls)
                    if index >= len(expected["calls"]) or key != expected["calls"][index][0]:
                        raise ValueError(f"Planner input differs at tick {self.schedule.steps + 1}, call {index}")
                    data = dict(expected["calls"][index][1])
                    data["trajectories"] = {vid: [tuple(p) for p in path]
                                            for vid, path in data["trajectories"].items()}
                    data["conflicts"] = tuple(Conflict(x["kind"], x["time"], tuple(x["agents"]),
                                                       tuple(map(tuple, x["locations"])))
                                              for x in data["conflicts"])
                    result = PlanResult(**data)
                calls.append([key, asdict(result)])
                return result

            coordinator.solve = tracked

        def step(self):
            self.service = []
            self.proposed = {}
            before = [(v.unique_id, v.position) for v in self.vehicles.values() if v.status != S.COMPLETED]

            def capture_prefix(paths):
                # Only the final prefix check in ChargingRouteCoordinator.step
                # feeds execution. Checks inside solver helpers do not.
                frame = sys._getframe(1)
                if frame.f_globals.get("__name__") == "sim.charging_routes" and frame.f_code.co_name == "step":
                    self.proposed = {vid: path[-1] for vid, path in paths.items() if path[-1] != path[0]}
                return original_validate(paths)

            if expected is None:
                if hasattr(charging_routes, "movement_errors"):
                    check_movement = charging_routes.movement_errors

                    def capture_movement(origins, destinations, walkable):
                        self.proposed = {vid: dest for vid, dest in destinations.items() if dest != origins[vid]}
                        return check_movement(origins, destinations, walkable)

                    with patch.object(charging_routes, "movement_errors", capture_movement):
                        super().step()
                else:
                    with patch.object(charging_routes, "validate_trajectories", capture_prefix):
                        super().step()
            else:
                super().step()
            tick = self.schedule.steps
            if tick == self.last_tick:
                return
            self.last_tick = tick
            for vid, v in self.vehicles.items():
                if v.status == S.COMPLETED:
                    self.exit_ticks.setdefault(vid, (tick, v.battery_level))
            bays = {vid: [sid, list(p)] for vid, (sid, p) in self.station_traffic.owners.items()}
            physical = dict(tick=tick,
                robots={vid: [list(v.position), v.battery_level,
                              v.status.value if v.status in (S.CHARGING, S.COMPLETED, S.DEAD) else "active",
                              v.charging_start_time, v.charging_complete] for vid, v in self.vehicles.items()},
                ports=[sorted(s.occupied_slots) for s in self.grid.charging_stations],
                online=[s.is_online for s in self.grid.charging_stations], bays=bays,
                sessions=[dict(s) for s in self.charging_sessions],
                exits={vid: list(entry) for vid, entry in self.exit_ticks.items()})
            frames.append(dict(physical=physical, outcome=self.outcome, safety=list(self.run_trace.last_violations),
                assignments=canonical(self.orchestrator.current_assignments),
                requests={vid: v.charging_request_tick for vid, v in self.vehicles.items()},
                state={vid: [v.status.value, v.target_station, list(v.target_position) if v.target_position else None,
                             v.charge_target, v.stabilized] for vid, v in self.vehicles.items()}))
            if expected is None:
                committed = {vid: v.position for vid, old in before
                             if (v := self.vehicles[vid]).position != old}
                if committed and committed != self.proposed:
                    raise ValueError(f"Unexpected movement outside route execution at tick {tick}")
                actions.append(dict(services=self.service, moves=self.proposed, bays=bays))

    with patch.object(model, "ChargingSimulationModel", ObservedModel):
        metrics = moc4.run_case(case, lock["options"], retry_limit=lock["retry_limit"])
    if metrics["outcome"] == "error":
        raise RuntimeError(f"{case['case_id']}: {metrics['reason']}")
    payload = dict(frames=frames, actions=actions if expected is None else None,
                   calls=calls, metrics=metrics)
    with gzip.open(out, "wt", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    run(args.source.resolve(), json.loads(args.spec.read_text(encoding="utf-8")), args.output, args.reference)
