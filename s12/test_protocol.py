import copy,unittest,inspect
from dataclasses import replace
from s12.protocol import Bus,Inbox,validate_step,make_plan,estimate
from shared_sim.world import World
from integration.prepare import LOCK
from local_sim.network import Network
from local_sim.safety_shield import guard
from bc_agent import Student

def world(positions=((0,0),(2,0)),pin=20):
    return World({'geometry':dict(board='.....\n.....\n.....',starts=positions,exit=(1,0),stations=[(1,1)],batteries=[pin]*len(positions))},LOCK)
a,b='vehicle_0','vehicle_1'
def cmd(m=None,s=(),bay=None,num=1):
    return dict(moves=m or {},services=list(s),bays=bay or {},logical_tick=num)
def plan(w,frames,epoch=1):
    return dict(epoch=epoch,plan_id='plan-'+str(epoch),valid_from=w.tick,launch_before=w.tick+8,
                valid_until=w.tick+7+len(frames),base={v:dict(sample=w.tick,position=r.position,battery=r.battery,
                    target=None,phase=r.phase) for v,r in w.robots.items()},online=list(w.online),length=len(frames),frames=frames)
def step(bus,w):
    order=bus.command(w,w.tick)
    return w.step(services=order['services'] if order else bus.hold(w),
                  moves=order['moves'] if order else {},bays=order['bays'] if order else None)

