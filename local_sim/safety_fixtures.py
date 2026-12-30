"""Scripted faulty policies and small closed-loop recovery fixtures."""
from .contracts import Action, Decision, Move, Service


class MoveEast:
    def decide(self, view):
        return Decision(Action(Move.EAST),reason="test_always_east")


class MoveWest:
    def decide(self, view):
        return Decision(Action(Move.WEST),reason="test_always_west")


class PrematureDock:
    def decide(self, view):
        return Decision(Action(service=Service.DOCK_SHORT,station_id=0),reason="test_dock_anywhere")


class Oscillating:
    def decide(self, view):
        direction = Move.EAST if view.self_state.position[0] <= 2 else Move.WEST
        return Decision(Action(direction),reason="test_oscillating",target_station=0)


class StalledActor:
    def decide(self, view):
        return Decision(reason="test_route_blocked",target_station=0)


FAULT_POLICIES = {"test_east":MoveEast,"test_west":MoveWest,"test_dock":PrematureDock,
                 "test_oscillation":Oscillating,"test_stalled":StalledActor}
