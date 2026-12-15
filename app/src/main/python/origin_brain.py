"""ORIGIN: standard-library artificial-life agents.
Hand-designed utility goals and action operators, bounded GOAP search, local
episodic memory and grounded symbol associations. No neural nets, RL, reward
optimization or external inference. A separate uniform random baseline uses
the same visible actuator choices. All world changes go through Experiment.
"""
import collections
import heapq
import itertools
import json
import math
import random
import secrets
import time
from pathlib import Path

KINDS=("water","food","material","relay","shelter","citizen")
CONCEPTS=("water","food","material","relay","shelter","citizen")
DIRECTIONS=[(math.cos(i*math.pi/4),math.sin(i*math.pi/4)) for i in range(8)]
MAX_MEMORY=96
MAX_AGE=160
EPISODE=192

def distance(a,b):
    return math.hypot(a["x"]-b["x"],a["z"]-b["z"])

def command(action="wait",target="",dx=0.,dz=0.,signal=None,gesture=-1):
    return dict(action=action,target=target,dx=float(dx),dz=float(dz),signal=signal or [],gesture=gesture,memory="")

def move_toward(a,b):
    dx,dz=b["x"]-a["x"],b["z"]-a["z"]
    scale=max(5.,math.hypot(dx,dz))
    return command("move",dx=dx/scale,dz=dz/scale)

def plan_search(initial,goal,operators,limit=128):
    """Uniform-cost GOAP over symbolic fact sets. Operators are
    (name, required facts, added facts, removed facts, cost, command).
    Returns the lowest-cost discovered plan within a bounded expansion budget.
    """
    initial=frozenset(initial);goal=frozenset(goal)
    queue=[(0.,0,initial,[])];best={initial:0.};counter=itertools.count(1)
    expanded=0
    while queue and expanded<limit:
        cost,_,state,path=heapq.heappop(queue)
        if cost>best[state]:continue
        if goal<=state:return path,expanded,cost
        expanded+=1
        for op in operators:
            name,requires,adds,removes,price,action=op
            if not requires<=state:continue
            nxt=(state-removes)|adds
            if nxt==state:continue
            total=cost+price
            if total>=best.get(nxt,float("inf")):continue
            best[nxt]=total
            heapq.heappush(queue,(total,next(counter),nxt,path+[op]))
    return None,expanded,float("inf")

