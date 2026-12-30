"""N0 on the unchanged 15 Step 7 validation scenarios. No expert or train data."""
from rollout7 import *
import sys,hashlib

def main(root):
    base=ROOT/'checkpoints/bc'
    cases=json.loads((base/'validation_cases.json').read_text())
    if len(cases)!=15 or any(c['split']!='validation' for c in cases): raise ValueError('validation only')
    results={}
    folders={'rule':None,'bc':base,'r1':root/'r1/model','r2':root/'r2/model',
             'control1':root/'r1/control','control2':root/'r2/control'}
    for name,path in folders.items():
        result=evaluate(cases,load(path) if path else None)
        if path: result['sha256']=hashlib.sha256((path/'best_model.pt').read_bytes()).hexdigest()
        results[name]=result
        print(name,result['total'],flush=True)
        (root/(name+'_validation.json')).write_text(json.dumps(result,indent=2))
    best=min(('r1','r2'),key=lambda k:rank(results[k]['total']))
    picked=min(('bc',best),key=lambda k:rank(results[k]['total']))
    common=[i for i in range(15) if all(r['cases'][i]['outcome']=='success' for r in results.values())]
    summary=dict(dagger_best=best,student_candidate=picked,common=common,
                 paired_makespan={k:sum(r['cases'][i]['ticks'] for i in common)/len(common) if common else None for k,r in results.items()},
                 metrics={k:r['total'] for k,r in results.items()})
    (root/'summary.json').write_text(json.dumps(summary,indent=2))

if __name__=='__main__': main(Path(sys.argv[1]))
