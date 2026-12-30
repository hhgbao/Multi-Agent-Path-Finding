"""Development-only catalog. No Step 10 fixture loader or teacher data."""
import hashlib, json, itertools
from pathlib import Path
from benchmark9_cases import cases9, feasibility
from dataset6.scenarios import digest,map_keys
from integration.prepare import LOCK,ROOT

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def check_frozen():
    lock=json.loads((ROOT/'step9.lock.json').read_bytes())
    for k,v in lock['sha256'].items():
        if sha(ROOT/k)!=v:raise ValueError(k+' changed')
    assert lock['d_learn']=='D-DAgger'
    return lock

def fixtures():
    anchors={c['case_id']:c['input_hash'] for c in check_frozen()['cases']}
    result={}
    for c in cases9():
        if c['extra']: continue
        assert c['split']=='development' and anchors[c['case_id']]==digest(c['geometry'])
        if c['robots']==50:
            g=dict(c['geometry'])
            for k in ('starts','batteries','release_ticks'): g[k]=g[k][:32]
            mk,lk=map_keys(g)
            c=dict(c,case_id=c['case_id'].replace('n50','n32').replace('p9','p12'),
                   geometry=g,robots=32,input_hash=digest(g),map_key=mk,layout_key=lk)
            c['minimum_isolated_slack']=feasibility(c)
        assert c['minimum_isolated_slack']>0
        result[c['case_id']]=c
    assert len(result)==16
    return result

METHODS=['C9A-net','C9A-latest','C9A-buffered','C9A-buffered-charge','D-rule','D-learn']
NETS=['N0','N2','N4','N5']
PILOT='p9-0-n16-m4-nominal'
def catalog():
    cases=fixtures()
    jobs=[]
    for name in sorted(cases,key=lambda k:(k!=PILOT,k)):
        for profile in NETS:
            for method in METHODS:
                jobs.append(dict(id=len(jobs),case=name,profile=profile,method=method,
                    horizon=8 if 'buffered' in method else 1 if method.startswith('C') else 0,
                    phase='pilot' if name==PILOT else 'extension'))
    for key in (PILOT,'p9-1-n16-m4-nominal'):
        for profile in NETS:
            jobs.append(dict(id=len(jobs),case=key,profile=profile,method='C9A-buffered-H4',horizon=4,phase='horizon'))
    return dict(fixtures=cases,jobs=jobs,
                step9_lock=sha(ROOT/'step9.lock.json'),source={k:sha(ROOT/k) for k in
                ['s12/design.py','s12/runner.py','s12/protocol.py','step11/dev11.py','s12/protocol.md']},
                ttl=8,teacher=False,weights=sha(ROOT/'checkpoints/dagger/weights.npz'),
                limits=LOCK['budget'])
