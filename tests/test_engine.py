import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app/src/main/python"))
from neuralis import Experiment, validate

def config(**kw):
    return dict(keys=["secret-"+str(i) for i in range(5)],models=["gemini-test"]*5,seed=42,random=False,**kw)
def action(**kw):
    return validate(dict(action="wait",**kw),"symbols")
class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
    def tearDown(self):
        self.tmp.cleanup()
    def test_channel_rejects_text(self):
        for signal in ("hello",[True],[16],list(range(7))):
            with self.assertRaises(ValueError): validate({"action":"wait","signal":signal},"symbols")
    def test_no_fallback(self):
        def fail(*args): raise OSError()
        e=Experiment(config(),self.tmp.name,fail)
        before=[(a["x"],a["health"]) for a in e.agents]
        e.step()
        self.assertEqual(e.tick,0)
        self.assertEqual(before,[(a["x"],a["health"]) for a in e.agents])
        self.assertEqual(e.metrics["calls"],5)
    def test_independent_observation(self):
        e=Experiment(config(),self.tmp.name)
        e.agents[1]["memory"]="PRIVATE"
        self.assertNotIn("PRIVATE",json.dumps(e.observe(e.agents[0])))
        self.assertNotIn("secret-",Path(e.log_path).read_text())
    def test_cooperation(self):
        e=Experiment(config(),self.tmp.name)
        for i,r in enumerate(e.relays):
            e.agents[i].update(x=r["x"],z=r["z"])
        e.apply({i:validate({"action":"hold","target":r["id"]},"symbols") for i,r in enumerate(e.relays)})
        self.assertTrue(e.open)
    def test_signals(self):
        e=Experiment(config(),self.tmp.name)
        e.apply({0:action(signal=[1,3,7])})
        self.assertEqual(e.agents[1]["inbox"][0]["signal"],[1,3,7])
        self.assertEqual(e.metrics["delivered"],4)
        self.assertNotIn("memory",json.dumps(e.snapshot()))
    def test_silence(self):
        e=Experiment(config(control="silenced"),self.tmp.name)
        e.apply({0:action(signal=[1])})
        self.assertEqual(e.agents[1]["inbox"],[])
    def test_seed_and_budget(self):
        e=Experiment(config(budget=1),self.tmp.name,lambda *args: ({"action":"wait"},5))
        f=Experiment(config(),self.tmp.name)
        self.assertEqual(e.resources,f.resources)
        e.step();e.step()
        self.assertTrue(e.finished)
        self.assertEqual(e.metrics["calls"],5)
    def test_manual_challenge_and_seed_zero(self):
        e=Experiment(config(manual=True),self.tmp.name)
        e.challenge("storm")
        e.apply({0:action()})
        self.assertEqual(e.hazard,"storm")
        self.assertEqual(e.agents[0]["health"],96)
        cfg=config();cfg["seed"]=0
        self.assertEqual(Experiment(cfg,self.tmp.name).seed,0)
    def test_combined_movement_and_interaction(self):
        e=Experiment(config(),self.tmp.name)
        a=e.agents[0];a.update(x=0,z=0)
        e.resources=[dict(id="water0",kind="water",x=4,z=0,quantity=3)]
        d=validate({"action":"drink","target":"water0","dx":.8,"dz":0},"symbols")
        e.apply({0:d})
        self.assertEqual(a["x"],4)
        self.assertEqual(e.resources[0]["quantity"],2)
    def test_vision_missing_freezes(self):
        e=Experiment(config(vision=True),self.tmp.name,lambda *args: ({"action":"move","dx":1},5))
        e.step()
        self.assertEqual(e.tick,0)
        self.assertEqual(e.metrics["calls"],0)
if __name__=="__main__": unittest.main()