class OriginBrain:
    def __init__(self,seed,random_only=False):
        self.rng=random.Random(seed)
        self.random_only=random_only
        self.lexicon={}
        self.memory={}
        self.visits=collections.Counter()
        self.episodes=collections.deque(maxlen=24)
        self.interpreted=0;self.grounded=0;self.inventions=0;self.plans=0;self.expanded=0
        self.last_plan=[];self.last_goal="";self.last_score=0.
        self.last_signal=[];self.last_guess={}
        self.processed=set()
    def reset_world(self):
        self.memory.clear();self.visits.clear();self.episodes.clear();self.processed.clear()
        self.last_plan=[];self.last_goal="";self.last_guess={}
    def observe(self,obs):
        a=obs["self_state"];tick=obs["round"]
        self.visits[(round(a["x"]/8),round(a["z"]/8))]+=1
        visible={o["id"]:dict(o) for o in obs["nearby"]}
        for key,old in list(self.memory.items()):
            if tick-old["seen"]>MAX_AGE or (distance(a,old)<=16 and key not in visible):
                self.memory.pop(key,None)
        for key,o in visible.items():self.memory[key]=dict(o,seen=tick)
        if len(self.memory)>MAX_MEMORY:
            for k in sorted(self.memory,key=lambda k:self.memory[k]["seen"])[:-MAX_MEMORY]:self.memory.pop(k)
        self.episodes.append((tick,round(a["x"],1),round(a["z"],1),obs["previous_result"]))
        return visible
    def associate(self,symbol,concept):
        counts=self.lexicon.setdefault(str(symbol),{})
        counts[concept]=min(999,int(counts.get(concept,0))+1)
        self.grounded+=1
    def interpret(self,obs,visible,learn):
        # Grounding comes from publicly observable physical interaction: the
        # sender must be visible, its last successful interaction target must
        # be visible locally, and the symbol must originate from that round.
        # No simulator-supplied semantic message or shared dictionary.
        peers={p["id"]:p for p in obs["citizens"] if p["alive"]}
        guesses={}
        for m in obs["inbox"]:
            signal=m.get("signal",[])
            if not signal:continue
            sym=signal[0];sender=m.get("from");sent=m.get("round",-1)
            key=(sender,sent,tuple(signal))
            if key in self.processed:continue
            self.processed.add(key)
            if len(self.processed)>256:self.processed={key}
            peer=peers.get(sender)
            if learn and peer and sent==obs["round"] and peer.get("last") in ("drink","eat","gather","hold","share","assist"):
                obj=visible.get(peer.get("last_target"))
                if obj and distance(peer,obj)<=3.1 and obj["kind"] in CONCEPTS:self.associate(sym,obj["kind"])
            counts=self.lexicon.get(str(sym),{})
            if counts:
                ranked=sorted(counts.items(),key=lambda p:(-p[1],p[0]))
                concept,n=ranked[0]
                # Require repeated consistent evidence; a lone guess is not a convention.
                if n>=2 and n/sum(counts.values())>=.67:
                    guesses[concept]=max(guesses.get(concept,0),min(n,8))
                    self.interpreted+=1
        self.last_guess=guesses
        return guesses
    def symbol(self,concept,learn):
        known=[(counts.get(concept,0),int(k)) for k,counts in self.lexicon.items() if counts.get(concept,0)>0]
        if known:
            best=max(n for n,_ in known);return self.rng.choice([s for n,s in known if n==best])
        if not learn:return None
        free=[i for i in range(16) if str(i) not in self.lexicon]
        s=self.rng.choice(free or list(range(16)))
        self.lexicon.setdefault(str(s),{})[concept]=1;self.inventions+=1
        return s
    def operators(self,a,objects,obs):
        facts=set()
        if a["food"]>0:facts.add("carried_food")
        if a["supplies"]>0:facts.add("carried_material")
        ops=[]
        def op(name,pre,adds,removes,cost,action):
            ops.append((name,frozenset(pre),frozenset(adds),frozenset(removes),float(cost),action))
        op("rest",[],["rested"],[],1,command("rest"))
        op("eat inventory",["carried_food"],["fed"],["carried_food"],1,command("eat"))
        locations={"near:"+o["id"] for o in objects}
        for o in objects:
            ident=o["id"];kind=o["kind"];near="near:"+ident;d=distance(a,o)
            if d<=3:facts.add(near)
            else:
                op("approach "+ident,[],[near],locations-{near},max(1,math.ceil((d-2.9)/5)),move_toward(a,o))
            if kind=="water":op("drink "+ident,[near],["hydrated"],[],1,command("drink",ident))
            elif kind=="food":
                op("eat "+ident,[near],["fed"],[],1,command("eat",ident))
                op("collect "+ident,[near],["carried_food"],[],1,command("gather",ident))
            elif kind=="material":op("collect "+ident,[near],["carried_material"],[],1,command("gather",ident))
            elif kind=="relay":op("hold "+ident,[near],["held:"+ident],[],1,command("hold",ident))
            elif kind=="shelter" and obs["shelter_open"]:op("shelter "+ident,[near],["safe"],[],1,command("rest"))
            elif kind=="citizen":
                op("assist "+ident,[near,"carried_material"],["assisted:"+ident],["carried_material"],1,command("assist",ident))
                op("share "+ident,[near,"carried_food"],["shared:"+ident],["carried_food"],1,command("share",ident))
        return facts,ops
    def decide(self,obs,learn=True,gestures=False):
        a=obs["self_state"];visible=self.observe(obs)
        peers=[dict(p,kind="citizen",quantity=1) for p in obs["citizens"] if p["alive"]]
        objects=list(self.memory.values())+peers
        objects=sorted(objects,key=lambda o:(distance(a,o),o["id"]))[:18]
        if self.random_only:
            # Same physical options and bounds, no goals or associations.
            opts=[command(),command("rest")]+[command("move",dx=x,dz=z) for x,z in DIRECTIONS]
            if a["food"]>0:opts.append(command("eat"))
            for o in list(visible.values())+peers:
                opts.append(move_toward(a,o))
                if distance(a,o)<=3:
                    k=o["kind"];ident=o["id"]
                    acts={"water":["drink"],"food":["eat","gather"],"material":["gather"],"relay":["hold"],"shelter":["rest"],"citizen":(["share"] if a["food"] else [])+(["assist"] if a["supplies"] else [])}[k]
                    opts.extend(command(act,ident) for act in acts)
            d=self.rng.choice(opts);d["signal"]=[] if self.rng.randrange(3) else [self.rng.randrange(16)]
            if gestures:d["gesture"]=self.rng.randrange(-1,8)
            self.last_goal="random baseline";self.last_plan=[d["action"]]
            return d
        guesses=self.interpret(obs,visible,learn)
        facts,ops=self.operators(a,objects,obs)
        hazard=obs["hazard"];hot=hazard in ("heat","drought");danger=hazard in ("storm","cold")
        goals=[("hydration",{"hydrated"},max(0,100-a["water"])*1.2+(14 if hot else 0),"water"),
               ("food",{"fed"},max(0,100-a["energy"])*.85,"food"),
               ("rest",{"rested"},max(0,100-a["energy"])*.68,None)]
        if a["food"]<2:goals.append(("food reserve",{"carried_food"},15.,"food"))
        if a["supplies"]<1:goals.append(("material reserve",{"carried_material"},12.,"material"))
        if obs["shelter_open"] and danger:goals.append(("shelter",{"safe"},90.,"shelter"))
        for o in objects:
            if o["kind"]=="relay" and not obs["shelter_open"]:
                occupied=any(distance(p,o)<=3 and p.get("last")=="hold" for p in peers)
                # Prefer vacant relays; no fixed roles or shared coordinator.
                goals.append(("cooperate "+o["id"],{"held:"+o["id"]},(68 if danger else 46)-(40 if occupied else 0),"relay"))
            if o["kind"]=="citizen":
                if o["health"]<75 and a["supplies"]>0:goals.append(("assist "+o["id"],{"assisted:"+o["id"]},42+(75-o["health"])*.6,"citizen"))
                if a["food"]>2:goals.append(("share "+o["id"],{"shared:"+o["id"]},18.,"citizen"))
        options=[]
        for name,goal,utility,concept in goals:
            if goal<=facts:continue
            # A signal can make an already possible goal more salient, not
            # reveal a hidden target or prescribe an action.
            utility+=min(12,guesses.get(concept,0)*2)
            if utility<8:continue
            plan,expanded,cost=plan_search(facts,goal,ops,limit=72)
            self.expanded+=expanded
            if plan:options.append((utility/(1+.19*cost)+self.rng.uniform(-2.5,2.5),name,plan,concept))
        explore=[]
        for dx,dz in DIRECTIONS:
            x=max(-48,min(48,a["x"]+5*dx));z=max(-48,min(48,a["z"]+5*dz))
            if math.hypot(x-a["x"],z-a["z"])<.5:continue
            score=19./(1+self.visits[(round(x/8),round(z/8))]*.4)+self.rng.uniform(0,9)
            explore.append((score,command("move",dx=dx,dz=dz)))
        if explore:
            score,action=max(explore,key=lambda p:p[0])
            options.append((score,"explore",[("explore",None,None,None,1,action)],None))
        if not options:return command()
        score,name,plan,concept=max(options,key=lambda p:p[0])
        d=dict(plan[0][-1]);self.last_goal=name;self.last_score=round(score,2)
        self.last_plan=[op[0] for op in plan];self.plans+=1
        # Invent/reuse a symbol only while acting on a locally grounded concept.
        # The meaning is private; only the integer is sent.
        if concept and d["action"] in ("drink","eat","gather","hold","assist","share") and d["target"] in visible and self.rng.random()<.85:
            sym=self.symbol(concept,learn)
            if sym is not None:d["signal"]=[sym]
        if gestures and d["signal"]:d["gesture"]=self.rng.randrange(8)
        self.last_signal=d["signal"]
        return d
    def export(self):
        return {"lexicon":self.lexicon,"grounded":self.grounded,"inventions":self.inventions}
    def load(self,data):
        clean={}
        for symbol,counts in data.get("lexicon",{}).items():
            if not symbol.isdigit() or not 0<=int(symbol)<16 or not isinstance(counts,dict):continue
            clean[symbol]={k:v for k,v in counts.items() if k in CONCEPTS and type(v) is int and 0<v<=999}
        self.lexicon=clean
        self.grounded=int(data.get("grounded",0));self.inventions=int(data.get("inventions",0))

