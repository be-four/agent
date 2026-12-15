import sys,tempfile,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app/src/main/python"))
from neuralis import Experiment
from local_brain import LocalLab,Policy,PARAMS,encode,ACT

def cfg(**kw):
    return dict(dict(engine="local",seed=73,random=False,live=False,rounds=0,mode="symbols",local_mode="fresh"),**kw)

class LocalTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory()
    def tearDown(self):self.tmp.cleanup()
    def test_parameters_and_independent_weights(self):
        p=Policy(1);q=Policy(2)
        self.assertEqual(sum(v.size for v in p.p.values()),PARAMS)
        self.assertEqual(PARAMS,57578)
        self.assertFalse(np.array_equal(p.p["w1"],q.p["w1"]))
    def test_real_gradient_update(self):
        lab=LocalLab(cfg(rounds=12),self.tmp.name,Experiment)
        old=lab.policies[0].p["w1"].copy()
        result=lab.batch(12)
        self.assertEqual(result["tick"],12)
        self.assertTrue(result["finished"])
        self.assertGreater(lab.policies[0].updates,0)
        self.assertFalse(np.array_equal(old,lab.policies[0].p["w1"]))
        self.assertTrue(np.isfinite(lab.policies[0].p["w1"]).all())
    def test_checkpoint_frozen_evaluation(self):
        lab=LocalLab(cfg(rounds=3),self.tmp.name,Experiment);lab.batch(3)
        ref=lab.policies[0].p["w1"].copy()
        other=LocalLab(cfg(local_mode="evaluate",rounds=5),self.tmp.name,Experiment)
        np.testing.assert_array_equal(other.policies[0].p["w1"],ref)
        other.batch(5);other.close()
        np.testing.assert_array_equal(other.policies[0].p["w1"],ref)
    def test_numeric_observation(self):
        lab=LocalLab(cfg(),self.tmp.name,Experiment)
        obs=lab.world.observe(lab.world.agents[0])
        x,mask,objects=encode(obs)
        self.assertEqual(x.shape,(224,))
        self.assertTrue(np.isfinite(x).all())
        self.assertEqual(int(mask[ACT+17:].sum()),1)
        self.assertLessEqual(len(objects),12)
    def test_episodes_and_no_api(self):
        lab=LocalLab(cfg(rounds=140),self.tmp.name,Experiment)
        lab.batch(128);lab.batch(12)
        self.assertEqual(lab.total,140)
        self.assertTrue(lab.finished)
        self.assertEqual(lab.world.metrics["calls"],0)
        self.assertGreaterEqual(lab.completed,1)
    def test_reproducible_fresh_policy(self):
        a=LocalLab(cfg(),self.tmp.name,Experiment)
        b=LocalLab(cfg(),self.tmp.name,Experiment)
        a.batch(3);b.batch(3)
        self.assertEqual(a.snapshot()["agents"],b.snapshot()["agents"])
if __name__=="__main__":unittest.main()
