"""9A controller process. Its model is a replica fed only delivered reports."""
import json
import sys
from dataclasses import asdict
from pathlib import Path


def serve(source, spec):
    sys.path.insert(0, str(source))
    from benchmarks.moc4 import setup_temp
    from core.coordination.protocol import PlanResult
    from core.grid import Grid
    from core.messages import VehicleStatus as Status
    from sim.model import ChargingSimulationModel

    setup_temp()
    lock = spec["lock"]
    static = spec["static"]
    model = None
    replay = []
    if spec.get("solver_reference"):
        import gzip
        with gzip.open(spec["solver_reference"], "rt", encoding="utf-8") as file:
            replay = json.load(file)["calls"]
    replay_index = 0
    services = []
    calls = 0
    timeouts = 0

    def build(reports):
        nonlocal model
        grid = Grid.from_string(static["board"])
        grid.set_exit(*static["exit"])
        for point in static["stations"]:
            grid.add_charging_station(*point,capacity=1)
        robots = [reports[vid] for vid in static["ids"]]
        model = ChargingSimulationModel(grid,[tuple(r["position"]) for r in robots],
                         [r["battery"] for r in robots],eecbs_cutoff=lock["budget"]["solver_cutoff_seconds"],
                         **lock["options"])
        model.initial_delay_steps = 0
        for v, release in zip(model.vehicles.values(),static.get("release_ticks",())):
            v.charging_release_tick = release
        model.route_coordinator.max_timeout_retries = lock["retry_limit"]
        original = model.route_coordinator.solve

        def solve(problem):
            nonlocal calls,replay_index,timeouts
            calls += 1
            if static.get("first_search_timeout") and calls == 1:
                timeouts += 1
                return PlanResult(False,{},0.,failure_code="search_timeout",
                                  reason="Benchmark injected a timeout on the first search")
            if not replay:
                result = original(problem)
                timeouts += int(result.failure_code == "search_timeout")
                return result
            fingerprint = json.loads(json.dumps([model.schedule.steps + 1, problem.grid.to_string(),
                                                 [asdict(a) for a in problem.agents]]))
            expected, payload = replay[replay_index]
            replay_index += 1
            if expected != fingerprint:
                raise ValueError(f"Solver request changed at call {replay_index}")
            result = dict(payload)
            result["trajectories"] = {vid:[tuple(p) for p in path] for vid,path in result["trajectories"].items()}
            result["conflicts"] = ()  # 9A does its own physical path validation.
            timeouts += int(result.get("failure_code") == "search_timeout")
            return PlanResult(**result)

        model.route_coordinator.solve = solve
        for station in grid.charging_stations:
            def dock(vid,station=station,occupy=station.occupy):
                admitted = occupy(vid)
                if admitted:
                    services.append(("dock",vid,station.station_id))
                return admitted
            station.occupy = dock
        for v in model.vehicles.values():
            def charge(v=v,act=v._act):
                charging = v.status == Status.CHARGING
                station = v.target_station
                act()
                if charging:
                    services.append(("charge",v.unique_id,station,v.charge_target))
            def release(v=v,finish=v._complete_charging):
                before = len(model.charging_sessions)
                finish()
                if len(model.charging_sessions) > before:
                    s = model.charging_sessions[-1]
                    services.append(("release",v.unique_id,s["station_id"],s["target"]))
            v._act = charge
            v._complete_charging = release

    def snapshot(model):
        return {vid: [list(v.position),v.battery_level,v.status.value,v.charging_complete]
                for vid,v in model.vehicles.items()}

    try:
        for line in sys.stdin:
            request = json.loads(line)
            reports = request["robots"]
            if model is None:
                build(reports)
            for vid,r in reports.items():
                v = model.vehicles[vid]
                if list(v.position) != r["position"]:
                    raise ValueError(f"Replica disagrees with delivered position of {vid}")
                v.battery_level = r["battery"]
            for sid,online in enumerate(request["online"]):
                model.set_station_available(sid,online)
            if spec.get("physical_release"):
                for vid, release in zip(static["ids"], static.get("release_ticks",())):
                    model.vehicles[vid].charging_release_tick = (0 if request["observation_tick"] + 1 >= release
                                                                  else model.schedule.steps + 2)
            before = snapshot(model)
            services.clear()
            model.step()
            after = snapshot(model)
            moves = {vid:r[0] for vid,r in after.items() if r[0] != before[vid][0]}
            bays = model.station_traffic.owners
            reply = dict(services=services,moves=moves,bays=bays,observed=before,predicted=after,
                         logical_tick=model.schedule.steps,solver_calls=calls,solver_timeouts=timeouts,replayed_solver_calls=replay_index)
            print(json.dumps(reply),flush=True)
    finally:
        if model:
            model.close()


if __name__ == "__main__":
    serve(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")))
