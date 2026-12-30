"""Physical transitions reused by 9A and the controller-independent World."""
from collections import Counter


def drain(battery, amount):
    return max(0.0, round(battery - amount, 10))


def add_charge(battery, target, rate):
    return max(battery, min(target, battery + rate))


def has_port(online, occupied, capacity):
    return online and occupied < min(1, capacity)


def reached_exit(position, station_exit, fully_charged, dead):
    return not dead and fully_charged and station_exit is not None and position == station_exit


def movement_errors(before, after, walkable):
    """Check one joint step including stationary bodies and robots entering EXIT."""
    errors = []
    if before.keys() != after.keys():
        return ["active_robot_set"]
    if len(set(before.values())) != len(before):
        errors.append("invalid_start_occupancy")
    targets = Counter(after.values())
    if any(count > 1 for count in targets.values()):
        errors.append("vertex_conflict")
    owner = {p: robot for robot, p in before.items()}
    for robot, origin in before.items():
        dest = after[robot]
        if not walkable(*dest) or sum(abs(a-b) for a,b in zip(origin,dest)) > 1:
            errors.append("illegal_move")
        if dest != origin and dest in owner and after[owner[dest]] == origin:
            errors.append("edge_swap")
    return errors


def terminal_outcome(safety, dead, all_completed):
    if safety:
        return "safety_violation"
    if dead:
        return "battery_failure"
    if all_completed:
        return "success"
    return None
