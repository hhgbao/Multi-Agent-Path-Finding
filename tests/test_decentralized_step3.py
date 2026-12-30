"""Closed-loop D-rule tests and local collision-guard checks."""
from dataclasses import replace
from itertools import combinations
import unittest

from integration.prepare import LOCK
from local_sim.charging_rule import ChargingRule
from local_sim.contracts import Move
from local_sim.navigation import can_enter, manhattan
from local_sim.scenarios import SCENARIOS, fixture
from local_sim.sensing import LocalConfig, Sensors
from run_decentralized import run_case
from shared_sim.world import World


class DecentralizedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {(name, enabled): run_case(case, enabled)
                    for name, case in SCENARIOS.items() for enabled in (True, False)}

    def test_complete_cycle_without_global_controller(self):
        for key, (result, trace) in self.runs.items():
            with self.subTest(case=key):
                self.assertEqual(result["outcome"], "success")
                self.assertEqual(result["qualified_exits"], result["robots"])
                self.assertEqual(result["dead"], 0)
                self.assertFalse(result["violations"])
                self.assertEqual(result["unserved"], 0)
                self.assertEqual(result["full_sessions"], result["robots"])
                self.assertTrue(all(f["state"]["tick"] == f["observed_tick"] + 1 for f in trace["frames"]))

    def test_radio_changes_a_station_selection_and_is_truly_disabled(self):
        on, trace = self.runs["two_ports", True]
        off, silent = self.runs["two_ports", False]
        self.assertTrue(all(not f["sent"] and not f["received"] for f in silent["frames"]))
        self.assertEqual(off["p2p_deliveries_scheduled"], 0)
        self.assertGreater(on["p2p_deliveries_scheduled"], 0)
        before = trace["frames"][3]["decisions"]["vehicle_3"]
        self.assertEqual(before["target_station"], 1)
        scores = {o["station_id"]: o for o in before["assessments"]}
        self.assertGreater(scores[0]["incoming_ahead"], scores[1]["incoming_ahead"])
        self.assertGreater(scores[0]["score"], scores[1]["score"])
        self.assertEqual(silent["frames"][3]["decisions"]["vehicle_3"]["target_station"], 0)

    def test_tight_robot_gets_short_charge_and_urgent_peer_gets_port_earlier(self):
        on, trace = self.runs["tight_queue", True]
        off, _ = self.runs["tight_queue", False]
        releases = [(f, vid, d) for f in trace["frames"] for vid,d in f["decisions"].items()
                    if d["reason"] == "yield_short"]
        self.assertEqual(len(releases), 1)
        frame, vid, decision = releases[0]
        self.assertEqual(vid, "vehicle_0")
        self.assertNotEqual(decision["action"]["move"], Move.WAIT)
        self.assertTrue(any(p["message"]["sender_id"] == "vehicle_1"
                            and p["message"]["intent"]["wait_budget"] <= 18
                            for p in frame["views"][vid]["inbox"]))
        self.assertLess(on["first_charge"]["vehicle_1"], off["first_charge"]["vehicle_1"])
        self.assertTrue(any(s["vehicle_id"] == vid and not s["will_resume"] for s in on["sessions"]))
        self.assertEqual(off["short_sessions"], 0)

    def test_station_closure_changes_goal_without_reading_a_global_schedule(self):
        result, trace = self.runs["port_outage", True]
        self.assertEqual(trace["frames"][0]["decisions"]["vehicle_0"]["target_station"], 0)
        self.assertEqual(trace["frames"][1]["decisions"]["vehicle_0"]["target_station"], 1)
        self.assertFalse(trace["frames"][1]["views"]["vehicle_0"]["station_readings"][0]["online"])
        self.assertEqual(result["qualified_exits"], 4)

    def test_wall_changes_choice_relative_to_manhattan(self):
        _, trace = self.runs["wall_detour", True]
        start = trace["scenario"]["starts"][0]
        ports = trace["scenario"]["stations"]
        self.assertEqual(manhattan(start, ports[0]), manhattan(start, ports[1]))
        d = trace["frames"][0]["decisions"]["vehicle_0"]
        self.assertEqual({s["station_id"]: s["steps"] for s in d["assessments"]}, {0: 10, 1: 4})
        self.assertEqual(d["target_station"], 1)

    def test_no_service_when_impossible_reports_failure(self):
        case = fixture(["..#....", "..#....", "..#...."], (6, 1), [(4, 1)], [(0, 1)], [0.5])
        result, trace = run_case(case)
        self.assertEqual(result["outcome"], "battery_failure")
        self.assertEqual(result["qualified_exits"], 0)
        self.assertEqual(result["unserved"], 1)
        self.assertTrue(all(f["proposals"]["vehicle_0"]["reason"] == "no_reachable_station"
                            for f in trace["frames"]))
        self.assertTrue(all(not f["applied"]["moves"] for f in trace["frames"]))
        self.assertGreater(result["failure"]["local_symptoms"]["energy_emergency"],0)


class MovementGuardTests(unittest.TestCase):
    def test_all_subsets_of_four_contenders_in_every_phase(self):
        cells = [(1, 2), (2, 1), (3, 2), (2, 3)]
        dest = (2, 2)
        for count in range(1, len(cells) + 1):
            for contenders in combinations(cells, count):
                world = World(fixture(["....."] * 5, (4, 0), [(4, 4)], contenders, [20] * count), LOCK)
                sensors = Sensors(world, LOCK, LocalConfig(sensor_radius=2))
                for tick in range(5):
                    world.tick = tick
                    allowed = []
                    for vid in world.robots:
                        view = sensors.observe(world, vid, ())
                        occupied = {item.position for item in view.visible_robots}
                        allowed.append(can_enter(view, dest, occupied))
                    self.assertLessEqual(sum(allowed), 1)

    def test_refuse_to_enter_occupied_cell_or_move_without_neighbor_sensor(self):
        world = World(fixture(["....."] * 5, (4, 0), [(4, 4)], [(1, 2), (2, 2)], [20, 20]), LOCK)
        view = Sensors(world, LOCK, LocalConfig()).observe(world, "vehicle_0", ())
        self.assertFalse(can_enter(view, (2, 2), {(2, 2)}))
        self.assertFalse(can_enter(replace(view, sensor_radius=0), (2, 2), set()))

    def test_actual_rule_keeps_locality_with_hidden_world_changes(self):
        case = fixture(["." * 25] * 5, (24, 2), [(4, 2), (22, 2)], [(1, 2), (21, 1)], [12, 16])
        first = World(case, LOCK)
        second = World(case, LOCK)
        second.robots["vehicle_1"].battery = 3
        second.robots["vehicle_1"].position = (23, 3)
        second.online[1] = False
        config = LocalConfig()
        a = Sensors(first, LOCK, config).observe(first, "vehicle_0", ())
        b = Sensors(second, LOCK, config).observe(second, "vehicle_0", ())
        self.assertEqual(a, b)
        self.assertEqual(ChargingRule().decide(a), ChargingRule().decide(b))


if __name__ == "__main__":
    unittest.main()
