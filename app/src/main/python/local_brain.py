"""Five independent trainable policies. NumPy only, no pretrained weights.
PPO uses clipped joint categorical likelihood, GAE, Adam and a tanh recurrent
state. Recurrent gradients are truncated at one transition (stored state).
The simulator provides actuator feasibility, not policy decisions.
"""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
os.environ.setdefault("OMP_NUM_THREADS","1")
import numpy as np
import math
import time
from pathlib import Path

INPUT=224
HIDDEN=128
REC=96
SLOTS=12
ACT=11+SLOTS*3
SIGNAL=17
GESTURE=9
OUT=ACT+SIGNAL+GESTURE+1
PARAMS=INPUT*HIDDEN+HIDDEN+HIDDEN*REC+REC*REC+REC+REC*OUT+OUT
KINDS=("food","water","material","relay","shelter","citizen")
HAZARDS=("clear","storm","heat","cold","drought")
DIRECTIONS=[(math.cos(i*math.pi/4),math.sin(i*math.pi/4)) for i in range(8)]
GAMMA=.99
LAMBDA=.95
CLIP=.2
LR=.0003
ROLLOUT=128

def softmax(logits,mask):
    z=np.where(mask,logits,-1e9)
    e=np.exp(z-z.max(axis=-1,keepdims=True))*mask
    return e/e.sum(axis=-1,keepdims=True)

def categorical(p,rng):
    return int(rng.choice(len(p),p=p.astype(np.float64)/float(np.sum(p.astype(np.float64)))))

def encode(obs,gestures=False):
    a=obs["self_state"]; w=obs["weather"]
    objects=[dict(o) for o in obs["nearby"]]
    objects.extend(dict(o,kind="citizen",quantity=1) for o in obs["citizens"] if o["alive"])
    # Stable local object slots, based on distance; the policy chooses the slot.
    objects.sort(key=lambda o:(math.hypot(o["x"]-a["x"],o["z"]-a["z"]),o["id"]))
    objects=objects[:SLOTS]
    x=np.zeros(INPUT,np.float32)
    x[:14]=[a["x"]/48,a["z"]/48,a["health"]/100,a["energy"]/100,a["water"]/100,
            min(a["food"],5)/5,min(a["supplies"],5)/5,float(obs["shelter_open"]),
            np.clip(w.get("temperature",22)/50,-1,1),min(w.get("wind",0)/80,1),
            min(w.get("rain",0)/20,1),float(str(obs["previous_result"]).startswith("failed")),
            min(obs["round"]/128,1),len(objects)/SLOTS]
    if obs["hazard"] in HAZARDS:x[14+HAZARDS.index(obs["hazard"])]=1
    mask=np.zeros(OUT-1,bool); mask[:11]=True; mask[2]=a["food"]>0
    # Numeric communication has no semantic mapping. One symbol or silence.
    mask[ACT:ACT+SIGNAL]=True
    mask[ACT+SIGNAL]=True
    if gestures:mask[ACT+SIGNAL:]=True
    for i,o in enumerate(objects):
        at=19+10*i
        k=KINDS.index(o["kind"])
        x[at+k]=1
        dx,dz=o["x"]-a["x"],o["z"]-a["z"]
        x[at+6:at+10]=[dx/16,dz/16,min(o.get("quantity",1),6)/6,o.get("health",100)/100]
        d=math.hypot(dx,dz)
        j=11+3*i
        mask[j]=d>.4
        if d<=3:
            mask[j+1]=(o["kind"] in ("water","food","material","relay") or
                       (o["kind"]=="citizen" and a["food"]>0))
            mask[j+2]=(o["kind"]=="food" or (o["kind"]=="citizen" and a["supplies"]>0))
    offset=19+10*SLOTS
    for i in range(5):x[offset+17*i+16]=1
    for m in obs["inbox"]:
        try:
            sender=int(m["from"][1:])-1
            sig=m["signal"][-1]
            if 0<=sender<5 and 0<=sig<16:
                x[offset+17*sender:offset+17*(sender+1)]=0
                x[offset+17*sender+sig]=1
        except (IndexError,KeyError,TypeError,ValueError):pass
    return x,mask,objects

