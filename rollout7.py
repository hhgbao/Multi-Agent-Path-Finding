"""Closed-loop development evaluation. No centralized solver or training data imports."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
from pathlib import Path
import json,time,gzip
from unittest.mock import patch
from collections import defaultdict,Counter
import numpy as np
from bc_agent import Predictor,Student,ChargingRule
from local_sim import runtime
from local_sim.network import Network,percentile
from local_sim.wire import read_view,encode,read_decision
from shared_sim.world import World
from shared_sim.configuration import LOCK,ROOT

def load(folder):
    with np.load(folder/'weights.npz',allow_pickle=False) as weights:
        return Predictor(weights,json.loads((folder/'normalization.json').read_text()))

def episode(c,model,save=None,condition='N0',isolated=None):
    class Actor:
        def __init__(self,name):
            self.agent=Student(model) if model else ChargingRule()
        def send(self,line):
            self.output=encode(self.agent.decide(read_view(line)))
        def receive(self): return read_decision(self.output)
        def close(self): pass
    w=World(c,LOCK)
    net=Network(condition,c['seed'])
    events=defaultdict(list)
    for e in c['geometry'].get('station_events',[]):
        events[e['tick']].append((e['station_id'],e['available']))
    reasons=Counter()
    requests={}
    frames=[]
    interventions=0
    cpu=time.process_time()
    with patch.object(runtime,'RobotProcess',isolated or Actor),runtime.LocalSimulation(w,LOCK,dict.fromkeys(w.robots,'bc' if model else 'charging_rule'),network=net) as sim:
        while not w.outcome:
            frame=sim.step(events[w.tick+1])
            for vid,v in frame['views'].items():
                if v['self_state']['battery']<v['static_map']['request_threshold']:
                    requests.setdefault(vid,w.tick)
            reasons.update(d['reason'] for d in frame['proposals'].values())
            interventions+=sum(d['intervened'] for d in frame['shield'].values())
            if save: frames.append(frame)
    elapsed=time.process_time()-cpu
    if save:
        with gzip.open(save,'wt') as stream: json.dump(dict(scenario=c['geometry'],frames=frames),stream)
    waits={v:t-requests[v] for v,t in w.first_charge.items()}
    return dict(case=c['case_id'],seed=c['seed'],network=condition,outcome=w.outcome,ticks=w.tick,robots=len(w.robots),
                exits=sum(b>=w.exit_soc for _,b in w.exits.values()),dead=sum(r.phase=='dead' for r in w.robots.values()),
                violations=w.violations,waits=waits,unserved=len(w.robots)-len(waits),shield=interventions,
                defer=reasons['bc_defer'],forced_wait=reasons['no_reachable_station'],cpu_s=elapsed,
                sent=net.metrics()['sent'],bytes=net.metrics()['bytes_sent'])

def aggregate(rows):
    waits=[v for r in rows for v in r['waits'].values()]
    makes=[r['ticks'] for r in rows if r['outcome']=='success']
    return dict(episodes=len(rows),success=len(makes),violations=sum(len(r['violations']) for r in rows),
                max_wait=max(waits,default=None),p95=percentile(waits,.95),mean_makespan=sum(makes)/len(makes) if makes else None,
                **{key:sum(r[key] for r in rows) for key in ('robots','exits','dead','unserved','shield','defer','forced_wait','cpu_s','sent','bytes')})

def rank(a):
    return (a['violations'],-a['exits'],a['dead'],-a['success'],a['unserved'],
            *(a[k] if a[k] is not None else float('inf') for k in ('max_wait','p95','mean_makespan','cpu_s','bytes')))

def evaluate(cases,model):
    rows=[episode(c,model) for c in cases]
    return dict(total=aggregate(rows),original=aggregate(rows[:9]),stress=aggregate(rows[9:]),cases=rows)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--folder',type=Path,default=ROOT/'checkpoints/bc')
    p.add_argument('--all',action='store_true')
    p.add_argument('--network',default='N0')
    args=p.parse_args()
    cases=json.loads((args.folder/'validation_cases.json').read_text())
    for model in (None,load(args.folder)):
        results=[episode(c,model,condition=args.network) for c in (cases if args.all else cases[:1])]
        print('D-BC' if model else 'D-rule',aggregate(results))

