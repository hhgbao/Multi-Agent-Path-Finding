"""Recompute descriptive Step 12 outputs with the Python standard library."""
from pathlib import Path
import argparse,collections,csv,gzip,hashlib,json,math,statistics as st
ROOT=Path(__file__).resolve().parents[1]
N,A,B,G,D,L,H='C9A-net C9A-latest C9A-buffered C9A-buffered-charge D-rule D-learn C9A-buffered-H4'.split()
NETS=['N0','N2','N4','N5']
METHODS=[N,A,B,G,D,L]
CONTRASTS=[(N,A),(A,B),(B,G),(N,B),(N,G),(N,D),(A,D),(B,D),(G,D),(D,L),(G,L),(A,H),(H,B)]
def read(path):return json.loads(path.read_bytes())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def fail(ok,message):
    if not ok:raise ValueError(message)
def save(path,entries):
    if not entries:return
    fields=list(dict.fromkeys(k for v in entries for k in v))
    with path.open('w',encoding='utf-8',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=fields);wr.writeheader();wr.writerows(entries)
def csvrows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def quant(a):
    if not a:return None
    a=sorted(a);j=.95*(len(a)-1);k=int(j)
    return a[k]+(j-k)*(a[min(k+1,len(a)-1)]-a[k])
def group(items,keys):
    groups=collections.defaultdict(list)
    for r in items:groups[tuple(r[k] for k in keys)].append(r)
    return groups
def summary(rows):
    def total(k):return sum(r[k] for r in rows if r.get(k)!=None) if any(r.get(k)!=None for r in rows) else None
    def median(k):
        a=[r[k] for r in rows if r.get(k)!=None]
        return st.median(a) if a else None
    waits=[w for r in rows for w in r['waits']]
    n=len(rows)
    sums={k:total(k) for k in ('violations collisions edge_swap vertex capacity success qualified_exits robots dead unserved demand_count qualified_exit_120 episode_timeout solver_calls solver_timeouts solved plan_calls logical_steps applied active rejected stale duplicate auto_services packets bytes').split()}
    return dict(n=n,**sums,qtsr=total('success')/n,qualified_rate=total('qualified_exits')/total('robots'),
        dead_rate=total('dead')/total('robots'),depletion_runs=sum(r['outcome']=='battery_failure' for r in rows),
        veto_runs=sum(r['outcome'].startswith('veto_') for r in rows),
        unserved_rate=total('unserved')/total('demand_count') if total('demand_count') else None,
        wait_n=len(waits),wait_max=max(waits,default=None),wait_p95=quant(waits),
        job_ids='|'.join(str(r['id']) for r in rows),
        **{'median_'+k:median(k) for k in 'wall_s cpu_s p95_age bytes_per_robot recovery_active max_executed_horizon'.split()})
def tab(rows,keys):
    return [dict(zip(keys,idx))|summary(rs) for idx,rs in sorted(group(rows,keys).items())]

def pairs(rows):
    details=[]
    for (case,net),rs in group(rows,['case','network']).items():
        by={r['method']:r for r in rs}
        fail(len(by)==len(rs),'Duplicate method')
        for left,right in CONTRASTS:
            if not {left,right}<=set(by):continue
            x,y=by[left],by[right]
            for k in ['family','robots','stations','energy','input_hash','network_seed','seed']:
                fail(x[k]==y[k],f'Pair mismatch {k}')
            status={(True,True):'both',(False,True):'right_only',(True,False):'left_only',(False,False):'neither'}[x['success'],y['success']]
            details.append(dict(case=case,network=net,left=left,right=right,robots=x['robots'],ports=x['stations'],
                 energy=x['energy'],family=x['family'],hash=x['input_hash'],network_seed=x['network_seed'],
                 left_job=x['id'],right_job=y['id'],status=status,left_exit=x['qualified_exits'],right_exit=y['qualified_exits'],
                 left_ticks=x['makespan'],right_ticks=y['makespan'],
                 delta_ticks=y['makespan']-x['makespan'] if status=='both' else None))
    out=[]
    for (l,r,n),items in group(details,['left','right','network']).items():
        counts=collections.Counter(i['status'] for i in items)
        x=[i['delta_ticks'] for i in items if i['status']=='both']
        out.append(dict(network=n,left=l,right=r,n=len(items),
            **{k:counts[k] for k in ('both','left_only','right_only','neither')},
            delta_qtsr_pp=100*(counts['right_only']-counts['left_only'])/len(items),
            delta_exit=sum(i['right_exit']-i['left_exit'] for i in items),
            mean_delta_ticks=st.mean(x) if x else None,median_delta_ticks=st.median(x) if x else None,
            joint_pairs='|'.join(str(i['left_job'])+'-'+str(i['right_job']) for i in items if i['status']=='both')))
    return details,out

