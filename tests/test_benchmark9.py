import unittest
from benchmark9 import pair,metrics,record_demand,World,LOCK
from benchmark9_cases import cases9,feasibility
from copy import deepcopy

class PilotDesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures=list(cases9())

    def test_factorial_and_shared_inputs(self):
        primary=[c for c in self.fixtures if not c['extra']]
        self.assertEqual(len(primary),16)
        self.assertEqual(len({(c['family'],c['robots'],c['stations'],c['energy']) for c in primary}),16)
        self.assertTrue(all(c['split']=='development' and c['minimum_isolated_slack']>0 for c in self.fixtures))
        self.assertEqual([c['robots']/c['stations'] for c in self.fixtures if c['extra']],[4,4])
        for c in primary:
            if c['stations']==4:
                twin=next(k for k in primary if k['family']==c['family'] and
                          k['energy']==c['energy'] and k['robots']==c['robots'] and k['stations']==8)
                for key in ['starts','batteries','release_ticks','board','exit']:
                    self.assertEqual(twin['geometry'][key],c['geometry'][key])

    def test_isolated_feasibility_rejects_impossible_robot(self):
        c=deepcopy(self.fixtures[0])
        c['geometry']['batteries'][0]=.11
        with self.assertRaisesRegex(ValueError,'no feasible isolated route'):
            feasibility(c)

    def test_request_clock_and_unserved(self):
        base=self.fixtures[0]
        g=dict(base['geometry'],starts=base['geometry']['starts'][:1],batteries=[15],release_ticks=[3])
        c=dict(base,geometry=g)
        w=World(c,LOCK)
        demand={}
        for _ in range(3):
            record_demand(c,w.snapshot(),demand)
            w.step()
        self.assertEqual(demand,{'vehicle_0':3})
        self.assertEqual(w.robots['vehicle_0'].battery,14.7)
        result=metrics(c,'D-rule','N0',w.snapshot(),'tick_budget',[],demand,{},None,1)
        self.assertEqual(result['unserved'],1)
        self.assertIsNone(result['wait_p95'])
        self.assertIsNone(result['makespan'])

    def test_pair_excludes_early_failure_and_detects_mismatch(self):
        base=dict(case='same',network='N0',network_seed=1,input_hash='abc')
        a=dict(base,method='a',success=True,makespan=100)
        b=dict(base,method='b',success=False,makespan=None)
        r=pair([a,b],'a','b','N0')
        self.assertEqual((r['n'],r['left_only'],r['both_success']),(1,1,0))
        self.assertIsNone(r['mean_makespan_delta'])
        self.assertEqual(pair([a,dict(b,success=True,makespan=80)],'a','b','N0')['mean_makespan_delta'],-20)
        with self.assertRaisesRegex(ValueError,'Mismatched inputs'):
            pair([a,dict(b,input_hash='def')],'a','b','N0')
