"""Register held-out fixtures and jobs before any policy evaluation."""
import hashlib
import itertools
import json
from pathlib import Path
import random
import zipfile

from benchmark9_cases import feasibility,cases9
from dataset6.scenarios import digest,map_keys
from local_sim.scenarios import SCENARIOS
from local_sim.navigation import travel_distances
from local_sim.charging_rule import ChargingRule
from local_sim.sensing import Sensors,LocalConfig
from shared_sim.world import World
from shared_sim.configuration import LOCK,ROOT

PROFILES=('N0','N2','N4','N5')
DESIGNS=(
    ('cross-passages', 102601, 25, 17, ((6,1,1,11),(12,6,1,10),(18,1,1,12),(7,9,3,1),(20,5,3,1))),
    ('rooms-with-doors', 102602, 26, 18, ((8,2,1,6),(8,10,1,7),(17,1,1,8),(17,11,1,6),(9,8,7,1),(1,12,5,1))),
    ('offset-aisles', 102603, 27, 17, ((4,4,9,1),(6,9,13,1),(13,13,8,1),(20,2,1,6),(23,7,1,7))),
)
def new_cases():
    for name,seed,width,height,walls in DESIGNS:
        grid=[['.']*width for _ in range(height)]
        for x,y,w,h in walls:
            for i,j in itertools.product(range(x,x+w),range(y,y+h)):
                grid[j][i]='#'
        board='\n'.join(map(''.join,grid))
        exit_cell=(width-1,height//2)
        rng=random.Random(seed)
        free=[(x,y) for y in range(height) for x in range(width) if grid[y][x]=='.' and (x,y)!=exit_cell]
        interior=[p for p in free if 2<=p[0]<width-2 and 2<=p[1]<height-2]
        rng.shuffle(interior)
        ports=[]
        for p in interior:
            if all(abs(p[0]-q[0])+abs(p[1]-q[1])>=4 for q in ports):
                ports.append(p)
                if len(ports)==8: break
        if len(ports)!=8: raise ValueError(name)
        starts=rng.sample([p for p in free if p not in ports],50)
        release=[rng.randint(1,6) for _ in starts]
        nominal=[round(rng.uniform(24,29),2) for _ in starts]
        proto=dict(board=board,exit=exit_cell,stations=ports[:4],starts=starts,batteries=nominal,release_ticks=release)
        world=World({'geometry':proto},LOCK)
        sensors=Sensors(world,LOCK,LocalConfig())
        rule=ChargingRule()
        tight=[]
        for i,p in enumerate(starts):
            view=sensors.observe(world,f'vehicle_{i}',())
            d=min(d for goal in ports[:4] if
                  (d:=travel_distances(view.static_map,goal,rule.forbidden(view,goal)).get(p)) is not None)
            tight.append(round(d*.5+2+.1*(release[i]-1)+rng.uniform(3,7),2))
        for n,m,energy in itertools.product((16,32,50),(4,8),('nominal','tight')):
            g=dict(proto,stations=ports[:m],starts=starts[:n],release_ticks=release[:n],
                   batteries=(nominal if energy=='nominal' else tight)[:n])
            wall,layout=map_keys(g)
            case=dict(case_id=f'b10-{seed}-{n}-{m}-{energy}',family=name,split='test10',
                      seed=seed,network_seed=seed+19000,robots=n,stations=m,energy=energy,geometry=g,
                      input_hash=digest(g),map_key=wall,layout_key=layout)
            case['minimum_isolated_slack']=feasibility(case)
            yield case

def overlap(cases,base):
    seen=[]
    source_counts={}
    def add(name,records):
        source_counts[name]=0
        for c in records:
            if 'geometry' in c and all(k in c['geometry'] for k in ('board','stations','exit')):
                seen.append((c.get('family'),c.get('seed'),c.get('network_seed'),*map_keys(c['geometry'])))
                source_counts[name]+=1
    add('step6_manifest_all_splits',base)
    add('step9_pilot',list(cases9()))
    add('step7_validation',json.loads((ROOT/'checkpoints/bc/validation_cases.json').read_text()))
    add('local_dev',SCENARIOS.values())
    add('step1_replays',[json.loads(p.read_text())['case'] for p in (ROOT/'evidence/replays').glob('*/fixture.json')])
    with zipfile.ZipFile(ROOT/LOCK['archive']) as z:
        for name in z.namelist():
            if name.endswith('.json') and ('fixtures/' in name or name.endswith('fixtures.json') or 'step1-' in name):
                records=json.loads(z.read(name))
                if isinstance(records,list):
                    add(name,[c for c in records if isinstance(c,dict)])
    for c in cases:
        for family,seed,network,wall,layout in seen:
            if (c['family']==family or c['seed'] in (seed,network) or c['network_seed'] in (seed,network)
                    or c['map_key']==wall or c['layout_key']==layout):
                raise ValueError(f"Development overlap: {c['case_id']}")
    if len({c['map_key'] for c in cases})!=len(DESIGNS):
        raise ValueError('Repeated holdout family')
    return source_counts

def plan(path):
    base=json.loads((ROOT/'data-step6/split_manifest.json').read_text())['cases']
    small=[c for c in base if c['split']=='test']
    large=list(new_cases())
    scores=overlap(large,base)
    jobs=[]
    for branch,fixtures,profiles,methods in (
            ('A',small,('N0',),('D-rule','D-BC','D-learn')),
            ('B',large,PROFILES,('C9A-net','D-rule','D-learn'))):
        for fixture,profile,method in itertools.product(fixtures,profiles,methods):
            jobs.append(dict(id=len(jobs),branch=branch,fixture=fixture['case_id'],profile=profile,method=method))
    for c in large:
        if (c['robots'],c['stations'],c['energy'])==(16,8,'nominal'):
            jobs.append(dict(id=len(jobs),branch='ideal',fixture=c['case_id'],profile='N0',method='C9A-ideal'))
    manifest=dict(protocol='step10_protocol.md',protocol_sha=hashlib.sha256((ROOT/'step10_protocol.md').read_bytes()).hexdigest(),
                  step9_lock_sha=hashlib.sha256((ROOT/'step9.lock.json').read_bytes()).hexdigest(),
                  design='3 independent families, one placement/link seed per family, descriptive paired results',
                  source_overlap_checks=scores,fixtures=small+large,jobs=jobs)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as f: json.dump(manifest,f,indent=2)
    path.with_suffix('.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest()+'\n',encoding='utf-8')
    print('Frozen',len(jobs),'jobs,',len(small),'small,',len(large),'large fixtures')

if __name__=='__main__':
    plan(ROOT/'evidence-step10/design.json')
