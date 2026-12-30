"""Pilot, conditional extension and replay runner. Only Step 9 development cases."""
import argparse, csv, gzip, json, os, sys, subprocess, time, uuid, traceback, hashlib
from pathlib import Path

from unittest.mock import patch
from collections import Counter
os.environ.update(OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")
import benchmark9 as b
import run_c9a_net
from integration.prepare import ROOT,LOCK,prepare
from step11.dev11 import worker
from s12.protocol import Inbox,Bus,make_plan,TTL
from s12.design import catalog,sha

def write(p,obj):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(p)

def human(pid):
    return f'{pid:04}'

def original(c,profile,src,tmp,script):
    # Identical run_c9a_net.run with solver.success counted in an instrumented copy.
    last={};seen=[]
    original_popen=subprocess.Popen
    class Reader:
        def __init__(self,raw):self.raw=raw
        def readline(self):
            line=self.raw.readline()
            if line:
                obj=json.loads(line)
                last.update(obj)
                seen.append(obj['logical_tick'])
            return line
        def close(self):self.raw.close()
    def proxy(argv,**kw):
        assert Path(argv[3]).name=='net_server_worker.py'
        proc=original_popen(argv[:3]+[str(script)]+argv[4:],**kw)
        proc.stdout=Reader(proc.stdout)
        return proc
    with patch.object(subprocess,'Popen',proxy):
        d=run_c9a_net.run(c,src,tmp,profile,c['network_seed'],physical_release=True)
    ages=[];prev=None
    for f in d['frames']:
        sample=f['server_observation']
        if sample and sample['observation_tick']!=prev:
            prev=sample['observation_tick']
            ages.append(f['tick']-1-prev)
    assert len(seen)==len(ages)
    d.update(plan_calls=len(seen),logical_steps=len(seen),solved=last.get('solved',0),
             mean_age=sum(ages)/len(ages) if ages else None,p95_age=b.percentile(ages,.95),
             rejected=int(d['outcome']=='command_expired'),auto_services=0,
             max_executed_horizon=int(any(f['applied'] for f in d['frames'])))
    return d

def central(c,job,src,tmp,script):
    g=c['geometry'];profile=job['profile'];h=job['horizon']
    assert not g.get('station_events')
    w=b.World(c,LOCK)
    ids=tuple(w.robots)
    net=b.Network(profile,c['network_seed'])
    bus=Bus(ids,job['method']=='C9A-buffered-charge')
    box=Inbox(ids)
    static={k:g[k] for k in ('board','stations','exit','release_ticks')}
    static['ids']=ids
    spec=tmp/'spec.json'
    write(spec,dict(static=static,lock=LOCK,physical_release=True))
    proc=subprocess.Popen([sys.executable,'-B','-X','utf8',str(script),str(src),str(spec)],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=src,
        env=dict(os.environ,TEMP=str(tmp),TMP=str(tmp),MILESTONE_TEST_TEMP=str(tmp)),text=True,encoding='utf8')
    last={}; frames=[]; plans=[]; ages=[]; held=None; queries=0
    def ask(request):
        nonlocal queries
        queries+=1
        proc.stdin.write(json.dumps(request)+'\n');proc.stdin.flush()
        answer=proc.stdout.readline()
        if not answer:raise RuntimeError("9A worker exited")
        reply=json.loads(answer)
        last.update(reply)
        return reply
    try:
        while not w.outcome and not bus.cancelled:
            t=w.tick
            bus.uplink(w,net,t)
            packets=net.receive('uplink',t)
            plan=None
            if box.receive(packets,t):
                ages.extend(t-p.sent_tick for p in box.book.values())
                held=make_plan(ids,box.book,box.epoch+1,t,min(h,w.tick_limit-t),ask)
                plans.append(held)
                plan=held['epoch']
                box.advance()
            if held and not box.started and t<held['launch_before'] and (t-held['valid_from'])%(2*net.extra+1)==0:
                net.send('downlink','server','actuator_bus',t,held,base_delay=0,
                         ttl=held['launch_before']-t,endpoints=tuple(r['position'] for r in held['base'].values()))
            for packet in net.receive('downlink',t):
                bus.install(packet.payload,t,w)
            if held and t>=held['launch_before'] and bus.started<held['epoch'] and not bus.cancelled:
                bus.cancel('undelivered')
            cmd=bus.command(w,t)
            auto=[] if cmd else bus.hold(w)
            state=w.step(services=cmd['services'] if cmd else auto,moves=cmd['moves'] if cmd else {},
                         bays=cmd['bays'] if cmd else None)
            frames.append(dict(tick=w.tick,state=state,applied=cmd,local_charge=auto,
                               ack=bus.ack,started=bus.started,planned=plan,call_count=last.get('solver_calls',0),
                               reason=bus.reason))
    finally:
        proc.stdin.close()
        try:proc.wait(timeout=20)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        proc.stdout.close()
    if proc.returncode!=0:raise RuntimeError('worker error '+str(proc.returncode))
    return dict(frames=frames,events=net.events,plans=plans,outcome=w.outcome or 'veto_'+bus.reason,
        network=net.metrics(),violations=w.violations,logical_steps=queries,plan_calls=len(plans),
        solver_calls=last.get('solver_calls',0),solver_timeouts=last.get('solver_timeouts',0),
        solved=last.get('solved',0),rejected=bus.rejected,duplicate=bus.duplicates,stale=box.stale,
        auto_services=bus.auto_services,max_executed_horizon=max((x[2] for x in bus.applied),default=0),
        mean_age=sum(ages)/len(ages) if ages else None,p95_age=b.percentile(ages,.95))

def local(c,job):
    frames=[];seen=[];events=[];rejected=0
    model=b.load(ROOT/'checkpoints/dagger') if job['method']=='D-learn' else None
    old=b.runtime.LocalSimulation.step
    def record(sim,*a):
        nonlocal events,rejected
        f=old(sim,*a)
        events=sim.radio.network.events
        rejected+=sum(v['intervened'] for v in f['shield'].values())
        for view in f['views'].values():
            for r in view['station_readings']:
                if r['observed_tick'] is not None:seen.append(f['observed_tick']-r['observed_tick'])
        frames.append({k:f[k] for k in ('state','applied','violations','outcome')}|{'tick':f['state']['tick']})
        return f
    with patch.object(b.runtime.LocalSimulation,'step',record):
        r=b.local_episode(c,job['method'],job['profile'],model)
    return r,dict(events=events,frames=frames,violations=frames[-1]['violations'],rejected=rejected,
           mean_age=sum(seen)/len(seen) if seen else None,p95_age=b.percentile(seen,.95))

def measure(c,job,d,elapsed,localrow):
    frames=d['frames']
    if localrow is None:
        first={};demand={}
        state=b.World(c,LOCK).snapshot()
        release=b.release_schedule(c)
        for f in frames:
            b.record_demand(c,state,demand,release)
            state=f['state']
            for v,r in state['robots'].items():
                if r[2]=='charging':first.setdefault(v,state['tick'])
        row=b.metrics(c,job['method'],job['profile'],state,d['outcome'],d['violations'],
                      demand,first,d['network'],elapsed)
    else:
        row=localrow
        row['wall_s']=elapsed
    keys='solver_calls solver_timeouts solved plan_calls logical_steps rejected duplicate stale auto_services max_executed_horizon mean_age p95_age'.split()
    row.update({k:d.get(k) for k in keys})
    def active(f):return bool(f['applied'] and (f['applied']['services'] or f['applied']['moves']))
    v=Counter(d['violations'])
    q120=sum(soc>=LOCK['exit_soc'] for _,soc in frames[min(len(frames),120)-1]['state']['exits'].values())
    recover=next((f['tick']-51 for f in frames if f['tick']>=51 and active(f)),None) if job['profile']=='N5' else None
    row.update(id=job['id'],phase=job['phase'],horizon=job['horizon'],qualified_exit_120=q120,
               vertex=v['vertex_conflict'],edge_swap=v['edge_swap'],capacity=v['invalid_dock']+v['invalid_buffer']+v['capacity_violation'],
               failure_rate=row['dead']/row['robots'],robot_completion=row['qualified_exits']/row['robots'],
               unserved_rate=row['unserved']/row['demand_count'] if row['demand_count'] else None,
               applied=sum(bool(f['applied']) for f in frames),active=sum(active(f) for f in frames),recovery_active=recover,
               sent_downlink=sum(e['channel']=='downlink' and e['result']=='sent' for e in d['events']),
               success=bool(row['success'] and not row['violations'] and not row['dead'] and row['ticks']<=240))
    if not row['success']:row['makespan']=None
    return row

SOURCE=None
def one(payload):
    global SOURCE
    out,c,j,trace=payload
    assert c['split']=='development' and c['case_id']==j['case']
    key=human(j['id'])
    scratch=out/'work'/str(os.getpid())
    scratch.mkdir(exist_ok=True,parents=True)
    tmp=scratch/(key+'-'+uuid.uuid4().hex[:5]);tmp.mkdir()
    if j['method'].startswith('C') and not SOURCE:
        SOURCE=prepare(scratch/('src'+uuid.uuid4().hex[:4]))[1]
    script=worker(tmp)
    t=time.perf_counter();localrow=None
    if j['method']=='C9A-net':d=original(c,j['profile'],SOURCE,tmp,script)
    elif j['method'].startswith('C'):d=central(c,j,SOURCE,tmp,script)
    else:localrow,d=local(c,j)
    r=measure(c,j,d,time.perf_counter()-t,localrow)
    if trace:
        with gzip.open(out/'replays'/(key+'.json.gz'),'wt',encoding='utf8',compresslevel=2) as f:
            json.dump(dict(case=c,job=j,row=r,trace=d),f,separators=(',',':'))
    write(out/'rows'/(key+'.json'),r)
    return key,j['method'],j['profile'],r['outcome'],r['ticks'],r['qualified_exits'],r['violations'],round(r['wall_s'],2)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--phase',choices=['smoke','pilot','extra','full','subset'],default='pilot')
    ap.add_argument('--jobs',type=int,nargs='+')
    ap.add_argument('--workers',type=int,default=4)
    a=ap.parse_args()
    if not __debug__:raise ValueError('Do not disable assertions')
    design=catalog();out=a.out.resolve()
    if out==ROOT or out.is_relative_to(ROOT/'evidence-step10') or out.is_relative_to(ROOT/'evidence-step11'):
        raise ValueError('Choose an isolated output directory')
    for name in ['rows','replays','errors']: (out/name).mkdir(exist_ok=True,parents=True)
    reg=out/'design.json'
    if reg.is_file():
        if json.loads(reg.read_bytes())!=json.loads(json.dumps(design)):raise RuntimeError('Design/source changed. Choose new --out.')
    else:
        write(reg,design);(out/'design.sha256').write_text(sha(reg))
    ids={'smoke':[0,1,2,3,4,5,8,14],'pilot':range(24),'full':range(384),'extra':range(384,392),'subset':[]}[a.phase]
    ids=list(a.jobs or ids)
    assert ids and len(set(ids))==len(ids) and min(ids)>=0 and max(ids)<392
    jobs=[design['jobs'][i] for i in ids if not (out/'rows'/(human(i)+'.json')).exists()]
    errors=[];started=time.perf_counter()
    todo=[j['id'] for j in jobs]
    if a.workers>1 and len(todo)>1:
        # Use ordinary child interpreters so Windows installations without named pipes also work.
        children=[]
        for i in range(min(a.workers,len(todo))):
            part=todo[i::a.workers]
            children.append(subprocess.Popen([sys.executable,'-B','-X','utf8','-m','s12.runner','--workers','1',
                '--phase',a.phase,'--out',str(out),'--jobs',*map(str,part)],cwd=ROOT))
        codes=[child.wait() for child in children]
        errors=[human(i) for i in todo if not (out/'rows'/(human(i)+'.json')).exists()]
        if any(codes) and not errors: errors.append('child_exit')
    else:
        for j in jobs:
            try:
                print(*one((out,design['fixtures'][j['case']],j,j['id']<24 or j['id']>=384 or a.phase=='subset')),flush=True)
            except Exception:
                k=human(j['id']);errors.append(k)
                msg=traceback.format_exc()
                (out/'errors'/(k+'.txt')).write_text(msg,encoding='utf8')
                print(k,msg[-650:],flush=True)
    elapsed=time.perf_counter()-started
    print('new',len(jobs),'errors',errors,'elapsed',round(elapsed,2),flush=True)
    write(out/('session-'+str(time.time_ns())+'.json'),dict(requested=ids,workers=a.workers,
        jobs=[j['id'] for j in jobs],errors=errors,seconds=elapsed))
    if errors:raise SystemExit(1)
if __name__=='__main__':main()
