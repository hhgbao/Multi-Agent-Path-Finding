"""Compare a re-executed pilot with the released results and physical traces."""
import argparse,gzip,json
from pathlib import Path
from s12.analyze import ROOT,fail,read

TIMING={'wall_s','cpu_s'}
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--rerun',type=Path,required=True)
    ap.add_argument('--record',type=Path)
    args=ap.parse_args()
    official=ROOT/'study12'
    fail(read(official/'design.json')==read(args.rerun/'design.json'),'Design changed')
    matches=[]
    for i in range(24):
        stem=f'{i:04}'
        rowfile=Path('rows')/(stem+'.json')
        actual=read(args.rerun/rowfile)
        ref=read(official/rowfile)
        fields={k for k in ref if k not in TIMING}
        fail({k:ref[k] for k in fields}=={k:actual[k] for k in fields},f'Metrics differ at {stem}')
        records=[]
        for root in (official,args.rerun):
            with gzip.open(root/'replays'/(stem+'.json.gz'),'rt',encoding='utf8') as f:
                records.append(json.load(f))
        left,right=records
        fail(left['job']==right['job'] and left['case']==right['case'],'Fixture changed')
        fail(left['trace']['frames']==right['trace']['frames'],f'Replay differs at {stem}')
        fail(left['trace']['events']==right['trace']['events'],f'Packets differ at {stem}')
        matches.append(dict(id=i,method=ref['method'],network=ref['network'],ticks=ref['ticks'],
                            outcome=ref['outcome'],qualified=ref['qualified_exits']))
    report=dict(jobs=len(matches),frames=sum(m['ticks'] for m in matches),packet_events_and_state_equal=True,
                volatile_excluded=sorted(TIMING),path_contains_spaces=' ' in str(args.rerun.resolve()),matches=matches)
    if args.record:args.record.write_text(json.dumps(report,indent=2),encoding='utf8')
    print('Rerun verified',len(matches),'jobs',report['frames'],'ticks',flush=True)
if __name__=='__main__':main()
