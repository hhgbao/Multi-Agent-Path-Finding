"""Run independent resumable shards with separate solver workspaces."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--central',type=int,default=4)
    p.add_argument('--local',type=int,default=6)
    args=p.parse_args()
    if min(args.central,args.local)<1: p.error('Shard counts must be positive')
    root=args.out.resolve()
    root.mkdir(parents=True,exist_ok=True)
    cfg=root/'shards.txt'
    expected=f'{args.central},{args.local}\n'
    if cfg.exists() and cfg.read_text()!=expected: raise ValueError('Resume with the same shard counts')
    cfg.write_text(expected)
    def shard(spec):
        group,i,n=spec
        dest=root/f'{group}-{i}'
        dest.mkdir(exist_ok=True)
        with (dest/'worker.log').open('a',encoding='utf-8') as log:
            subprocess.run([sys.executable,'run10.py','--out',str(dest),'--group',group,'--shard',str(i),
                            '--shards',str(n)],stdout=log,stderr=subprocess.STDOUT,check=True)
        print(f'Finished {group} {i+1}/{n}',flush=True)
    specs=[(g,i,n) for g,n in [('central',args.central),('local',args.local)] for i in range(n)]
    with ThreadPoolExecutor(max_workers=len(specs)) as pool:
        list(pool.map(shard,specs))

if __name__=='__main__': main()
