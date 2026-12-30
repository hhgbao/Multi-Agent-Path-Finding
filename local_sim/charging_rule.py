"""Energy-aware local charging policy. Imports only robot-side contracts/routing."""
from math import ceil, floor

from .contracts import Action, Decision, Intent, MessageKind, Move, Service, StationAssessment, manhattan
from .navigation import flood, holding_cells, neighbors, travel_distances, walk
from .service_forecast import forecast_service


class ChargingRule:
    dwell_ticks = 3
    switch_gain = 4.0
    renew_ticks = 2
    occupied_delay = 12
    lease_delay = 10
    unknown_delay = 4

    def __init__(self):
        self.requested = False
        self.target = None
        self.choice_tick = 0
        self.advertised = None
        self.short_done = False
        self.short_session = False
        self.holding = None
        self.parking = None
        self.park_until = 0

    def forbidden(self, view, goal):
        grid = view.static_map
        return (frozenset(grid.stations) | {grid.exit_position}) - {goal, view.self_state.position}

    def assess(self, view):
        own = view.self_state
        grid = view.static_map
        options = []
        for reading in view.station_readings:
            sid = reading.station_id
            port = grid.stations[sid]
            age = reading.age_at(view.tick)
            if (own.dock_online is False if own.position == port else reading.online is False):
                continue
            distance = travel_distances(grid, port, self.forbidden(view, port)).get(own.position)
            if distance is None or own.battery <= grid.move_drain * distance:
                continue
            eta = (view.tick + distance, own.robot_id)
            ahead = sum(d.message.intent.station_id == sid
                        and (d.message.intent.eta_tick, d.message.sender_id) < eta for d in view.inbox)
            wait = ((self.occupied_delay if reading.occupied and own.position != port else 0)
                    + ahead * self.lease_delay + (self.unknown_delay if age is None else min(age, 5)))
            forecast = forecast_service(own.battery, distance, wait, move_drain=grid.move_drain,
                                        wait_drain=grid.wait_drain, reserve=grid.reserve)
            score = forecast.service_ticks + 12 * max(0, -forecast.margin)
            options.append(StationAssessment(sid, distance, wait, ahead, forecast.margin, round(score, 4)))
        return tuple(options)

    def station_priority(self, view, assessment):
        """Lower is better. The future learned policy can replace this function."""
        return assessment.score

    def choose(self, view, options):
        previous = next((o for o in options if o.station_id == self.target), None)
        scores = {o.station_id: self.station_priority(view, o) for o in options}
        selected = min(options, key=lambda o: (scores[o.station_id], o.steps, o.station_id), default=None)
        if previous is not None and selected.station_id != previous.station_id:
            # A low-energy robot should not spend extra moves chasing noisy
            # changes in queue forecasts. An unavailable station is excluded.
            low_energy_detour = (self.wait_budget(view, previous.steps) <= 40
                                  and selected.steps > previous.steps)
            margin_switch = (view.reconsider_station and selected.margin >= 0
                             and scores[selected.station_id] < scores[previous.station_id])
            if (low_energy_detour or (not margin_switch and (
                    view.tick - self.choice_tick < self.dwell_ticks
                    or scores[previous.station_id] - scores[selected.station_id] < self.switch_gain))):
                selected = previous
        sid = None if selected is None else selected.station_id
        if self.target != sid:
            self.target, self.choice_tick, self.holding = sid, view.tick, None
            changed = True
        else:
            changed = False
        return selected, changed

    def announce(self, view, selected):
        if selected is None:
            if self.advertised is not None:
                self.advertised = None
                return Intent(MessageKind.CANCEL)
            return None
        sid = selected.station_id
        if (self.advertised is None or self.advertised[0] != sid
                or view.tick - self.advertised[1] >= self.renew_ticks):
            self.advertised = (sid, view.tick)
            return Intent(MessageKind.INTENT, sid, view.tick + selected.steps,
                          wait_budget=self.wait_budget(view, selected.steps))
        return None

    def wait_budget(self, view, distance):
        grid = view.static_map
        margin = view.self_state.battery - grid.move_drain * distance - grid.reserve
        return max(0, floor(margin / grid.wait_drain))

    def hold_point(self, view, port, occupied):
        grid = view.static_map
        origin = view.self_state.position
        forbidden = self.forbidden(view, port) | {port}
        field = flood(grid, origin, (set(occupied) | forbidden) - {origin})
        if self.holding in field:
            return self.holding
        candidates = [cell for cell in holding_cells(grid, port) if cell in field]
        if not candidates:
            return origin
        to_port = travel_distances(grid, port, frozenset())
        return min(candidates, key=lambda cell: (field[cell] + to_port[cell], field[cell], cell))

    def walk_to_exit(self, view, occupied):
        grid = view.static_map
        goal = grid.exit_position
        if goal not in occupied:
            return walk(view, goal, occupied, self.forbidden(view, goal))
        # Filter EXIT from motion while a body is present. An open lobby lets
        # us approach an adjacent cell. Keep a single-cell throat clear.
        approaches = [pos for _, pos in neighbors(grid, goal) if pos not in grid.stations]
        if len(approaches) < 2 or view.self_state.position in approaches:
            return Move.WAIT, "wait_occupied"
        origin = view.self_state.position
        blocked = (occupied | set(self.forbidden(view, goal))) - {origin}
        reachable = flood(grid, origin, blocked)
        free = [pos for pos in approaches if pos in reachable]
        if not free:
            return Move.WAIT, "wait_occupied"
        staging = min(free, key=lambda pos: (reachable[pos], pos))
        move, reason = walk(view, staging, occupied, self.forbidden(view, staging))
        return move, f"stage_occupied_{reason}" if move != Move.WAIT else "wait_occupied"

    def serve(self, view, occupied):
        own = view.self_state
        grid = view.static_map
        sid = grid.stations.index(own.position)
        if own.battery >= grid.full_target:
            self.short_session = False
            move, _ = self.walk_to_exit(view, occupied)
            return Decision(Action(move, Service.RELEASE_FULL, sid), self.announce(view, None), "full_release", sid)
        if self.short_session and own.battery >= grid.short_target:
            # Prefer to yield only when a recently announced contender is due soon and cannot wait
            # safely for a full top-up with a small handoff margin.
            remaining = ceil((grid.full_target - own.battery) / grid.charge_rate)
            waiting = any(intent.station_id == sid and intent.eta_tick <= view.tick + remaining
                          and intent.wait_budget is not None
                          and intent.wait_budget <= remaining + 4
                          for intent in (d.message.intent for d in view.inbox))
            bay = self.hold_point(view, own.position, occupied) if waiting else own.position
            if bay != own.position:
                blocked = self.forbidden(view, bay)
                route = flood(grid, bay, (set(occupied) | blocked) - {own.position})
                distance = route.get(own.position)
                # Check both legal legs. Allow four phase waits per move,
                # plus the planned six parked ticks. Future traffic can add delay.
                back = travel_distances(grid, own.position, self.forbidden(view, own.position)).get(bay)
                affordable = (distance is not None and back is not None and forecast_service(
                    own.battery, distance + back, 6 + 4 * (distance + back),
                    move_drain=grid.move_drain, wait_drain=grid.wait_drain, reserve=grid.reserve).margin > 0)
                if affordable:
                    move, reason = walk(view, bay, occupied, blocked)
                    if move != Move.WAIT:
                        self.parking, self.park_until = bay, view.tick + distance + 6
                        self.short_done, self.short_session = True, False
                        self.target, self.holding = None, None
                        return Decision(Action(move, Service.RELEASE_SHORT, sid), self.announce(view, None),
                                        "yield_short", sid)
                    if reason == "yield_phase":
                        return Decision(Action(service=Service.CHARGE_SHORT, station_id=sid),
                                        reason="yield_wait_phase", target_station=sid)
            self.short_done, self.short_session = True, False
        service = Service.CHARGE_SHORT if self.short_session else Service.CHARGE_FULL
        return Decision(Action(service=service, station_id=sid), reason=service.value, target_station=sid)

    def decide(self, view):
        own = view.self_state
        grid = view.static_map
        occupied = {peer.position for peer in view.visible_robots}
        if own.fully_charged:
            move, reason = self.walk_to_exit(view, occupied)
            return Decision(Action(move), self.announce(view, None), f"exit_{reason}")
        if own.phase == "charging":
            return self.serve(view, occupied)
        if not self.requested and own.battery >= grid.request_threshold:
            return Decision(reason="above_request_threshold")
        self.requested = True
        if self.parking is not None:
            if view.tick < self.park_until:
                move, reason = walk(view, self.parking, occupied, self.forbidden(view, self.parking))
                return Decision(Action(move), reason=f"parking_{reason}")
            self.parking = None
        options = self.assess(view)
        selected, changed = self.choose(view, options)
        if selected is None:
            return Decision(outgoing=self.announce(view, None), reason="no_reachable_station")
        sid = selected.station_id
        port = grid.stations[sid]
        reading = view.station_readings[sid]
        if own.position == port:
            if own.dock_online is not True:
                return Decision(reason="wait_station_beacon", target_station=sid, assessments=options)
            self.short_session = own.battery < grid.short_target and not self.short_done
            service = Service.DOCK_SHORT if self.short_session else Service.DOCK_FULL
            return Decision(Action(service=service, station_id=sid), self.announce(view, None),
                            service.value, sid, options)
        target = port
        if port in occupied or (reading.occupied is True and reading.observed_tick == view.tick):
            if (manhattan(own.position, port) == 1 and self.wait_budget(view, selected.steps) <= 22):
                target = own.position
            elif manhattan(own.position, port) <= 4:
                self.holding = self.hold_point(view, port, occupied)
                target = self.holding
        else:
            self.holding = None
        blocked = self.forbidden(view, target)
        if target != port and own.position != port:
            blocked = blocked | {port}
        move, reason = walk(view, target, occupied, blocked)
        if changed:
            reason = f"select_station_{reason}"
        elif target != port:
            reason = f"queue_{reason}"
        return Decision(Action(move), self.announce(view, selected), reason, sid, options)
