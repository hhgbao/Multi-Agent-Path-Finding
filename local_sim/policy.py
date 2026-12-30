"""Small policies to exercise inputs and outputs in Step 2."""
from .contracts import Action, Decision, Intent, MessageKind, Move, Service, manhattan
from .charging_rule import ChargingRule
from .safety_fixtures import FAULT_POLICIES


class IdlePolicy:
    def decide(self, view):
        return Decision(reason="wait")


class ProbePolicy:
    """One short move, one intent and cancellation on a fixed schedule.

    The decision depends on visible occupancy and received messages.
    A complete charging policy belongs to Step 3.
    """
    def decide(self, view):
        own = view.self_state
        pos = own.position
        trapped = {r.position for r in view.visible_robots}
        dest = (pos[0]+1, pos[1])
        inbox_has_intent = bool(view.inbox)
        move = Move.WAIT
        reason = "peer_intent" if inbox_has_intent else "observe"
        if (view.tick == 0 and view.sensor_radius >= 1 and own.phase == "active"
                and own.battery > view.static_map.move_drain and view.static_map.walkable(dest)
                and dest not in trapped):
            move = Move.EAST
            reason = "visible_cell_free"
        outgoing = None
        if view.tick == 0 and view.static_map.stations:
            stations = list(enumerate(view.static_map.stations))
            sid, target = min(stations, key=lambda item: (manhattan(pos, item[1]), item[0]))
            outgoing = Intent(MessageKind.INTENT, sid, view.tick + manhattan(pos, target))
        elif view.tick == 2:
            outgoing = Intent(MessageKind.CANCEL)
        return Decision(Action(move), outgoing, reason)


class ChargingFixturePolicy:
    """A single-port fixture to exercise the typed service actions."""
    def decide(self, view):
        own = view.self_state
        sid = 0
        if own.phase == "charging":
            service = (Service.RELEASE_SHORT if own.battery >= view.static_map.short_target
                       else Service.CHARGE_SHORT)
            return Decision(Action(service=service, station_id=sid), reason="short_session")
        if view.tick == 0 and own.position == view.static_map.stations[sid]:
            return Decision(Action(service=Service.DOCK_SHORT, station_id=sid), reason="dock_here")
        return Decision(reason="wait")


POLICIES = {"idle": IdlePolicy, "probe": ProbePolicy, "charge_fixture": ChargingFixturePolicy,
            "charging_rule": ChargingRule, **FAULT_POLICIES}
