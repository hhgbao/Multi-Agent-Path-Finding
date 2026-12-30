"""Derive report tables from the pilot JSON rather than copying numbers manually."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from local_sim.network import percentile

def summarize(path):
    rows=json.loads((path/'runs.json').read_text())
    groups=defaultdict(list)
    main=defaultdict(list)
    for row in rows:
        key=(row['method'],row['network'])
        groups[key].append(row)
        if row['robots'] in (16,50) and row['stations'] in (4,8) and row['method']!='C9A-ideal':
            main[key].append(row)
    def metrics(group):
        wait=[w for r in group for w in r['waits']]
        return dict(n=len(group), success=sum(r['success'] for r in group),
                    exits=sum(r['qualified_exits'] for r in group),
                    robots=sum(r['robots'] for r in group),dead=sum(r['dead'] for r in group),
                    violations=sum(r['violations'] for r in group),unserved=sum(r['unserved'] for r in group),
                    episode_timeouts=sum(r['episode_timeout'] for r in group),
                    command_expired=sum(r['outcome']=='command_expired' for r in group),
                    solver_timeouts=sum(r['solver_timeouts'] or 0 for r in group) if group[0]['solver_timeouts'] is not None else None,
                    wait_max=max(wait,default=None),wait_p95=percentile(wait,.95),
                    wall_median_s=percentile([r['wall_s'] for r in group],.5))
    result={label:{f'{n}/{m}':metrics(g) for (n,m),g in sorted(groupset.items())}
            for label,groupset in [('main',main),('all',groups)]}
    (path/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result['main'],indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    summarize(parser.parse_args().folder)
