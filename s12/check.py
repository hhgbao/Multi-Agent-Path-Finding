"""Check the archived results. Standard library. No teacher, training, or test simulations."""
import gzip,json,math,sys,csv,hashlib,collections,statistics
from pathlib import Path
from s12.analyze import ROOT,read,csvrows,sha,fail,save,analyze,NETS,group
from dataset6.scenarios import audit_splits,digest,map_keys
from shared_sim.world import World
from integration.prepare import LOCK

base=ROOT/'study12'
audit=base/'audit'

def check_orig():
    h=ROOT/'SHA256SUMS.txt'
    cnt=0
    for line in h.read_text(encoding='utf8').splitlines():
        want,name=line.split('  ',1)
        fail(sha(ROOT/name)==want,'Original artifact changed '+name)
        cnt+=1
    fail(cnt==1923,'Missing originals')
    return cnt

def old_counts():
    # Archived summaries only, kept outside estimation.
    old=ROOT/'evidence-step11'
    loss=csvrows(old/'traces/n2_link_audit.csv')
    fail(len(loss)==36 and sum(int(r['solver_calls']) for r in loss)==0,'N2')
    fail(sum(int(r['complete_batches']) for r in loss)==2,'Complete batches')
    need={}
    for r in csvrows(old/'audit/N4_robots.csv'):
        d=abs(int(r['start_x'])-int(r['exit_x']))+abs(int(r['start_y'])-int(r['exit_y']))
        target=LOCK['options']['charge_target'];rate=LOCK['options']['charging_policy']['charge_rate']
        lower=d+math.ceil((target-float(r['initial_soc']))/rate)
        need[r['case']]=max(lower,need.get(r['case'],0))
    limit=LOCK['budget']['max_ticks']//(1+3+3)
    fail(len(need)==36 and min(need.values())>limit,'N4 bound')
    return dict(old_n2_zero_solver=len(loss),old_n4_max_batches=limit,old_n4_min_range=[min(need.values()),max(need.values())])

def verify_splits(design):
    manifest=read(ROOT/'data-step6/split_manifest.json')['cases']
    audit_splits(manifest)
    for r in manifest:
        fail(digest(r['geometry'])==r['input_hash'] and map_keys(r['geometry'])==(r['map_key'],r['layout_key']),'Geometry hash')
    families={k:{r['family'] for r in manifest if r['split']==k} for k in ['train','validation','test']}
    cs=list(design['fixtures'].values())
    for c in cs:
        fail(c['family'] in families['train'] and c['split']=='development' and c['input_hash']==digest(c['geometry']),'Not development')
        fail(c['minimum_isolated_slack']>0,'Isolated route')
    for _,rows in group(cs,['family','energy']).items():
        for field in ['starts','batteries','release_ticks','stations']:
            largest=max((r['geometry'][field] for r in rows),key=len)
            for r in rows:
                data=r['geometry'][field]
                fail(data==largest[:len(data)],'Nesting '+field)
    fail(sha(ROOT/'checkpoints/dagger/best_model.pt')==sha(ROOT/'dagger8/r1/model/best_model.pt'),'wrong checkpoint')
    return dict(original_families={k:len(v) for k,v in families.items()},
                development_families=sorted({c['family'] for c in cs}),dataset_labels_read=False)

