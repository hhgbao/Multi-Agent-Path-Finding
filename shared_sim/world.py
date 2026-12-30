"""Controller-independent tick runner for the single-cell, single-port C9A contract.

Ordered service intents encode the controller's choices at the start of a tick.
All moves are simultaneous. The world validates permissions and capacity,
without electing a winner when controllers propose incompatible moves.
"""
from dataclasses import dataclass
from math import isfinite

from .physics import add_charge, drain, has_port, movement_errors, reached_exit, terminal_outcome


@dataclass
class Robot:
    position: tuple
    battery: float
    phase: str = "active"
    charge_start: int | None = None
    fully_charged: bool = False


class World:
    def __init__(self, case, lock):
        g = case["geometry"]
        self.board = g["board"].strip().splitlines()
        self.exit = tuple(g["exit"])
        self.stations = [tuple(p) for p in g["stations"]]
        self.online = [True] * len(self.stations)
        self.ports = [set() for _ in self.stations]
        self.robots = {f"vehicle_{i}": Robot(tuple(p), b)
                       for i, (p, b) in enumerate(zip(g["starts"], g["batteries"], strict=True))}
        self.sessions = []
        self.bays = {}
        self.first_charge = {}
        self.exits = {}
        self.tick = 0
        self.outcome = None
        self.violations = []
        policy = lock["options"]["charging_policy"]
        self.move_drain = policy["move_drain"]
        self.wait_drain = policy["wait_drain"]
        self.charge_rate = policy["charge_rate"]
        self.full_target = lock["options"]["charge_target"]
        self.short_target = lock["defaults_in_archive"]["stabilization_target"]
        self.tick_limit = lock["budget"]["max_ticks"]
        self.exit_soc = lock["exit_soc"]
        if not self.robots or not all(self.walkable(*p) for p in [self.exit, *self.stations]):
            raise ValueError("Scenario needs robots and walkable EXIT and ports")
        starts = [r.position for r in self.robots.values()]
        if len(set(starts)) != len(starts) or not all(self.walkable(*p) for p in starts):
            raise ValueError("Robot starts must be unique and walkable")
        if any(not isfinite(r.battery) or not 0 <= r.battery <= 100 for r in self.robots.values()):
            raise ValueError("Initial battery is outside [0, 100]")

    def walkable(self, x, y):
        return 0 <= y < len(self.board) and 0 <= x < len(self.board[y]) and self.board[y][x] != "#"

    def step(self, *, services=(), moves=None, availability=(), bays=None):
        if self.outcome is not None:
            raise RuntimeError("Run already ended")
        self.tick += 1
        for sid, online in availability:
            self.online[sid] = online
        if bays is not None:
            self.bays = dict(bays)
        points = [tuple(p) for _, p in self.bays.values()]
        if (len(set(points)) != len(points) or any(not self.walkable(*p) for p in points)
                or any(p in self.stations or p == self.exit for p in points)):
            self.violations.append("invalid_buffer")
        active = {vid: r for vid, r in self.robots.items() if r.phase != "completed"}
        before = {vid: r.position for vid, r in active.items()}
        battery_before = {vid: r.battery for vid, r in active.items()}
        for r in active.values():
            if r.battery == 0:
                r.phase = "dead"
        service_per_robot = {}
        for service in services:
            kind, vid, *_ = service
            previous = service_per_robot.get(vid)
            if previous is not None and (previous, kind) != ("dock", "charge"):
                self.violations.append("duplicate_service_intent")
                continue
            service_per_robot[vid] = kind
            self.apply_service(service)
        moves = moves or {}
        after = dict(before)
        for vid, position in moves.items():
            if vid not in active:
                self.violations.append("inactive_move")
                continue
            dest = tuple(position)
            if dest != before[vid] and active[vid].phase in {"charging", "dead"}:
                self.violations.append("immobile_move")
            after[vid] = dest
        self.violations.extend(movement_errors(before, after, self.walkable))
        if not self.violations:
            depleted = [vid for vid, r in active.items()
                        if after[vid] != before[vid] and r.battery < self.move_drain]
            for vid in depleted:
                active[vid].phase = "dead"
                active[vid].battery = 0.0
            if not depleted and not any(r.phase == "dead" for r in active.values()):
                for vid, r in active.items():
                    r.position = after[vid]
            for vid, r in active.items():
                if r.phase == "dead":
                    continue
                if r.position != before[vid]:
                    r.battery = drain(battery_before[vid], self.move_drain)
                elif r.phase != "charging":
                    r.battery = drain(r.battery, self.wait_drain)
                if r.battery == 0:
                    r.phase = "dead"
                if reached_exit(r.position, self.exit, r.fully_charged, r.phase == "dead"):
                    r.phase = "completed"
                    self.exits[vid] = (self.tick, r.battery)
        self.outcome = terminal_outcome(self.violations, any(r.phase == "dead" for r in active.values()),
                                        all(r.phase == "completed" for r in self.robots.values()))
        if self.outcome is None and self.tick >= self.tick_limit:
            self.outcome = "tick_budget"
        return self.snapshot()

    def apply_service(self, service):
        kind, vid, sid, *args = service
        r = self.robots[vid]
        port = self.ports[sid]
        if r.position != self.stations[sid] or r.phase in {"dead", "completed"}:
            self.violations.append("invalid_service_position")
            return
        if kind == "dock":
            if r.phase == "charging" or r.fully_charged or not has_port(self.online[sid], len(port), 1):
                self.violations.append("invalid_dock")
                return
            port.add(vid)
            r.phase = "charging"
            r.charge_start = self.tick - 1
            self.first_charge.setdefault(vid, self.tick)
        elif kind in {"charge", "release"}:
            target = args[0]
            if vid not in port or r.phase != "charging" or target not in {self.short_target, self.full_target}:
                self.violations.append("invalid_service")
                return
            if kind == "charge":
                r.battery = add_charge(r.battery, target, self.charge_rate)
                return
            if r.battery < target:
                self.violations.append("early_release")
                return
            will_resume = target == self.short_target
            self.sessions.append(dict(vehicle_id=vid, station_id=sid, start_tick=r.charge_start,
                                      end_tick=self.tick - 1, target=target, battery=r.battery,
                                      policy="stabilize", will_resume=will_resume))
            port.remove(vid)
            r.phase = "active"
            r.fully_charged = not will_resume
            if will_resume:
                r.charge_start = None
        else:
            raise ValueError(f"Unknown service intent {kind!r}")

    def snapshot(self):
        return dict(tick=self.tick,
                    robots={vid: [list(r.position), r.battery, r.phase, r.charge_start, r.fully_charged]
                            for vid, r in self.robots.items()},
                    ports=[sorted(port) for port in self.ports], online=list(self.online),
                    bays={vid: [sid, list(point)] for vid, (sid, point) in self.bays.items()},
                    sessions=list(self.sessions), exits={vid: list(entry) for vid, entry in self.exits.items()})