def analyze(base,complete=False):
    out=base/'report';out.mkdir(exist_ok=True)
    design=read(base/'design.json')
    fail(sha(base/'design.json')==(base/'design.sha256').read_text().strip(),'Design hash')
    for k,d in design['source'].items():fail(sha(ROOT/k)==d,k)
    fail(sha(ROOT/'step9.lock.json')==design['step9_lock'],'Step 9 lock')
    fail(sha(ROOT/'checkpoints/dagger/weights.npz')==design['weights'],'Student changed')
    data=[]
    for path in sorted((base/'rows').glob('*.json')):
        r=read(path);j=design['jobs'][r['id']];c=design['fixtures'][j['case']]
        fail(path.stem==f"{r['id']:04}" and (j['method'],j['profile'],j['case'],j['horizon'])==
            (r['method'],r['network'],r['case'],r['horizon']),'Job metadata')
        fail(c['split']=='development' and all(r[k]==c[k] for k in ('input_hash','network_seed','family','energy','robots','stations')),'Case mismatch')
        fail(r['success']==(not r['dead'] and not r['violations'] and r['qualified_exits']==r['robots']
                           and r['outcome']=='success' and r['ticks']<=240),'Qualification')
        fail(r['wait_n']+r['unserved']==r['demand_count'] and r['wait_n']==len(r['waits']),'Waiting')
        fail(r['qualified_exit_120']<=r['qualified_exits']<=r['robots'],'Throughput')
        fail(r['active']<=r['applied']<=r['ticks'],'Activity')
        if r['method'].startswith('C'):
            fail(r['solved']<=r['solver_calls'] and r['max_executed_horizon']<=r['horizon'],'Planner metrics')
        data.append(r)
    ids={r['id'] for r in data};primary=[r for r in data if r['id']<384]
    coverage=dict(primary=len(primary),pilot=sum(i<24 for i in ids),extra=len(data)-len(primary),
        missing=sorted(set(range(392))-ids),violations=sum(r['violations'] for r in data),
        errors=[p.name for p in (base/'errors').glob('*.txt')],design_sha256=sha(base/'design.json'))
    if complete:fail(not coverage['missing'] and len(data)==392,'Incomplete study')
    (out/'coverage.json').write_text(json.dumps(coverage,indent=2))
    print('evaluated',len(data),'primary',len(primary),'safety',coverage['violations'])
    save(out/'runs.csv',data)
    save(out/'pilot.csv',[r for r in data if r['id']<24])
    for fn,keys in [('ablation',['network','method']),('load',['network','robots','stations','method']),
            ('energy',['network','energy','method']),('cells',['network','robots','stations','energy','method']),
            ('family',['family','network','method']),('terminations',['network','method','outcome'])]:
        save(out/(fn+'.csv'),tab(primary,keys))
    details,contrasts=pairs(data)
    save(out/'pairs.csv',details);save(out/'paired.csv',contrasts)
    tiny=[r for r in data if r['robots']==16 and r['stations']==4 and r['energy']=='nominal' and r['method'] in (A,H,B)]
    if tiny:save(out/'horizons.csv',tab(tiny,['network','method','horizon']))
    return data

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,default=ROOT/'study12');ap.add_argument('--complete',action='store_true')
    args=ap.parse_args();analyze(args.out,args.complete)
