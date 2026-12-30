"""Exploratory only. Two Step 9 development boards, C9A-net synchronous vs bounded latest.
No changes to the frozen worker, reports or planner on disk. The temporary worker
adds a counter of successful route solves to distinguish them from policy steps.
"""
import argparse, csv, gzip, json, os, sys, uuid, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from benchmark9_cases import cases9
from integration.prepare import LOCK, prepare
from local_sim.network import Network
from shared_sim.world import World
from shared_sim.physics import drain
from run10 import read_design
from run_c9a_net import run as frozen
TTL=8
POLICY=LOCK["options"]["charging_policy"]

def worker(folder):
    src=(ROOT/"integration/net_server_worker.py").read_text(encoding="utf8")
    for a,b in [('    calls = 0','    calls = 0\n    solved = 0'),
                ('nonlocal calls,replay_index,timeouts','nonlocal calls,replay_index,timeouts,solved'),
                ('result = original(problem)','result = original(problem)\n                solved += int(result.success)'),
                ('solver_calls=calls,','solved=solved,solver_calls=calls,')]:
        if src.count(a)!=1: raise ValueError('Worker hook changed')
        src=src.replace(a,b)
    path=folder/"counted.py"
    path.write_text(src,encoding="utf8")
    return path

def fresh(book,t,n):
    return len(book)==n+1 and all(p.sent_tick<=t<p.expires_tick for p in book.values())

def forecast(packet,t,fixed):
    # No command has occurred since these reports. A docked or completed robot
    # keeps its charge. Others pay the shared wait cost once per physical step.
    b=packet.payload["battery"]
    for _ in range(0 if fixed else t-packet.sent_tick):
        b=drain(b,POLICY["wait_drain"])
    return dict(position=packet.payload["position"],battery=b)

def admissible(book,t,cmd,world,fixed):
    # Local vetoes on the receiving side of the existing atomic bus. No state
    # read here is sent to the planner and no robot is elected by the guard.
    if not fresh(book,t,len(world.robots)): return False
    if book["stations"].payload["online"]!=world.online: return False
    for vid,r in world.robots.items():
        f=forecast(book[vid],t,vid in fixed)
        if tuple(f["position"])!=r.position or abs(f["battery"]-r.battery)>1e-7: return False
        if vid in cmd["moves"] and r.battery<=POLICY["move_drain"]: return False
    return True

