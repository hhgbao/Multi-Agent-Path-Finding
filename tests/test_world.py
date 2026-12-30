"""Directed regression cases complement the solver-driven replay suite."""
import unittest

from integration.prepare import LOCK
from shared_sim.world import World


def world(starts, batteries):
    return World({"geometry": {"board": ".....\n..#..\n.....", "exit": [4, 0],
                               "stations": [[2, 0]], "starts": starts, "batteries": batteries}}, LOCK)


class WorldTests(unittest.TestCase):
    def test_following_into_vacated_cell(self):
        run = world([[0, 0], [1, 0]], [10., 10.])
        state = run.step(moves={"vehicle_0": (1, 0), "vehicle_1": (2, 0)})
        self.assertEqual(state["robots"]["vehicle_0"][:2], [[1, 0], 9.5])
        self.assertEqual(state["robots"]["vehicle_1"][:2], [[2, 0], 9.5])

    def test_same_destination_is_rejected_without_moving_either_robot(self):
        run = world([[0, 0], [2, 0]], [10., 10.])
        run.step(moves={"vehicle_0": (1, 0), "vehicle_1": (1, 0)})
        self.assertEqual(run.outcome, "safety_violation")
        self.assertIn("vertex_conflict", run.violations)
        self.assertEqual(run.robots["vehicle_0"].position, (0, 0))
        self.assertEqual(run.robots["vehicle_1"].position, (2, 0))

    def test_swap_and_wall(self):
        run = world([[0, 0], [1, 0]], [10., 10.])
        run.step(moves={"vehicle_0": (1, 0), "vehicle_1": (0, 0)})
        self.assertIn("edge_swap", run.violations)
        run = world([[2, 0]], [10.])
        run.step(moves={"vehicle_0": (2, 1)})
        self.assertIn("illegal_move", run.violations)

    def test_port_closure_does_not_interrupt_charging(self):
        run = world([[2, 0]], [8.])
        run.step(services=[("dock", "vehicle_0", 0), ("charge", "vehicle_0", 0, 20.)])
        run.step(availability=[(0, False)], services=[("charge", "vehicle_0", 0, 20.)])
        self.assertEqual(run.robots["vehicle_0"].battery, 18.)
        self.assertEqual(run.ports, [{"vehicle_0"}])
        run = world([[2, 0]], [8.])
        run.step(availability=[(0, False)], services=[("dock", "vehicle_0", 0)])
        self.assertIn("invalid_dock", run.violations)

    def test_exit_before_final_session_does_not_complete(self):
        run = world([[3, 0]], [55.])
        run.step(moves={"vehicle_0": (4, 0)})
        self.assertEqual(run.exits, {})
        self.assertIsNone(run.outcome)

    def test_multiple_charge_actions_do_not_exceed_tick_rate(self):
        run = world([[2, 0]], [8.])
        run.step(services=[("dock", "vehicle_0", 0), ("charge", "vehicle_0", 0, 20.),
                           ("charge", "vehicle_0", 0, 20.)])
        self.assertIn("duplicate_service_intent", run.violations)
        self.assertEqual(run.robots["vehicle_0"].battery, 13.)

    def test_insufficient_move_energy_and_wait_energy(self):
        run = world([[0, 0], [1, 0]], [.4, 10.])
        run.step(moves={"vehicle_0": (0, 1), "vehicle_1": (2, 0)})
        self.assertEqual(run.outcome, "battery_failure")
        self.assertEqual(run.robots["vehicle_0"].position, (0, 0))
        self.assertEqual(run.robots["vehicle_1"].position, (1, 0))
        run = world([[1, 0]], [.1])
        run.step()
        self.assertEqual(run.outcome, "battery_failure")

    def test_buffer_claims_are_checked(self):
        run = world([[0, 0], [1, 0]], [10., 10.])
        run.step(bays={"vehicle_0": (0, (3, 1)), "vehicle_1": (0, (3, 1))})
        self.assertIn("invalid_buffer", run.violations)


if __name__ == "__main__":
    unittest.main()
