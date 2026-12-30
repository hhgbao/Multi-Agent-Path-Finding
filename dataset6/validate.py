"""Independent quality and leakage checks for the generated dataset."""
from collections import Counter
import gzip
import hashlib
import json

from .scenarios import audit_splits,digest,map_keys


FEATURE_KEYS={"battery","charging_phase","stations","mask","visible_offsets"}
STATION_KEYS={"dx","dy","distance","capacity","estimated_wait","energy_slack","online","occupied",
              "information_age","received_intents","incoming_ahead","distance_to_exit"}
MASK_KEYS={"reachable","energy_ok","eligible"}
SPLITS=("train","validation","test")


def records(root,split):
    if split not in SPLITS:
        raise ValueError("Unknown dataset split")
    with gzip.open(root/f"{split}.jsonl.gz","rt",encoding="utf-8") as file:
        for line in file:
            yield json.loads(line)


def training_pairs(root,split="train"):
    """The training boundary exposes only features and eligible station labels."""
    if split not in ("train","validation"):
        raise ValueError("The locked test split is reserved for final evaluation")
    for row in records(root,split):
        validate_row(row)
        label=row["charge_label"]
        if label["usable_for_station_training"]:
            yield row["features"],label["teacher_station"]


def validate_row(row):
    feature,meta,label=row["features"],row["meta"],row["charge_label"]
    if (set(feature)!=FEATURE_KEYS or any(set(s)!=STATION_KEYS for s in feature["stations"])
            or any(set(m)!=MASK_KEYS for m in feature["mask"])):
        raise ValueError("Unexpected model feature field")
    if digest(feature)!=row["observation_hash"]:
        raise ValueError("Observation hash differs")
    if len(feature["stations"])!=len(feature["mask"]) or meta["station_ids"]!=list(range(len(feature["stations"]))):
        raise ValueError("Station ordering or mask length differs")
    tick=meta["tick"]
    if meta["local_view_tick"]!=tick:
        raise ValueError("Mismatched observation and dispatch ticks")
    for delivery in meta["received_messages"]:
        msg=delivery["message"]
        if (delivery["receiver_id"]!=meta["robot_id"] or msg["sender_id"]==meta["robot_id"]
                or not(msg["sent_tick"]<delivery["received_tick"]<=tick<msg["expires_tick"])):
            raise ValueError("Noncausal peer delivery")
    for observed, modelled in zip(meta["station_readings"],feature["stations"],strict=True):
        raw=observed["observed_tick"]
        age=modelled["information_age"]
        if (raw is None and age is not None) or (raw is not None and (raw>tick or age!=tick-raw)):
            raise ValueError("Noncausal beacon reading")
    sid=label["teacher_station"]
    if sid is None and (label["teacher_slot"] is not None or label["teacher_action"]!="defer"):
        raise ValueError("Deferred row carries a station label")
    if sid is not None:
        if not (type(sid) is int and 0<=sid<len(feature["stations"]) and type(label["teacher_slot"]) is int):
            raise ValueError("Invalid station index or slot")
        if label["teacher_action"]!="select_station" or label["eligible_locally"] != feature["mask"][sid]["eligible"]:
            raise ValueError("Teacher label mismatch")
    if label["usable_for_station_training"] and (sid is None or not feature["mask"][sid]["eligible"]
            or label["duplicate"] or label["assignment_status"]!="committed"):
        raise ValueError("Ineligible sample entered training subset")
    if any(label.get(key) is not None and label[key]<=tick for key in ("charge_start","exit_tick")):
        raise ValueError("Outcome tick must follow dispatch")


def audit(root):
    manifest=json.loads((root/"dataset_manifest.json").read_text(encoding="utf-8"))
    for name,expected in manifest["hashes"].items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=expected:
            raise ValueError(f"Dataset file changed: {name}")
    splitfile=json.loads((root/"split_manifest.json").read_text(encoding="utf-8"))
    plan=splitfile["cases"]
    audit_splits(plan)
    if digest(plan)!=splitfile["manifest_hash"]:
        raise ValueError("Split manifest changed")
    by_case={}
    for case in plan:
        if (case["map_key"],case["layout_key"])!=map_keys(case["geometry"]):
            raise ValueError("Map geometry key differs")
        if digest(case["geometry"])!=case["input_hash"] or case["case_id"] in by_case:
            raise ValueError("Invalid or duplicate fixture")
        by_case[case["case_id"]]=case
    seen=Counter()
    samples={}
    for split in SPLITS:
        count=0
        for row in records(root,split):
            validate_row(row)
            meta=row["meta"]
            case=by_case[meta["scenario_id"]]
            if case["split"]!=split or meta["split"]!=split or case["family"]!=meta["family"]:
                raise ValueError("Record moved across dataset splits")
            if len(row["features"]["stations"])!=case["stations"]:
                raise ValueError("Wrong station count")
            count+=1
            seen[case["case_id"]]+=1
        samples[split]=count
    episodes=json.loads((root/"episodes.json").read_text(encoding="utf-8"))
    if len(episodes)!=len(plan) or {e["case_id"] for e in episodes}!=set(by_case):
        raise ValueError("Episode manifest does not cover the frozen scenario plan")
    return dict(passed=True,episodes=len(plan),samples=samples,zero_row_cases=[k for k in by_case if seen[k]==0],
                geometric_partition_overlap=0,noncausal_rows=0,unexpected_feature_rows=0)
