import sys,tempfile,unittest,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app/src/main/python"))
from neuralis import Experiment
from origin_brain import OriginLab,OriginBrain,plan_search,command

def cfg(**kw):return dict(dict(engine="origin",seed=7,random=False,live=False,rounds=0,mode="symbols",local_mode="fresh"),**kw)
def op(name,pre,add,cost):return (name,frozenset(pre),frozenset(add),frozenset(),cost,command())
class OriginTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory()
    def tearDown(self):self.tmp.cleanup()
    def test_search(self):
        p,n,c=plan_search(set(),{"done"},[op("expensive",[],["done"],8),op("first",[],["near"],1),op("second",["near"],["done"],2)])
        self.assertEqual([x[0] for x in p],["first","second"]);self.assertEqual(c,3)
    def test_independent_and_offline(self):
        lab=OriginLab(cfg(rounds=12),self.tmp.name,Experiment)
        self.assertTrue(all(not b.lexicon for b in lab.brains))
        lab.brains[0].associate(3,"food")
        self.assertFalse(lab.brains[1].lexicon)
        s=lab.batch(12)
        self.assertEqual(s["tick"],12);self.assertEqual(s["metrics"]["calls"],0)
        self.assertGreater(s["origin"]["plans"],0);self.assertTrue(s["finished"])
    def test_grounding_needs_visible_evidence(self):
        b=OriginBrain(1)
        obs={"round":1,"inbox":[{"from":"a2","signal":[7],"round":1}],"citizens":[{"id":"a2","alive":True,"x":0,"z":0,"last":"drink","last_target":"water0"}]}
        b.interpret(obs,{},True);self.assertFalse(b.lexicon)
        visible={"water0":{"id":"water0","kind":"water","x":0,"z":1}}
        for tick in (2,3):
            obs["round"]=tick;obs["inbox"][0]["round"]=tick
            b.interpret(obs,visible,True)
        self.assertEqual(b.lexicon["7"]["water"],2)
        self.assertIn("water",b.last_guess)
    def test_checkpoint_frozen(self):
        a=OriginLab(cfg(),self.tmp.name,Experiment);a.brains[0].associate(5,"relay");a.close()
        b=OriginLab(cfg(local_mode="evaluate",rounds=5),self.tmp.name,Experiment)
        saved=copy.deepcopy(b.brains[0].lexicon);b.batch(5);b.close()
        self.assertEqual(saved,b.brains[0].lexicon)
    def test_random_baseline(self):
        a=OriginLab(cfg(engine="random",rounds=6),self.tmp.name,Experiment)
        s=a.batch(6);self.assertEqual(s["origin"]["plans"],0);self.assertEqual(s["origin"]["grounded"],0)
        self.assertFalse(a.checkpoint_path.exists())
    def test_seed(self):
        a=OriginLab(cfg(),self.tmp.name,Experiment);b=OriginLab(cfg(),self.tmp.name,Experiment)
        self.assertEqual(a.batch(4)["agents"],b.batch(4)["agents"])
if __name__=="__main__":unittest.main()
