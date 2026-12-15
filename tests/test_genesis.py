import unittest,sys,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app/src/main/python"))
from neuralis import Experiment
from origin_brain import OriginLab
class GenesisTests(unittest.TestCase):
    def test_offline_and_no_lexicon(self):
        with tempfile.TemporaryDirectory() as d:
            lab=OriginLab(dict(engine="genesis",seed=42,rounds=20,mode="gestures"),d,Experiment)
            lab.batch(20)
            self.assertEqual(lab.total,20)
            self.assertTrue(all(not b.lexicon for b in lab.brains))
            self.assertGreater(sum(b.patterns for b in lab.brains),0)
            self.assertEqual(lab.world.metrics["calls"],0)
            self.assertEqual(sum(json.loads(x)["type"]=="genesis_event" for x in lab.log_path.read_text().splitlines()),20)
    def test_chaos_no_learning(self):
        with tempfile.TemporaryDirectory() as d:
            lab=OriginLab(dict(engine="chaos",seed=42,rounds=10),d,Experiment)
            lab.batch(10)
            self.assertTrue(all(not b.models for b in lab.brains))