def decode(a,objects,choice,sig,gesture):
    action=dict(action="wait",dx=0.,dz=0.,target="",signal=[] if sig==16 else [int(sig)],
                gesture=int(gesture)-1,memory="")
    if choice==1:action["action"]="rest"
    elif choice==2:action["action"]="eat"
    elif 3<=choice<11:
        action["action"]="move";action["dx"],action["dz"]=DIRECTIONS[choice-3]
    elif choice>=11:
        slot,variant=divmod(choice-11,3);o=objects[slot]
        if variant==0:
            # This is a selected movement actuator, not automatic target selection.
            dx,dz=o["x"]-a["x"],o["z"]-a["z"]
            scale=max(5,math.hypot(dx,dz))
            action.update(action="move",dx=dx/scale,dz=dz/scale)
        else:
            kind=o["kind"]
            command={"water":"drink","food":"eat","material":"gather","relay":"hold","citizen":"share"}[kind] if variant==1 else ("gather" if kind=="food" else "assist")
            action.update(action=command,target=o["id"])
    return action

class Policy:
    def __init__(self,seed):
        self.rng=np.random.default_rng(seed)
        def weight(i,o,scale=1):
            return (self.rng.standard_normal((i,o))*scale/math.sqrt(i)).astype(np.float32)
        self.p={"w1":weight(INPUT,HIDDEN),"b1":np.zeros(HIDDEN,np.float32),
                "wx":weight(HIDDEN,REC),"wh":weight(REC,REC,.65),"bh":np.zeros(REC,np.float32),
                "wo":weight(REC,OUT,.12),"bo":np.zeros(OUT,np.float32)}
        self.h=np.zeros(REC,np.float32)
        self.m={k:np.zeros_like(v) for k,v in self.p.items()}
        self.v={k:np.zeros_like(v) for k,v in self.p.items()}
        self.t=0;self.buffer=[];self.updates=0;self.loss=0.;self.reward=0.
    def reset(self):
        self.h.fill(0)
    def forward(self,x,h):
        p=self.p
        z=np.tanh(x@p["w1"]+p["b1"])
        nh=np.tanh(z@p["wx"]+h@p["wh"]+p["bh"])
        return z,nh,nh@p["wo"]+p["bo"]
    def heads(self,y,mask):
        return [softmax(y[...,lo:hi],mask[...,lo:hi]) for lo,hi in ((0,ACT),(ACT,ACT+SIGNAL),(ACT+SIGNAL,OUT-1))]
    def decide(self,obs,gestures,training):
        x,mask,objects=encode(obs,gestures)
        previous=self.h.copy()
        _,self.h,y=self.forward(x,previous)
        probs=self.heads(y,mask)
        choices=[categorical(p,self.rng) for p in probs]
        logp=sum(math.log(max(float(p[k]),1e-12)) for p,k in zip(probs,choices))
        transition={"x":x,"h":previous,"mask":mask,"choices":choices,"logp":logp,"value":float(y[-1])}
        return decode(obs["self_state"],objects,*choices),transition
    def value(self,obs,gestures):
        x,_,_=encode(obs,gestures)
        return float(self.forward(x,self.h)[2][-1])
    def add(self,tr,reward,done):
        self.reward+=reward
        self.buffer.append(dict(tr,reward=float(reward),done=bool(done)))
    def update(self,bootstrap=0.):
        if not self.buffer:return
        rows=self.buffer;self.buffer=[]
        n=len(rows)
        adv=np.zeros(n,np.float32);last=0.;nv=bootstrap
        for i in reversed(range(n)):
            r=rows[i];continuing=1.-float(r["done"])
            delta=r["reward"]+GAMMA*nv*continuing-r["value"]
            last=delta+GAMMA*LAMBDA*continuing*last;adv[i]=last;nv=r["value"]
        returns=adv+np.array([r["value"] for r in rows],np.float32)
        adv=(adv-adv.mean())/(adv.std()+1e-6) if n>1 else adv
        x=np.stack([r["x"] for r in rows]);h=np.stack([r["h"] for r in rows])
        mask=np.stack([r["mask"] for r in rows]);chosen=np.array([r["choices"] for r in rows])
        old=np.array([r["logp"] for r in rows],np.float32)
        for epoch in range(3):
            perm=self.rng.permutation(n)
            for start in range(0,n,64):
                ids=perm[start:start+64];xx=x[ids];hh=h[ids];mm=mask[ids];cc=chosen[ids]
                z,nh,y=self.forward(xx,hh);ps=self.heads(y,mm);batch=len(ids);idx=np.arange(batch)
                lp=sum(np.log(np.maximum(p[idx,cc[:,i]],1e-12)) for i,p in enumerate(ps))
                ratio=np.exp(np.clip(lp-old[ids],-15,15));aa=adv[ids]
                active=~(((aa>=0)&(ratio>1+CLIP))|((aa<0)&(ratio<1-CLIP)))
                dlp=-aa*ratio*active/batch
                dy=np.zeros_like(y)
                for i,(lo,hi) in enumerate(((0,ACT),(ACT,ACT+SIGNAL),(ACT+SIGNAL,OUT-1))):
                    p=ps[i];one=np.zeros_like(p);one[idx,cc[:,i]]=1
                    logp=np.log(np.maximum(p,1e-12));ent=(p*logp).sum(1,keepdims=True)
                    dy[:,lo:hi]=dlp[:,None]*(one-p)+.01*p*(logp-ent)/batch
                error=y[:,-1]-returns[ids]
                dy[:,-1]=.5*np.clip(error,-10,10)/batch
                p=self.p
                dn=(dy@p["wo"].T)*(1-nh*nh)
                dz=(dn@p["wx"].T)*(1-z*z)
                g={"wo":nh.T@dy,"bo":dy.sum(0),"wx":z.T@dn,"wh":hh.T@dn,"bh":dn.sum(0),
                   "w1":xx.T@dz,"b1":dz.sum(0)}
                norm=math.sqrt(sum(float(np.sum(v*v)) for v in g.values()))
                scale=min(1.,.5/max(norm,1e-8));self.t+=1
                for k in p:
                    grad=g[k]*scale
                    self.m[k]=.9*self.m[k]+.1*grad
                    self.v[k]=.999*self.v[k]+.001*grad*grad
                    p[k]-=LR*(self.m[k]/(1-.9**self.t))/(np.sqrt(self.v[k]/(1-.999**self.t))+1e-8)
                self.loss=float(-np.minimum(ratio*aa,np.clip(ratio,1-CLIP,1+CLIP)*aa).mean()+.25*np.mean(error*error))
        self.updates+=1

