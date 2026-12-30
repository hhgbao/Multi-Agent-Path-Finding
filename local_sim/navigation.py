"""Grid routing and a local movement guard, adapted from charging V2/V6."""
from collections import deque
from functools import lru_cache

from .contracts import DELTAS, Move, manhattan


@lru_cache(maxsize=4096)
def neighbors(grid, cell):
    x, y = cell
    return tuple((move, (x+dx, y+dy))
                 for move, (dx, dy) in DELTAS.items()
                 if move != Move.WAIT and grid.walkable((x+dx, y+dy)))


def flood(grid, goal, blocked=frozenset()):
    if goal in blocked or not grid.walkable(goal):
        return {}
    distance = {goal: 0}
    todo = deque([goal])
    while todo:
        cell = todo.popleft()
        for _, other in neighbors(grid, cell):
            if other not in distance and other not in blocked:
                distance[other] = distance[cell] + 1
                todo.append(other)
    return distance


@lru_cache(maxsize=128)
def travel_distances(grid, goal, forbidden):
    return flood(grid, goal, forbidden)


def phase(cell):
    return (cell[0] + 2 * cell[1]) % 5


def can_enter(view, dest, occupied):
    """Only use empty cells. Every contender for dest has a distinct phase."""
    origin = view.self_state.position
    if (view.sensor_radius < 1 or dest in occupied or manhattan(origin, dest) != 1
            or not view.static_map.walkable(dest)):
        return False
    if phase(origin) == view.tick % 5:
        return True
    # At radius two every potential contender for dest is visible.
    return view.sensor_radius >= 2 and all(manhattan(cell, dest) != 1 for cell in occupied)


def walk(view, goal, occupied, forbidden):
    origin = view.self_state.position
    if origin == goal:
        return Move.WAIT, "at_goal"
    blocked = (set(occupied) | set(forbidden)) - {origin}
    field = flood(view.static_map, goal, blocked)
    if origin not in field:
        return Move.WAIT, "route_blocked"
    choices = [(field[dest], move, dest) for move, dest in neighbors(view.static_map, origin)
               if dest in field and field[dest] < field[origin]]
    for _, move, dest in choices:
        if can_enter(view, dest, occupied):
            return move, "advance"
    return Move.WAIT, "yield_phase"


@lru_cache(maxsize=32)
def holding_cells(grid, port):
    """Prefer bays off one canonical path from each port to EXIT."""
    ports = frozenset(grid.stations)
    to_exit = travel_distances(grid, grid.exit_position, frozenset())
    protected = set(ports) | {grid.exit_position}
    for start in ports:
        cell = start
        while to_exit.get(cell, 0):
            cell = min(dest for _, dest in neighbors(grid, cell)
                       if to_exit.get(dest) == to_exit[cell] - 1)
            protected.add(cell)
    return tuple(cell for cell, d in travel_distances(grid, port, frozenset()).items()
                 if 2 <= d <= 4 and cell not in protected and len(neighbors(grid, cell)) >= 2)
