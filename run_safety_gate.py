"""Run G1 and write auditable closed-loop and injected-conflict evidence."""
import argparse
import csv
import gzip
import html
import json
from pathlib import Path

from local_sim.lifecycle import transitions
from local_sim.safety_suite import run_directed
from run_acceptance import ROOT, run_suite


LABELS = {
    "vertex":"Hai xe tranh một ô", "edge_swap":"Hai xe đề xuất đổi chỗ",
    "station_conflict":"Tranh ô cổng sạc", "dock_wrong_cell":"Đề xuất sạc sai ô",
    "buffer_conflict":"Tranh ô đệm", "exit_conflict":"Tranh cửa EXIT",
    "wall":"Đề xuất đi xuyên tường", "energy":"Đề xuất di chuyển thiếu pin",
    "energy_emergency":"Pin không đủ và dừng an toàn", "head_on_no_radio":"Đối đầu không có radio",
    "urgent_yield":"Yêu cầu nhường ở hành lang", "alternate_path":"Lập lại đường tới cùng trạm",
    "livelock":"Thoát lặp qua lại", "starvation_blocked_exit":"EXIT bị chặn vĩnh viễn",
}


def run_gate(output):
    normal = run_suite(output / "acceptance")
    targeted = run_directed()
    directive = output / "directed"
    directive.mkdir()
    template = (ROOT / "replay.html.template").read_text(encoding="utf-8")
    from run_acceptance import write_replay

    rows = []
    for name,result in targeted.items():
        frames = result["frames"]
        record = {k:v for k,v in result.items() if k not in {"frames","scenario"}}
        record["case"] = name
        record["qualified_exits"] = sum(soc>=50 for _,soc in result["exits"].values())
        record["robots"] = len(frames[0]["state"]["robots"])
        trace = dict(frames=frames, scenario=result["scenario"], lifecycle=transitions(frames,30.))
        write_replay(directive / f"{name}.html",LABELS[name],record,trace,template)
        with gzip.open(directive / f"{name}.json.gz","wt",encoding="utf-8") as file:
            json.dump(dict(result=record,trace=trace),file,separators=(",",":"),ensure_ascii=False)
        rows.append(record)
        print(f"{'PASS' if result['passed'] else 'FAIL'} {name} {result['outcome']} tick={result['ticks']}",flush=True)

    qualified = sum(r["qualified"] for r in normal)
    robots = sum(r["robots"] for r in normal)
    all_passed = all(r["passed"] and not r["violations"] for r in [*normal,*rows])
    summary = dict(gate="G1",passed=all_passed,acceptance_passed=sum(r["passed"] for r in normal),
                   acceptance_total=len(normal),acceptance_qualified=qualified,acceptance_robots=robots,
                   directed_passed=sum(r["passed"] for r in rows),directed_total=len(rows),
                   executed_violations=sum(len(r["violations"]) for r in [*normal,*rows]),
                   shield_interventions=sum(sum(r["interventions"].values()) for r in rows),directed=rows)
    (output / "g1.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    with (directive / "directed.csv").open("w",encoding="utf-8-sig",newline="") as file:
        writer = csv.DictWriter(file,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    links = "".join(f'<li><a href="directed/{name}.html">{html.escape(label)}</a></li>' for name,label in LABELS.items())
    (output/"index.html").write_text('<!doctype html><html lang="vi"><meta charset="utf-8">'
      '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Replay G1</title>'
      '<style>body{max-width:720px;margin:40px auto;padding:0 18px;font:17px/1.6 Segoe UI,sans-serif;'
      'color:#18324b}li{padding:5px 0}a{color:#076d91}</style>'
      '<h1>Replay G1</h1><p><a href="acceptance/index.html">Bảy ca sạc và EXIT</a></p>'
      '<h2>Ca thử chắn và phục hồi</h2><ul>'+links+'</ul>',encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    summary = run_gate(args.out)
    print(json.dumps({k:v for k,v in summary.items() if k!="directed"},indent=2))
    return int(not summary["passed"])


if __name__=="__main__":
    raise SystemExit(main())
