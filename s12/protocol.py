"""Cumulative ACKs travel on uplinks. Only the receiving atomic bus can veto a plan.
No reference to the physical World is passed to the server planner."""
from copy import copy
from shared_sim.physics import add_charge,drain
from integration.prepare import LOCK
TTL=8
P=LOCK['options']['charging_policy']

def estimate(b,phase,target,steps):
    for _ in range(steps):
        if phase=='active': b=drain(b,P['wait_drain'])
        if phase=='charging' and target is not None:b=add_charge(b,target,P['charge_rate'])
    return b

class Inbox:
    """A complete set needs the current completed epoch from each source.
    A repeated ACK in a subsequent packet repairs a lost ACK without replay."""
    def __init__(self,ids):
        self.sources=set(ids)|{'stations'}
        self.book={}
        self.epoch=0
        self.started=False
        self.stale=0

    def receive(self,packets,t):
        for p in packets:
            if p.source not in self.sources or not p.sent_tick<=t<p.expires_tick:
                self.stale+=1
                continue
            data=p.payload
            if data['started']==self.epoch: self.started=True
            old=self.book.get(p.source)
            if data['ack']!=self.epoch or (old and old.sent_tick>=p.sent_tick):
                self.stale+=1
                continue
            self.book[p.source]=p
        for key,p in list(self.book.items()):
            if p.expires_tick<=t:
                del self.book[key]; self.stale+=1
        return self.book.keys()==self.sources

    def advance(self):
        self.epoch+=1
        self.book.clear()
        self.started=False

def make_plan(ids,book,epoch,t,h,ask):
    # Forecast only within this plan using reports and the replica's predictions.
    # Release eligibility uses the latest sample time. No future observation is read.
    now=max(p.sent_tick for p in book.values())
    links={s:now-p.sent_tick for s,p in book.items()}
    states={}
    for v in ids:
        r=book[v].payload
        states[v]=dict(position=list(r['position']),battery=estimate(r['battery'],r['phase'],r['target'],links[v]))
    online=book['stations'].payload['online']
    frames=[]
    for i in range(h):
        reply=ask(dict(robots=states,online=online,observation_tick=now+i))
        frames.append({k:reply[k] for k in ('logical_tick','moves','services','bays')})
        states={v:dict(position=r[0],battery=r[1]) for v,r in reply['predicted'].items()}
        if any(a['battery']<=0 for a in states.values()):break
        if all(str(a[2]).lower()=='completed' for a in reply['predicted'].values()):break
    baseline={v:dict(book[v].payload,sample=book[v].sent_tick) for v in ids}
    exp=min(p.expires_tick for p in book.values())
    return dict(epoch=epoch,plan_id=f'plan-{epoch}',valid_from=t,launch_before=exp,
                valid_until=exp+len(frames)-1,base=baseline,online=online,length=len(frames),frames=frames)

def validate_step(w,cmd,halted=()):
    """Preflight the entire batch on a detached physical snapshot. Never pick a winner."""
    try:
        if any(v in halted for v in cmd['moves']): return 'halted'
        if any(w.robots[v].battery<=w.move_drain for v in cmd['moves']):return 'battery'
        if any(s[0] not in ('charge','release','dock') or not 0<=s[2]<len(w.stations)
               or not w.online[s[2]] for s in cmd['services']):return 'station'
        clone=copy(w)
        clone.robots={v:copy(r) for v,r in w.robots.items()}
        clone.ports=[set(port) for port in w.ports]
        for attr in ('first_charge','bays','online','exits','sessions','violations'):
            setattr(clone,attr,copy(getattr(w,attr)))
        clone.step(moves=cmd['moves'],services=cmd['services'],bays=cmd['bays'])
        if clone.violations:return clone.violations[0]
    except (KeyError,TypeError,ValueError,IndexError):
        return 'malformed'
    return None

