"""Own-history recovery and requests to yield. The shield certifies every move."""
from collections import deque
from dataclasses import dataclass, replace
from math import floor

from .contracts import Action, Intent, MessageKind, Move, Service, manhattan
from .navigation import flood, neighbors, travel_distances, walk


@dataclass(frozen=True, slots=True)
class RecoveryStatus:
    event: str
    stalled_ticks: int
    reconsider_station: bool = False
    peer: str | None = None


class LocalRecovery:
    stall_limit = 6
    starvation_limit = 24

    def __init__(self):
        self.progress = deque(maxlen=8)
        self.goal = None
        self.stall = 0
        self.best_distance = None
        self.escape = None
        self.return_tick = 0
        self.request_tick = -100

    def destination(self, view, decision):
        if view.self_state.fully_charged:
            return view.static_map.exit_position
        sid = decision.target_station
        if sid is not None and sid < len(view.static_map.stations):
            return view.static_map.stations[sid]
        return None

    def forbidden(self, view, goal):
        return (set(view.static_map.stations) | {view.static_map.exit_position}) - {goal,view.self_state.position}

    def budget(self, view, distance=0):
        grid = view.static_map
        surplus = view.self_state.battery-grid.move_drain*distance-grid.reserve
        return max(0,floor(surplus/grid.wait_drain))

    def directional_blocker(self, view, target, occupied):
        if target is None:
            return None
        origin = view.self_state.position
        distance = travel_distances(view.static_map,target,frozenset(self.forbidden(view,target)))
        toward = [cell for _, cell in neighbors(view.static_map,origin)
                  if distance.get(cell,float("inf")) < distance.get(origin,float("inf"))]
        return next((occupied[cell] for cell in toward if cell in occupied),None)

    def retreat(self, view, blocked, goal, pressure=None):
        origin, grid = view.self_state.position, view.static_map
        forbidden = self.forbidden(view,None)
        distances = flood(grid,origin,(set(blocked) | forbidden) - {origin})
        candidates = [cell for cell, distance in distances.items()
                      if 1 <= distance <= min(3,view.sensor_radius)
                      and distance*grid.move_drain+grid.reserve < view.self_state.battery]
        if not candidates:
            return Move.WAIT, None
        # Prefer a nearby turnout with a separate connection. Avoid retracing
        # the last failed few steps when there is another equally safe way out.
        recent = set(self.progress)
        def on_approach_axis(cell):
            if pressure is None:
                return False
            return (cell[1] == origin[1]) if pressure[0] != origin[0] else (cell[0] == origin[0])

        candidates.sort(key=lambda cell: (on_approach_axis(cell), len(neighbors(grid,cell)) < 3, cell in recent,
                                          distances[cell], -(manhattan(cell,goal) if goal else 0), cell))
        for candidate in candidates:
            move,_ = walk(view,candidate,blocked,self.forbidden(view,candidate))
            if move != Move.WAIT:
                return move,candidate
        return Move.WAIT,None

    def confirm_progress(self, view, goal):
        origin = view.self_state.position
        if goal != self.goal:
            self.goal, self.stall, self.best_distance = goal,0,None
            self.progress.clear()
        self.progress.append(origin)
        distance = None if goal is None else travel_distances(
            view.static_map,goal,frozenset(self.forbidden(view,goal))).get(origin)
        if distance is not None and (self.best_distance is None or distance < self.best_distance):
            self.best_distance, self.stall = distance,0
        elif goal is not None:
            self.stall += 1
        recent = list(self.progress)[-6:]
        oscillates = (len(recent) == 6 and recent[0] != recent[1] and
                      recent[::2] == [recent[0]]*3 and recent[1::2] == [recent[1]]*3)
        return distance,oscillates

    def correct(self, view, proposal):
        own = view.self_state
        goal = self.destination(view,proposal)
        if proposal.action.service != Service.NONE or own.phase != "active":
            self.stall, self.best_distance, self.escape = 0,None,None
            self.progress.clear()
            return proposal, RecoveryStatus("service",0)

        distance, oscillates = self.confirm_progress(view,goal)
        occupied = {peer.position:peer for peer in view.visible_robots}
        if self.escape is not None:
            if view.tick < self.return_tick:
                move,_ = walk(view,self.escape,occupied,self.forbidden(view,self.escape))
                return replace(proposal,action=Action(move),reason="recovery_retreat"), RecoveryStatus("retreat_hold",self.stall)
            self.escape = None
        if own.battery <= view.static_map.move_drain:
            return replace(proposal,action=Action(),reason="recovery_emergency_wait"), RecoveryStatus("energy_emergency",self.stall)

        peers = {peer.robot_id:peer for peer in view.visible_robots}
        for delivery in view.inbox:
            packet, intent = delivery.message,delivery.message.intent
            if intent.kind != MessageKind.YIELD_REQUEST or intent.yield_cell != own.position:
                continue
            peer = peers.get(packet.sender_id)
            if (peer and manhattan(peer.position,own.position)==1 and view.tick-packet.sent_tick<=3
                    and intent.wait_budget+4 < self.budget(view,distance or 0)):
                move,bay = self.retreat(view,occupied,goal,peer.position)
                if move != Move.WAIT:
                    self.escape,self.return_tick = bay,view.tick+6
                    d = replace(proposal,action=Action(move),reason="recovery_yield_peer")
                    return d, RecoveryStatus("yield_for_peer",self.stall,peer=peer.robot_id)

        blocker = self.directional_blocker(view,goal,occupied)
        blocked = (proposal.reason.endswith("route_blocked") or
                   proposal.reason in {"exit_wait_occupied","no_reachable_station"} or blocker is not None)
        if oscillates:
            move,bay = self.retreat(view,occupied,goal)
            if move != Move.WAIT:
                self.escape,self.return_tick = bay,view.tick+6
                return replace(proposal,action=Action(move),reason="recovery_livelock_retreat"), RecoveryStatus("livelock_retreat",self.stall)
            return replace(proposal,action=Action(),reason="recovery_livelock_wait"), RecoveryStatus("livelock_wait",self.stall)
        if goal is None or self.stall < self.stall_limit or not blocked:
            if proposal.reason == "no_reachable_station":
                return proposal, RecoveryStatus("no_energy_feasible_station",self.stall,True)
            return proposal, RecoveryStatus("monitor",self.stall)

        move,why = walk(view,goal,occupied,self.forbidden(view,goal))
        if move != Move.WAIT and proposal.action.move == Move.WAIT:
            return replace(proposal,action=Action(move),reason="recovery_replan"), RecoveryStatus("local_replan",self.stall)
        if (blocker and not own.fully_charged and manhattan(own.position,blocker.position)==1):
            remaining = self.budget(view,distance or 0)
            if remaining <= 30 and view.tick-self.request_tick>=3:
                self.request_tick = view.tick
                message = Intent(MessageKind.YIELD_REQUEST,wait_budget=remaining,yield_cell=blocker.position)
                return replace(proposal,outgoing=message,reason="recovery_request_yield"), RecoveryStatus("request_yield",self.stall,peer=blocker.robot_id)
            # Under radio silence, both bodies use the same ID ordering for
            # a local retreat. This never replaces the phase grant to move.
            if why == "route_blocked" and own.robot_id > blocker.robot_id:
                move,bay = self.retreat(view,occupied,goal,blocker.position)
                if move != Move.WAIT:
                    self.escape,self.return_tick = bay,view.tick+6
                    return replace(proposal,action=Action(move),reason="recovery_retreat"), RecoveryStatus("retreat",self.stall,peer=blocker.robot_id)
        label = "starvation_risk" if self.stall >= self.starvation_limit else "local_stall"
        return proposal, RecoveryStatus(label,self.stall,True,blocker.robot_id if blocker else None)
