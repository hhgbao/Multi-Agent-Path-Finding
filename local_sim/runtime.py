"""Trusted world adapter. Policies run independently using JSON over stdio."""
from dataclasses import asdict, replace
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread

from .contracts import DELTAS, Decision, Move, Service
from .policy import POLICIES
from .radio import Mailbox, Radio
from .network_adapter import NetworkRadio
from .sensing import LocalConfig, Sensors
from .recovery import LocalRecovery
from .safety_shield import guard
from .wire import encode, read_decision


SERVICE_COMMANDS = {
    Service.DOCK_SHORT: ("dock", "charge"),
    Service.DOCK_FULL: ("dock", "charge"),
    Service.CHARGE_SHORT: ("charge",),
    Service.CHARGE_FULL: ("charge",),
    Service.RELEASE_SHORT: ("release",),
    Service.RELEASE_FULL: ("release",),
}
SHORT_STAGE = frozenset({Service.DOCK_SHORT, Service.CHARGE_SHORT, Service.RELEASE_SHORT})


class RobotProcess:
    def __init__(self, policy_name, timeout=10):
        if policy_name not in POLICIES:
            raise ValueError(f"Unknown policy {policy_name!r}")
        self.timeout = timeout
        self.responses = Queue()
        self.process = subprocess.Popen(
            [sys.executable, "-I", "-X", "utf8", str(Path(__file__).with_name("worker.py")), policy_name],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", bufsize=1,
        )
        self.reader = Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            for line in self.process.stdout:
                self.responses.put(line)
        finally:
            self.responses.put(None)

    def send(self, payload):
        self.process.stdin.write(payload + "\n")
        self.process.stdin.flush()

    def receive(self):
        try:
            line = self.responses.get(timeout=self.timeout)
        except Empty as exc:
            raise RuntimeError("Robot policy did not return a decision in time") from exc
        if line is None:
            raise RuntimeError("Robot policy exited before returning a decision")
        try:
            return read_decision(line)
        except (ValueError, TypeError, KeyError, AttributeError):
            return Decision(reason="invalid_wire_decision")

    def close(self):
        try:
            self.process.stdin.close()
        finally:
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.reader.join(timeout=2)
            self.process.stdout.close()


class LocalSimulation:
    def __init__(self, world, lock, policies, config=None, network=None, *, recovery=True):
        if set(policies) != set(world.robots):
            raise ValueError("Each robot must be assigned a local policy")
        self.world = world
        self.config = config or LocalConfig()
        self.sensors = Sensors(world, lock, self.config)
        self.radio = Radio(self.config) if network is None else NetworkRadio(network,self.config)
        self.mailboxes = {vid: Mailbox(vid) for vid in world.robots}
        self.recovery = {vid: LocalRecovery() for vid in world.robots} if recovery else {}
        self.recheck = {}
        self.processes = {}
        try:
            for vid, policy in policies.items():
                self.processes[vid] = RobotProcess(policy)
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        for vid, worker in list(self.processes.items()):
            worker.close()
            del self.processes[vid]

    def step(self, availability=()):
        world = self.world
        if world.outcome:
            raise RuntimeError("Simulation has ended")
        availability = tuple(availability)
        delivery_results = self.radio.deliver(world.tick, self.mailboxes)
        reports = self.radio.beacons(world,availability) if isinstance(self.radio,NetworkRadio) else None
        views = {}
        for vid, robot in world.robots.items():
            if robot.phase in {"dead", "completed"} or robot.battery <= 0:
                continue
            inbox = self.mailboxes[vid].active(world.tick, self.config.max_neighbors)
            view = self.sensors.observe(world, vid, inbox, availability,
                                        None if reports is None else reports.get(vid,()))
            views[vid] = replace(view, reconsider_station=self.recheck.get(vid,False))
        serialized = {vid: encode(view) for vid, view in views.items()}
        for vid, data in serialized.items():
            self.processes[vid].send(data)
        proposals = {vid: self.processes[vid].receive() for vid in serialized}
        decisions, recoveries, shields = {}, {}, {}
        for vid, proposed in proposals.items():
            view = views[vid]
            candidate, precheck = guard(view, proposed)
            if vid in self.recovery:
                candidate, event = self.recovery[vid].correct(view, candidate)
                self.recheck[vid] = event.reconsider_station
                recoveries[vid] = asdict(event)
            decisions[vid], verdict = guard(view, candidate)
            intervention = precheck if precheck.intervened and not verdict.intervened else verdict
            shields[vid] = dict(asdict(intervention), precheck=asdict(precheck), final_check=asdict(verdict),
                                checked_action=asdict(candidate.action))
            if proposed.reason == "invalid_wire_decision":
                shields[vid].update(intervened=True,reason="invalid_wire_decision",mode="physical")
        moves, services = self.to_world_actions(decisions, views)
        sent = tuple(d for vid, decision in decisions.items() if decision.outgoing is not None
                     for d in self.radio.send(world, vid, decision.outgoing))
        state = world.step(services=services, moves=moves, availability=availability)
        return dict(observed_tick=world.tick-1, views={vid: asdict(v) for vid, v in views.items()},
                    wire=serialized, decisions={vid: asdict(d) for vid, d in decisions.items()},
                    proposals={vid: asdict(d) for vid, d in proposals.items()}, shield=shields, recovery=recoveries,
                    sent=[asdict(d) for d in sent],
                    received=[{"delivery": asdict(d), "result": result} for d, result in delivery_results],
                    applied=dict(services=services, moves=moves), state=state,
                    outcome=world.outcome, violations=list(world.violations))

    @staticmethod
    def to_world_actions(decisions, views):
        services = []
        moves = {}
        for vid, decision in decisions.items():
            action = decision.action
            view = views[vid]
            x, y = view.self_state.position
            if action.move != Move.WAIT:
                dx, dy = DELTAS[action.move]
                moves[vid] = (x+dx, y+dy)
            if action.service == Service.NONE:
                continue
            sid = action.station_id
            if sid >= len(view.static_map.stations) or view.static_map.stations[sid] != (x, y):
                raise ValueError(f"{vid} proposed service away from its station")
            target = (view.static_map.short_target if action.service in SHORT_STAGE
                      else view.static_map.full_target)
            for command in SERVICE_COMMANDS[action.service]:
                services.append((command, vid, sid) if command == "dock" else (command, vid, sid, target))
        return moves, services
