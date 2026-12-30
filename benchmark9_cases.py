"""Development-only factorial fixtures with paired starts, batteries and releases."""
import random
from dataset6.scenarios import make_plan, digest, map_keys
from local_sim.charging_rule import ChargingRule
from local_sim.sensing import Sensors, LocalConfig
from local_sim.navigation import travel_distances
from shared_sim.world import World
from shared_sim.configuration import LOCK

def release_schedule(case):
    return {f'vehicle_{i}': max(1, tick) for i,tick in enumerate(
        case['geometry'].get('release_ticks',[1]*len(case['geometry']['starts'])))}

def feasibility(case):
    world=World(case, LOCK)
    sensors=Sensors(world, LOCK, LocalConfig())
    release=release_schedule(case)
    if set(release)!=set(world.robots):
        raise ValueError('Invalid release schedule length')
    values=[]
    for vid,r in world.robots.items():
        view=sensors.observe(world,vid,())
        grid=view.static_map
        paths=[travel_distances(grid,p,ChargingRule().forbidden(view,p)).get(r.position) for p in grid.stations]
        slack=[r.battery-(release[vid]-1)*grid.wait_drain-d*grid.move_drain-grid.reserve
               for d in paths if d is not None]
        if not slack or max(slack)<=0:
            raise ValueError(f"{case['case_id']}: {vid} has no feasible isolated route")
        values.append(max(slack))
    return min(values)

def cases9():
    layouts=[c for c in make_plan() if c['split']=='train' and c['robots']==6][:2]
    for index,template in enumerate(layouts):
        board=template['geometry']['board']
        exit_cell=tuple(template['geometry']['exit'])
        free=[(x,y) for y,row in enumerate(board.splitlines()) for x,z in enumerate(row)
              if z=='.' and (x,y)!=exit_cell]
        seed=91600+index
        rng=random.Random(seed)
        interior=[p for p in free if 1<p[0]<len(board.splitlines()[0])-2 and 1<p[1]<len(board.splitlines())-2]
        rng.shuffle(interior)
        ports=[]
        for p in interior:
            if all(sum(abs(a-b) for a,b in zip(p,q))>=4 for q in ports):
                ports.append(p)
                if len(ports)==8: break
        starts=rng.sample([p for p in free if p not in ports],50)
        nominal=[round(rng.uniform(24,29),2) for p in starts]
        releases=[1+rng.randrange(6) for p in starts]
        prototype=dict(board=board,exit=exit_cell,stations=ports[:3],starts=starts,batteries=nominal,release_ticks=releases)
        w=World({'geometry':prototype},LOCK)
        s=Sensors(w,LOCK,LocalConfig())
        tight=[]
        for i,p in enumerate(starts):
            v=s.observe(w,f'vehicle_{i}',())
            length=min(d for goal in v.static_map.stations if
                (d:=travel_distances(v.static_map,goal,ChargingRule().forbidden(v,goal)).get(p)) is not None)
            tight.append(round(.5*length + 2 + .1*(releases[i]-1)+rng.uniform(3,7),2))
        shapes=[(n,m,False) for n in (16,50) for m in (4,8)]
        if index==0: shapes.extend([(12,3,True),(24,6,True)])
        for n,m,extra in shapes:
            for energy,pin in [('nominal',nominal),('tight',tight)]:
                if extra and energy!='nominal': continue
                g=dict(prototype,stations=ports[:m],starts=starts[:n],batteries=pin[:n],release_ticks=releases[:n])
                mk,lk=map_keys(g)
                case=dict(case_id=f'p9-{index}-n{n}-m{m}-{energy}',family=template['family'],
                          seed=seed,network_seed=seed+100,robots=n,stations=m,energy=energy,
                          split='development',extra=extra,geometry=g,input_hash=digest(g),map_key=mk,layout_key=lk)
                case['minimum_isolated_slack']=feasibility(case)
                yield case
