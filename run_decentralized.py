"""Run the rule-based charging agents using only Step 2 LocalView and P2P."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

from shared_sim.configuration import LOCK
from local_sim.lifecycle import transitions
from local_sim.runtime import LocalSimulation
from local_sim.network import Network, CONDITIONS, percentile
from local_sim.scenarios import SCENARIOS
from local_sim.sensing import LocalConfig
from shared_sim.world import World


def run_case(case, radio_enabled=True, condition=None, seed=7):
    world = World(case, LOCK)
    config = LocalConfig(messages_enabled=radio_enabled)
    policies = dict.fromkeys(world.robots, "charging_rule")
    availability = defaultdict(list)
    for event in case["geometry"].get("station_events", ()):
        availability[event["tick"]].append((event["station_id"], event["available"]))
    frames, requests, choices = [], {}, defaultdict(list)
    network = Network(condition, seed) if condition else None
    with LocalSimulation(world, LOCK, policies, config, network) as run:
        while not world.outcome:
            frame = run.step(availability=availability[world.tick+1])
            frames.append(frame)
            for vid, view in frame["views"].items():
                if view["self_state"]["battery"] < view["static_map"]["request_threshold"]:
                    requests.setdefault(vid, frame["state"]["tick"])
                decision = frame["decisions"][vid]
                if decision["reason"].startswith("select_station"):
                    choices[vid].append({"tick": frame["observed_tick"], "station": decision["target_station"],
                                         "assessments": decision["assessments"]})
        network_age = list(run.radio.information_age) if network else []
    trace = dict(scenario=case["geometry"], frames=frames,
                 lifecycle=transitions(frames, LOCK["defaults_in_archive"]["request_threshold"]))
    stats = {
        "radio_enabled": radio_enabled,
        "outcome": world.outcome, "ticks": world.tick,
        "makespan": world.tick if world.outcome == "success" else None,
        "robots": len(world.robots),
        "qualified_exits": sum(soc >= world.exit_soc for _, soc in world.exits.values()),
        "arrived_exit_by_robot": {vid: {"tick": tick, "battery": soc} for vid, (tick, soc) in world.exits.items()},
        "dead": sum(r.phase == "dead" for r in world.robots.values()),
        "violations": world.violations,
        "first_request": requests, "first_charge": world.first_charge,
        "max_request_to_charge": max((tick-requests[vid] for vid, tick in world.first_charge.items()
                                      if vid in requests), default=None),
        "unserved": len(set(requests) - set(world.first_charge)),
        "sessions": world.sessions,
        "short_sessions": sum(s["will_resume"] for s in world.sessions),
        "full_sessions": sum(not s["will_resume"] for s in world.sessions),
        "station_selections": choices,
        "p2p_deliveries_scheduled": sum(len(f["sent"]) for f in frames),
        "p2p_deliveries_seen": dict(Counter(r["result"] for f in frames for r in f["received"])),
        "shield_interventions": dict(Counter(v["reason"] for f in frames
                                             for v in f["shield"].values() if v["intervened"])),
        "recovery_events": dict(Counter(e["event"] for f in frames for e in f["recovery"].values()
                                        if e["event"] not in {"monitor","service"})),
    }
    if network:
        resumes = [e["event_tick"] for e in network.events if e["result"] == "delivered" and e["event_tick"] >= 50]
        stats["network"] = {**network.metrics(), "condition": condition, "seed": seed,
                            "p95_beacon_age": percentile(network_age,.95),
                            "first_delivery_after_recovery": (min(resumes)-50 if resumes else None)
                            if condition == "N5" else None}
        trace["network_events"] = network.events
    if world.outcome != "success":
        risk = stats["recovery_events"]
        stats["failure"] = {"outcome":world.outcome,"violations":list(world.violations),
                            "dead_robots":[vid for vid,r in world.robots.items() if r.phase=="dead"],
                            "local_symptoms":risk}
    return stats, trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=SCENARIOS, default="one_port")
    parser.add_argument("--all", action="store_true", help="Run all development fixtures")
    parser.add_argument("--radio", choices=("on", "off", "both"), default="both")
    parser.add_argument("--network", choices=CONDITIONS, help="Use the shared seeded network profile")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    runs = []
    for name in SCENARIOS if args.all else [args.case]:
        for enabled in [True, False] if args.radio == "both" else [args.radio == "on"]:
            row, trace = run_case(SCENARIOS[name], enabled, args.network, args.seed)
            suffix = "on" if enabled else "off"
            row["case"] = name
            runs.append(row)
            with gzip.open(args.out / f"{name}-{suffix}.json.gz", "wt", encoding="utf-8") as file:
                json.dump(trace, file, separators=(",", ":"))
            print(f"{name:13} radio={suffix:3} {row['outcome']:17} "
                  f"{row['qualified_exits']}/{row['robots']} EXIT, t={row['ticks']}, "
                  f"wait={row['max_request_to_charge']}, short={row['short_sessions']}, errors={row['violations']}", flush=True)
    (args.out / "results.json").write_text(json.dumps(runs, indent=2), encoding="utf-8")
    return int(any(r["qualified_exits"] != r["robots"] or r["violations"] or r["outcome"] != "success" for r in runs))


if __name__ == "__main__":
    raise SystemExit(main())
