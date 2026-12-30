"""Collect a reproducible station-choice dataset from Centralized 9A."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
import zipfile

from dataset6.scenarios import audit_splits,digest,make_plan,map_keys
from dataset6.teacher import run_episode
from local_sim.sensing import LocalConfig
from shared_sim.configuration import LOCK,ROOT


def json_save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")


def prepare(out):
    archive=ROOT/LOCK["archive"]
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=LOCK["sha256"]:
        raise ValueError("Teacher archive differs from the frozen 9A")
    target=out/"teacher_checkout"
    target.mkdir()
    prior=set()
    with zipfile.ZipFile(archive) as z:
        z.extractall(target)
        for name in z.namelist():
            if name.endswith(".json") and ("fixtures/" in name or name.endswith("fixtures.json") or "step1-" in name):
                data=json.loads(z.read(name))
                if isinstance(data,list):
                    for row in data:
                        if isinstance(row,dict) and "geometry" in row:
                            prior.add(map_keys(row["geometry"])[0])
    return target/"multi-robot-windows",prior


def summarize(rows_by_split,episodes):
    output={}
    for split,rows in rows_by_split.items():
        ep=[e for e in episodes if e["split"]==split]
        labels=[r for r in rows if r["charge_label"]["teacher_station"] is not None]
        committed=[r for r in labels if r["charge_label"]["assignment_status"]=="committed"]
        usable=[r for r in labels if r["charge_label"]["usable_for_station_training"]]
        ambiguous=defaultdict(set)
        for row in committed:
            ambiguous[row["observation_hash"]].add(row["charge_label"]["teacher_station"])
        second=0
        assignments=defaultdict(list)
        for row in labels:
            assignments[(row["meta"]["scenario_id"],row["meta"]["robot_id"])].append(row["charge_label"]["teacher_station"])
        second=sum(sum(a!=b for a,b in zip(seq,seq[1:])) for seq in assignments.values())
        batteries=[r["features"]["battery"] for r in rows]
        output[split]=dict(episodes=len(ep),outcomes=Counter(e["outcome"] for e in ep),
            rows=len(rows),station_labels=len(labels),committed_labels=len(committed),
            deferred=len(rows)-len(labels),usable=len(usable),usable_rate_of_rows=len(usable)/max(len(rows),1),
            locally_eligible=sum(r["charge_label"]["eligible_locally"] is True for r in labels),
            energy_filtered=sum(r["charge_label"]["energy_filtered"] is True for r in labels),
            other_masked=sum(r["charge_label"]["eligible_locally"] is False and
                             not r["charge_label"]["energy_filtered"] for r in labels),
            revoked=len(labels)-len(committed),duplicates=sum(r["charge_label"]["duplicate"] for r in rows),
            groups_same_features_different_station=sum(len(s)>1 for s in ambiguous.values()),
            messages_seen=sum(bool(r["meta"]["received_messages"]) for r in rows),
            batteries=dict(min=min(batteries,default=None),max=max(batteries,default=None),
                           bins=Counter("<10" if b<10 else "10–<20" if b<20 else "20+" for b in batteries)),
            phases=Counter(r["features"]["charging_phase"] for r in rows),loads=Counter(str(e["robots"]) for e in ep),
            station_distribution=Counter(str(r["charge_label"]["teacher_station"]) for r in usable),
            different_station_reselections=second,
            different_station_reselection_rate=second/max(1,len(labels)-len(assignments)),
            short_sessions=sum(e["short_sessions"] for e in ep),full_sessions=sum(e["full_sessions"] for e in ep),
            solver_calls=sum(e["solver_calls"] for e in ep),solver_timeouts=sum(e["solver_timeouts"] for e in ep),
            episodes_with_timeout=sum(e["solver_timeouts"]>0 for e in ep),
            teacher_timeout_call_rate=sum(e["solver_timeouts"] for e in ep)/max(1,sum(e["solver_calls"] for e in ep)),
            short_session_rate=sum(e["short_sessions"] for e in ep)/max(1,sum(e["short_sessions"]+e["full_sessions"] for e in ep)),
            energy_filtered_rate=sum(r["charge_label"]["energy_filtered"] is True for r in labels)/max(1,len(labels)))
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=2)
    parser.add_argument("--smoke",action="store_true")
    args=parser.parse_args()
    if args.workers<1:
        parser.error("--workers must be positive")
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    source,prior=prepare(out)
    plan=make_plan()
    audit_splits(plan,prior)
    if args.smoke:
        plan=[next(c for c in plan if c["split"]==s) for s in ("train","validation","test")]
    json_save(out/"split_manifest.json",dict(seed=61218,case_count=len(plan),previous_geometry_keys_checked=len(prior),
                                         map_counts=Counter({s:len({c["family"] for c in plan if c["split"]==s})
                                                              for s in ("train","validation","test")}),
                                         cases=plan,manifest_hash=digest(plan)))
    tmp=out/"tmp"
    tmp.mkdir()
    records={s:[] for s in ("train","validation","test")}
    episodes=[]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs=[pool.submit(run_batch,source,tmp,plan[i::args.workers],i)
              for i in range(args.workers) if i<len(plan)]
        results={diag["case_id"]:(rows,diag) for job in jobs for rows,diag in job.result()}
    for case in plan:
        rows,diag=results[case["case_id"]]
        records[case["split"]].extend(rows)
        episodes.append(diag)
    for name, rows in records.items():
        with gzip.open(out/f"{name}.jsonl.gz","wt",encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row,separators=(",",":"),ensure_ascii=False,allow_nan=False)+"\n")
    json_save(out/"episodes.json",episodes)
    json_save(out/"quality.json",summarize(records,episodes))
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob("*.json*"))}
    json_save(out/"dataset_manifest.json",dict(schema="station-choice-1",teacher_archive_sha256=LOCK["sha256"],
              assignment_hook="NegotiatingOrchestrator._make_slot_assignments after vehicle motion",
              radio_origin="causal D-rule proxy on teacher positions and past local messages, fixed one-tick delay",
              config=asdict(LocalConfig()),hashes=hashes,python=sys.version.split()[0]))


def run_batch(source,tmp,cases,index):
    scratch=tmp/str(index)
    scratch.mkdir()
    config=scratch/"jobs.json"
    json_save(config,cases)
    result=scratch/"observed.json"
    env=dict(os.environ,TEMP=str(scratch),TMP=str(scratch),MILESTONE_TEST_TEMP=str(scratch),
             OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
    subprocess.run([sys.executable,str(Path(__file__).resolve()),"--worker",str(source),
                    str(config),str(result)],env=env,check=True)
    return json.loads(result.read_text(encoding="utf-8"))


if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--worker":
        source=Path(sys.argv[2])
        sys.path.insert(0,str(source))
        from benchmarks import moc4
        moc4.setup_temp()
        collected=[]
        for case in json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")):
            rows,diag=run_episode(source,case,LOCK)
            collected.append((rows,diag))
            print(case["case_id"],case["split"],diag["outcome"],f"{len(rows)} decisions",flush=True)
        json_save(Path(sys.argv[4]),collected)
    else:
        main()
