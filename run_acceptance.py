"""Run the seven D-rule acceptance cases and produce replay plus evidence."""
import argparse
import csv
import gzip
import hashlib
import html
import json
from pathlib import Path

from local_sim.scenarios import SCENARIOS
from run_decentralized import run_case


ROOT = Path(__file__).resolve().parent
SUITE = (
    ("solo", "Một robot, một trạm", "solo", None),
    ("one_port", "Nhiều robot tranh một cổng", "one_port", None),
    ("yield_short", "Nhường cổng cho robot pin thấp", "tight_queue", None),
    ("reroute", "Chọn trạm khác khi trạm đóng", "port_outage", None),
    ("outage", "Mất liên lạc ở tick 30–49", "eight_robots", "N5"),
    ("narrow", "Qua hành lang hẹp", "narrow", None),
    ("blocked_exit", "EXIT bị robot khác chiếm", "blocked_exit", None),
)


def verify_lock(root=ROOT):
    lock = json.loads((root / "d-rule.lock.json").read_text(encoding="utf-8"))
    for name, expected in lock["sha256"].items():
        actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"File changed since D-rule baseline was frozen: {name}")
    return lock


def gate(case, result, trace):
    frames = trace["frames"]
    common = (result["outcome"] == "success" and result["qualified_exits"] == result["robots"]
              and result["dead"] == result["unserved"] == 0 and not result["violations"]
              and result["full_sessions"] == result["robots"])
    full = all(any(e["robot"] == vid and e["phase"] == "FULL_CHARGING" for e in trace["lifecycle"])
               for vid in result["arrived_exit_by_robot"])
    phases = lambda vid: {e["phase"] for e in trace["lifecycle"] if e["robot"] == vid}
    if case == "solo":
        evidence = dict(first_charge=result["first_charge"]["vehicle_0"],
                        exit=result["arrived_exit_by_robot"]["vehicle_0"])
        targeted = result["robots"] == 1 and result["full_sessions"] == 1 and evidence["first_charge"] < evidence["exit"]["tick"]
    elif case == "one_port":
        evidence = dict(first_charge=result["first_charge"],
                        max_port_occupancy=max(len(f["state"]["ports"][0]) for f in frames))
        targeted = evidence["max_port_occupancy"] == 1 and len(set(result["first_charge"].values())) == 3
    elif case == "yield_short":
        order = [s["will_resume"] for s in result["sessions"] if s["vehicle_id"] == "vehicle_0"]
        evidence = dict(short_then_full=order, donor_phases=sorted(phases("vehicle_0")),
                        recipient_first_charge=result["first_charge"]["vehicle_1"])
        targeted = (order == [True,False] and {"YIELDING","PARKING","RESELECTING"}.issubset(phases("vehicle_0"))
                    and evidence["recipient_first_charge"] < next(s["start_tick"]+1 for s in result["sessions"]
                                                                   if s["vehicle_id"]=="vehicle_0" and not s["will_resume"]))
    elif case == "reroute":
        old = frames[0]["decisions"]["vehicle_0"]["target_station"]
        new = frames[1]["decisions"]["vehicle_0"]["target_station"]
        closed = frames[1]["views"]["vehicle_0"]["station_readings"][old]["online"] is False
        evidence = dict(changed_from=old, changed_to=new, saw_closed_beacon=closed, observed_tick=1)
        targeted = closed and new is not None and new != old
    elif case == "outage":
        events = trace["network_events"]
        in_cut = [e for e in events if 30 <= e["event_tick"] < 50]
        deliveries = [e for e in events if e["result"] == "delivered"]
        outage_skips = sum(e["result"] == "outage" for e in in_cut)
        evidence = dict(outage_lost=outage_skips,
                        delivered_during_cut=sum(e["result"] == "delivered" for e in in_cut),
                        movements_during_cut=sum(len(f["applied"]["moves"]) for f in frames
                                                 if 30 <= f["observed_tick"] < 50),
                        first_delivery_after_cut=min((e["event_tick"] for e in deliveries
                                                     if e["event_tick"] >= 50), default=None))
        targeted = (outage_skips > 0 and evidence["delivered_during_cut"] == 0
                    and evidence["movements_during_cut"] > 0 and evidence["first_delivery_after_cut"] is not None)
    elif case == "narrow":
        crossing = [(f["state"]["tick"],vid) for f in frames for vid,pos in f["applied"]["moves"].items()
                    if list(pos) == [8,3]]
        evidence = dict(corridor_crossings=crossing)
        targeted = len({vid for _,vid in crossing}) >= 2
    elif case == "blocked_exit":
        waits = [f for f in frames if (f["decisions"].get("vehicle_0", {}).get("reason") == "exit_wait_occupied")]
        exit_cell = list(trace["scenario"]["exit"])
        proof = all(f["views"]["vehicle_0"]["self_state"]["fully_charged"]
                    and any(list(p["position"]) == exit_cell for p in f["views"]["vehicle_0"]["visible_robots"])
                    and f["decisions"]["vehicle_0"]["action"]["move"] == "wait" for f in waits)
        evidence = dict(wait_ticks=[f["observed_tick"] for f in waits],
                        exit=result["arrived_exit_by_robot"]["vehicle_0"])
        targeted = bool(waits) and proof and evidence["exit"]["tick"] > waits[-1]["observed_tick"]
    else:
        raise ValueError(case)
    return common and full and targeted, evidence


