"""C9A server behind a modeled uplink and an atomic command-batch downlink."""
import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys

from integration.prepare import LOCK, ROOT, prepare
from local_sim.network import CONDITIONS, Network, percentile
from local_sim.scenarios import SCENARIOS
from shared_sim.world import World


REFERENCE = ROOT / "evidence/replays/development-s101-narrow-outage"


def run(case, source, output, condition, seed, replay=False, *, physical_release=False):
    world = World(case, LOCK)
    g = case["geometry"]
    network = Network(condition,seed)
    static = {key:g[key] for key in ("board","exit","stations")}
    static["ids"] = list(world.robots)
    for key in ("release_ticks","first_search_timeout"):
        if key in g:
            static[key] = g[key]
    spec = output/"server.json"
    spec.write_text(json.dumps(dict(static=static,lock=LOCK,physical_release=physical_release,solver_reference=str(REFERENCE/"original.json.gz")
                                   if replay else None)),encoding="utf-8")
    scratch = output/"tmp"
    scratch.mkdir()
    env = dict(os.environ,TEMP=str(scratch),TMP=str(scratch),MILESTONE_TEST_TEMP=str(scratch),
               OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
    server = subprocess.Popen([sys.executable,"-X","utf8",str(ROOT/"integration/net_server_worker.py"),
                               str(source),str(spec)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                               cwd=source,env=env,text=True,encoding="utf-8")
    pending, last_observed = None, None
    reports, frames, ages = {}, [], []
    min_report = 0
    solver_calls = solver_timeouts = 0
    applied_ids = set()
    changes = {}
    for event in g.get("station_events", []):
        changes.setdefault(event["tick"], []).append((event["station_id"],event["available"]))
    stop = None
    try:
        while world.outcome is None and stop is None:
            t = world.tick
            availability = changes.get(t+1,[])
            online = [dict(availability).get(sid,on) for sid,on in enumerate(world.online)]
            for vid,r in world.robots.items():
                network.send("uplink",vid,"server",t,dict(position=r.position,battery=r.battery),
                             base_delay=0,ttl=8,endpoints=(r.position,))
            network.send("uplink","stations","server",t,dict(online=online),base_delay=0,ttl=8)
            for packet in network.receive("uplink",t):
                if packet.sent_tick >= min_report:
                    reports.setdefault(packet.sent_tick,{})[packet.source] = packet.payload
            ready = [at for at,book in reports.items() if len(book) == len(world.robots)+1]
            if pending is None and ready:
                at = max(ready)
                book = reports[at]
                sent = dict(robots={vid:book[vid] for vid in world.robots},online=book["stations"]["online"], observation_tick=at)
                server.stdin.write(json.dumps(sent)+"\n")
                server.stdin.flush()
                answer = server.stdout.readline()
                if not answer:
                    raise RuntimeError("C9A replica stopped unexpectedly")
                pending = dict(command=json.loads(answer), until=t+8, start=t)
                solver_calls = pending["command"]["solver_calls"]
                solver_timeouts = pending["command"]["solver_timeouts"]
                last_observed = dict(observation_tick=at, by_robot=sent["robots"])
                ages.append(t-at)
                reports.clear()
            applied = None
            if pending:
                if t >= pending["until"]:
                    stop = "command_expired"
                else:
                    if (t-pending["start"]) % (network.extra+1) == 0:
                        cmd = pending["command"]
                        payload = {key:cmd[key] for key in ("logical_tick","services","moves","bays")}
                        network.send("downlink","server","actuator_bus",t,payload,base_delay=0,
                                     ttl=pending["until"]-t,endpoints=tuple(r[0] for r in cmd["observed"].values()))
                    for delivery in network.receive("downlink",t):
                        cmd = delivery.payload
                        if cmd["logical_tick"] == pending["command"]["logical_tick"] and cmd["logical_tick"] not in applied_ids:
                            applied = cmd
                            applied_ids.add(cmd["logical_tick"])
                            pending = None
                            min_report = t+1
                            reports.clear()
                            break
            state = world.step(services=applied["services"] if applied else (),
                               moves=applied["moves"] if applied else {},availability=availability,
                               bays=applied["bays"] if applied else None)
            # A negative budget or port rejection is recorded by the physical simulator.
            frames.append(dict(tick=state["tick"],state=state,applied=applied,
                               server_observation=last_observed,outcome=world.outcome or stop))
    finally:
        server.stdin.close()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        server.stdout.close()
    metrics = network.metrics()
    recovered = next((f["tick"]-1-50 for f in frames if f["tick"]-1>=50 and f["applied"]),None)
    return dict(condition=condition,seed=seed,outcome=world.outcome or stop,ticks=world.tick,
                qualified=sum(soc>=world.exit_soc for _,soc in world.exits.values()),
                robots=len(world.robots),violations=world.violations,network=metrics,
                p95_telemetry_age=percentile(ages,.95),recovery_ticks_from_50=recovered if condition=="N5" else None,
                solver_calls=solver_calls,solver_timeouts=solver_timeouts,
                frames=frames,events=network.events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network",choices=CONDITIONS,default="N0")
    parser.add_argument("--seed",type=int,default=7)
    parser.add_argument("--case",choices=["reference",*SCENARIOS],default="reference")
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    original, _ = prepare(out/"source")
    reference = args.case == "reference"
    case = json.loads((REFERENCE/"fixture.json").read_text(encoding="utf-8"))["case"] if reference else SCENARIOS[args.case]
    replay = reference and args.network == "N0"
    row = run(case,original,out,args.network,args.seed,replay)
    if replay:
        with gzip.open(REFERENCE/"original.json.gz","rt",encoding="utf-8") as file:
            expected = json.load(file)["frames"]
        actual = row["frames"]
        try:
            for want,got in zip(expected,actual,strict=True):
                if want["physical"] != got["state"]:
                    raise ValueError(f"physical divergence at tick {got['tick']}")
            row["parity"] = True
        except ValueError as error:
            row["parity"] = str(error)
    with gzip.open(out/"network-trace.json.gz","wt",encoding="utf-8") as file:
        json.dump(row,file,separators=(",",":"))
    summary = {key:value for key,value in row.items() if key not in {"frames","events"}}
    (out/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))
    return int(replay and row["parity"] is not True)


if __name__ == "__main__":
    raise SystemExit(main())
