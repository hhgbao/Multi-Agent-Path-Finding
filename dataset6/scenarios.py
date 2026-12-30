"""Freeze novel map families before producing expert labels."""
from collections import deque
import hashlib
import json
import random


# Independent, hand-authored wall templates. Each tuple is (x, y, width, height).
TEMPLATES = (
    ((4,3,1,8),(12,2,2,5)), ((6,5,8,1),(15,9,5,2)), ((8,2,2,5),(13,7,1,6)),
    ((3,4,9,1),(9,5,1,4)), ((6,2,1,11),(15,3,1,8)), ((3,3,4,2),(16,8,4,3)),
    ((7,2,1,10),(8,8,5,1),(17,4,2,3)), ((4,4,3,6),(15,4,3,6)),
    ((5,6,6,1),(10,2,1,4),(16,8,4,1)), ((7,8,8,1),(12,3,5,1)),
    ((10,2,1,4),(10,8,1,5),(16,4,4,1)), ((3,5,1,8),(4,5,7,1),(14,8,6,1)),
    ((5,3,1,6),(9,7,1,6),(13,3,1,6)), ((8,3,6,2),(8,9,6,2)),
    ((4,2,2,4),(11,6,2,4),(18,10,2,3)), ((5,5,12,1),(5,9,9,1)),
    ((6,6,4,4),(14,2,1,8)), ((4,3,2,8),(12,5,7,1),(18,6,1,5)),
    ((9,3,1,8),(10,10,5,1),(16,2,1,6)), ((5,3,10,1),(8,7,1,6),(12,10,6,1)),
)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()


def map_keys(geometry):
    walls = tuple("".join("#" if c=="#" else "." for c in row) for row in geometry["board"].strip().splitlines())
    station_cells = {tuple(p) for p in geometry["stations"]}
    exit_cell = tuple(geometry["exit"])
    annotated = tuple("".join("S" if (x,y) in station_cells else "E" if (x,y)==exit_cell else c
                              for x,c in enumerate(row)) for y,row in enumerate(walls))

    def canonical(rows):
        variants = []
        for _ in range(4):
            variants.extend(("\n".join(rows),"\n".join(row[::-1] for row in rows)))
            rows = tuple("".join(row[x] for row in reversed(rows)) for x in range(len(rows[0])))
        return digest(min(variants))

    return canonical(walls),canonical(annotated)


def make_plan():
    groups = list(range(len(TEMPLATES)))
    random.Random(61218).shuffle(groups)
    splits = {family: ("train" if i<14 else "validation" if i<17 else "test") for i,family in enumerate(groups)}
    plan = []
    for group, walls in enumerate(TEMPLATES):
        width, height = 23+group%3, 15+group%2
        grid = [["."]*width for _ in range(height)]
        for x,y,w,h in walls:
            for i in range(x,x+w):
                for j in range(y,y+h):
                    grid[j][i]="#"
        free = [(x,y) for y in range(height) for x in range(width) if grid[y][x]=="."]
        exit_cell = (width-1,height//2)

        def distances(origin):
            todo = deque([origin])
            dist = {origin:0}
            while todo:
                x,y = todo.popleft()
                for p in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                    if p not in dist and 0<=p[0]<width and 0<=p[1]<height and grid[p[1]][p[0]]==".":
                        dist[p]=dist[x,y]+1
                        todo.append(p)
            return dist

        ports_available = [p for p in free if p != exit_cell and 1 < p[0] < width-2 and 1 < p[1] < height-2]
        for i,(n,m,energy) in enumerate(((6,2,"nominal"),(10,3,"tight"),(14,4,"mixed"))):
            seed = 61500+10*group+i
            rng = random.Random(seed)
            shuffled = ports_available[:]
            rng.shuffle(shuffled)
            stations = []
            for p in shuffled:
                if all(abs(p[0]-q[0])+abs(p[1]-q[1])>=5 for q in stations):
                    stations.append(p)
                if len(stations)==m:
                    break
            port_dist=[distances(p) for p in stations]
            starts = rng.sample([p for p in free if p not in stations and p!=exit_cell
                                 and all(p in ds for ds in port_dist)],n)
            pin=[]
            for pos in starts:
                minimum = .5*min(ds[pos] for ds in port_dist)
                tight = energy=="tight" or (energy=="mixed" and len(pin)%2==0)
                pin.append(round(min(29.,minimum+2+rng.uniform(3,9)) if tight else rng.uniform(18,29),2))
            geo=dict(board="\n".join("".join(row) for row in grid),exit=exit_cell,stations=stations,starts=starts,
                     batteries=pin,release_ticks=[0 if i!=2 else rng.randint(0,5) for _ in starts])
            mk,lk=map_keys(geo)
            plan.append(dict(case_id=f"s6-f{group:02d}-n{n}", family=f"template-{group:02d}",split=splits[group],
                             seed=seed,robots=n,stations=m,energy=energy,geometry=geo,input_hash=digest(geo),
                             map_key=mk,layout_key=lk))
    audit_splits(plan)
    return plan


def audit_splits(plan, prior_maps=frozenset()):
    for field in ("family","map_key","layout_key","input_hash","seed"):
        seen={}
        for case in plan:
            value=case[field]
            if seen.setdefault(value,case["split"])!=case["split"]:
                raise ValueError(f"Split overlap for {field}: {value}")
            if case["map_key"] in prior_maps:
                raise ValueError(f"Old development geometry reused: {case['case_id']}")
