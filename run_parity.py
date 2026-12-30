"""Reproduce C9A parity and replay it on the shared World."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys

from integration.prepare import LOCK, ROOT, prepare
from shared_sim.world import World

FIXTURES = (
    "data/benchmarks/step1-development.json",
    "verification/moc-4/fixtures.json",
    "verification/moc-4-centralized-final/fixtures/target.json",
    "verification/moc-4-centralized-final/fixtures/selection.json",
)
EPSILON = 1e-6


def read_gzip(path):
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return json.load(file)


def difference(want, got, path=""):
    if type(want) is not type(got):
        if type(want) in (int, float) and type(got) in (int, float) and abs(want-got) <= EPSILON:
            return None
        return path, want, got
    if isinstance(want, dict):
        if want.keys() != got.keys():
            return path, list(want), list(got)
        for key in want:
            bad = difference(want[key], got[key], f"{path}/{key}")
            if bad:
                return bad
    elif isinstance(want, list):
        if len(want) != len(got):
            return path, len(want), len(got)
        for index, (left, right) in enumerate(zip(want, got)):
            bad = difference(left, right, f"{path}/{index}")
            if bad:
                return bad
    elif isinstance(want, float):
        if abs(want - got) > EPSILON:
            return path, want, got
    elif want != got:
        return path, want, got
    return None


def compare(want, got, where):
    mismatch = difference(want, got)
    if mismatch:
        path, left, right = mismatch
        raise ValueError(f"{where} {path} expected {left!r}, got {right!r}")


def run_case(index, case, old, new, output):
    work = output / f"case-{index:02}"
    work.mkdir()
    scratch = work / "tmp"
    scratch.mkdir()
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               TEMP=str(scratch), TMP=str(scratch), MILESTONE_TEST_TEMP=str(scratch))
    spec = work / "fixture.json"
    spec.write_text(json.dumps(dict(case=case, lock=LOCK)), encoding="utf-8")
    ref, intg = work / "original.json.gz", work / "integrated.json.gz"
    for source, dest, flags in [(old, ref, []), (new, intg, ["--reference", str(ref)])]:
        args = [sys.executable, str(ROOT / "integration/run_worker.py"), str(source), str(spec), str(dest), *flags]
        process = subprocess.run(args, cwd=source, env=env, capture_output=True, text=True, errors="replace")
        if process.returncode:
            raise ValueError(f"{case['case_id']} ({source.parent.name}): {process.stderr}")
    oracle, port = read_gzip(ref), read_gzip(intg)
    for idx, (want, got) in enumerate(zip(oracle["frames"], port["frames"], strict=True), 1):
        compare(want, got, f"{case['case_id']} integrated tick {idx}")
    a, b = oracle["metrics"], port["metrics"]
    for field in ("outcome", "ticks", "dead", "qualified_completion", "request_ticks", "request_to_charge",
                  "exits", "safety", "travel_steps", "solver_calls", "solver_timeouts", "solver_failures"):
        compare(a[field], b[field], f"{case['case_id']} integrated metric {field}")
    if a["outcome"] == "wall_budget":
        raise ValueError("Wall cap interrupted the parity run. Use fewer workers on this machine.")
    world = World(case, LOCK)
    geometry = case["geometry"]
    limits = {}
    for event in geometry.get("station_events", []):
        limits.setdefault(event["tick"], []).append((event["station_id"], event["available"]))
    max_error = 0.0
    for tick, (frame, actions) in enumerate(zip(oracle["frames"], oracle["actions"], strict=True), 1):
        current = world.step(**actions, availability=limits.get(tick, []))
        compare(frame["physical"], current, f"{case['case_id']} shared World tick {tick}")
        max_error = max(max_error, *(abs(r[1]-current["robots"][vid][1])
                                     for vid, r in frame["physical"]["robots"].items()))
        outcome = frame["outcome"]
        if outcome == "running":
            outcome = "tick_budget" if tick == LOCK["budget"]["max_ticks"] else None
        compare(outcome, world.outcome, f"{case['case_id']} shared World outcome tick {tick}")
        compare(frame["safety"], world.violations, f"{case['case_id']} shared World safety tick {tick}")
    starts = {vid: a["request_ticks"][vid] + delay for vid, delay in a["request_to_charge"].items()}
    compare(starts, world.first_charge, f"{case['case_id']} shared World first charge")
    return dict(case_id=case["case_id"], input_hash=case["input_hash"], robots=case["robots"],
                stations=case["stations"], outcome=a["outcome"], ticks=a["ticks"],
                robot_ticks=case["robots"] * a["ticks"], qualified=a["qualified_completion"],
                dead=a["dead"], safety=sum(a["safety"].values()), solver_calls=a["solver_calls"],
                solver_timeouts=a["solver_timeouts"], short_sessions=sum(row["will_resume"] for row in world.sessions),
                full_sessions=sum(not row["will_resume"] for row in world.sessions),
                station_changes=sum(len(events) for t, events in limits.items() if t <= world.tick),
                max_battery_error=max_error, first_divergence="", parity_9a=True, parity_world=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--smoke", action="store_true", help="Run four development cases only")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=False)
    old, new = prepare(output / "source")
    cases = [case for rel in FIXTURES for case in json.loads((old / rel).read_text(encoding="utf-8"))]
    if args.smoke:
        cases = [cases[i] for i in (0, 8, 9, 10)]
    if len({case["input_hash"] for case in cases}) != len(cases):
        raise ValueError("Fixture hashes are not unique")
    rows = []
    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(run_case, i, case, old, new, output): case for i, case in enumerate(cases)}
        for job, case in jobs.items():
            try:
                row = job.result()
                rows.append(row)
                print(f"PASS {row['case_id']} {row['outcome']} {row['ticks']} ticks", flush=True)
            except Exception as exc:
                failures.append(dict(case_id=case["case_id"], error=str(exc)))
                print(f"FAIL {case['case_id']} {exc}", flush=True)
    with (output / "parity.csv").open("w", encoding="utf-8-sig", newline="") as f:
        if rows:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    totals = dict(archive_sha256=LOCK["sha256"], expected=len(cases), passed=len(rows), failures=failures,
                  outcomes=dict(Counter(r["outcome"] for r in rows)),
                  fixture_sources=list(FIXTURES), python=sys.version.split()[0],
                  worlds=["original 9A", "9A integrated with shared physical primitives", "controller-independent World"],
                  max_battery_error=max((r["max_battery_error"] for r in rows), default=None))
    for field in ("ticks", "robot_ticks", "safety", "solver_calls", "solver_timeouts", "short_sessions",
                  "full_sessions", "station_changes", "qualified", "dead"):
        totals[field] = sum(r[field] for r in rows)
    (output / "parity.json").write_text(json.dumps(totals, indent=2), encoding="utf-8")
    print(json.dumps(totals, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
