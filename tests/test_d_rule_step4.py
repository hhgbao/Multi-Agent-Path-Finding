"""Acceptance tests for the frozen, teacher-independent D-rule."""
from dataclasses import replace
from pathlib import Path
import unittest
from unittest.mock import patch

from local_sim.charging_rule import ChargingRule
from local_sim.contracts import StationAssessment
from local_sim.scenarios import SCENARIOS, fixture
from local_sim.sensing import Sensors, LocalConfig
from local_sim.service_forecast import forecast_service
from run_acceptance import SUITE, gate, verify_lock
from run_decentralized import run_case
from shared_sim.configuration import LOCK
from shared_sim.world import World


class DRuleAcceptanceTests(unittest.TestCase):
    def test_seven_required_cases_demonstrate_the_claims(self):
        for key,_label,fixture_id,mode in SUITE:
            with self.subTest(case=key):
                row,trace = run_case(SCENARIOS[fixture_id],condition=mode,seed=7)
                passed, evidence = gate(key,row,trace)
                self.assertTrue(passed,evidence)

    def test_slack_on_the_three_station_example(self):
        common = dict(move_drain=.5,wait_drain=.1,reserve=2.)
        options = [forecast_service(12,steps,wait,**common)
                   for steps,wait in ((4,50),(8,5),(12,0))]
        self.assertEqual([o.margin for o in options],[3.,5.5,4.])
        self.assertEqual([o.service_ticks for o in options],[54,13,12])

    def test_candidate_ranking_seam_and_reachability_gate(self):
        class ReverseScorer(ChargingRule):
            def station_priority(self, view, assessment):
                return -assessment.score

        world = World(SCENARIOS["two_ports"],LOCK)
        view = Sensors(world,LOCK,LocalConfig()).observe(world,"vehicle_0",())
        policy = ChargingRule()
        alternative = ReverseScorer()
        assessments = policy.assess(view)
        self.assertNotEqual(policy.choose(view,assessments)[0].station_id,
                            alternative.choose(view,assessments)[0].station_id)
        depleted_view = replace(view,self_state=replace(view.self_state,battery=.5))
        self.assertEqual(policy.assess(depleted_view),())
        self.assertIsNone(alternative.choose(depleted_view,alternative.assess(depleted_view))[0])
        self.assertEqual(assessments[0].margin,8.5)

    def test_low_energy_robot_protects_commitment_but_can_abandon_closed_port(self):
        world = World(SCENARIOS["two_ports"],LOCK)
        view = Sensors(world,LOCK,LocalConfig()).observe(world,"vehicle_0",())
        view = replace(view,tick=12,self_state=replace(view.self_state,battery=4.))
        nearby = StationAssessment(0,2,12,0,-.2,16.4)
        remote = StationAssessment(1,3,0,0,.5,3.)
        policy = ChargingRule()
        policy.target = 0
        self.assertEqual(policy.choose(view,(nearby,remote))[0].station_id,0)
        self.assertEqual(policy.choose(view,(remote,))[0].station_id,1)

    def test_permanently_occupied_exit_is_not_counted_as_complete(self):
        case = fixture(["........."]*5,(8,2),[(5,2)],[(5,2),(8,2)],[19,100])
        result, trace = run_case(case)
        self.assertEqual(result["outcome"],"tick_budget")
        self.assertEqual(result["qualified_exits"],0)
        self.assertFalse(result["violations"])
        self.assertTrue(any(f["decisions"]["vehicle_0"]["reason"] == "exit_wait_occupied"
                            for f in trace["frames"]))

    def test_frozen_code_verifies_and_detects_a_changed_policy(self):
        verify_lock()
        read_bytes = Path.read_bytes

        def altered(path):
            contents = read_bytes(path)
            return contents + b"\n# changed for test" if path.name == "charging_rule.py" else contents

        with patch.object(Path, "read_bytes", altered):
            with self.assertRaisesRegex(ValueError,"charging_rule.py"):
                verify_lock()


if __name__ == "__main__":
    unittest.main()
