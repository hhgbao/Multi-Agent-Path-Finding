"""Exercise timeout and infeasible-energy fixtures outside all learning splits."""
import argparse
import json
import os
from pathlib import Path

from build_dataset import prepare
from dataset6.teacher import run_episode
from shared_sim.configuration import LOCK,ROOT


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    output=args.out.resolve()
    output.mkdir(parents=True,exist_ok=False)
    source,_=prepare(output)
    temp=output/"temp"
    temp.mkdir()
    os.environ.update(TEMP=str(temp),TMP=str(temp),MILESTONE_TEST_TEMP=str(temp),
                      OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
    import sys
    sys.path.insert(0,str(source))
    from benchmarks.moc4 import setup_temp
    setup_temp()
    reports=[]
    for name in ("development-s101-first-search-timeout","development-s101-insufficient-energy"):
        data=json.loads((ROOT/"evidence"/"replays"/name/"fixture.json").read_text(encoding="utf-8"))
        case=data["case"]
        case.update(family="prior-development",split="qa_only")
        rows,status=run_episode(source,case,LOCK)
        reports.append(dict(**status,recorded_rows=len(rows),
                            class_counts={k:sum(row["charge_label"]["teacher_action"]==k for row in rows)
                                          for k in ("select_station","defer")},used_in_training=False))
    if reports[0]["solver_timeouts"]!=1 or reports[1]["outcome"]!="battery_failure":
        raise RuntimeError(f"Unexpected controlled-failure results: {reports}")
    (output/"qa_only.json").write_text(json.dumps(reports,indent=2),encoding="utf-8")
    print(json.dumps(reports,indent=2))


if __name__=="__main__":
    main()
