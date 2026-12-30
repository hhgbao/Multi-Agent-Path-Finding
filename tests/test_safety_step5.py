"""Independent actuator, local arbitration and recovery tests."""
from dataclasses import replace
import random
import unittest

from local_sim.contracts import Action, Decision, Delivery, Intent, Message, MessageKind, Move, Service
from local_sim.radio import Mailbox
from local_sim.recovery import LocalRecovery
from local_sim.safety_shield import guard
from local_sim.safety_suite import run_directed, layout
from local_sim.sensing import LocalConfig, Sensors
from local_sim.runtime import LocalSimulation
from shared_sim.configuration import LOCK
from shared_sim.world import World


class SafetyTests(unittest.TestCase):
    def local(self, case):
        world = World(case,LOCK)
        return world,Sensors(world,LOCK,LocalConfig())

    def test_all_directed_injections_and_recovery(self):
        results = run_directed()
        self.assertEqual(len(results),14)
        for name,result in results.items():
            with self.subTest(case=name):
                self.assertTrue(result["passed"],(result["violations"],result["outcome"]))

    def test_random_proposals_need_no_global_arbitration(self):
        rng = random.Random(90205)
        for sample in range(180):
            starts = rng.sample([(x,y) for x in range(9) for y in range(5)],rng.randrange(2,15))
            world = World(layout(starts),LOCK)
            world.tick = sample % 5
            views = {vid:Sensors(world,LOCK,LocalConfig(sensor_radius=rng.choice((1,2,5))))
                     .observe(world,vid,()) for vid in world.robots}
            raw = {vid:Decision(Action(rng.choice(list(Move)))) for vid in world.robots}

            def approved(ids):
                return {vid:guard(views[vid],raw[vid])[0] for vid in ids}

            actions = approved(world.robots)
            self.assertEqual(actions,approved(reversed(world.robots)))
            moves,services = LocalSimulation.to_world_actions(actions,views)
            world.step(moves=moves,services=services)
            self.assertEqual(world.violations,[],f"sample {sample}")

    def test_full_release_holds_on_invalid_move_and_short_release_is_cancelled(self):
        world,sensor = self.local(layout([(7,3),(8,3)]))
        v = world.robots["vehicle_0"]
        v.phase="charging"
        v.battery=90
        view = sensor.observe(world,"vehicle_0",())
        full = Decision(Action(Move.EAST,Service.RELEASE_FULL,0))
        blocked, verdict = guard(view,full)
        self.assertTrue(verdict.intervened)
        self.assertEqual(blocked.action,Action(service=Service.RELEASE_FULL,station_id=0))
        short = Decision(Action(Move.EAST,Service.RELEASE_SHORT,0))
        blocked,_ = guard(view,short)
        self.assertEqual(blocked.action,Action())
        early = guard(replace(view,self_state=replace(view.self_state,battery=19.)),short)
        self.assertEqual(early[1].reason,"station_early_release")

    def test_no_view_cannot_enter_and_uncertified_exit_is_blocked(self):
        world,sensor = self.local(layout([(7,1)]))
        view = sensor.observe(world,"vehicle_0",())
        action = Decision(Action(Move.EAST))
        self.assertEqual(guard(view,action)[1].reason,"exit_before_full_charge")
        blind = replace(view,sensor_radius=0,self_state=replace(view.self_state,fully_charged=True))
        self.assertEqual(guard(blind,action)[1].reason,"unknown_neighbor")

    def test_closed_station_and_invalid_intent_are_rejected_locally(self):
        world,sensor = self.local(layout([(7,3)]))
        world.online[0] = False
        view = sensor.observe(world,"vehicle_0",())
        d = Decision(Action(service=Service.DOCK_SHORT,station_id=0))
        self.assertEqual(guard(view,d)[1].reason,"station_cannot_dock")
        bad = Decision(outgoing=Intent(MessageKind.INTENT,20,3))
        checked,reason = guard(view,bad)
        self.assertIsNone(checked.outgoing)
        self.assertEqual(reason.reason,"invalid_message")

    def test_urgent_request_has_own_mailbox_slot_and_does_not_grant_motion(self):
        box = Mailbox("vehicle_1")
        station = Message("vehicle_0",1,0,5,Intent(MessageKind.INTENT,0,3))
        request = Message("vehicle_0",2,0,5,Intent(MessageKind.YIELD_REQUEST,wait_budget=2,yield_cell=(2,1)))
        self.assertEqual(box.receive(Delivery("vehicle_1",1,station),1),"accepted")
        self.assertEqual(box.receive(Delivery("vehicle_1",1,request),1),"accepted")
        self.assertEqual(len(box.active(1,8)),2)
        world,sensors = self.local(layout([(1,1),(2,1)]))
        local_view = sensors.observe(world,"vehicle_1",box.active(1,8))
        value,verdict = guard(local_view,Decision(Action(Move.WEST)))
        self.assertEqual(value.action,Action())
        self.assertEqual(verdict.mode,"occupied_prevents_edge_swap")

    def test_unseen_sender_does_not_trigger_voluntary_retreat(self):
        world,sensor = self.local(layout([(1,1),(8,4)]))
        world.tick=4
        packet = Message("vehicle_1",1,3,8,Intent(MessageKind.YIELD_REQUEST,wait_budget=0,yield_cell=(1,1)))
        view = sensor.observe(world,"vehicle_0",(Delivery("vehicle_0",4,packet),))
        decision,status = LocalRecovery().correct(view,Decision())
        self.assertEqual(decision.action,Action())
        self.assertNotEqual(status.event,"yield_for_peer")


if __name__=="__main__":
    unittest.main()
