"""Development scenarios for the decentralized charging policy."""
def fixture(rows, exit_cell, stations, starts, batteries, events=()):
    return {"geometry": {"board": "\n".join(rows), "exit": exit_cell, "stations": stations,
                         "starts": starts, "batteries": batteries, "station_events": events}}


def room(width, height):
    return ["." * width] * height


SCENARIOS = {
    "solo": fixture(room(9, 5), (8, 2), [(4, 2)], [(1, 2)], [8]),
    "two_ports": fixture(room(13, 7), (12, 3), [(5, 2), (5, 4)],
                         [(2, 2), (2, 3), (2, 4), (1, 1)], [12, 16, 14, 15]),
    "one_port": fixture(room(12, 8), (11, 4), [(5, 4)],
                        [(5, 3), (2, 4), (3, 6)], [7, 11, 14]),
    "tight_queue": fixture(room(12, 8), (11, 4), [(5, 4)],
                           [(5, 4), (4, 4), (3, 6)], [7, 3.4, 14]),
    "wall_detour": fixture([".....#......."] * 6 + ["............."] * 3,
                           (12, 4), [(7, 3), (3, 7)],
                           [(3, 3), (2, 2), (3, 5), (7, 6)], [11, 13, 12, 15]),
    "narrow": fixture(["###############", "#....#####....#", "#....#####....#",
                       "...............", "#....##.##....#", "#....#####....#",
                       "###############"],
                      (14, 3), [(11, 2), (2, 4)],
                      [(1, 2), (2, 2), (3, 4), (11, 4), (12, 4), (12, 1)], [13, 12, 12, 14, 18, 15]),
    "port_outage": fixture(room(13, 7), (12, 3), [(5, 2), (5, 4)],
                           [(2, 2), (2, 3), (2, 4), (1, 1)], [12, 16, 14, 15],
                           [{"tick": 2, "station_id": 0, "available": False},
                            {"tick": 18, "station_id": 0, "available": True}]),
    "eight_robots": fixture(room(15, 9), (14, 4), [(6, 2), (6, 6)],
                            [(1, 1), (2, 2), (3, 2), (3, 3), (1, 6), (2, 7), (3, 6), (2, 5)],
                            [13, 12, 16, 15, 17, 16, 18, 19]),
    "blocked_exit": fixture(room(9, 5), (8, 2), [(5, 2)], [(5, 2), (8, 2)], [19, 33.4]),
}