class OriginLab:
    def __init__(self,cfg,directory,world_factory):
        self.cfg=dict(cfg);self.root=Path(directory);self.root.mkdir(parents=True,exist_ok=True)
        self.factory=world_factory;self.random_only=cfg.get("engine") in ("random","chaos")
        self.seed=int(cfg["seed"]) if cfg.get("seed") is not None else secrets.randbits(48)
        self.run_mode=cfg.get("local_mode","fresh")
        if self.run_mode not in ("fresh","resume","evaluate"):raise ValueError("Invalid mode")
        self.training=not self.random_only and self.run_mode!="evaluate"
        self.genesis=cfg.get("engine") in ("genesis","chaos")
        if self.genesis:
            from genesis_brain import GenesisBrain
            self.brains=[GenesisBrain(self.seed+1009*i,self.random_only) for i in range(5)]
        else:self.brains=[OriginBrain(self.seed+1009*i,self.random_only) for i in range(5)]
        self.checkpoint_path=self.root/("genesis-patterns-v1.json" if self.genesis else "origin-symbols-v1.json")
        self.total=0;self.episode=1;self.completed=0;self.finished=False;self.reason=""
        self.history=[];self.team_gates=0;self.team_deaths=0;self.last_weather=0.;self.cached_weather=None
        self.log_path=self.root/("origin-"+str(time.time_ns())+".jsonl")
        if not self.random_only and self.run_mode!="fresh":self.load()
        self.world=self.new_world()
        self.world.record("origin_start",{"seed":self.seed,"engine":cfg.get("engine"),"settings":self.cfg,"state":self.snapshot()})
    def new_world(self):
        config=dict(self.cfg,seed=self.seed+self.episode-1,rounds=0,budget=1000000,memory="reset",live=False,vision=False,log_rounds=False)
        e=self.factory(config,str(self.root),journal=self.log_path,record_start=False)
        if self.cached_weather:e.weather=dict(self.cached_weather)
        return e
    def load(self):
        if not self.checkpoint_path.exists():raise ValueError("No ORIGIN checkpoint")
        data=json.loads(self.checkpoint_path.read_text())
        if data.get("version")!=1 or len(data.get("brains",[]))!=5:raise ValueError("Invalid ORIGIN checkpoint")
        for brain,item in zip(self.brains,data["brains"]):brain.load(item)
    def save_progress(self):
        if not self.training:return
        temp=self.checkpoint_path.with_suffix(".tmp")
        temp.write_text(json.dumps({"version":1,"brains":[b.export() for b in self.brains]},separators=(",",":")))
        temp.replace(self.checkpoint_path)
    def close(self):self.save_progress()
    def challenge(self,hazard):self.world.challenge(hazard)
    def snapshot(self):
        s=self.world.snapshot();s["world_round"]=s["tick"];s["tick"]=self.total;s["finished"]=self.finished;s["reason"]=self.reason
        # Agreement is an observer statistic, never fed into any brain.
        agreeing=0;compared=0
        for sym in map(str,range(16)):
            best=[]
            for b in self.brains:
                c=b.lexicon.get(sym,{})
                if c and max(c.values())>=2:best.append(max(sorted(c),key=lambda k:c[k]))
            for a,b in itertools.combinations(best,2):compared+=1;agreeing+=int(a==b)
        s["origin"]={"engine":self.cfg.get("engine","origin"),"mode":self.run_mode,
            "episode":self.episode,"completed_episodes":self.completed,"plans":sum(b.plans for b in self.brains),
            "grounded":sum(b.grounded for b in self.brains),"inventions":sum(b.inventions for b in self.brains),
            "interpreted":sum(b.interpreted for b in self.brains),"agreement":round(agreeing/compared,3) if compared else None,
            "agreement_pairs":compared,"team_gates":self.team_gates,"team_deaths":self.team_deaths,
            "checkpoint":self.checkpoint_path.exists(),"training":self.training,"history":self.history[-20:],
            "brains":[{"goal":b.last_goal,"plan":b.last_plan,"utility":b.last_score,"memory":len(b.memory),
                       "symbols":len(b.lexicon),"grounded":b.grounded,"interpretations":b.interpreted,
                       "lexicon":b.lexicon,"patterns":getattr(b,"patterns",0),"hypotheses":len(getattr(b,"models",{}))} for b in self.brains]}
        return s
    def one(self,log=True):
        if self.finished:return
        e=self.world
        if self.cfg.get("live") and time.monotonic()-self.last_weather>300:
            e.cfg["live"]=True;e.refresh_weather();e.cfg["live"]=False
            self.cached_weather=dict(e.weather);self.last_weather=time.monotonic()
        before=[(a["alive"],a["generation"]) for a in e.agents];old_gate=e.open
        obs=[e.observe(a) for a in e.agents]
        decisions={}
        for i,a in enumerate(e.agents):
            if not a["alive"]:continue
            decisions[i]=self.brains[i].decide(obs[i],self.training,self.cfg.get("mode")=="gestures")
            a["status"]="random" if self.random_only else "symbolic"
        e.apply(decisions);self.total+=1
        if self.genesis:
            e.record("genesis_event",{"total":self.total,"actions":decisions,"messages":e.messages,"agents":[{k:a[k] for k in ("id","x","z","health","water","energy","alive","last")} for a in e.agents],"hazard":e.hazard})
        if e.open and not old_gate:self.team_gates+=1
        for i,a in enumerate(e.agents):
            if before[i][0] and (not a["alive"] or a["generation"]!=before[i][1]):
                self.team_deaths+=1
                self.brains[i].reset_world()
        episode_end=e.tick>=EPISODE or not any(a["alive"] for a in e.agents)
        limit=int(self.cfg.get("rounds",0));limit_end=limit>0 and self.total>=limit
        if episode_end or limit_end:
            self.completed+=1
            item={"episode":self.episode,"rounds":e.tick,"survivors":sum(a["alive"] for a in e.agents),"gate":e.open}
            self.history.append(item);self.history=self.history[-100:]
            e.record("origin_episode",item);self.save_progress()
            if limit_end:self.finished=True;self.reason="Round limit reached"
        if log or self.total%32==0 or episode_end or limit_end:
            e.record("origin_round",{"total":self.total,"actions":decisions,"state":self.snapshot()})
        if episode_end and not self.finished:
            self.episode+=1
            for b in self.brains:b.reset_world()
            self.world=self.new_world()
            e.record("episode_reset",{"episode":self.episode})
    def step(self,images=None):self.one();return self.snapshot()
    def batch(self,n):
        for _ in range(max(1,min(128,int(n)))):
            if self.finished:break
            self.one(log=False)
        return self.snapshot()
