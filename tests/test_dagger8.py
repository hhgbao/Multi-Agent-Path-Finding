import unittest,json,gzip,hashlib
from pathlib import Path
from dataset6.scenarios import digest,make_plan
from dataset6.validate import FEATURE_KEYS,STATION_KEYS
from rollout7 import ROOT,rank,load

class DaggerTests(unittest.TestCase):
    def test_training_boundary(self):
        cases={c['case_id'] for c in make_plan() if c['split']=='train'}
        for r in ('r1','r2'):
            p=ROOT/'dagger8'/r
            with gzip.open(p/'snapshots.gz','rt') as stream:
                eps=list(map(json.loads,stream))
            self.assertEqual({e['case'] for e in eps},cases)
            snapshots={(e['case'],s['tick'],s['robot']):s for e in eps for s in e['samples']}
            hashes=set()
            with gzip.open(p/'labels.gz','rt') as stream:
                for a in map(json.loads,stream):
                    s=snapshots[a['case'],a['tick'],a['robot']]
                    self.assertEqual(digest(s['state']),a['snapshot'])
                    self.assertEqual(s['features'],a['features'])
                    self.assertEqual(set(a['features']),FEATURE_KEYS)
                    self.assertTrue(all(set(t)==STATION_KEYS for t in a['features']['stations']))
                    self.assertTrue(s['can_defer'] if a['label'] is None else s['features']['mask'][a['label']]['eligible'])
                    self.assertNotIn(a['hash'],hashes)
                    hashes.add(a['hash'])
            self.assertEqual(len(hashes),json.loads((p/'queries.json').read_text())['summary']['counts']['accepted'])

    def test_round_lineage(self):
        for kind in ('model','control'):
            src=ROOT/'checkpoints/bc'
            for r in ('r1','r2'):
                f=ROOT/'dagger8'/r/kind
                cfg=json.loads((f/'train_config.json').read_text())
                self.assertEqual(cfg['parent_sha'],hashlib.sha256((src/'best_model.pt').read_bytes()).hexdigest())
                self.assertEqual(cfg['aggregated_per_step'],64 if kind=='model' else 0)
                self.assertEqual((src/'normalization.json').read_bytes(),(f/'normalization.json').read_bytes())
                src=f

    def test_checkpoint(self):
        f=ROOT/'dagger8'
        d=json.loads((f/'summary.json').read_text())
        best=min(('r1','r2'),key=lambda k:rank(d['metrics'][k]))
        self.assertEqual(d['dagger_best'],best)
        for name in ('best_model.pt','weights.npz'):
            self.assertEqual((ROOT/'checkpoints/dagger'/name).read_bytes(),(f/best/'model'/name).read_bytes())
        self.assertTrue(all(c['split']=='validation' for c in json.loads((ROOT/'checkpoints/dagger/validation_cases.json').read_text())))

    def test_bridge_evidence(self):
        d=json.loads((ROOT/'dagger8/audit.json').read_text())
        self.assertEqual(d['matches'],14)
        self.assertEqual(len(d['rejections']),10)
        self.assertEqual(d['charged_cases'],2)