def write_replay(path, label, result, trace, template):
    frames = [dict(observed_tick=f["observed_tick"], state=f["state"], decisions=f["decisions"],
                   proposals=f.get("proposals",{}), shield=f.get("shield",{}), recovery=f.get("recovery",{}),
                   views={vid:{"inbox": view["inbox"]} for vid,view in f["views"].items()}) for f in trace["frames"]]
    data = dict(label=label, result=result, scenario=trace["scenario"], frames=frames,
                lifecycle=trace["lifecycle"])
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    path.write_text(template.replace("@@PAYLOAD@@", payload), encoding="utf-8")


def run_suite(output):
    lock = verify_lock()
    output.mkdir(parents=True, exist_ok=False)
    template = (ROOT / "replay.html.template").read_text(encoding="utf-8")
    rows = []
    for key,label,fixture_id,network in SUITE:
        result, trace = run_case(SCENARIOS[fixture_id], True, network, seed=lock["network_seed"])
        passed, evidence = gate(key,result,trace)
        rows.append(dict(case=key,label=label,fixture=fixture_id,network=network or "baseline_radio",
                         robots=result["robots"],qualified=result["qualified_exits"],ticks=result["ticks"],
                         outcome=result["outcome"],dead=result["dead"],violations=result["violations"],
                         max_wait=result["max_request_to_charge"],short_sessions=result["short_sessions"],
                         full_sessions=result["full_sessions"],passed=passed,evidence=evidence))
        write_replay(output/f"{key}.html",label,result,trace,template)
        with gzip.open(output/f"{key}.json.gz","wt",encoding="utf-8") as file:
            json.dump(dict(result=result, trace=trace),file,ensure_ascii=False,separators=(",",":"))
        print(f"{'PASS' if passed else 'FAIL'} {key:13} {result['qualified_exits']}/{result['robots']} EXIT "
              f"tick={result['ticks']} short={result['short_sessions']} errors={result['violations']}",flush=True)
    (output/"acceptance.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
    with (output/"acceptance.csv").open("w",encoding="utf-8-sig",newline="") as file:
        fields = [f for f in rows[0] if f!="evidence"]
        writer = csv.DictWriter(file,fieldnames=fields,extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    links = "".join(f'<li><a href="{r["case"]}.html">{html.escape(r["label"])}</a>'
                    f' · {r["qualified"]}/{r["robots"]} EXIT · {r["ticks"]} tick</li>' for r in rows)
    (output/"index.html").write_text('<!doctype html><html lang="vi"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Replay D-rule</title>'
        '<style>body{max-width:720px;margin:40px auto;padding:0 18px;font:17px/1.6 Segoe UI,sans-serif;'
        'color:#18324b}li{padding:6px 0}a{color:#076d91}</style>'
        '<h1>Bảy replay nghiệm thu D-rule</h1><ul>'+links+"</ul>",encoding="utf-8")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    rows = run_suite(args.out)
    return int(not all(r["passed"] for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
