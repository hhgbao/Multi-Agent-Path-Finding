"""Resume registered Step 10 jobs without updating policies."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import time
import traceback
from unittest.mock import patch

import benchmark9 as bench
from dataset6.scenarios import digest
from integration.prepare import prepare
from plan10 import ROOT

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read_design():
    path=ROOT/'evidence-step10/design.json'
    if sha(path)!=path.with_suffix('.sha256').read_text().strip(): raise ValueError('Design hash changed')
    design=json.loads(path.read_text())
    if sha(ROOT/'step10_protocol.md')!=design['protocol_sha'] or sha(ROOT/'step9.lock.json')!=design['step9_lock_sha']:
        raise ValueError('Protocol or model lock changed')
    for path,h in json.loads((ROOT/'step9.lock.json').read_text())['sha256'].items():
        if sha(ROOT/path)!=h: raise ValueError(f'Locked file changed: {path}')
    for c in design['fixtures']:
        if digest(c['geometry'])!=c['input_hash']: raise ValueError('Fixture changed')
    return design

def evaluate(case,job,source,scratch,models,save=None):
    method,condition=job['method'],job['profile']
    violations=Counter()
    at120=0
    recovery=None
    policy_calls=[]
    response_calls=[]
    world_step=bench.World.step
    decide=bench.ChargingRule.decide
    network_event=bench.Network.write_event
    def tracked_step(world,**kw):
        nonlocal at120,recovery
        before=len(world.violations)
        if method=='C9A-net' and condition=='N5' and world.tick>=50 and kw.get('bays') is not None and recovery is None:
            recovery=world.tick-50
        result=world_step(world,**kw)
        violations.update(world.violations[before:])
        if world.tick<=120:
            at120=sum(soc>=world.exit_soc for _,soc in world.exits.values())
        return result
    def timed_decide(actor,view):
        start=time.perf_counter()
        result=decide(actor,view)
        policy_calls.append((time.perf_counter()-start)*1000)
        return result
    def observed_packet(net,packet,tick,result,size=0):
        nonlocal recovery
        if condition=='N5' and method.startswith('D-') and tick>=50 and result=='delivered' and recovery is None:
            recovery=tick-50
        return network_event(net,packet,tick,result,size)
    class TimedReader:
        def __init__(self,stream): self.stream=stream
        def readline(self):
            start=time.perf_counter()
            out=self.stream.readline()
            response_calls.append((time.perf_counter()-start)*1000)
            return out
        def close(self): self.stream.close()
    with patch.object(bench.World,'step',tracked_step),patch.object(bench.ChargingRule,'decide',timed_decide),patch.object(bench.Network,'write_event',observed_packet):
        if method.startswith('C9A'):
            if method=='C9A-net':
                import run_c9a_net as cnet
                popen=cnet.subprocess.Popen
                def measured_popen(*a,**kw):
                    proc=popen(*a,**kw)
                    proc.stdout=TimedReader(proc.stdout)
                    return proc
                with patch.object(cnet.subprocess,'Popen',measured_popen):
                    row=bench.central_episode(case,method,condition,source,scratch,save)
            else:
                row=bench.central_episode(case,method,condition,source,scratch,save)
        else:
            row=bench.local_episode(case,method,condition,models.get(method),save)
    if method=='C9A-ideal' and save:
        import gzip
        with gzip.open(save,'rt') as file:
            data=json.load(file)
        frames=data['frames']
        at120=max((sum(b>=bench.LOCK['exit_soc'] for _,b in f['physical']['exits'].values())
                   for f in frames if f['physical']['tick']<=120),default=0)
        violations.update(v for f in frames for v in f['safety'])
    row.update(job_id=job['id'],branch=job['branch'],
               success=bool(row['success'] and not row['violations'] and not row['dead']
                            and row['ticks']<=bench.LOCK['budget']['max_ticks']),
               qualified_exit_120=at120,edge_swaps=violations['edge_swap'],vertex_conflicts=violations['vertex_conflict'],
               capacity_events=sum(violations[s] for s in ('invalid_dock','capacity_violation','station_capacity')),
               violation_types=dict(violations),decision_policy_p95_ms=bench.percentile(policy_calls,.95),
               server_response_p95_ms=bench.percentile(response_calls,.95),recovery_ticks=recovery)
    return row

def atomic(path,value):
    tmp=path.with_suffix('.tmp')
    bench.write(tmp,value)
    tmp.replace(path)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--shard',type=int,default=0)
    p.add_argument('--shards',type=int,default=1)
    p.add_argument('--group',choices=('all','central','local'),default='all')
    p.add_argument('--replay',type=int)
    p.add_argument('--smoke',action='store_true')
    args=p.parse_args()
    design=read_design()
    source=None
    fixtures={c['case_id']:c for c in design['fixtures']}
    jobs=design['jobs']
    if args.smoke:
        from benchmark9_cases import cases9
        c=next(cases9())
        fixtures={c['case_id']:c}
        jobs=[dict(id=i,branch='smoke',fixture=c['case_id'],profile=n,method=m) for i,(n,m) in enumerate(
            (n,m) for n in ('N0','N5') for m in ('C9A-net','D-rule','D-learn'))]
    if args.replay is not None: jobs=[j for j in jobs if j['id']==args.replay]
    if args.group!='all': jobs=[j for j in jobs if j['method'].startswith('C9A')==(args.group=='central')]
    jobs=jobs[args.shard::args.shards]
    out=args.out.resolve()
    rows=out/'rows'
    rows.mkdir(parents=True,exist_ok=True)
    errors=out/'errors'
    errors.mkdir(exist_ok=True)
    work=out/'work'
    work.mkdir(exist_ok=True)
    models={}
    for j in jobs:
        target=rows/f"{j['id']:04}.json"
        if target.exists() and args.replay is None: continue
        method=j['method']
        if method.startswith('C9A') and source is None:
            sourcepath=work/'source'
            source=(sourcepath/'integrated/multi-robot-windows' if sourcepath.exists() else prepare(sourcepath)[1])
        if method in ('D-BC','D-learn') and method not in models:
            models[method]=bench.load(ROOT/'checkpoints'/('bc' if method=='D-BC' else 'dagger'))
        for retry in range(2):
            scratch=work/f"{j['id']:04}-{time.time_ns()}"
            scratch.mkdir()
            replay=out/f"replay-{j['id']:04}.json.gz" if args.replay is not None or method=='C9A-ideal' else None
            try:
                row=evaluate(fixtures[j['fixture']],j,source,scratch,models,replay)
                atomic(target,row)
                print(j['id'],method,j['profile'],row['outcome'],row['qualified_exits'],row['ticks'],flush=True)
                break
            except Exception:
                log=errors/f"{j['id']:04}-{time.time_ns()}.txt"
                log.write_text(traceback.format_exc(),encoding='utf-8')
                print(j['id'],'infrastructure exception',log.name,flush=True)

if __name__=='__main__': main()