class Bus:
    """Robots cache their own moves and service orders. All pass or all stop."""
    def __init__(self,ids,auto=False):
        self.ids=tuple(ids)
        self.auto=auto
        self.ack=self.started=0
        self.plan=None
        self.cancelled=False
        self.cache={}
        self.target={}
        self.reason=None
        self.rejected=0
        self.duplicates=0
        self.applied=[]
        self.auto_services=0

    def uplink(self,w,net,t):
        for v in self.ids:
            r=w.robots[v]
            payload=dict(position=r.position,battery=r.battery,phase=r.phase,
                         target=self.target.get(v) if self.auto else None,started=self.started,ack=self.ack)
            net.send('uplink',v,'server',t,payload,base_delay=0,ttl=TTL,endpoints=(r.position,))
        net.send('uplink','stations','server',t,dict(online=list(w.online),ack=self.ack,started=self.started),
                 base_delay=0,ttl=TTL)

    def cancel(self,reason):
        self.plan=None
        self.cache.clear()
        self.cancelled=True
        self.reason=reason
        self.rejected+=1
        return False

    def install(self,p,t,w):
        if self.cancelled:return False
        if p['epoch']<=self.started:
            self.duplicates+=1
            return False
        if p['epoch']!=self.ack+1 or self.plan or p['plan_id']!=f"plan-{p['epoch']}":
            self.rejected+=1
            return False
        if not p['valid_from']<=t<p['launch_before'] or t+len(p['frames'])>p['valid_until']:
            return self.cancel('expired')
        if (not p['frames'] or p['length']!=len(p['frames']) or set(p['base'])!=set(self.ids)
                or any(not {'moves','services','bays','logical_tick'}<=set(f) for f in p['frames'])):
            return self.cancel('partial')
        if list(w.online)!=p['online']:return self.cancel('station_status')
        for v,b in p['base'].items():
            r=w.robots[v]
            age=t-b['sample']
            if not 0<=age<TTL:return self.cancel('stale')
            if (tuple(b['position'])!=r.position or r.phase!=b['phase'] or
                abs(r.battery-estimate(b['battery'],b['phase'],b['target'],age))>1e-7):
                return self.cancel('state_mismatch')
        self.cache={v:[] for v in self.ids}
        for frame in p['frames']:
            if set(frame['moves'])-set(self.ids) or any(s[1] not in self.cache for s in frame['services']):
                return self.cancel('unknown_robot')
            for v in self.ids:self.cache[v].append((frame['moves'].get(v),[]))
            for j,s in enumerate(frame['services']):self.cache[s[1]][-1][1].append((j,s))
        self.expected={v:tuple(p['base'][v]['position']) for v in self.ids}
        self.plan=p
        self.index=0
        self.start=t
        self.started=p['epoch']
        return True

    def hold(self,w):
        actions=[]
        if self.auto and not self.cancelled:
            for v,target in self.target.items():
                r=w.robots[v]
                if r.phase=='charging' and r.battery<target:
                    sid=w.stations.index(r.position)
                    if w.online[sid] and v in w.ports[sid]:
                        actions.append(['charge',v,sid,target])
        self.auto_services+=len(actions)
        return actions

    def command(self,w,t,halted=()):
        if self.plan is None:return None
        if t!=self.start+self.index or t>=self.plan['valid_until']:
            self.cancel('expired')
            return None
        if any(v not in self.cache or len(self.cache[v])<=self.index for v in self.ids):
            self.cancel('partial')
            return None
        if any(w.robots[v].position!=self.expected[v] for v in self.ids):
            self.cancel('unexpected_stop')
            return None
        frame=self.plan['frames'][self.index]
        orders={v:self.cache[v][self.index] for v in self.ids}
        moves={v:p for v,(p,_) in orders.items() if p is not None}
        services=[s for _,s in sorted(pair for _,items in orders.values() for pair in items)]
        if moves!=frame['moves'] or services!=frame['services']:
            self.cancel('partial')
            return None
        err=validate_step(w,frame,halted)
        if err:
            self.cancel(err)
            return None
        for s in services:
            if s[0]=='charge':self.target[s[1]]=s[3]
            if s[0]=='release':self.target.pop(s[1],None)
        self.expected.update({v:tuple(p) for v,p in moves.items()})
        self.index+=1
        self.applied.append((t,self.started,self.index))
        if self.index==self.plan['length']:
            self.ack=self.started
            self.cache.clear()
            self.plan=None
        return frame
