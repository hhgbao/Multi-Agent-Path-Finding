"""Offline C9A-ideal dispatch queries. Never run in the student process."""
import sys,json,gzip,hashlib
from pathlib import Path
from collections import Counter
from dataset6.scenarios import make_plan,digest
from shared_sim.configuration import LOCK,ROOT

class Reject(ValueError): pass
def require(ok,msg):
    if not ok: raise Reject(msg)

def restore(c,s):
    from sim.model import ChargingSimulationModel
    from core.grid import Grid
    from core.messages import VehicleStatus as S
    from agents.negotiating_orchestrator import StationQueue
    require(c['split']=='train','split')
    require(not s['bays'] and not s['parking'] and not s['tickets'],'unmapped_right')
    g=c['geometry']
    grid=Grid.from_string(g['board'])
    grid.set_exit(*g['exit'])
    for p in g['stations']: grid.add_charging_station(*p,capacity=1)
    require(len(s['ports'])==len(s['online'])==len(g['stations']) and all(s['online']),'availability')
    require(set(s['robots'])=={f'vehicle_{i}' for i in range(c['robots'])},'fleet')
    m=ChargingSimulationModel(grid,[],[],scenario_name=c['case_id'],eecbs_cutoff=2,**LOCK['options'])
    m.schedule.steps=m.schedule.time=s['tick']
    m.initial_delay_steps=0
    m.charging_sessions=list(s['sessions'])
    o=m.orchestrator
    busy={}
    for sid,port in enumerate(s['ports']):
        require(len(port)<=1,'capacity')
        for vid in port:
            require(vid in s['robots'] and vid not in busy,'port_owner')
            busy[vid]=sid
    require(set(busy)==set(s['stage']),'stage')
    # Completed robots are removed from physical occupancy, even when several share EXIT.
    for i in range(c['robots']):
        vid=f'vehicle_{i}'
        pos,b,phase,start,full=s['robots'][vid]
        require(b>0 and phase in ('completed','active','charging'),'phase')
        require((phase=='charging')==(vid in busy),'phantom_port')
        require((phase=='completed')==(vid in s['exits']),'exit')
        require(phase!='completed' or (full and pos==list(g['exit'])),'completed')
        require(phase!='active' or tuple(pos) not in map(tuple,g['stations']),'dock_transition')
        m.add_vehicle(tuple(pos),b)
        v=m.vehicles[vid]
        v.charging_complete=full
        v.charging_start_time=start
        v.charging_release_tick=0
        previous=[a for a in s['sessions'] if a['vehicle_id']==vid]
        require(all(a['start_tick']<=a['end_tick']<s['tick'] for a in previous),'session_time')
        require(full==any(not a['will_resume'] for a in previous),'session_completion')
        v.stabilized=bool(previous)
        if phase=='completed': v.status=S.COMPLETED
        elif full:
            v.status=S.EXITING
            v.target_position=grid.exit_position
        elif phase=='charging':
            sid=busy[vid]
            station=grid.charging_stations[sid]
            target=s['stage'][vid]
            require(target in (20,90) and start is not None and start<s['tick'] and b<target,'charge_boundary')
            require(v.position==station.position and station.occupy(vid),'dock_position')
            v.status=S.CHARGING
            v.stabilized=target==90
            v.charge_target=target
            v.target_station=v.assigned_station=sid
            v.target_position=v.position
            v.assigned_queue_position=0
            q=o.station_queues[sid]=StationQueue(sid,c['robots'])
            q.queue=[vid]
            o.current_assignments[vid]=(sid,0)
            o._release_station_dispatch(sid,[vid])
            require(m.charging_policy.target(m,v,station)==target,'wrong_charge')
        else:
            require(b<30,'not_requesting')
            o._enqueue_request(v)
    m.message_queue.clear()
    o._update_station_states()
    o.refresh_station_entries()
    require(not o.station_entry_grants and not m.station_traffic.owners and not m.station_traffic.stabilization_parking,'rights')
    require(o.current_assignments=={v:(sid,0) for v,sid in busy.items()},'head')
    for sid,station in enumerate(grid.charging_stations):
        require(sorted(station.occupied_slots)==s['ports'][sid],'port')
    for vid,v in m.vehicles.items():
        phase='active' if v.status in (S.EXITING,S.IDLE) else v.status.value
        require([list(v.position),v.battery_level,phase,v.charging_start_time,v.charging_complete]==s['robots'][vid],'roundtrip')
    return m

def query(c,s):
    m=restore(c,s)
    o=m.orchestrator
    # A fresh simultaneous request batch; no historical teacher inbox is invented.
    o.batch_due_tick=m.schedule.steps
    o._dispatch_waiting_requests()
    for sid,port in enumerate(s['ports']):
        if port: require(o.station_queues[sid].queue[0]==port[0],'head_changed')
    require(m.assignment_stats['hungarian_calls']==1,'no_dispatch')
    assignments={r['vehicle_id']:r['station_id'] for r in m.assignment_history}
    for vid,sid in assignments.items():
        require(o.current_assignments[vid][0]==sid and o.dispatched[vid][0]==sid,'dispatch')
    return assignments,m.assignment_stats['last_unassigned']

def main(dest):
    from build_dataset import prepare
    archive=ROOT/LOCK['archive']
    require(hashlib.sha256(archive.read_bytes()).hexdigest()==LOCK['sha256'],'archive')
    import uuid
    tmp=dest/('expert_'+uuid.uuid4().hex[:8])
    tmp.mkdir()
    source,_=prepare(tmp)
    sys.path.insert(0,str(source))
    run(dest)

def run(dest):
    lookup={c['case_id']:c for c in make_plan() if c['split']=='train'}
    counts=Counter()
    events=Counter()
    tags=Counter()
    unique=set()
    audit=[]
    with gzip.open(dest/'snapshots.gz','rt') as stream,gzip.open(dest/'labels.gz','wt') as out:
        for line in stream:
            ep=json.loads(line)
            c=lookup[ep['case']]
            events.update(ep['events'])
            cache={}
            for row in ep['samples']:
                vid=row['robot']
                s=row['state']
                key=digest(s)
                rec=dict(case=c['case_id'],tick=row['tick'],robot=vid,snapshot=key,network=ep['network'],streams=row['streams'])
                audit.append(rec)
                try:
                    require('exit_blocked' not in row['streams'],'exit_only')
                    require(s['tick']==row['tick'] and row['features']['battery']==s['robots'][vid][1],'alignment')
                    if key not in cache: cache[key]=query(c,s)
                    assigned,rejected=cache[key]
                    require(vid in assigned or vid in rejected,'outside_batch')
                    y=assigned.get(vid)
                    f=row['features']
                    if y is None:
                        require(row['can_defer'],'defer_unavailable')
                    else: require(f['mask'][y]['eligible'],'masked')
                    h=digest(f)
                    require(h not in unique,'duplicate')
                    unique.add(h)
                    rec.update(status='accepted',label=y,student=row['student'],reason=rejected.get(vid))
                    tags.update(row['tags'])
                    print(json.dumps(dict(**rec,features=f,tags=row['tags'],hash=h)),file=out)
                except Reject as e: rec['status']=str(e)
                counts[rec['status']]+=1
    summary=dict(counts=counts,events=events,tags=tags,random=sum('random' in r['streams'] and r['status']=='accepted' for r in audit))
    print(summary)
    (dest/'queries.json').write_text(json.dumps(dict(summary=summary,audit=audit),indent=2))

if __name__=='__main__': main(Path(sys.argv[1]).resolve())

