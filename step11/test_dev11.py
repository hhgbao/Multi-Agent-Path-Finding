"""Uses the same numpy installation as the optional development runner."""
from types import SimpleNamespace as NS
import unittest
from step11.dev11 import admissible, fresh, forecast
class TestGuard(unittest.TestCase):
    def setUp(self):
        self.packet=NS(sent_tick=3,expires_tick=11,payload=dict(position=(0,1),battery=12))
        self.book={'v':self.packet,'stations':NS(sent_tick=4,expires_tick=12,payload=dict(online=[True]))}
        self.world=NS(robots={'v':NS(position=(0,1),battery=11.8)},online=[True])
        self.cmd={'moves':{'v':(0,2)}}
    def test_require_all_sources(self):
        self.assertFalse(fresh({'v':self.packet},5,1))
    def test_ttl(self):
        self.assertTrue(fresh(self.book,10,1))
        self.assertFalse(fresh(self.book,11,1))
        self.assertFalse(fresh(self.book,3,1))
    def test_projection_and_veto(self):
        self.assertTrue(admissible(self.book,5,self.cmd,self.world,set()))
        self.world.robots['v'].battery=11.7
        self.assertFalse(admissible(self.book,5,self.cmd,self.world,set()))
        self.assertEqual(forecast(self.packet,5,True)['battery'],12)
    def test_position_and_online(self):
        self.world.robots['v'].position=(1,1)
        self.assertFalse(admissible(self.book,5,self.cmd,self.world,set()))
        self.world.robots['v'].position=(0,1)
        self.world.online=[False]
        self.assertFalse(admissible(self.book,5,self.cmd,self.world,set()))
    def test_no_move_on_last_charge(self):
        self.packet.payload['battery']=0.7
        self.world.robots['v'].battery=0.5
        self.assertFalse(admissible(self.book,5,self.cmd,self.world,set()))
if __name__=='__main__':unittest.main()
