"""Construct a detached LocalView inside the simulator."""
from dataclasses import dataclass

from .contracts import LocalView, SelfState, StaticMap, StationReading, VisibleRobot, manhattan


@dataclass(frozen=True, slots=True)
class LocalConfig:
    sensor_radius: int = 5
    beacon_radius: int = 8
    message_radius: int = 8
    max_neighbors: int = 8
    station_ttl: int = 6
    message_ttl: int = 5
    beacon_enabled: bool = True
    messages_enabled: bool = True

    def __post_init__(self):
        for name in ("sensor_radius", "beacon_radius", "message_radius", "max_neighbors",
                     "station_ttl", "message_ttl"):
            value = getattr(self, name)
            minimum = 2 if name == "message_ttl" else 1 if name in {"max_neighbors", "station_ttl"} else 0
            if type(value) is not int or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
        for name in ("beacon_enabled", "messages_enabled"):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"{name} must be boolean")


class Sensors:
    def __init__(self, world, lock, config):
        rows = tuple("".join("#" if cell == "#" else "." for cell in row) for row in world.board)
        options = lock["options"]
        reserve = max(options["charging_policy"]["reserve"], options["assignment_safety_margin"])
        self.grid = StaticMap(rows, tuple(world.stations), world.exit,
                              world.short_target, world.full_target, world.move_drain,
                              world.wait_drain, lock["defaults_in_archive"]["request_threshold"],
                              world.charge_rate, reserve)
        self.config = config
        self.cache = {}

    def observe(self, world, robot_id, deliveries, availability=(), network_reports=None):
        own = world.robots[robot_id]
        tick = world.tick
        cfg = self.config
        active = {vid: r.position for vid, r in world.robots.items() if r.phase != "completed"}
        x, y = own.position
        visible = tuple(VisibleRobot(vid, p) for vid, p in sorted(active.items())
                        if vid != robot_id and max(abs(x-p[0]), abs(y-p[1])) <= cfg.sensor_radius)
        occupied = set(active.values())
        changed = dict(availability)
        readings = []
        cache = self.cache.setdefault(robot_id, {})
        if network_reports is not None:
            for report in network_reports:
                old = cache.get(report.station_id)
                if old is None or report.observed_tick > old.observed_tick:
                    cache[report.station_id] = report
        for sid, pos in enumerate(self.grid.stations):
            if (network_reports is None and cfg.beacon_enabled
                    and manhattan(own.position, pos) <= cfg.beacon_radius):
                reading = StationReading(sid, changed.get(sid, world.online[sid]),
                                         pos in occupied or bool(world.ports[sid]), tick)
                cache[sid] = reading
            else:
                reading = cache.get(sid)
                if reading is None or reading.age_at(tick) >= cfg.station_ttl or not cfg.beacon_enabled:
                    cache.pop(sid, None)
                    reading = StationReading(sid, None, None, None)
            readings.append(reading)
        inbox = tuple(d for d in deliveries if d.receiver_id == robot_id
                      and d.message.sender_id != robot_id
                      and d.message.sent_tick < d.received_tick <= tick < d.message.expires_tick)
        dock = next((i for i, p in enumerate(self.grid.stations) if p == own.position), None)
        dock_online = None if dock is None else changed.get(dock,world.online[dock])
        return LocalView(tick, self.grid, SelfState(robot_id, own.position, own.battery, own.phase,
                                                   own.fully_charged,dock_online), cfg.sensor_radius, cfg.beacon_radius,
                         visible, tuple(readings), inbox[:cfg.max_neighbors])
