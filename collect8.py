"""Student runs first. No teacher imports in this process."""
import random,sys
from collections import deque
from rollout7 import *
from bc_features import extract_features
from dataset6.scenarios import make_plan,digest

def collect(case,condition,model,iteration):
    if case['split']!='train': raise ValueError('train only')
    w=World(case,LOCK)
    rng=random.Random(case['seed']+iteration*100000)
    agents={}
    history=defaultdict(lambda:deque(maxlen=12))
    idle=Counter()
    stats=Counter()
    sampled=defaultdict(list)
    class Recorder:
        def __init__(self,name):
            self.agent=agents[name]=Student(model)
        def send(self,line):
            self.v=read_view(line)
            self.output=encode(self.agent.decide(self.v))
        def receive(self): return read_decision(self.output)
        def close(self): pass
    with patch.object(runtime,'RobotProcess',Recorder),runtime.LocalSimulation(w,LOCK,{v:v for v in w.robots},network=Network(condition,case['seed'])) as sim:
        while not w.outcome:
            tick=w.tick
            snapshot=w.snapshot()
            snapshot['stage']={v:(20 if agents[v].short_session else 90) for v,r in w.robots.items() if r.phase=='charging'}
            snapshot['parking']={v:a.parking for v,a in agents.items() if a.parking is not None}
            snapshot['tickets']={}
            before={v:(a.target,a.short_done,a.holds) for v,a in agents.items()}
            frame=sim.step()
            demand=Counter(d['target_station'] for d in frame['proposals'].values() if d['target_station'] is not None)
            for vid,d in frame['proposals'].items():
                view=sim.processes[vid].v
                own=view.self_state
                sid=d['target_station']
                old,short,holds=before[vid]
                stationary=frame['decisions'][vid]['action']['move']=='wait'
                idle[vid]=idle[vid]+1 if stationary and own.phase=='active' else 0
                if own.fully_charged:
                    if stationary and sum(abs(x-y) for x,y in zip(own.position,w.exit))<=4:
                        stats['exit_blocked']+=1
                        if not sampled['exit_blocked']: sampled['exit_blocked'].append(dict(tick=tick,robot=vid,state=snapshot))
                    continue
                if not d['assessments'] and d['reason']!='bc_defer': continue
                if tick==0: continue
                h=history[vid]
                if sid is not None: h.append(sid)
                tags=[]
                if idle[vid]>=5: tags.append('wait')
                if max((o['margin'] for o in d['assessments']),default=999)<3: tags.append('risk')
                if sid is not None and demand[sid]>=3: tags.append('crowd')
                if sum(a!=b for a,b in zip(h,list(h)[1:]))>=2: tags.append('switch')
                if condition=='N8' or condition=='N5' and 30<=tick<50: tags.append('offline')
                if short: tags.append('return')
                if sid is not None and view.station_readings[sid].occupied and sum(abs(x-y) for x,y in zip(own.position,w.stations[sid]))<=2:
                    tags.append('door')
                stats.update(tags)
                # Uniform reservoir within each stratum, including the unconditional random stream.
                if own.position in w.stations: continue
                stats['random']+=1
                buckets=[]
                for key in ['random']+tags:
                    limit=4 if key=='random' else 3
                    k=rng.randrange(stats[key])
                    if k<limit: buckets.append((key,k))
                if not buckets: continue
                phase='after_short' if short else 'below_short' if own.battery<20 else 'direct_full'
                f=extract_features(view,phase)
                example=dict(tick=tick,robot=vid,state=snapshot,features=f,tags=tags,student=sid,
                             can_defer=old is None and holds<2 and not view.reconsider_station and
                             max((s['energy_slack'] for s in f['stations'] if s['energy_slack'] is not None),default=0)>.1)
                for key,k in buckets:
                    if k<len(sampled[key]): sampled[key][k]=example
                    else: sampled[key].append(example)
    unique={}
    for key,rows in sampled.items():
        for row in rows:
            unique[(row['tick'],row['robot'])]=row
            row.setdefault('streams',[]).append(key)
    return dict(case=case['case_id'],network=condition,seed=case['seed'],outcome=w.outcome,events=stats,
                samples=list(unique.values()))

if __name__=='__main__':
    folder=Path(sys.argv[1])
    model=load(folder)
    iteration=int(sys.argv[2])
    dest=Path(sys.argv[3])
    dest.mkdir(parents=True,exist_ok=False)
    cases=[c for c in make_plan() if c['split']=='train']
    with gzip.open(dest/'snapshots.gz','wt') as file:
        for i,c in enumerate(cases):
            condition=['N0','N5','N8','N0'][(i+iteration)%4]
            row=collect(c,condition,model,iteration)
            print(json.dumps(row,separators=(',',':')),file=file)
            print(i,row['outcome'],len(row['samples']),flush=True)
