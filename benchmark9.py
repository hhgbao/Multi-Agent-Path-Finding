"""Run the fixed Step 9 pilot and the validation-only model selection."""
import argparse
import csv
import gzip
import itertools
import json
import os
import time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from benchmark9_cases import cases9,release_schedule
from rollout7 import ROOT, LOCK, World, runtime, Network, Student, ChargingRule, load, percentile
from local_sim.contracts import Decision
from local_sim.navigation import flood
from local_sim.recovery import LocalRecovery,RecoveryStatus
from local_sim.wire import encode,read_view,read_decision

def write(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')

def trace(path,value):
    with gzip.open(path,'wt',encoding='utf-8') as file:
        json.dump(value,file,separators=(',',':'))

class ProgressStudent(Student):
    """Use D-rule's service forecast when progress stalls and battery is tight."""
    def __init__(self,model):
        super().__init__(model)
        self.monitored_target=None
        self.best_distance=None
        self.last_progress=0
        self.last_switch=-8
        self.interventions=0
    def choose(self,view,options):
        current=next((o for o in options if o.station_id==self.target),None)
        if self.target!=self.monitored_target or current is None:
            self.monitored_target=self.target
            self.best_distance=None
            self.last_progress=view.tick
        if current is not None:
            if self.best_distance is None or current.steps<self.best_distance:
                self.best_distance=current.steps
                self.last_progress=view.tick
            if (current.steps>0 and current.margin<4 and view.tick-self.last_progress>=5
                    and view.tick-self.last_switch>=8):
                pos=view.self_state.position
                grid=view.static_map
                occupied={r.position for r in view.visible_robots}
                candidates=[]
                for o in options:
                    goal=grid.stations[o.station_id]
                    if o.station_id==self.target or goal in occupied or o.margin<=current.margin+1:
                        continue
                    distance=flood(grid,pos,self.forbidden(view,goal)|occupied).get(goal)
                    if distance is not None:
                        margin=o.margin-(distance-o.steps)*grid.move_drain
                        if margin>max(1,current.margin+1):
                            candidates.append((o.score,-margin,o.station_id,o))
                if candidates:
                    self.last_switch=view.tick
                    self.interventions+=1
                    # Keep the same superclass routing, charging and message logic.
                    return super().choose(view,(min(candidates)[-1],))
        return super().choose(view,options)
    def decide(self,view):
        previous=self.interventions
        decision=super().decide(view)
        if self.interventions!=previous:
            return replace(decision,reason='energy_progress_switch_'+decision.reason)
        return decision

def local_episode(case,method,condition,model,save=None):
    w=World(case,LOCK)
    release=release_schedule(case)
    network=Network(condition,case.get('network_seed',case['seed']))
    actors={}
    frames=[]
    demand={}
    events=defaultdict(list)
    for e in case['geometry'].get('station_events',[]):
        events[e['tick']].append((e['station_id'],e['available']))
    class Actor:
        def __init__(self,vid):
            self.agent=ProgressStudent(model) if method=='D-hybrid' else Student(model) if model else ChargingRule()
            actors[vid]=self.agent
        def send(self,line):
            view=read_view(line)
            self.output=encode(self.agent.decide(view) if view.tick+1>=release[view.self_state.robot_id]
                               else Decision(reason='before_release'))
        def receive(self): return read_decision(self.output)
        def close(self): pass
    class Recovery(LocalRecovery):
        def correct(self,view,proposal):
            if proposal.reason=='before_release':
                return proposal,RecoveryStatus('before_release',0)
            return super().correct(view,proposal)
    start=time.perf_counter()
    cpu=time.process_time()
    with patch.object(runtime,'RobotProcess',Actor),runtime.LocalSimulation(
            w,LOCK,{v:v for v in w.robots},network=network) as sim:
        sim.recovery={vid:Recovery() for vid in w.robots}
        while not w.outcome:
            record_demand(case,w.snapshot(),demand,release)
            frame=sim.step(events[w.tick+1])
            if save: frames.append(frame)
    row=metrics(case,method,condition,w.snapshot(),w.outcome,w.violations,demand,w.first_charge,
                network.metrics(),time.perf_counter()-start,time.process_time()-cpu)
    row['monitor_switches']=sum(getattr(a,'interventions',0) for a in actors.values())
    if save: trace(save,dict(scenario=case['geometry'],frames=frames,events=network.events))
    return row

def record_demand(case,state,result,release=None):
    threshold=LOCK['defaults_in_archive']['request_threshold']
    tick=state['tick']+1
    schedule=release if release is not None else release_schedule(case)
    for vid,release_tick in schedule.items():
        _,battery,phase,_,full=state['robots'][vid]
        if tick>=release_tick and 0<battery<threshold and phase=='active' and not full:
            result.setdefault(vid,tick)

def metrics(case,method,condition,state,outcome,violations,demand,first,network,wall,cpu=None):
    ticks=state['tick']
    exits=sum(b>=LOCK['exit_soc'] for _,b in state['exits'].values())
    n=len(state['robots'])
    waits=[first[v]-t for v,t in demand.items() if v in first]
    if any(w<0 for w in waits): raise ValueError('Service before demand')
    sent=network['sent'] if network else None
    size=network['bytes_sent'] if network else None
    return dict(case=case['case_id'], input_hash=case['input_hash'],family=case['family'],
                seed=case['seed'],network_seed=case.get('network_seed',case['seed']),
                robots=n,stations=len(case['geometry']['stations']),energy=case['energy'],
                method=method,network=condition,outcome=outcome,ticks=ticks,
                success=outcome=='success' and exits==n,makespan=ticks if outcome=='success' and exits==n else None,
                qualified_exits=exits,dead=sum(r[2]=='dead' for r in state['robots'].values()),
                violations=len(violations),collisions=sum(x in ('vertex_conflict','edge_swap') for x in violations),
                unserved=len(demand.keys()-first.keys()),without_charge=n-len(first),
                demand_count=len(demand),wait_n=len(waits),wait_max=max(waits,default=None),
                wait_p95=percentile(waits,.95),waits=waits,
                episode_timeout=outcome in ('tick_budget','wall_budget','timeout','wall_timeout'),
                solver_calls=None,solver_timeouts=None,wall_s=wall,cpu_s=cpu,
                packets=sent,bytes=size,packets_per_tick=sent/ticks if sent is not None and ticks else None,
                bytes_per_robot=size/n if size is not None else None,
                packets_delivered=network['received'] if network else None,
                p95_packet_delay=network['p95_delay'] if network else None)

def central_episode(case,method,condition,source,scratch,save):
    from run_c9a_net import run
    from integration.run_worker import run as ideal
    start=time.perf_counter()
    if method=='C9A-net':
        result=run(case,source,scratch,condition,case['network_seed'],physical_release=True)
        frames=result['frames']
        states=[f['state'] for f in frames]
        safety=result['violations']
        outcome=result['outcome']
        network=result['network']
    else:
        os.environ.update(TEMP=str(scratch),TMP=str(scratch),MILESTONE_TEST_TEMP=str(scratch))
        path=scratch/'ideal.gz'
        ideal(source,{'case':case,'lock':LOCK},path,None)
        with gzip.open(path,'rt') as file: result=json.load(file)
        frames=result['frames']
        states=[f['physical'] for f in frames]
        safety=[v for f in frames for v in f['safety']]
        outcome=result['metrics']['outcome']
        network=None
    elapsed=time.perf_counter()-start
    demand={}
    first={}
    initial=World(case,LOCK).snapshot()
    for before,after in zip([initial]+states,states):
        record_demand(case,before,demand)
        for vid,robot in after['robots'].items():
            if robot[2]=='charging':
                first.setdefault(vid,after['tick'])
    if save: trace(save,dict(scenario=case['geometry'],**result))
    row=metrics(case,method,condition,states[-1] if states else initial,outcome,safety,
                demand,first,network,elapsed)
    source_metrics=result if network else result['metrics']
    for field in ('solver_calls','solver_timeouts'): row[field]=source_metrics[field]
    return row

def pair(rows,left,right,condition):
    groups=defaultdict(dict)
    for r in rows:
        if r['network']==condition and r['method'] in (left,right):
            groups[r['case']][r['method']]=r
    paired=[(g[left],g[right]) for g in groups.values() if set(g)=={left,right}]
    if any(a['input_hash']!=b['input_hash'] or a['network_seed']!=b['network_seed'] for a,b in paired):
        raise ValueError('Mismatched inputs')
    common=[(a,b) for a,b in paired if a['success'] and b['success']]
    delta=[b['makespan']-a['makespan'] for a,b in common]
    return dict(left=left,right=right,network=condition,n=len(paired),
                both_success=len(common),left_only=sum(a['success'] and not b['success'] for a,b in paired),
                right_only=sum(b['success'] and not a['success'] for a,b in paired),
                neither=sum(not a['success'] and not b['success'] for a,b in paired),
                mean_makespan_delta=sum(delta)/len(delta) if delta else None)

def ranking(rows):
    served=[w for r in rows for w in r['waits']]
    return (sum(r['violations'] for r in rows),-sum(r['qualified_exits'] for r in rows),
            sum(r['dead'] for r in rows),-sum(r['success'] for r in rows),
            sum(r['unserved'] for r in rows),max(served,default=float('inf')),
            percentile(served,.95) if served else float('inf'),
            sum(r['makespan'] or 0 for r in rows))

def validation(out):
    cases=json.loads((ROOT/'checkpoints/bc/validation_cases.json').read_text())
    if len(cases)!=15 or any(c['split']!='validation' for c in cases):
        raise ValueError('Expected Step 7 development validation only')
    rows=[]
    for method,model in [('D-rule',None),('D-BC',load(ROOT/'checkpoints/bc')),
                         ('D-DAgger',load(ROOT/'checkpoints/dagger')),('D-hybrid',load(ROOT/'checkpoints/dagger'))]:
        for i,c in enumerate(cases):
            r=local_episode(c,method,'N0',model,out/f'{method}-{i}.gz' if i in (4,7) else None)
            rows.append(r)
            print(method,c['case_id'],r['outcome'],flush=True)
    by={name:[r for r in rows if r['method']==name] for name in ('D-rule','D-BC','D-DAgger','D-hybrid')}
    chosen=min(('D-BC','D-DAgger'),key=lambda name:ranking(by[name]))
    improved=ranking(by['D-hybrid'])<ranking(by['D-DAgger'])
    result=dict(d_learn=chosen,hybrid_strict_improvement=improved,
                ranks={k:ranking(v) for k,v in by.items()},rows=rows,
                comparisons=[pair(rows,'D-DAgger','D-hybrid','N0'),pair(rows,'D-BC','D-DAgger','N0')])
    write(out/'validation.json',result)

def export(out,rows):
    columns=[k for k in rows[0] if k!='waits']+['monitor_switches'] if 'monitor_switches' not in rows[0] else [k for k in rows[0] if k!='waits']
    with (out/'runs.csv').open('w',newline='',encoding='utf-8') as file:
        writer=csv.DictWriter(file,fieldnames=columns,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    write(out/'runs.json',rows)
    primary=[r for r in rows if r['robots'] in (16,50) and r['stations'] in (4,8)]
    cohorts=[('main',primary),('all',rows)]
    for n,m,energy in sorted({(r['robots'],r['stations'],r['energy']) for r in rows}):
        cohorts.append((f'{n}/{m}/{energy}',[r for r in rows if (r['robots'],r['stations'],r['energy'])==(n,m,energy)]))
    comparisons=[]
    for label,selected in cohorts:
        for network in sorted({r['network'] for r in selected}):
            comparisons.append(dict(cohort=label,**pair(selected,'C9A-net','D-rule',network)))
            learned=next((r['method'] for r in selected if r['method'] in ('D-BC','D-DAgger')),None)
            if learned:
                comparisons.append(dict(cohort=label,**pair(selected,'D-rule',learned,network)))
    write(out/'paired.json',comparisons)
    with (out/'paired.csv').open('w',newline='',encoding='utf-8') as file:
        writer=csv.DictWriter(file,fieldnames=list(comparisons[0]))
        writer.writeheader()
        writer.writerows(comparisons)

def pilot(out,chosen,part,profiles,smoke,indices=None):
    from integration.prepare import prepare
    out.mkdir(parents=True,exist_ok=False)
    cases=list(cases9())
    if smoke: cases=cases[:1]
    if indices is not None: cases=[cases[i] for i in indices]
    write(out/'fixtures.json',cases)
    central=part in ('all','central')
    local=part in ('all','local')
    source=prepare(out/'source')[1] if central else None
    model=load(ROOT/'checkpoints'/('dagger' if chosen=='D-DAgger' else 'bc')) if local else None
    rows=[]
    recorded=set()
    for case,condition in itertools.product(cases,profiles):
        variants=(['C9A-net'] if central else [])+(['D-rule',chosen] if local else [])
        if central and condition=='N0' and case['robots']==16 and case['stations']==8 and case['energy']=='nominal':
            variants+=['C9A-ideal']
        for method in variants:
            name=f"{case['case_id']}-{condition}-{method}"
            keep=(method,condition) not in recorded
            replay=out/(name+'.gz') if keep else None
            if method.startswith('C9A'):
                scratch=out/'scratch'/name
                scratch.mkdir(parents=True)
                result=central_episode(case,method,condition,source,scratch,replay)
            else:
                result=local_episode(case,method,condition,model if method==chosen else None,replay)
            recorded.add((method,condition))
            rows.append(result)
            print(name,result['outcome'],result['qualified_exits'],result['ticks'],flush=True)
            export(out,rows)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('validation','pilot','merge'))
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--part',choices=('all','central','local'),default='all')
    parser.add_argument('--validation',type=Path)
    parser.add_argument('--profiles',nargs='+',choices=('N0','N2','N4','N5'),default=['N0','N5'])
    parser.add_argument('--indices',nargs='+',type=int)
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--parts',nargs='+',type=Path)
    args=parser.parse_args()
    if args.mode=='validation':
        args.out.mkdir(parents=True,exist_ok=False)
        validation(args.out.resolve())
    elif args.mode=='pilot':
        if args.validation is None and args.part!='central': parser.error('--validation is required')
        chosen=json.loads(args.validation.read_text())['d_learn'] if args.validation else 'D-DAgger'
        if chosen not in ('D-BC','D-DAgger'): parser.error('Invalid validation selection')
        pilot(args.out.resolve(),chosen,args.part,args.profiles,args.smoke,args.indices)
    else:
        if not args.parts: parser.error('--parts is required')
        args.out.mkdir(parents=True,exist_ok=False)
        rows=[row for p in args.parts for row in json.loads((p/'runs.json').read_text())]
        if len({(r['case'],r['method'],r['network']) for r in rows})!=len(rows):
            parser.error('Duplicate paired runs')
        export(args.out,rows)





