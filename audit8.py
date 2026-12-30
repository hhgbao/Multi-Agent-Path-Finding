"""Independent first-dispatch sanity check plus negative tests on live student states."""
import sys,gzip,json,copy,uuid
from label8 import ROOT,make_plan,query,restore,Reject,LOCK,digest
from build_dataset import prepare

def audit(folder):
    target=folder/('audit_'+uuid.uuid4().hex[:8])
    target.mkdir()
    source,_=prepare(target)
    sys.path.insert(0,str(source))
    from sim.model import ChargingSimulationModel
    from core.grid import Grid
    from shared_sim.world import World
    cases={c['case_id']:c for c in make_plan() if c['split']=='train'}
    parity=[]
    for c in cases.values():
        if c['robots']!=10: continue
        g=c['geometry']
        grid=Grid.from_string(g['board'])
        grid.set_exit(*g['exit'])
        for p in g['stations']: grid.add_charging_station(*p,capacity=1)
        m=ChargingSimulationModel(grid,list(map(tuple,g['starts'])),g['batteries'],eecbs_cutoff=2,**LOCK['options'])
        m.initial_delay_steps=0
        for v in m.vehicles.values(): v.charging_release_tick=0
        for _ in range(8):
            m.step()
            if m.assignment_stats['calls']: break
        if not m.assignment_stats['calls']: raise AssertionError('no first dispatch')
        s=World(c,LOCK).snapshot()
        s.update(stage={},tickets={},parking={},tick=m.schedule.steps)
        for vid,v in m.vehicles.items():
            s['robots'][vid][:2]=[list(v.position),v.battery_level]
        chosen={r['vehicle_id']:r['station_id'] for r in m.assignment_history}
        actual,_=query(c,s)
        parity.append(dict(case=c['case_id'],native=chosen,reconstructed=actual,match=actual==chosen))
    tests=[]
    charged=0
    for r in ('r1','r2'):
        folder_r=folder/r
        with gzip.open(folder_r/'labels.gz','rt') as file:
            approved={a['snapshot']:a for a in map(json.loads,file)}
        with gzip.open(folder_r/'snapshots.gz','rt') as file:
            for e in map(json.loads,file):
                c=cases[e['case']]
                for sample in e['samples']:
                    s=sample['state']
                    h=digest(s)
                    if h not in approved or not s['stage'] or not s['sessions']: continue
                    row=approved[h]
                    chosen,_=query(c,s)
                    if chosen.get(row['robot'])!=row['label']: raise AssertionError('label replay')
                    charged+=1
                    for key,value in [('parking',{'vehicle_0':[0,0]}),('bays',{'vehicle_0':[0,[0,0]]}),
                                      ('tickets',{'vehicle_0':1}),('stage',{}),('ports',[[] for _ in s['ports']])]:
                        try: restore(c,dict(s,**{key:value}))
                        except Reject as exc: tests.append(dict(round=r,corrupt=key,rejected=str(exc)))
                        else: raise AssertionError('accepted bad state')
                    break
                else: continue
                break
    report=dict(matches=sum(x['match'] for x in parity),n=len(parity),charged_cases=charged,rejections=tests,first_batch=parity)
    (folder/'audit.json').write_text(json.dumps(report,indent=2))
    print(report['matches'],report['n'],charged,len(tests))
    if charged!=2 or len(tests)!=10: raise AssertionError('coverage')
if __name__=='__main__':
    from pathlib import Path
    audit(Path(sys.argv[1]).resolve())
