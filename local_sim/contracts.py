"""Immutable values at the simulator-to-policy boundary."""
from dataclasses import dataclass
from enum import Enum


Position = tuple[int, int]


def manhattan(p: Position, q: Position) -> int:
    return abs(p[0] - q[0]) + abs(p[1] - q[1])


class Move(str, Enum):
    WAIT = "wait"
    NORTH = "north"
    EAST = "east"
    SOUTH = "south"
    WEST = "west"


DELTAS = {
    Move.WAIT: (0, 0), Move.NORTH: (0, -1), Move.EAST: (1, 0),
    Move.SOUTH: (0, 1), Move.WEST: (-1, 0),
}


class Service(str, Enum):
    NONE = "none"
    DOCK_SHORT = "dock_short"
    DOCK_FULL = "dock_full"
    CHARGE_SHORT = "charge_short"
    CHARGE_FULL = "charge_full"
    RELEASE_SHORT = "release_short"
    RELEASE_FULL = "release_full"


RELEASES = frozenset({Service.RELEASE_SHORT, Service.RELEASE_FULL})


class MessageKind(str, Enum):
    INTENT = "intent"
    CANCEL = "cancel"
    YIELD_REQUEST = "yield_request"


@dataclass(frozen=True, slots=True)
class StaticMap:
    rows: tuple[str, ...]
    stations: tuple[Position, ...]
    exit_position: Position
    short_target: float
    full_target: float
    move_drain: float
    wait_drain: float
    request_threshold: float
    charge_rate: float = 5.0
    reserve: float = 2.0

    def walkable(self, cell: Position) -> bool:
        x, y = cell
        return 0 <= y < len(self.rows) and 0 <= x < len(self.rows[y]) and self.rows[y][x] != "#"


@dataclass(frozen=True, slots=True)
class SelfState:
    robot_id: str
    position: Position
    battery: float
    phase: str
    fully_charged: bool
    dock_online: bool | None = None


@dataclass(frozen=True, slots=True)
class VisibleRobot:
    robot_id: str
    position: Position


@dataclass(frozen=True, slots=True)
class StationReading:
    station_id: int
    online: bool | None
    occupied: bool | None
    observed_tick: int | None
    commitments: int | None = None

    def age_at(self, tick: int) -> int | None:
        return None if self.observed_tick is None else tick - self.observed_tick


@dataclass(frozen=True, slots=True)
class Intent:
    """Policy proposal. The radio adds identity, sequence and transmission time."""
    kind: MessageKind
    station_id: int | None = None
    eta_tick: int | None = None
    wait_budget: int | None = None
    yield_cell: Position | None = None

    def __post_init__(self):
        if not isinstance(self.kind, MessageKind):
            raise ValueError("Unknown message kind")
        if self.kind == MessageKind.INTENT:
            if type(self.station_id) is not int or self.station_id < 0:
                raise ValueError("INTENT requires a nonnegative station ID")
            if type(self.eta_tick) is not int or self.eta_tick < 0:
                raise ValueError("INTENT requires a nonnegative ETA")
            if self.wait_budget is not None and (type(self.wait_budget) is not int or self.wait_budget < 0):
                raise ValueError("Wait budget must be a nonnegative number of ticks")
            if self.yield_cell is not None:
                raise ValueError("A station intent does not carry a yield cell")
        elif self.kind == MessageKind.YIELD_REQUEST:
            if (self.station_id is not None or self.eta_tick is not None
                    or not isinstance(self.yield_cell, tuple) or len(self.yield_cell) != 2
                    or any(type(x) is not int or x < 0 for x in self.yield_cell)
                    or type(self.wait_budget) is not int or self.wait_budget < 0):
                raise ValueError("Yield request requires a grid cell and wait budget")
        elif self.station_id is not None or self.eta_tick is not None or self.wait_budget is not None:
            raise ValueError("CANCEL does not carry station data")
        elif self.yield_cell is not None:
            raise ValueError("CANCEL does not carry a yield cell")


@dataclass(frozen=True, slots=True)
class Message:
    sender_id: str
    sequence: int
    sent_tick: int
    expires_tick: int
    intent: Intent


@dataclass(frozen=True, slots=True)
class Delivery:
    receiver_id: str
    received_tick: int
    message: Message


@dataclass(frozen=True, slots=True)
class LocalView:
    tick: int
    static_map: StaticMap
    self_state: SelfState
    sensor_radius: int
    beacon_radius: int
    visible_robots: tuple[VisibleRobot, ...]
    station_readings: tuple[StationReading, ...]
    inbox: tuple[Delivery, ...]
    reconsider_station: bool = False


@dataclass(frozen=True, slots=True)
class Action:
    move: Move = Move.WAIT
    service: Service = Service.NONE
    station_id: int | None = None

    def __post_init__(self):
        if not isinstance(self.move, Move) or not isinstance(self.service, Service):
            raise ValueError("Unknown robot action")
        if self.service == Service.NONE:
            if self.station_id is not None:
                raise ValueError("Only service actions take a station ID")
        elif type(self.station_id) is not int or self.station_id < 0:
            raise ValueError("Service requires a nonnegative station ID")
        if self.service not in RELEASES and self.service != Service.NONE and self.move != Move.WAIT:
            raise ValueError("Robot must stay in place while starting or continuing charging")


@dataclass(frozen=True, slots=True)
class StationAssessment:
    station_id: int
    steps: int
    wait_ticks: int
    incoming_ahead: int
    margin: float
    score: float


@dataclass(frozen=True, slots=True)
class Decision:
    action: Action = Action()
    outgoing: Intent | None = None
    reason: str = ""
    target_station: int | None = None
    assessments: tuple[StationAssessment, ...] = ()

    def __post_init__(self):
        if not isinstance(self.action, Action) or (self.outgoing is not None and not isinstance(self.outgoing, Intent)):
            raise ValueError("Decision requires an action and an optional message intent")
        if not isinstance(self.reason, str):
            raise ValueError("Reason must be text")
        if self.target_station is not None and (type(self.target_station) is not int or self.target_station < 0):
            raise ValueError("Invalid target station")
        if not isinstance(self.assessments, tuple) or any(not isinstance(s, StationAssessment) for s in self.assessments):
            raise ValueError("Invalid station assessments")
