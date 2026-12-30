"""Checks for geometry grouping, temporal integrity and loader boundaries."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dataset6.scenarios import audit_splits,digest,make_plan,map_keys
from dataset6.validate import training_pairs,validate_row
from dataset6.teacher import extract_features
from local_sim.sensing import LocalConfig,Sensors
from shared_sim.configuration import LOCK
from shared_sim.world import World


class DatasetTests(unittest.TestCase):
    def test_grouped_split_counts_and_frozen_fixtures(self):
        plan=make_plan()
        self.assertEqual(plan,make_plan())
        self.assertEqual(len(plan),60)
        for split,count in (("train",14),("validation",3),("test",3)):
            rows=[r for r in plan if r["split"]==split]
            self.assertEqual(len({r["family"] for r in rows}),count)
            self.assertEqual(len(rows),count*3)
        self.assertEqual(len({r["map_key"] for r in plan}),20)

    def test_wall_and_layout_keys_are_invariant_to_reflection_and_rotation(self):
        geo=make_plan()[0]["geometry"]
        rows=geo["board"].splitlines()
        height=len(rows)
        mirror=dict(board="\n".join(r[::-1] for r in rows),exit=(len(rows[0])-1-geo["exit"][0],geo["exit"][1]),
                    stations=[(len(rows[0])-1-x,y) for x,y in geo["stations"]])
        rotate=dict(board="\n".join("".join(r[x] for r in reversed(rows)) for x in range(len(rows[0]))),
                    exit=(height-1-geo["exit"][1],geo["exit"][0]),stations=[(height-1-y,x) for x,y in geo["stations"]])
        self.assertEqual(map_keys(geo),map_keys(mirror))
        self.assertEqual(map_keys(geo),map_keys(rotate))

    def test_changed_split_and_prior_map_are_detected(self):
        plan=make_plan()
        corrupt=deepcopy(plan)
        corrupt[0]["split"]="test" if plan[0]["split"]!="test" else "train"
        with self.assertRaisesRegex(ValueError,"Split overlap"):
            audit_splits(corrupt)
        with self.assertRaisesRegex(ValueError,"Old development"):
            audit_splits(plan,{plan[1]["map_key"]})

    def test_hidden_dynamic_state_does_not_change_features(self):
        case={"geometry":{"board":"\n".join(["."*30]*4),"exit":(29,3),
                          "stations":[(2,3),(27,0)],"starts":[(1,1),(26,1)],"batteries":[12,19]}}
        world=World(case,LOCK)
        sensor=Sensors(world,LOCK,LocalConfig())
        before=extract_features(sensor.observe(world,"vehicle_0",()),"below_short")
        world.robots["vehicle_1"].battery=2
        world.robots["vehicle_1"].position=(28,3)
        world.online[1]=False
        after=extract_features(sensor.observe(world,"vehicle_0",()),"below_short")
        self.assertEqual(before,after)

    def row(self):
        case=make_plan()[0]
        world=World(case,LOCK)
        view=Sensors(world,LOCK,LocalConfig()).observe(world,"vehicle_0",())
        features=extract_features(view,"direct_full")
        sid=next(i for i,s in enumerate(features["mask"]) if s["eligible"])
        return dict(meta=dict(robot_id="vehicle_0",tick=0,local_view_tick=0,received_messages=[],
                              station_readings=[dict(observed_tick=r.observed_tick) for r in view.station_readings],
                              station_ids=list(range(len(view.static_map.stations)))),
                    features=features,observation_hash=digest(features),charge_label=dict(
                        teacher_station=sid,teacher_slot=0,assignment_status="committed",
                        teacher_action="select_station",eligible_locally=True,duplicate=False,
                        usable_for_station_training=True))

    def test_allowlist_rejects_teacher_fields_and_future_messages(self):
        row=self.row()
        validate_row(row)
        invalid=deepcopy(row)
        invalid["features"]["teacher_station"]=0
        invalid["observation_hash"]=digest(invalid["features"])
        with self.assertRaisesRegex(ValueError,"feature"):
            validate_row(invalid)
        row["meta"]["received_messages"]=[{"receiver_id":"vehicle_0","received_tick":1,
                                           "message":{"sender_id":"vehicle_1","sent_tick":0,"expires_tick":5}}]
        with self.assertRaisesRegex(ValueError,"Noncausal"):
            validate_row(row)

    def test_test_split_is_not_a_training_loader_input(self):
        with self.assertRaisesRegex(ValueError,"locked test"):
            list(training_pairs(Path("."),"test"))
        row=self.row()
        with patch("dataset6.validate.records",return_value=iter([row])):
            examples=list(training_pairs(Path(".")))
        self.assertEqual(examples,[(row["features"],row["charge_label"]["teacher_station"])])
        self.assertNotIn("robot_id",examples[0][0])


if __name__=="__main__":
    unittest.main()
