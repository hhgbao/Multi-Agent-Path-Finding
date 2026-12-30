"""Run the locked Centralized 9A with shared physical primitives."""
import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys

from integration.prepare import LOCK, ROOT, prepare
from run_parity import FIXTURES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    parser.add_argument("--case", default="development-s101-narrow-outage", help="Fixture case_id")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    _, integrated = prepare(out / "source")
    candidates = [case for path in FIXTURES for case in json.loads((integrated / path).read_text(encoding="utf-8"))]
    case = next((case for case in candidates if case["case_id"] == args.case), None)
    if case is None:
        parser.error("Unknown fixture: " + args.case)
    spec = out / "fixture.json"
    spec.write_text(json.dumps(dict(case=case, lock=LOCK)), encoding="utf-8")
    scratch = out / "tmp"
    scratch.mkdir()
    net = dict(os.environ, TEMP=str(scratch), TMP=str(scratch), MILESTONE_TEST_TEMP=str(scratch),
               OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    trace = out / "central.json.gz"
    subprocess.run([sys.executable, str(ROOT / "integration/run_worker.py"), str(integrated), str(spec),
                    str(trace)], cwd=integrated, env=net, check=True)
    with gzip.open(trace, "rt", encoding="utf-8") as f:
        row = json.load(f)["metrics"]
    summary = {key: row[key] for key in ("outcome", "ticks", "qualified_completion", "dead",
                                         "safety", "p95_wait", "solver_calls", "solver_timeouts")}
    (out / "central-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
