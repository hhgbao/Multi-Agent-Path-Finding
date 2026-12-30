"""Finalize the report and the portable bundle after the benchmark finishes."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from run10 import read_design
from report10 import read_rows
from pack10 import build,ROOT

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execution',type=Path,default=ROOT/'evidence-step10/execution')
    p.add_argument('--report',type=Path,default=ROOT/'evidence-step10/report')
    p.add_argument('--zip',type=Path,required=True)
    p.add_argument('--check',type=Path,required=True)
    p.add_argument('--partial',action='store_true',help='Snapshot only completed atomic run records')
    p.add_argument('--wait',action='store_true')
    args=p.parse_args()
    design=read_design()
    if args.wait:
        while True:
            rows,missing=read_rows(args.execution,design)
            if not missing: break
            print(f'{len(rows)}/{len(design["jobs"])} evaluable',flush=True)
            time.sleep(45)
    else:
        rows,missing=read_rows(args.execution,design)
    if missing and not args.partial:
        p.error(f'{len(missing)} jobs are missing. Use --partial only for an interim snapshot.')
    # Generate from a fixed snapshot so the CSVs and LaTeX cannot race the workers.
    records=args.report/'snapshot'/'sealed'/'rows'
    records.mkdir(parents=True,exist_ok=False)
    for row in rows:
        (records/f"{row['job_id']:04}.json").write_text(json.dumps(row),encoding='utf-8')
    for script in ('report10.py','paper10.py'):
        subprocess.run([sys.executable,str(ROOT/script),'--execution',str(args.report/'snapshot'),
                        '--out',str(args.report)],cwd=ROOT,check=True)
    coverage=args.report/'coverage.json'
    report=json.loads(coverage.read_text())
    report['infrastructure_logs']=len(list(args.execution.glob('*/errors/*.txt')))
    coverage.write_text(json.dumps(report,indent=2),encoding='utf-8')
    assert report['completed']+len(report['missing'])==report['registered']
    for n in ('qtsr.svg','paired_makespan.svg'): ET.parse(args.report/n)
    build(args.zip,args.check)

if __name__=='__main__': main()
