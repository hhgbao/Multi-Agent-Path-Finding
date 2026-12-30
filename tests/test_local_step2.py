"""Regression tests for the LocalView and robot-process boundary."""
from dataclasses import FrozenInstanceError, fields
import json
import unittest

from demo_local import FOCUS, run_demo, scenario
from integration.prepare import LOCK
from local_sim.contracts import (Action, Decision, Delivery, Intent, Message, MessageKind,
                                 Move, Service)
from local_sim.radio import Mailbox, Radio
from local_sim.runtime import LocalSimulation
from local_sim.sensing import LocalConfig, Sensors
from local_sim.wire import read_decision, read_view
from shared_sim.world import World


class LocalInterfaceTests(unittest.TestCase):
    def test_changed_hidden_state_does_not_change_wire_or_decision_over_time(self):
        a, b = run_demo(), run_demo("hidden")
        self.assertNotEqual(a[0]["state"]["robots"], b[0]["state"]["robots"])
        self.assertNotEqual(a[0]["state"]["online"], b[0]["state"]["online"])
        self.assertNotEqual(a[0]["state"]["bays"], b[0]["state"]["bays"])
        for left, right in zip(a, b, strict=True):
            self.assertEqual(left["wire"][FOCUS], right["wire"][FOCUS])
            self.assertEqual(left["decisions"][FOCUS], right["decisions"][FOCUS])
            self.assertNotIn("vehicle_2", left["wire"][FOCUS])
            self.assertNotIn("vehicle_3", right["wire"][FOCUS])
            self.assertFalse(left["violations"])
            self.assertFalse(right["violations"])

    def test_visible_cell_change_reaches_the_policy(self):
        original = run_demo(steps=1)[0]
        control = run_demo("visible", steps=1)[0]
        self.assertEqual(original["decisions"][FOCUS]["action"]["move"], Move.EAST)
        self.assertEqual(control["decisions"][FOCUS]["action"]["move"], Move.WAIT)
        self.assertEqual(original["state"]["robots"][FOCUS][0], [3, 4])
        self.assertEqual(control["state"]["robots"][FOCUS][0], [2, 4])

    def test_wire_only_contains_detached_allowed_fields(self):
        frame = run_demo(steps=1)[0]
        wire = frame["wire"][FOCUS]
        data = json.loads(wire)
        self.assertEqual(set(data), {"tick", "static_map", "self_state", "sensor_radius", "beacon_radius",
                                     "visible_robots", "station_readings", "inbox", "reconsider_station"})
        self.assertEqual(data["visible_robots"], [{"robot_id": "vehicle_1", "position": [4, 4]}])
        self.assertEqual(set(data["static_map"]), {"rows", "stations", "exit_position", "short_target",
                                                   "full_target", "move_drain", "wait_drain", "request_threshold",
                                                   "charge_rate", "reserve"})
        self.assertIsNone(data["station_readings"][1]["occupied"])
        self.assertIsNone(data["station_readings"][1]["online"])
        view = read_view(wire)
        with self.assertRaises(FrozenInstanceError):
            view.self_state.battery = 0
        self.assertIsInstance(view.static_map.rows, tuple)
        self.assertEqual({f.name for f in fields(view.visible_robots[0])}, {"robot_id", "position"})

    def test_visible_peer_battery_is_private(self):
        world = World(scenario(), LOCK)
        sensors = Sensors(world, LOCK, LocalConfig())
        before = sensors.observe(world, FOCUS, ())
        world.robots["vehicle_1"].battery = 84
        self.assertEqual(before, sensors.observe(world, FOCUS, ()))

    def test_fov_and_beacon_have_independent_range_boundaries(self):
        case = scenario()
        case["geometry"]["starts"] = [[2, 2], [4, 4], [5, 2]]
        world = World(case, LOCK)
        sensor = Sensors(world, LOCK, LocalConfig(sensor_radius=2, beacon_radius=2))
        view = sensor.observe(world, FOCUS, ())
        self.assertEqual([r.robot_id for r in view.visible_robots], ["vehicle_1"])
        self.assertIsNone(view.station_readings[0].observed_tick)

    def test_cache_only_uses_last_seen_state_and_expires(self):
        world = World(scenario(), LOCK)
        world.robots[FOCUS].position = (6, 4)
        sensors = Sensors(world, LOCK, LocalConfig(beacon_radius=1, station_ttl=2))
        reading = sensors.observe(world, FOCUS, ()).station_readings[0]
        self.assertEqual((reading.online, reading.occupied, reading.age_at(0)), (True, False, 0))
        world.step(moves={FOCUS: (7, 4)})
        world.online[0] = False
        reading = sensors.observe(world, FOCUS, ()).station_readings[0]
        self.assertEqual((reading.online, reading.occupied, reading.age_at(1)), (True, False, 1))
        world.step()
        reading = sensors.observe(world, FOCUS, ()).station_readings[0]
        self.assertEqual((reading.online, reading.occupied, reading.age_at(2)), (None, None, None))

    def test_availability_event_is_visible_before_decision_and_matches_execution(self):
        world = World(scenario(), LOCK)
        with LocalSimulation(world, LOCK, {vid: "idle" for vid in world.robots}) as sim:
            result = sim.step(availability=((0, False),))
        self.assertFalse(result["views"][FOCUS]["station_readings"][0]["online"])
        self.assertFalse(result["state"]["online"][0])

    def test_radio_causality_cancel_and_disabled(self):
        on = run_demo()
        self.assertEqual([len(f["views"][FOCUS]["inbox"]) for f in on], [0, 1, 1, 0, 0])
        self.assertEqual(on[1]["decisions"][FOCUS]["reason"], "peer_intent")
        self.assertEqual(on[1]["views"][FOCUS]["inbox"][0]["message"]["sender_id"], "vehicle_1")
        self.assertEqual(on[1]["views"][FOCUS]["inbox"][0]["received_tick"], 1)
        off = run_demo(config=LocalConfig(messages_enabled=False))
        self.assertTrue(all(not f["views"][FOCUS]["inbox"] and not f["sent"] for f in off))
        self.assertEqual(off[1]["decisions"][FOCUS]["reason"], "observe")

    def test_message_can_arrive_from_outside_fov_but_within_radio_range(self):
        world = World(scenario(), LOCK)
        world.robots["vehicle_1"].position = (9, 4)
        with LocalSimulation(world, LOCK, {vid: "probe" for vid in world.robots}) as sim:
            sim.step()
            frame = sim.step()
        self.assertEqual(frame["views"][FOCUS]["visible_robots"], ())
        self.assertEqual(frame["views"][FOCUS]["inbox"][0]["message"]["sender_id"], "vehicle_1")

    def test_radio_range_recipient_limit_and_no_same_tick_delivery(self):
        case = scenario()
        case["geometry"]["starts"].append([5, 4])
        case["geometry"]["batteries"].append(15.)
        world = World(case, LOCK)
        cfg = LocalConfig(message_radius=3, max_neighbors=1)
        radio = Radio(cfg)
        sent = radio.send(world, FOCUS, Intent(MessageKind.INTENT, 0, 3))
        self.assertEqual([d.receiver_id for d in sent], ["vehicle_1"])
        mailboxes = {vid: Mailbox(vid) for vid in world.robots}
        self.assertEqual(radio.deliver(0, mailboxes), ())
        self.assertEqual(radio.deliver(1, mailboxes)[0][1], "accepted")
        self.assertEqual(len(mailboxes["vehicle_1"].active(1, 1)), 1)
        self.assertFalse(mailboxes["vehicle_2"].active(1, 1))
        self.assertFalse(mailboxes["vehicle_3"].active(1, 1))

    def test_mailbox_rejects_old_duplicate_wrong_recipient_and_expired(self):
        mail = Mailbox(FOCUS)

        def delivery(seq, receiver=FOCUS, kind=MessageKind.INTENT):
            intent = Intent(kind, 0, 3) if kind == MessageKind.INTENT else Intent(kind)
            return Delivery(receiver, 1, Message("vehicle_1", seq, 0, 5, intent))

        self.assertEqual(mail.receive(delivery(1), 0), "not_delivered")
        self.assertEqual(mail.receive(delivery(2), 1), "accepted")
        self.assertEqual(mail.receive(delivery(2), 1), "duplicate_or_old")
        self.assertEqual(mail.receive(delivery(1), 2), "duplicate_or_old")
        self.assertEqual(mail.receive(delivery(3, "vehicle_2"), 2), "wrong_receiver")
        self.assertEqual(mail.receive(delivery(3, kind=MessageKind.CANCEL), 2), "cancelled")
        self.assertEqual(mail.active(2, 8), ())
        self.assertEqual(mail.receive(delivery(4), 3), "accepted")
        self.assertEqual(mail.active(5, 8), ())
        self.assertEqual(mail.receive(delivery(5), 5), "expired")

    def test_typed_actions_drive_world_and_reject_forged_robot_id(self):
        case = scenario()
        case["geometry"]["starts"][0] = [5, 4]
        case["geometry"]["batteries"][0] = 18.0
        world = World(case, LOCK)
        with LocalSimulation(world, LOCK, {FOCUS: "charge_fixture", "vehicle_1": "idle", "vehicle_2": "idle"}) as sim:
            first, second = sim.step(), sim.step()
        self.assertEqual(first["applied"]["services"], [("dock", FOCUS, 0), ("charge", FOCUS, 0, 20)])
        self.assertEqual(first["state"]["robots"][FOCUS][1], 20)
        self.assertTrue(second["state"]["sessions"][0]["will_resume"])
        self.assertEqual(second["state"]["ports"][0], [])
        self.assertEqual(second["state"]["robots"][FOCUS][1], 19.9)
        with self.assertRaises(TypeError):
            read_decision(json.dumps({"action": {"move": "east", "service": "none", "station_id": None,
                                                 "robot_id": "vehicle_2"}, "outgoing": None, "reason": ""}))
        with self.assertRaises(ValueError):
            Decision(Action(Move.EAST, Service.DOCK_SHORT, 0))


if __name__ == "__main__":
    unittest.main()