def replays(design):
    rows=[];sample=[]
    for p in sorted((base/'replays').glob('*.json.gz')):
        with gzip.open(p,'rt',encoding='utf8') as f:o=json.load(f)
        i=int(p.name.split('.')[0]);job=design['jobs'][i]
        r=read(base/'rows'/f'{i:04}.json')
        fail(o['job']==job and o['case']==design['fixtures'][r['case']],'Replay metadata')
        for k,v in r.items():
            if k not in ('wall_s','cpu_s'):fail(o['row'][k]==v,str((i,k)))
        d=o['trace'];w=World(o['case'],LOCK); active=applied=0
        for frame in d['frames']:
            cmd=frame['applied']
            kw={k:cmd[k] for k in ['services','moves','bays'] if k in cmd} if cmd else dict(services=frame.get('local_charge',[]))
            state=w.step(**kw)
            fail(state==frame['state'] and not w.violations,f'Replay physical mismatch {i} at {w.tick}')
            active+=int(bool(cmd and (cmd['moves'] or cmd['services'])))
            applied+=int(bool(cmd))
            if i in (7,8,9,12,13,14,15,38,230,231):
                sample.append(dict(job=i,tick=w.tick,profile=r['network'],method=r['method'],applied=int(bool(cmd)),
                    active=int(bool(cmd and (cmd['moves'] or cmd['services']))),epoch=frame.get('started'),ack=frame.get('ack'),
                    auto=len(frame.get('local_charge',[])),solves=frame.get('call_count'),v7_soc=w.robots['vehicle_7'].battery,
                    qualified=sum(b>=50 for _,b in w.exits.values()),reason=frame.get('reason')))
        fail((active,applied,w.tick)==(r['active'],r['applied'],r['ticks']),'Execution counters')
        fail(sum(e['bytes'] for e in d['events'])==r['bytes'],'Traffic')
        fail(sum(soc>=50 for _,soc in w.exits.values())==r['qualified_exits'],'EXIT')
        if i in (230,231):
            fail(d['frames'][-2]['state']['robots']['vehicle_7'][1]==19.98 and r['outcome']=='veto_early_release','guard case')
            fail(['release','vehicle_7',3,20] in d['plans'][-1]['frames'][5]['services'],'release command')
        rows.append(dict(id=i,case=r['case'],method=r['method'],network=r['network'],ticks=w.tick,
                    outcome=r['outcome'],qualified=r['qualified_exits'],replay=p.name,sha256=sha(p)))
    save(audit/'replay_index.csv',rows);save(audit/'milestones.csv',sample)
    return dict(replays=len(rows),ticks=sum(r['ticks'] for r in rows))

def parity(data):
    parity=[]
    for old in csvrows(ROOT/'evidence-step11/dev/dev.csv'):
        method='C9A-net' if old['mode']=='sync' else 'C9A-latest'
        r=next(x for x in data if (x['case'],x['network'],x['method'])==(old['case'],old['network'],method))
        key=f"{old['case']}-{old['network']}-{old['mode']}.json.gz"
        with gzip.open(ROOT/'evidence-step11/dev'/key,'rt') as f:a=json.load(f)
        with gzip.open(base/'replays'/f"{r['id']:04}.json.gz",'rt') as f:b=json.load(f)['trace']
        fail([f['state'] for f in a['frames']]==[f['state'] for f in b['frames']],key)
        for orig,k in [('applied','applied'),('nonempty','active'),('qualified','qualified_exits'),
                       ('solved','solved'),('solver_calls','solver_calls'),('steps','logical_steps')]:
            fail(int(old[orig])==r[k],(key,k))
        parity.append(dict(id=r['id'],case=r['case'],network=r['network'],method=method,match=True,frames=len(a['frames'])))
    save(audit/'parity11.csv',parity)
    return dict(matches=len(parity),matched_ticks=sum(x['frames'] for x in parity))

def main():
    audit.mkdir(exist_ok=True)
    summary=dict(step11_files=check_orig())
    d=read(base/'design.json')
    summary.update(old_counts());summary.update(verify_splits(d))
    complete='--partial' not in sys.argv
    data=analyze(base,complete)
    summary.update(replays(d));summary.update(parity(data))
    if complete:
        for r in csvrows(base/'report/paired.csv'):
            fail(int(r['both'])+int(r['right_only'])+int(r['left_only'])+int(r['neither'])==int(r['n']),'Pairs')
            fail(bool(r['mean_delta_ticks'])==(int(r['both'])>0),'Undefined delta')
            fail(int(r['n'])==(2 if 'H4' in r['right']+r['left'] else 16),'Sample size')
        fail(all(not r['violations'] for r in data),'Physical safety event')
    (audit/'verification.json').write_text(json.dumps(summary,indent=2))
    print(summary)

if __name__=='__main__':main()
