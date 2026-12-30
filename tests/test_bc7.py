import unittest,json
from rollout7 import ROOT,load,rank,np
from bc_agent import Student,encode_choices,extract_features
from dataset6.teacher import extract_features as original
from local_sim.sensing import LocalConfig,Sensors
from shared_sim.configuration import LOCK
from shared_sim.world import World

folder=ROOT/'checkpoints/bc'
class BehaviorCloning(unittest.TestCase):
    def setUp(self):
        self.model=load(folder)
        case=json.loads((folder/'validation_cases.json').read_text())[0]
        world=World(case,LOCK)
        self.v=Sensors(world,LOCK,LocalConfig()).observe(world,'vehicle_0',())
        self.f=extract_features(self.v,'direct_full')

    def test_same_features(self):
        self.assertEqual(self.f,original(self.v,'direct_full'))

    def test_permutation(self):
        s=self.model.logits(self.f)
        self.f['mask'].reverse()
        self.f['stations'].reverse()
        alt=self.model.logits(self.f)
        np.testing.assert_allclose(alt[:-1],s[:-1][::-1],atol=1e-5)
        self.assertAlmostEqual(alt[-1],s[-1],places=5)

    def test_all_masked(self):
        for m in self.f['mask']: m['eligible']=False
        a=self.model.logits(self.f)
        self.assertTrue(np.isneginf(a[:-1]).all() and np.isfinite(a[-1]))

    def test_defer_limit(self):
        class Always:
            def logits(self,f): return np.array([0.]*len(f['stations'])+[10.])
        policy=Student(Always())
        self.assertEqual([policy.decide(self.v).reason=='bc_defer' for _ in range(3)],[True,True,False])

    def test_safety_first(self):
        d=json.loads((folder/'validation_results.json').read_text())
        a=d['rule']['total']
        self.assertLess(rank(a),rank(dict(a,violations=1,exits=126)))
        self.assertEqual(d['winner'],min(('7','17','27'),key=lambda k:rank(d[k]['total'])))

    def test_export(self):
        import torch
        from train7 import net,prepare,forward,batch
        ck=torch.load(folder/'best_model.pt',map_location='cpu',weights_only=True)
        model=net()
        model.load_state_dict(ck['state_dict'])
        pairs,_=prepare()
        _,norm=batch(pairs['train'])
        self.assertEqual(ck['norm'],norm)
        val=pairs['validation']
        (x,m,y),_=batch(val,norm)
        with torch.no_grad(): scores=forward(model,x,m).numpy()
        for i,(f,_) in enumerate(val):
            a=self.model.logits(f)
            np.testing.assert_allclose(a,scores[i,:len(a)],atol=2e-5)

