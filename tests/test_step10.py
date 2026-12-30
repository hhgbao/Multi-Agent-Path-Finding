import json
from pathlib import Path
import tempfile
import unittest
from run10 import read_design
from report10 import paired,read_rows,summary

class Step10Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design=read_design()

    def test_manifest_balanced_and_non_varying_pin_across_ports(self):
        from collections import Counter
        jobs=self.design['jobs']
        self.assertEqual(Counter(j['branch'] for j in jobs),{'A':27,'B':432,'ideal':3})
        fixtures={c['case_id']:c for c in self.design['fixtures']}
        cells=Counter((fixtures[j['fixture']]['robots'],fixtures[j['fixture']]['stations'],
                       fixtures[j['fixture']]['energy'],j['profile'],j['method']) for j in jobs if j['branch']=='B')
        self.assertEqual(len(cells),144)
        self.assertTrue(all(n==3 for n in cells.values()))
        for c in fixtures.values():
            if c['split']!='test10' or c['stations']!=4: continue
            d=next(d for d in fixtures.values() if d['stations']==8 and d['family']==c['family']
                   and d['robots']==c['robots'] and d['energy']==c['energy'])
            for key in ('starts','batteries','release_ticks'):
                self.assertEqual(c['geometry'][key],d['geometry'][key])

    def test_success_conditioning(self):
        baseline=dict(case='a',input_hash='h',network_seed=3,qualified_exits=16,robots=16,success=True,makespan=42)
        failed=dict(baseline,success=False,makespan=None,qualified_exits=8)
        out=paired([baseline],[failed])
        self.assertEqual((out['n'],out['left_only'],out['both']),(1,1,0))
        self.assertIsNone(out['makespan_delta'])
        self.assertEqual(out['qualified_fraction_delta'],-.5)
        with self.assertRaises(ValueError):
            paired([baseline],[dict(failed,network_seed=1)])

    def test_empty_directory_retains_registered_denominator(self):
        rows,missing=read_rows(Path('no-such-execution-test-step10'),self.design)
        self.assertEqual(rows,[])
        self.assertEqual(len(missing),462)

