"""Last-mile actuator checks. Each call accepts one LocalView and proposal."""
from dataclasses import dataclass, replace

from .contracts import Action, DELTAS, MessageKind, Move, RELEASES, Service, manhattan
from .navigation import can_enter, holding_cells, phase


DOCK = frozenset({Service.DOCK_SHORT, Service.DOCK_FULL})
SHORT = frozenset({Service.DOCK_SHORT, Service.CHARGE_SHORT, Service.RELEASE_SHORT})


@dataclass(frozen=True, slots=True)
class ShieldResult:
    reason: str
    mode: str
    destination: tuple[int, int] | None
    intervened: bool


def cell_type(grid, cell):
    if cell == grid.exit_position:
        return "exit_conflict"
    if cell in grid.stations:
        return "station_conflict"
    if cell is not None and any(cell in holding_cells(grid, port) for port in grid.stations):
        return "buffer_conflict"
    return "vertex_conflict"


def service_error(view, action):
    own, grid = view.self_state, view.static_map
    service = action.service
    if service == Service.NONE:
        return None
    sid = action.station_id
    if sid >= len(grid.stations) or own.position != grid.stations[sid]:
        return "station_wrong_cell"
    if service in DOCK:
        if own.phase != "active" or own.dock_online is not True or own.fully_charged:
            return "station_cannot_dock"
    elif own.phase != "charging":
        return "station_no_active_session"
    if service in RELEASES:
        goal = grid.short_target if service in SHORT else grid.full_target
        if own.battery < goal:
            return "station_early_release"
    return None


def guard(view, decision):
    """Stop only this robot. World never picks a winner on its behalf."""
    own, grid = view.self_state, view.static_map
    action = decision.action
    outgoing = decision.outgoing
    dest = None
    if outgoing:
        intent = outgoing
        invalid_station = (intent.kind == MessageKind.INTENT and
                           (intent.station_id >= len(grid.stations) or intent.eta_tick < view.tick))
        invalid_yield = (intent.kind == MessageKind.YIELD_REQUEST and
                         (not grid.walkable(intent.yield_cell) or manhattan(own.position,intent.yield_cell) != 1))
        if invalid_station or invalid_yield:
            decision = replace(decision, outgoing=None)
    message_changed = outgoing is not decision.outgoing

    def stop(reason, mode, keep_service=False):
        checked = Action(service=action.service, station_id=action.station_id) if keep_service else Action()
        return replace(decision, action=checked), ShieldResult(reason, mode, dest, True)

    if own.phase in {"dead", "completed"} or own.battery <= 0:
        return stop("inactive", "physical")
    issue = service_error(view, action)
    if issue:
        return stop(issue, "physical")
    if action.move == Move.WAIT:
        return decision, ShieldResult("invalid_message" if message_changed else "wait", "stationary", None, message_changed)

    dx, dy = DELTAS[action.move]
    dest = (own.position[0]+dx, own.position[1]+dy)
    keep_service = action.service == Service.RELEASE_FULL
    if own.phase == "charging" and action.service not in RELEASES:
        return stop("charging_body", "physical")
    if not grid.walkable(dest):
        return stop("wall_or_boundary", "physical", keep_service)
    if own.battery <= grid.move_drain:
        return stop("insufficient_move_energy", "physical", keep_service)
    if view.sensor_radius < 1:
        return stop("unknown_neighbor", "sensor", keep_service)
    if dest == grid.exit_position and not (own.fully_charged or action.service == Service.RELEASE_FULL):
        return stop("exit_before_full_charge", "physical")
    if dest in grid.stations:
        sid = grid.stations.index(dest)
        reading = view.station_readings[sid]
        if reading.online is False and reading.observed_tick == view.tick:
            return stop("station_closed", "physical", keep_service)
    occupied = {peer.position for peer in view.visible_robots}
    if dest in occupied:
        return stop(cell_type(grid,dest), "occupied_prevents_edge_swap", keep_service)

    # Disagreement or missing radio grants cannot authorize a conflicting move.
    # All contenders for this particular destination have distinct phases.
    if not can_enter(view, dest, occupied):
        return stop(cell_type(grid,dest), "yield_phase", keep_service)
    mode = "scheduled_phase" if phase(own.position) == view.tick % 5 else "sole_visible_contender"
    return decision, ShieldResult("invalid_message" if message_changed else "approved",mode,dest,message_changed)