class LocalLab:
    def __init__(self,cfg,directory,world_factory):
        self.cfg=dict(cfg);self.root=Path(directory);self.root.mkdir(parents=True,exist_ok=True)
        self.factory=world_factory
        self.seed=int(cfg["seed"]) if cfg.get("seed") is not None else int.from_bytes(os.urandom(6),"big")
        self.run_mode=cfg.get("local_mode","fresh")
        if self.run_mode not in ("fresh","resume","evaluate"):raise ValueError("Invalid local mode")
        self.training=self.run_mode!="evaluate"
        self.gestures=cfg.get("mode")=="gestures"
        self.policies=[Policy((self.seed+i*1009)%(2**63)) for i in range(5)]
        self.checkpoint_path=self.root/"local-policy-v1.npz"
        self.total=0;self.episode=1;self.completed=0;self.finished=False;self.reason=""
        self.history=[];self.episode_rewards=[0.]*5;self.last_rewards=[0.]*5
        self.team_gates=0;self.team_deaths=0;self.last_weather=0.;self.cached_weather=None
        self.log_path=self.root/("local-"+str(time.time_ns())+".jsonl")
        if self.run_mode!="fresh":self.load()
        self.world=self.new_world()
        self.world.record("local_start",{"architecture":"independent recurrent PPO, one-step truncated gradients",
          "parameters_per_agent":PARAMS,"seed":self.seed,"mode":self.run_mode,"settings":self.cfg,"state":self.snapshot()})
    def new_world(self):
        config=dict(self.cfg,engine="local",seed=self.seed+self.episode-1,rounds=0,budget=1000000,
                    memory="reset",live=False,vision=False,log_rounds=False)
        e=self.factory(config,str(self.root),journal=self.log_path,record_start=False)
        if self.cached_weather:e.weather=dict(self.cached_weather)
        return e
    def save(self):
        if not self.training:return
        arrays={"version":np.array([1]),"total":np.array([self.total]),"episodes":np.array([self.completed])}
        for i,p in enumerate(self.policies):
            arrays["t"+str(i)]=np.array([p.t,p.updates])
            for k,v in p.p.items():
                arrays[f"p{i}_{k}"]=v
                arrays[f"m{i}_{k}"]=p.m[k]
                arrays[f"v{i}_{k}"]=p.v[k]
        temp=self.checkpoint_path.with_suffix(".tmp")
        with temp.open("wb") as out:np.savez_compressed(out,**arrays)
        temp.replace(self.checkpoint_path)
    def load(self):
        if not self.checkpoint_path.exists():raise ValueError("No trained checkpoint; choose Fresh training first")
        with np.load(self.checkpoint_path,allow_pickle=False) as data:
            if int(data["version"][0])!=1:raise ValueError("Incompatible checkpoint")
            for i,p in enumerate(self.policies):
                for k in p.p:
                    for prefix,target in (("p",p.p),("m",p.m),("v",p.v)):
                        a=data[f"{prefix}{i}_{k}"]
                        if a.shape!=target[k].shape or not np.isfinite(a).all():raise ValueError("Invalid checkpoint")
                        target[k][...]=a
                p.t,p.updates=map(int,data["t"+str(i)])
    def snapshot(self):
        s=self.world.snapshot()
        s["world_round"]=s["tick"];s["tick"]=self.total;s["finished"]=self.finished;s["reason"]=self.reason
        s["learning"]={"mode":self.run_mode,"episode":self.episode,"completed_episodes":self.completed,
            "parameters":PARAMS,"updates":sum(p.updates for p in self.policies),
            "mean_reward":round(sum(self.episode_rewards)/5,3),"last_reward":round(sum(self.last_rewards)/5,3),
            "reward_history":self.history[-24:],"team_gates":self.team_gates,"team_deaths":self.team_deaths,
            "checkpoint":self.checkpoint_path.exists(),"training":self.training}
        return s
    def challenge(self,hazard):
        self.world.challenge(hazard)
    def one(self,log=True):
        if self.finished:return
        e=self.world
        if self.cfg.get("live") and time.monotonic()-self.last_weather>300:
            e.cfg["live"]=True;e.refresh_weather();e.cfg["live"]=False
            self.cached_weather=dict(e.weather);self.last_weather=time.monotonic()
        decisions={};trans={};before={};old_gate=e.open;old_assists=e.metrics["assists"];old_shares=e.metrics["shares"]
        for i,a in enumerate(e.agents):
            if not a["alive"]:continue
            before[i]=dict(a)
            decisions[i],trans[i]=self.policies[i].decide(e.observe(a),self.gestures,self.training)
            a["status"]="learning" if self.training else "evaluating"
        e.apply(decisions)
        self.total+=1
        new_gate=e.open and not old_gate
        if new_gate:self.team_gates+=1
        team=12. if new_gate else 0.
        team+=.5*((e.metrics["assists"]-old_assists)+(e.metrics["shares"]-old_shares))
        episode_end=e.tick>=128 or not any(a["alive"] for a in e.agents)
        limit=int(self.cfg.get("rounds",0))
        limit_end=limit>0 and self.total>=limit
        for i,d in decisions.items():
            a=e.agents[i];old=before[i]
            died=not a["alive"] or a["generation"]!=old["generation"]
            if died:self.team_deaths+=1
            r=-.035+team
            if died:r-=8.
            else:
                r+=.045*(a["health"]-old["health"])+.012*(a["energy"]-old["energy"])+.025*(a["water"]-old["water"])
                # Successful useful interactions, never a reward for sending a signal.
                if not str(a["last"]).startswith("failed") and d["action"] in ("drink","eat","gather","assist","share"):r+=.12
                if str(a["last"]).startswith("failed"):r-=.08
            if episode_end and a["alive"] and not died:r+=1.
            self.episode_rewards[i]+=r
            self.last_rewards[i]=r
            p=self.policies[i]
            if self.training:
                p.add(trans[i],r,died or episode_end or limit_end)
                if len(p.buffer)>=ROLLOUT or died or episode_end or limit_end:
                    bootstrap=0. if died or episode_end or limit_end else p.value(e.observe(a),self.gestures)
                    p.update(bootstrap)
            if died:p.reset()
        if episode_end or limit_end:
            if self.training:
                for p in self.policies:p.update(0.)
            self.completed+=1
            item={"episode":self.episode,"rounds":e.tick,"mean_reward":round(sum(self.episode_rewards)/5,3),
                  "survivors":sum(a["alive"] for a in e.agents),"gate":e.open}
            self.history.append(item);self.history=self.history[-100:]
            e.record("episode",item)
            self.save()
            if limit_end:self.finished=True;self.reason="Training round limit reached"
        if log or self.total%32==0 or episode_end or limit_end:
            e.record("local_round",{"total":self.total,"actions":decisions,"rewards":self.last_rewards,"state":self.snapshot()})
        if episode_end and not self.finished:
            self.episode+=1
            self.episode_rewards=[0.]*5
            for p in self.policies:p.reset()
            self.world=self.new_world()
            e.record("episode_reset",{"episode":self.episode,"seed":self.seed+self.episode-1})
    def step(self,images=None):
        self.one();return self.snapshot()
    def batch(self,n):
        for _ in range(max(1,min(int(n),128))):
            if self.finished:break
            self.one(log=False)
        return self.snapshot()
    def save_progress(self):
        if self.training:
            for i,p in enumerate(self.policies):
                a=self.world.agents[i]
                if p.buffer:p.update(p.value(self.world.observe(a),self.gestures) if a["alive"] else 0.)
            self.save()

    def close(self):
        self.save_progress()
