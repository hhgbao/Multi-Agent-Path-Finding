"""Reconcile the original archive, job IDs and pairs. Audit the N4 feasibility bound."""
from pathlib import Path
from math import ceil
import csv,hashlib,json,statistics,zipfile,argparse
ROOT=Path(__file__).resolve().parents[1]
ORIGINAL='cf4813dcb44f1c2c9f23ab7ba95a93143087f27783e395ade29f952fd8639049'
base=ROOT/'evidence-step10'
report=base/'report'
out=ROOT/'evidence-step11/audit'
def sha(b): return hashlib.sha256(b).hexdigest()
def read(name):
    with (report/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def save(name,rows):
    with (out/name).open("w",newline="",encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--zip',type=Path)
    args=ap.parse_args()
    out.mkdir(exist_ok=True,parents=True)
    design=json.loads((base/'design.json').read_bytes())
    assert sha((base/'design.json').read_bytes())==(base/'design.sha256').read_text().strip()
    lock=json.loads((ROOT/'step9.lock.json').read_bytes())
    assert sha((ROOT/'step9.lock.json').read_bytes())==design['step9_lock_sha']
    assert sha((ROOT/'step10_protocol.md').read_bytes())==design['protocol_sha']
    for name,h in lock['sha256'].items(): assert sha((ROOT/name).read_bytes())==h,name
    if args.zip:
        assert sha(args.zip.read_bytes())==ORIGINAL
        with zipfile.ZipFile(args.zip) as z:
            # results.tex is intentionally edited in place. The original stays in the ZIP.
            files=[f for f in z.namelist() if not f.endswith('/') and f!='evidence-step10/report/results.tex']
            for f in files:
                disk=ROOT/f
                if f=='SHA256SUMS.txt' and (out/'step10-sums.txt').is_file():
                    disk=out/'step10-sums.txt'
                assert disk.read_bytes()==z.read(f),f
            (out/'origin.json').write_text(json.dumps(dict(source=args.zip.name,sha256=ORIGINAL,
                entries_verified=len(files),original_results_tex_sha256=sha(z.read('evidence-step10/report/results.tex'))),indent=2))
    fixtures={c['case_id']:c for c in design['fixtures']}
    data=read('runs.csv'); runs={int(r['job_id']):r for r in data}
    assert len(runs)==len(data)==len(design['jobs'])==462
    hashes={m:sha((ROOT/'checkpoints'/model/'weights.npz').read_bytes()) for m,model in [('D-BC','bc'),('D-learn','dagger')]}
    index=[]
    for j in design['jobs']:
        r=runs[j['id']];f=fixtures[j['fixture']]
        assert (r['case'],r['input_hash'],r['method'],r['network'],r['branch'])==(j['fixture'],f['input_hash'],j['method'],j['profile'],j['branch'])
        assert (r['success']=='True')==(r['outcome']=='success' and int(r['violations'])==0 and int(r['dead'])==0 and int(r['ticks'])<=240 and r['qualified_exits']==r['robots'])
        assert int(r['violations'])==0
        index.append({k:r[k] for k in ['job_id','branch','case','input_hash','seed','network_seed','network','method','success','outcome','qualified_exits','robots','ticks']} | dict(weights_sha256=hashes.get(r['method'],''),lock_sha256=design['step9_lock_sha']))
    save('jobs.csv',index)
    pairs=[]
    for p in read('paired.csv'):
        if p['scope']!='network':continue
        b='A' if p['comparison'].startswith('small') else 'B'
        def keyed(m):
            return {(r['case'],r['input_hash'],r['network_seed']):r for r in data if r['branch']==b and r['network']==p['network'] and r['method']==m}
        left=keyed(p['left']);right=keyed(p['right']);assert left.keys()==right.keys() and len(left)==int(p['n'])
        group=[]
        for key,l in left.items():
            r=right[key];ok=(l['success']=='True',r['success']=='True')
            category={(True,True):'both',(True,False):'left_only',(False,True):'right_only',(False,False):'neither'}[ok]
            group.append(dict(contrast=p['comparison'],profile=p['network'],case=key[0],family=l['family'],robots=l['robots'],ports=l['stations'],energy=l['energy'],input_hash=key[1],network_seed=key[2],left=p['left'],right=p['right'],left_job=l['job_id'],right_job=r['job_id'],outcome=category,left_makespan=l['makespan'],right_makespan=r['makespan'],delta_ticks=int(r['makespan'])-int(l['makespan']) if all(ok) else ''))
        for k in ('both','left_only','right_only','neither'):assert sum(r['outcome']==k for r in group)==int(p[k])
        delta=[r['delta_ticks'] for r in group if r['outcome']=='both']
        assert abs(statistics.mean(delta)-float(p['makespan_delta']))<1e-8 if delta else not p['makespan_delta']
        pairs.extend(group)
    save('pairs.csv',pairs)
    save('N5_joint.csv',[r for r in pairs if r['contrast']=='architecture' and r['profile']=='N5' and r['outcome']=='both'])
    cfg=json.loads((ROOT/'centralized.lock.json').read_bytes()); horizon=cfg['budget']['max_ticks']
    rate=cfg['options']['charging_policy']['charge_rate'];target=cfg['options']['charge_target']
    assert (horizon,rate,target)==(240,5,90)
    bounds=[];robots=[]
    for r in data:
        if (r['network'],r['method'])!=('N4','C9A-net'):continue
        g=fixtures[r['case']]['geometry'];x,y=g['exit'];lo=[]
        for i,((u,v),b) in enumerate(zip(g['starts'],g['batteries'],strict=True)):
            d=abs(x-u)+abs(y-v);charge=max(0,ceil((target-b)/rate))
            lo.append(d+charge)
            robots.append(dict(case=r['case'],job=r['job_id'],robot=f'vehicle_{i}',initial_soc=b,start_x=u,start_y=v,exit_x=x,exit_y=y,distance=d,min_charges=charge,min_batches=d+charge))
        cap=horizon//7
        bounds.append(dict(case=r['case'],job=r['job_id'],witness=f'vehicle_{lo.index(max(lo))}',min_batches=max(lo),available=cap,deficit=max(lo)-cap,solver_calls=r['solver_calls'],timeouts=r['solver_timeouts'],exit_qualified=r['qualified_exits'],end=r['outcome']))
    assert len(bounds)==36 and len(robots)==1176 and all(b['deficit']>0 for b in bounds)
    save('N4_bounds.csv',bounds);save('N4_robots.csv',robots)
    facts=dict(jobs=len(runs),pair_rows=len(pairs),N4_solver_calls=sum(int(b['solver_calls']) for b in bounds),
        N4_nonzero_exit_episodes=sum(int(b['exit_qualified'])>0 for b in bounds),
        N4_bounds=[min(b['min_batches'] for b in bounds),max(b['min_batches'] for b in bounds)],
        unqualified_successes=[k for k,r in runs.items() if r['outcome']=='success' and r['success']=='False'],
        checkpoints=hashes)
    print(facts)
    (out/'checks.json').write_text(json.dumps(facts,indent=2))
if __name__=='__main__':main()