def experiment(case,profile,latest,source,scratch,script):
    g=case["geometry"]
    assert case["split"]=="development" and not g.get("station_events") and profile in ("N0","N2")
    w=World(case,LOCK)
    n=len(w.robots)
    net=Network(profile,case["network_seed"])
    static={k:g[k] for k in ("board","stations","exit","release_ticks")}
    static["ids"]=list(w.robots)
    spec=scratch/"spec.json"
    spec.write_text(json.dumps(dict(static=static,lock=LOCK,physical_release=True)),encoding="utf-8")
    env=dict(os.environ,TEMP=str(scratch),TMP=str(scratch),MILESTONE_TEST_TEMP=str(scratch),
             OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
    proc=subprocess.Popen([sys.executable,"-X","utf8",str(script),str(source),str(spec)],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=source,env=env,text=True,encoding="utf8")
    book={}; pending=None; clock=[]; last={}; stop=None
    fixed=set() # Derived from acknowledged service and move commands only.
    try:
        while not w.outcome and not stop:
            t=w.tick
            for vid,r in w.robots.items():
                net.send("uplink",vid,"server",t,dict(position=r.position,battery=r.battery),
                         base_delay=0,ttl=TTL,endpoints=(r.position,))
            net.send("uplink","stations","server",t,dict(online=list(w.online)),base_delay=0,ttl=TTL)
            packets=net.receive("uplink",t)
            observed=None; applied=None; ages=None
            if pending is None:
                if not latest: book.clear()
                for p in packets:
                    if p.source not in book or p.sent_tick>book[p.source].sent_tick: book[p.source]=p
                if fresh(book,t,n):
                    ages={v:t-p.sent_tick for v,p in book.items()}
                    observed=dict(observation_tick=t,online=book["stations"].payload["online"],
                                  robots={v:forecast(book[v],t,v in fixed) for v in static["ids"]})
                    proc.stdin.write(json.dumps(observed)+"\n");proc.stdin.flush()
                    answer=proc.stdout.readline()
                    if not answer: raise RuntimeError("server stopped")
                    last=json.loads(answer)
                    pending=(t,{k:last[k] for k in ("logical_tick","services","moves","bays")})
            if pending:
                start,cmd=pending
                if t>=start+TTL: stop="command_expired"
                else:
                    net.send("downlink","server","actuator_bus",t,cmd,base_delay=0,ttl=start+TTL-t,
                             endpoints=tuple(r[0] for r in last["observed"].values()))
                    for p in net.receive("downlink",t):
                        if latest and not admissible(book,t,p.payload,w,fixed):
                            stop="guard_reject" # never continue with an uncommitted replica
                            break
                        applied=p.payload
                        for kind,vid,*_ in applied["services"]:
                            if kind=="dock": fixed.add(vid)
                            elif kind=="release": fixed.discard(vid)
                        for vid,pos in applied["moves"].items():
                            if tuple(pos)==w.exit and last["predicted"][vid][3]: fixed.add(vid)
                        pending=None; book.clear()
                        break
            state=w.step(services=applied["services"] if applied else (),moves=applied["moves"] if applied else {},
                         bays=applied["bays"] if applied else None)
            clock.append(dict(t=t,ages=ages,applied=applied,request=observed,state=state,
                              calls=last.get("solver_calls",0),solved=last.get("solved",0),stop=stop))
    finally:
        proc.stdin.close()
        try: proc.wait(timeout=15)
        except subprocess.TimeoutExpired: proc.kill();proc.wait()
        proc.stdout.close()
    batches=[c["applied"] for c in clock if c["applied"]]
    qualified=sum(b>=w.exit_soc for _,b in w.exits.values())
    row=dict(case=case["case_id"],input_hash=case["input_hash"],network=profile,seed=net.seed,
             mode="latest" if latest else "sync",ticks=w.tick,outcome=w.outcome or stop,
             qualified=qualified,robots=n,success=int(w.outcome=="success" and qualified==n and not w.violations),
             violations=len(w.violations),steps=sum(x["request"] is not None for x in clock),
             solver_calls=last.get("solver_calls",0),solved=last.get("solved",0),timeouts=last.get("solver_timeouts",0),
             applied=len(batches),nonempty=sum(bool(b["moves"] or b["services"]) for b in batches),
             moves=sum(len(b["moves"]) for b in batches),services=sum(len(b["services"]) for b in batches),
             uplink=net.by_channel["uplink"]["delivered"],downlink=net.by_channel["downlink"]["delivered"])
    return row,dict(row=row,fixture=case,frames=clock,events=net.events)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=ROOT/"evidence-step11/dev")
    out=parser.parse_args().out.resolve();out.mkdir(exist_ok=True,parents=True)
    read_design()
    designs=[c for c in cases9() if (c["robots"],c["stations"],c["energy"])==(16,4,"nominal")]
    assert len(designs)==2
    registered={c["case_id"]:c for c in json.loads((ROOT/"step9.lock.json").read_text())["cases"]}
    results=[]
    name=out / ('work-'+uuid.uuid4().hex[:8])
    name.mkdir()
    tmp=Path(name);source,_=prepare(tmp/"src");script=worker(tmp)
    for case in designs:
        assert registered[case["case_id"]]["input_hash"]==case["input_hash"]
        for profile in ("N2","N0"):
            if profile=="N0" and case!=designs[0]: continue
            pair=[]
            for latest in (False,True):
                sub=tmp/str(len(results));sub.mkdir()
                row,data=experiment(case,profile,latest,source,sub,script)
                results.append(row);pair.append(data)
                print(row,flush=True)
                with gzip.open(out/f'{row["case"]}-{profile}-{row["mode"]}.json.gz',"wt",encoding="utf8") as f:
                    json.dump(data,f,separators=(",",":"))
                with (out/"dev.csv").open("w",newline="",encoding="utf8") as f:
                    wr=csv.DictWriter(f,fieldnames=list(row));wr.writeheader();wr.writerows(results)
            if profile=="N0":
                assert pair[0]["frames"]==pair[1]["frames"]
            elif profile=="N2":
                fdir=sub/"frozen";fdir.mkdir()
                ref=frozen(case,source,fdir,profile,case["network_seed"],physical_release=True)
                assert [x["state"] for x in ref["frames"]]==[x["state"] for x in pair[0]["frames"]]
                assert ref["events"]==pair[0]["events"]
    (out/"checks.json").write_text(json.dumps(dict(N0_sync_latest_frames_equal=True,
        N2_sync_frozen_states_and_events_equal=2,development_only=True,TTL=TTL)),encoding="utf8")
if __name__=="__main__": main()
