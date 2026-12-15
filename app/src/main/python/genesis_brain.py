"""GENESIS: generic episodic prediction, stochastic exploration, no lexicon.
Primitive emissions are actuators, not semantic messages. No communication reward.
"""
import collections
import math
from origin_brain import OriginBrain, command, move_toward, distance, DIRECTIONS

class GenesisBrain(OriginBrain):
    def __init__(self,seed,random_only=False):
        super().__init__(seed,random_only)
        self.models={}
        self.pending=None
        self.patterns=0
        self.emissions=set()
    def reset_world(self):
        super().reset_world()
        self.pending=None
    def features(self,obs):
        a=obs["self_state"]
        f=["base","water:"+str(int(a["water"]//25)),"energy:"+str(int(a["energy"]//25)),
           "health:"+str(int(a["health"]//25)),"hazard:"+obs["hazard"]]
        f += ["near:"+o["kind"] for o in obs["nearby"] if distance(a,o)<8]
        f += ["pose:"+str(p["pose"]) for p in obs["citizens"] if p["pose"]>=0]
        f += ["pulse:"+",".join(map(str,m["signal"])) for m in obs["inbox"]]
        return sorted(set(f))[:48]
    def decide(self,obs,learn=True,gestures=False):
        a=obs["self_state"]; visible=self.observe(obs); f=self.features(obs)
        now=[a[k] for k in ("health","water","energy","food","supplies")]
        if self.pending and learn and not self.random_only:
            old,keys,act=self.pending
            delta=[n-p for n,p in zip(now,old)]
            for key in keys:
                key=key+"|"+act
                n,s=self.models.get(key,[0,[0.]*5])
                self.models[key]=[n+1,[x+y for x,y in zip(s,delta)]]
            self.patterns+=1
            if len(self.models)>12000:
                self.models.pop(next(iter(self.models)))
        opts=[(command("rest"),"rest"),(command(),"wait")]
        opts += [(command("move",dx=x,dz=z),"move") for x,z in DIRECTIONS]
        if a["food"]:opts.append((command("eat"),"eat:inventory"))
        peers=[dict(p,kind="citizen") for p in obs["citizens"] if p["alive"]]
        for obj in list(self.memory.values())+peers:
            kind=obj["kind"];d=distance(a,obj)
            if d>2.9:opts.append((move_toward(a,obj),"approach:"+kind))
            else:
                acts={"water":["drink"],"food":["eat","gather"],"material":["gather"],"relay":["hold"],"shelter":["rest"],"citizen":(["share"] if a["food"] else [])+(["assist"] if a["supplies"] else [])}[kind]
                opts += [(command(act,obj["id"] if act!="rest" else ""),act+":"+kind) for act in acts]
        weights=[2.,(100-a["water"])/35.,(100-a["energy"])/55.,.25,.1]
        def score(item):
            d,act=item
            estimates=[self.models[key+"|"+act] for key in f if key+"|"+act in self.models]
            n=sum(x[0] for x in estimates)
            value=sum(sum(w*v for w,v in zip(weights,x[1])) for x in estimates)/max(1,n)
            # Physical survival priors only; no signal or relay semantics.
            if act in ("drink:water","approach:water"):value+=(100-a["water"])*(.8 if act.startswith("drink") else .35)
            if act=="rest":value+=(100-a["energy"])*.22
            if act.startswith("eat"):value+=(100-a["energy"])*.35
            if act=="approach:shelter" and obs["hazard"] in ("storm","cold"):value+=18
            if act=="move":
                cell=(round((a["x"]+5*d["dx"])/8),round((a["z"]+5*d["dz"])/8))
                value+=12/(1+self.visits[cell])
            return value+ self.rng.uniform(0,12)
        d,act=self.rng.choice(opts) if self.random_only or self.rng.random()<.22 else max(opts,key=score)
        # Arbitrary variable-length pulses, independent of resource/action type.
        if self.rng.random()<.28:
            d["signal"]=[self.rng.randrange(16) for _ in range(self.rng.randint(1,6))]
            self.emissions.add(tuple(d["signal"]))
        if gestures and self.rng.random()<.25:d["gesture"]=self.rng.randrange(8)
        self.pending=(now,f,act);self.plans+=1
        self.last_goal="random exploration" if self.random_only else "general prediction"
        self.last_plan=[act];self.last_signal=d["signal"]
        return d
    def export(self):
        return {"models":self.models,"patterns":self.patterns}
    def load(self,data):
        self.models={k:v for k,v in list(data.get("models",{}).items())[:12000] if isinstance(k,str) and isinstance(v,list) and len(v)==2 and isinstance(v[0],int) and v[0]>0 and isinstance(v[1],list) and len(v[1])==5 and all(isinstance(x,(int,float)) and math.isfinite(x) for x in v[1])}
        self.patterns=int(data.get("patterns",0))
