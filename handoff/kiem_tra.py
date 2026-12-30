"""Prepare an independent review of the released report. Uses Python stdlib."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
BENCH = "C9A-Step12-Ablation-Windows.zip"
PAPER = "C9A-Step13-IROS-LaTeX.zip"
PDF = "C9A-Step13-IROS-Report.pdf"
QUICK = (6, 7, 9, 12, 14, 15, 230)
PILOT = tuple(range(24))
VOLATILE = {"wall_s", "cpu_s"}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def verify_manifest():
    expected = {}
    for line in (ROOT / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines():
        checksum, name = line.split("  ", 1)
        require(name in {BENCH, PAPER, PDF} and name not in expected, "Unexpected manifest entry")
        expected[name] = checksum
    require(set(expected) == {BENCH, PAPER, PDF}, "Incomplete manifest")
    for name, checksum in expected.items():
        require(digest(ROOT / name) == checksum, "SHA-256 mismatch: " + name)
    return expected

def unpack(archive, target):
    with zipfile.ZipFile(archive) as source:
        for name in source.namelist():
            require((target / name).resolve().is_relative_to(target.resolve()), "Invalid ZIP path")
        source.extractall(target)

def normalize(path):
    return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")

def run_module(cwd, *args):
    subprocess.run([sys.executable, "-B", "-X", "utf8", *args], cwd=cwd, check=True)

def prepare(out):
    checksums = verify_manifest()
    out.mkdir(parents=True, exist_ok=False)
    bench = out / "Step 12"
    paper = out / "Step 13"
    unpack(ROOT / BENCH, bench)
    unpack(ROOT / PAPER, paper)
    embedded = paper / PDF
    if embedded.exists():
        require(digest(embedded) == checksums[PDF], "PDF in source ZIP differs from the delivered PDF")
    # Regenerate in the extracted working copy. Keep the release ZIPs intact.
    numbers = normalize(paper / "numbers.tex")
    run_module(bench, "-m", "s12.package", "--verify")
    run_module(bench, "-m", "s12.check")
    run_module(paper, "audit.py", "--zip", str(ROOT / BENCH), "--tables-only")
    require(numbers == normalize(paper / "numbers.tex"), "Regenerated LaTeX table macros differ")
    summary = {
        "status": "PASS",
        "package_sha256": checksums,
        "table_macros_match_release": True,
        "rerun": "Use compare after running a solver pilot.",
    }
    (out / "kiem-tra-du-lieu.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("PASS: integrity, archived evidence and regenerated LaTeX tables.")

def compare(run, suite):
    jobs = QUICK if suite == "quick" else PILOT
    report = {"suite": suite, "cases": [], "ignored_fields": sorted(VOLATILE)}
    with zipfile.ZipFile(ROOT / BENCH) as baseline:
        for i in jobs:
            filename = f"{i:04}.json"
            expected = json.loads(baseline.read("study12/rows/" + filename))
            actual_file = run / "rows" / filename
            row = {"job": i, "case": expected["case"], "method": expected["method"], "network": expected["network"]}
            if not actual_file.is_file():
                row.update(status="missing", error_logs=[p.name for p in (run/"errors").glob(f"{i:04}*.txt")])
            else:
                actual = json.loads(actual_file.read_bytes())
                diff = {k: {"expected": expected.get(k), "actual": actual.get(k)}
                        for k in sorted((set(expected) | set(actual)) - VOLATILE)
                        if expected.get(k) != actual.get(k)}
                row.update(status="different" if diff else "match", fields=diff)
            report["cases"].append(row)
    report["matched"] = sum(r["status"] == "match" for r in report["cases"])
    report["total"] = len(jobs)
    (run / "doi-chieu-chay-lai.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Matched {report['matched']} of {report['total']} runs. See doi-chieu-chay-lai.json.")
    return report["matched"] != report["total"]

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--out", type=Path, default=ROOT / "Doi chieu")
    cmp = sub.add_parser("compare")
    cmp.add_argument("--run", type=Path, required=True)
    cmp.add_argument("--suite", choices=("quick", "pilot"), default="quick")
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare(args.out.resolve())
    else:
        verify_manifest()
        if compare(args.run.resolve(), args.suite):
            raise SystemExit(1)

if __name__ == "__main__":
    main()
