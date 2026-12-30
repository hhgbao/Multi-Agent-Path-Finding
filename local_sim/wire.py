"""JSON protocol. Neither World nor policy objects cross this boundary."""
from dataclasses import asdict
import json

from .contracts import (Action, Decision, Delivery, Intent, LocalView, Message,
                        MessageKind, Move, SelfState, Service, StaticMap, StationAssessment, StationReading, VisibleRobot)


def encode(value):
    return json.dumps(asdict(value), separators=(",", ":"), sort_keys=True, allow_nan=False)


def read_intent(data):
    params = {**data, "kind": MessageKind(data["kind"])}
    if params.get("yield_cell") is not None:
        params["yield_cell"] = tuple(params["yield_cell"])
    return Intent(**params)


def read_delivery(data):
    packet = data["message"]
    message = Message(**{**packet, "intent": read_intent(packet["intent"])})
    return Delivery(**{**data, "message": message})


def read_view(line):
    data = json.loads(line)
    grid = data["static_map"]
    own = data["self_state"]
    return LocalView(**{
        **data,
        "static_map": StaticMap(**{**grid, "rows": tuple(grid["rows"]), "stations": tuple(map(tuple, grid["stations"])),
                                  "exit_position": tuple(grid["exit_position"])}),
        "self_state": SelfState(**{**own, "position": tuple(own["position"])}),
        "visible_robots": tuple(VisibleRobot(**{**x, "position": tuple(x["position"])})
                                for x in data["visible_robots"]),
        "station_readings": tuple(StationReading(**x) for x in data["station_readings"]),
        "inbox": tuple(read_delivery(x) for x in data["inbox"]),
    })


def read_decision(line):
    data = json.loads(line)
    action = data["action"]
    return Decision(**{
        **data,
        "action": Action(**{**action, "move": Move(action["move"]), "service": Service(action["service"])}),
        "outgoing": None if data["outgoing"] is None else read_intent(data["outgoing"]),
        "assessments": tuple(StationAssessment(**x) for x in data.get("assessments", ())),
    })
