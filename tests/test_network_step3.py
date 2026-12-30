"""Seeded link profiles and expiring commitments."""
import unittest

from local_sim.network import CONDITIONS, Network
from local_sim.network_adapter import StationLeases
from local_sim.scenarios import SCENARIOS
from run_decentralized import run_case


class NetworkTests(unittest.TestCase):
    def test_fault_schedule_reproducible_and_seed_sensitive(self):
        def schedule(seed):
            net = Network("N2",seed)
            for t in range(80):
                net.send("peer","robot-a","robot-b",t,{},base_delay=1,ttl=6)
                net.receive("peer",t)
            return net.events,net.metrics()
        first, stats = schedule(7)
        self.assertEqual(first,schedule(7)[0])
        self.assertNotEqual(first,schedule(8)[0])
        self.assertGreater(stats["lost"],0)
        self.assertEqual(stats["sent"],stats["received"]+stats["lost"]+stats["pending"])

    def test_delay_expiry_and_controlled_outage(self):
        net = Network("N4")
        net.send("uplink","a","server",1,{},base_delay=0,ttl=3)
        net.send("uplink","b","server",1,{},base_delay=0,ttl=5)
        self.assertEqual(net.receive("uplink",3),())
        self.assertEqual([p.source for p in net.receive("uplink",4)],["b"])
        self.assertEqual(net.metrics()["lost"],1)
        self.assertEqual(net.metrics()["p95_delay"],3)
        net = Network("N5")
        for t in range(29,51):
            net.send("uplink","a","server",t,{},base_delay=0,ttl=4)
            self.assertEqual(bool(net.receive("uplink",t)),t in {29,50})
        self.assertEqual(net.metrics()["lost"],20)

    def test_profiles_and_zone(self):
        self.assertEqual(set(CONDITIONS),{f"N{i}" for i in range(9)})
        net = Network("N6",region=(1,1,2,2))
        net.send("beacon","1","a",0,{},base_delay=0,ttl=5,endpoints=((0,0),(2,2)))
        net.send("beacon","1","b",0,{},base_delay=0,ttl=5,endpoints=((0,0),(3,2)))
        self.assertEqual([p.destination for p in net.receive("beacon",0)],["b"])
        net = Network("N7")
        net.send("peer","a","b",0,{},base_delay=0,ttl=5)
        net.send("beacon","1","b",0,{},base_delay=0,ttl=5)
        self.assertEqual(net.receive("peer",0),())
        self.assertEqual(len(net.receive("beacon",0)),1)

    def test_expiring_lease_no_regression_after_delayed_cancel(self):
        leases = StationLeases()
        self.assertTrue(leases.receive("r1",1,5,1))
        self.assertTrue(leases.receive("r1",2,7,2))
        self.assertFalse(leases.receive("r1",1,10,3,cancel=True))
        self.assertEqual(leases.count(6),1)
        self.assertEqual(leases.count(7),0)
        self.assertFalse(leases.receive("r1",2,10,8))
        self.assertFalse(leases.receive("r2",1,8,8))

    def test_n8_local_contact_sensor_without_beacon_or_peer_link(self):
        result,_ = run_case(SCENARIOS["solo"],True,"N8",7)
        self.assertEqual(result["qualified_exits"],1)
        self.assertEqual(result["network"]["received"],0)
        self.assertFalse(result["violations"])


if __name__ == "__main__":
    unittest.main()