class TestGuard(unittest.TestCase):
    def test_vertex(self):
        w=world(((0,2),(2,2)))
        self.assertEqual(validate_step(w,cmd({a:[1,2],b:[1,2]})),'vertex_conflict')
    def test_exit(self):
        w=world()
        self.assertEqual(validate_step(w,cmd({a:[1,0],b:[1,0]})),'vertex_conflict')
        self.assertIsNone(validate_step(w,cmd({a:[1,0]})))
        self.assertEqual(w.tick,0)
    def test_swap(self):
        w=world(((0,0),(1,0)))
        self.assertEqual(validate_step(w,cmd({a:[1,0],b:[0,0]})),'edge_swap')
    def test_buffer(self):
        self.assertEqual(validate_step(world(),cmd(bay={a:[0,[2,1]],b:[0,[2,1]]})),'invalid_buffer')
    def test_station_capacity(self):
        w=world(((1,1),(2,0)))
        w.ports[0].add(b)
        self.assertEqual(validate_step(w,cmd(s=[['dock',a,0]])),'invalid_dock')
        self.assertEqual(w.ports[0],{b})
    def test_energy(self):
        w=world(pin=.5)
        self.assertEqual(validate_step(w,cmd({a:[0,1]})),'battery')
        for _ in range(5):w.step()
        self.assertEqual(w.outcome,'battery_failure')
    def test_stale_position(self):
        w=world();p=plan(w,[cmd()]);bus=Bus(w.robots)
        w.robots[a].position=(0,2)
        self.assertFalse(bus.install(p,0,w))
        self.assertEqual(bus.reason,'state_mismatch')
    def test_expired(self):
        w=world();bus=Bus(w.robots)
        self.assertFalse(bus.install(plan(w,[cmd()]),8,w))
        self.assertEqual(bus.reason,'expired')
    def test_partial_payload(self):
        w=world();bus=Bus(w.robots)
        p=plan(w,[cmd(),cmd()]);p['frames'].pop()
        self.assertFalse(bus.install(p,0,w))
        self.assertEqual(bus.reason,'partial')
    def test_partial_delivery(self):
        w=world();bus=Bus(w.robots)
        self.assertTrue(bus.install(plan(w,[cmd({a:[0,1]})]),0,w))
        del bus.cache[b]
        step(bus,w)
        self.assertEqual(bus.reason,'partial')
        self.assertEqual(w.robots[a].position,(0,0))
    def test_duplicate_and_out_of_order(self):
        w=world();bus=Bus(w.robots);p=plan(w,[cmd(),cmd()])
        self.assertFalse(bus.install(plan(w,[cmd()],2),0,w))
        self.assertTrue(bus.install(p,0,w));step(bus,w)
        self.assertFalse(bus.install(p,1,w));step(bus,w)
        self.assertTrue(bus.install(plan(w,[cmd()],2),2,w))
        self.assertFalse(bus.install(p,2,w));step(bus,w)
        self.assertEqual(bus.ack,2)
        self.assertEqual(len(bus.applied),3)
    def test_unexpected_halt(self):
        w=world();bus=Bus(w.robots)
        bus.install(plan(w,[cmd({a:[0,1],b:[2,1]})]),0,w)
        self.assertIsNone(bus.command(w,0,halted=(b,)))
        self.assertEqual(bus.reason,'halted')
        self.assertEqual(bus.applied,[])
    def test_interrupted_prefix(self):
        w=world();bus=Bus(w.robots)
        bus.install(plan(w,[cmd({a:[0,1]}),cmd({a:[0,2]})]),0,w)
        step(bus,w)
        w.robots[a].position=(0,0)
        self.assertIsNone(bus.command(w,1))
        self.assertEqual(bus.reason,'unexpected_stop')
    def test_outage_moving_and_recovery(self):
        w=world();bus=Bus(w.robots);box=Inbox(w.robots);net=Network('N5')
        w.tick=29
        self.assertTrue(bus.install(plan(w,[cmd({a:[0,1]}),cmd({a:[0,2]})]),29,w))
        box.advance()
        step(bus,w)
        for t in range(30,50):
            bus.uplink(w,net,t)
            self.assertFalse(box.receive(net.receive('uplink',t),t))
            step(bus,w)
        self.assertEqual(w.robots[a].position,(0,2))
        self.assertEqual(len(bus.applied),2)
        bus.uplink(w,net,50)
        self.assertTrue(box.receive(net.receive('uplink',50),50))
        self.assertTrue(bus.install(plan(w,[cmd()],2),50,w))
    def test_autonomous_charging_outage(self):
        for auto in (False,True):
            w=world(((1,1),),pin=8);bus=Bus(w.robots,auto);w.tick=29
            bus.install(plan(w,[cmd(s=[['dock',a,0],['charge',a,0,20]])]),29,w)
            step(bus,w)
            for _ in range(20):step(bus,w)
            self.assertEqual(w.robots[a].battery,20 if auto else 13)
            self.assertEqual(w.ports[0],{a})
            self.assertEqual(bus.auto_services,2 if auto else 0)
    def test_lost_ack(self):
        w=world();bus=Bus(w.robots);box=Inbox(w.robots);net=Network()
        box.advance();p=plan(w,[cmd({a:[0,1]})])
        bus.install(p,0,w);step(bus,w)
        bus.uplink(w,net,1)
        partial=net.receive('uplink',1)[:-1]
        self.assertFalse(box.receive(partial,1))
        self.assertFalse(bus.install(p,1,w))
        step(bus,w);bus.uplink(w,net,2)
        self.assertTrue(box.receive(net.receive('uplink',2),2))
        self.assertEqual(bus.applied,[(0,1,1)])
    def test_lost_command_retry(self):
        w=world();bus=Bus(w.robots)
        p=plan(w,[cmd({a:[0,1]})])
        w.step()
        self.assertTrue(bus.install(p,1,w))
        step(bus,w)
        self.assertEqual(bus.ack,1)
    def test_no_future_or_stale_telemetry(self):
        w=world();bus=Bus(w.robots);box=Inbox(w.robots);net=Network()
        bus.uplink(w,net,0);p=net.receive('uplink',0)
        self.assertFalse(box.receive(p,-1));self.assertFalse(box.receive(p,8))
        self.assertFalse(box.book)
        bus.uplink(w,net,9);self.assertTrue(box.receive(net.receive('uplink',9),9))
        self.assertTrue(box.receive([replace(p[0],sent_tick=8,expires_tick=16)],9))
        self.assertEqual(box.book[a].sent_tick,9)
        self.assertFalse(box.receive([],17))
    def test_no_true_state_for_server(self):
        w=world();bus=Bus(w.robots);box=Inbox(w.robots);net=Network('N5')
        w.tick=29;bus.uplink(w,net,29);box.receive(net.receive('uplink',29),29)
        w.robots[a].position=(4,2);w.robots[a].battery=2
        bus.uplink(w,net,30);box.receive(net.receive('uplink',30),30)
        captured=[]
        def ask(req):
            captured.append(copy.deepcopy(req))
            return dict(cmd(),predicted={v:[r['position'],r['battery'],'active',False] for v,r in req['robots'].items()})
        make_plan(tuple(w.robots),box.book,1,30,1,ask)
        self.assertEqual(captured[0]['robots'][a],dict(position=[0,0],battery=20))
        self.assertNotIn('world',inspect.signature(make_plan).parameters)
        self.assertEqual(list(inspect.signature(Student.decide).parameters),['self','view'])
        self.assertNotIn('world',inspect.signature(guard).parameters)

if __name__=='__main__': unittest.main()

