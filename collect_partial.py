"""Additional 9A admission decisions on existing development families only."""
import os,sys,json,gzip
from pathlib import Path
from collections import Counter
from build_dataset import prepare
from dataset6.teacher import run_episode
from dataset6.validate import validate_row
from dataset6.scenarios import make_plan,digest,map_keys
from shared_sim.configuration import LOCK

def main(dest):
    dest.mkdir(exist_ok=False)
    source,_=prepare(dest)
    tmp=dest.resolve()/'tmp'
    tmp.mkdir()
    os.environ.update(TEMP=str(tmp),TMP=str(tmp),MILESTONE_TEST_TEMP=str(tmp),OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
    sys.path.insert(0,str(source))
    from benchmarks.moc4 import setup_temp
    setup_temp()
    report=[]
    for c in make_plan():
        if c['split']=='test' or c['robots']!=6: continue
        g=c['geometry']
        g['station_events']=[dict(tick=t,station_id=i,available=t>1) for t in (1,7) for i in range(1)]
        c.update(case_id=c['case_id']+'-partial',input_hash=digest(g))
        rows,status=run_episode(source,c,LOCK)
        for r in rows: validate_row(r)
        with gzip.open(dest/(c['case_id']+'.gz'),'wt') as f:
            for r in rows: print(json.dumps(r),file=f)
        counts=Counter(r['charge_label']['admission_reason'] for r in rows)
        print(c['case_id'],status['outcome'],counts,flush=True)
        report.append(dict(case=c,status=status))
        (dest/'report.json').write_text(json.dumps(report,indent=2))

if __name__=='__main__': main(Path(sys.argv[1]).resolve())



