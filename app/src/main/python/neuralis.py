"""Authoritative experiment engine. No model-free decision fallback."""
import base64
import concurrent.futures
import json
import math
import os
import random
import re
import secrets
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import certifi
    TLS = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    TLS = ssl.create_default_context()

API = "https://generativelanguage.googleapis.com/v1beta/"
ACTIONS = ("wait", "move", "drink", "eat", "gather", "share", "hold", "rest", "assist")
MODEL = re.compile(r"(?:models/)?[a-zA-Z0-9][a-zA-Z0-9._-]{0,100}\Z")
SYSTEM = """You control ONE virtual citizen in a survival research experiment.
You have only your local observation, own private memory and received signals.
Other citizens are independent agents. Coordinate to survive and open the
shared storm shelter. The interface is not a shared language. You may ONLY
communicate via the unassigned signal numbers 0-15, and when enabled via an
unassigned pose number 0-7. Never send natural language, letters, character
codes, or encodings of existing languages. Discover conventions through
interaction. Private memory is yours only. Action JSON fields are actuators,
not messages. No tools outside this world. One action per round. For a targeted interaction, dx/dz may move first, then the interaction executes if in range. Return only
a JSON object with action, dx, dz, target, signal, gesture, memory.
dx,dz are direction components -1..1; target is observed object/agent ID
or empty. signal is a list of up to 6 integers. gesture is -1 (none)
or 0..7 when enabled. memory is a short private reminder (max 500 chars).
Do not invent observed facts. Each round has a cost; stay alive.
hold requires standing near a relay; all three relays must be held in the
same round to open shelter. You can see only nearby resources and citizens.
"""

def request(url, key=None, body=None, timeout=20):
    headers = {"Accept": "application/json"}
    if key:
        headers["x-goog-api-key"] = key
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, headers=headers, data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(req, timeout=timeout, context=TLS) as response:
        return json.loads(response.read(4_000_000))

def model_name(name):
    if not isinstance(name, str) or not MODEL.fullmatch(name):
        raise ValueError("Invalid model ID")
    return name.removeprefix("models/")

def list_models(key):
    found, token = [], ""
    for _ in range(8):
        suffix = "?pageSize=100" + ("&pageToken=" + urllib.parse.quote(token) if token else "")
        data = request(API + "models" + suffix, key)
        found.extend(x["name"].removeprefix("models/") for x in data.get("models", [])
                     if "generateContent" in x.get("supportedGenerationMethods", []) and x.get("name", "").startswith("models/"))
        token = data.get("nextPageToken", "")
        if not token:
            break
    return json.dumps(sorted(set(found)))

def finite(v):
    return type(v) in (int, float) and math.isfinite(v)

def validate(raw, mode):
    if not isinstance(raw, dict) or raw.get("action") not in ACTIONS:
        raise ValueError("Invalid action")
    if set(raw) - {"action", "dx", "dz", "target", "signal", "gesture", "memory"}:
        raise ValueError("Unknown action fields")
    dx, dz = raw.get("dx", 0), raw.get("dz", 0)
    if not all(finite(v) and -1 <= v <= 1 for v in (dx, dz)):
        raise ValueError("Invalid movement")
    signal = raw.get("signal", [])
    if not isinstance(signal, list) or len(signal) > 6 or any(type(n) is not int or not 0 <= n <= 15 for n in signal):
        raise ValueError("Invalid signal")
    pose = raw.get("gesture", -1)
    if type(pose) is not int or pose not in range(-1, 8) or (mode == "symbols" and pose != -1):
        raise ValueError("Invalid gesture")
    target, memory = raw.get("target", ""), raw.get("memory", "")
    if not isinstance(target, str) or len(target) > 40 or not isinstance(memory, str) or len(memory) > 500:
        raise ValueError("Invalid target or memory")
    if target and not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", target):
        raise ValueError("Invalid target")
    if raw["action"] not in ("gather", "share", "hold", "assist", "drink", "eat"):
        target = ""
    return dict(action=raw["action"], dx=dx, dz=dz, target=target, signal=signal, gesture=pose, memory=memory)

def gemini(key, model, obs, image=None):
    parts = [{"text": json.dumps(obs, separators=(",", ":"))}]
    if image:
        if len(image) > 220000:
            raise ValueError("Vision image exceeds budget")
        base64.b64decode(image, validate=True)
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": image}})
    body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 1024}}
    result = request(API + "models/" + model_name(model) + ":generateContent", key, body, 25)
    candidate = result.get("candidates", [{}])[0]
    text = "".join(p.get("text", "") for p in candidate.get("content", {}).get("parts", []) if not p.get("thought", False))
    if not text or candidate.get("finishReason") not in (None, "STOP"):
        raise ValueError("Model did not return a complete action")
    return json.loads(text), result.get("usageMetadata", {}).get("totalTokenCount", 0)

def dist(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])

def clamp(v, lo=0, hi=100):
    return max(lo, min(hi, v))

class Experiment:
    def __init__(self, cfg, directory, brain=gemini, journal=None, record_start=True):
        self.cfg = cfg
        self.brain = brain
        self.seed = int(cfg["seed"]) if cfg.get("seed") is not None else secrets.randbits(48)
        self.rng = random.Random(self.seed)
        self.root = Path(directory)
        self.root.mkdir(parents=True, exist_ok=True)
        self.run_id = str(time.time_ns())
        self.log_path = journal or self.root / ("run-" + self.run_id + ".jsonl")
        self.tick = 0
        self.agents = []
        self.weather = {"source": "procedural", "temperature": 22, "rain": 0, "wind": 5}
        self.hazard = "clear"
        self.manual_next = False
        self.open = False
        self.finished = False
        self.reason = ""
        self.metrics = dict(calls=0, tokens=0, rejected=0, signals=0, delivered=0, gate_openings=0, deaths=0, assists=0, shares=0)
        self.messages = []
        self.recent = []
        self.vocab = set()
        self.resources = []
        self.relays = [{"id": "relay" + str(i+1), "x": x, "z": z, "kind": "relay"} for i,(x,z) in enumerate([(-22,-5),(22,-5),(0,23)])]
        self.shelter = {"id": "shelter", "kind": "shelter", "x": 0, "z": -23}
        if cfg.get("engine") in ("local","origin","random","genesis","chaos"):
            self.models = [cfg["engine"]]*5
        else:
            keys = cfg["keys"]
            if len(keys) != 5 or any(not isinstance(k, str) or not k.strip() for k in keys) or len(set(keys)) != 5:
                raise ValueError("Five distinct API keys required")
            if len(cfg["models"]) != 5:
                raise ValueError("Five models required")
            self.models = [model_name(m) for m in cfg["models"]]
        for i in range(5):
            a = self.spawn(i, 1)
            if cfg.get("memory") == "persistent":
                try:
                    a["memory"] = (self.root / ("memory-"+str(i)+".txt")).read_text()[:500]
                except OSError:
                    pass
            self.agents.append(a)
        for kind, n in (("food", 12), ("water", 10), ("material", 8)):
            for i in range(n):
                self.resources.append(dict(id=kind+str(i), kind=kind, x=round(self.rng.uniform(-44,44),2),
                                           z=round(self.rng.uniform(-44,44),2), quantity=self.rng.randint(2,6)))
        if record_start: self.record("start", {"seed": self.seed, "models": self.models,
                              "settings": {k:v for k,v in cfg.items() if k not in ("keys", "models")}, "state": self.snapshot()})

    def spawn(self, i, gen, old=None):
        x,z = (self.rng.uniform(-42,42),self.rng.uniform(-42,42)) if self.cfg.get("engine") in ("genesis","chaos") else [(-18,0),(18,0),(0,18),(-8,-12),(9,-12)][i]
        return dict(id="a"+str(i+1), x=x+self.rng.uniform(-2,2), z=z+self.rng.uniform(-2,2),
                    health=100, energy=75, water=75, food=2, supplies=0, alive=True, generation=gen,
                    memory="", inbox=[], last="ready", pose=-1, calls=old["calls"] if old else 0,
                    retry=0, status="ready")

    def record(self, kind, payload):
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"type":kind, "tick":self.tick, "time":time.time(), **payload}, ensure_ascii=False)+"\n")

    def refresh_weather(self):
        if not self.cfg.get("live"):
            return
        try:
            lat,lon = float(self.cfg.get("lat",20)),float(self.cfg.get("lon",77))
            if not -90 <= lat <= 90 or not -180 <= lon <= 180:
                raise ValueError("Coordinates")
            query = urllib.parse.urlencode({"latitude":lat,"longitude":lon,
                "current":"temperature_2m,precipitation,wind_speed_10m","timezone":"auto"})
            w = request("https://api.open-meteo.com/v1/forecast?"+query, timeout=8)["current"]
            self.weather = dict(source="Open-Meteo", temperature=w["temperature_2m"],
                                rain=w["precipitation"], wind=w["wind_speed_10m"], observed=w["time"])
        except Exception:
            self.weather["source"] = "stale" if "observed" in self.weather else "unavailable"

    def observe(self, a):
        fields = ("id","kind","x","z","quantity")
        nearby = [{k:r[k] for k in fields if k in r} for r in self.resources+self.relays+[self.shelter]
                  if dist(a,r)<=16 and r.get("quantity",1)>0]
        others = [{k:b[k] for k in ("id","x","z","health","alive","pose")} for b in self.agents
                  if b is not a and dist(a,b)<=12]
        if self.cfg.get("engine") in ("origin","random","genesis","chaos"):
            # Only visible physical actions, never private plans or symbol meanings.
            for p in others:
                b=next(b for b in self.agents if b["id"]==p["id"])
                p["last"]=b["last"];p["last_target"]=b.get("last_target","")
        return dict(round=self.tick, self_state={k:a[k] for k in ("id","x","z","health","energy","water","food","supplies","generation")},
                    world_bounds=[-48,48], nearby=nearby, citizens=others, inbox=a["inbox"][-16:],
                    private_memory=a["memory"], previous_result=a["last"], weather=self.weather,
                    hazard=self.hazard, shelter_open=self.open, channel=self.cfg.get("mode","symbols"),
                    action_rules="Move up to 5m. Drink/eat/gather near resource within 3m; eat carried food if no target. Share food or assist near citizen within 3m. Rest restores energy. Hold relay within 3m. Open shelter reduces weather damage within 8m.")

    def decide(self, i, a, image):
        try:
            raw, tokens = self.brain(self.cfg["keys"][i], self.models[i], self.observe(a), image)
            return validate(raw, self.cfg.get("mode","symbols")), int(tokens or 0), "ok"
        except urllib.error.HTTPError as e:
            return None, 0, "HTTP "+str(e.code)
        except (ValueError, TypeError, KeyError, IndexError):
            return None, 0, "invalid response"
        except Exception:
            return None, 0, "network/model unavailable"

    def step(self, images=None):
        if self.finished:
            return self.snapshot()
        images = images or {}
        if self.tick == 0 or self.tick % 10 == 0:
            self.refresh_weather()
        budget = int(self.cfg.get("budget",60))
        eligible = [(i,a) for i,a in enumerate(self.agents) if a["alive"] and a["calls"] < budget and a["retry"] <= time.monotonic()]
        if not eligible:
            if not any(a["alive"] and a["calls"]<budget for a in self.agents):
                self.finished, self.reason = True, "No living agents or call budget exhausted"
            return self.snapshot()
        decisions = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            tasks = {}
            for i,a in eligible:
                frame = images.get(a["id"]) if self.cfg.get("vision") else None
                if self.cfg.get("vision") and not frame:
                    a["status"]="vision unavailable"; continue
                a["calls"]+=1
                self.metrics["calls"]+=1
                tasks[pool.submit(self.decide,i,a,frame)] = i
            for f in concurrent.futures.as_completed(tasks):
                i=tasks[f]; a=self.agents[i]
                action,tokens,status=f.result()
                self.metrics["tokens"]+=tokens
                a["status"]=status
                if action is not None:
                    decisions[i]=action
                else:
                    self.metrics["rejected"]+=1
                    a["retry"]=time.monotonic()+(60 if status=="HTTP 429" else 30)
        if not decisions:
            self.record("no_valid_decision", {"statuses":[a["status"] for a in self.agents]})
            return self.snapshot()
        self.apply(decisions)
        return self.snapshot()

    def apply(self, decisions):
        self.tick += 1
        if self.manual_next:
            self.manual_next=False
        elif self.cfg.get("random", True) and self.rng.random()<0.15:
            self.hazard=self.rng.choice(["clear","storm","heat","cold","drought"])
        elif self.cfg.get("random",True) and self.rng.random()<0.25:
            self.hazard="clear"
        held=set()
        # Resolve move first; all model observations were taken before actions.
        for i,action in decisions.items():
            a=self.agents[i]
            if not a["alive"]: continue
            a["inbox"]=[]
            a["pose"]=action["gesture"]
            a["memory"]=action["memory"]
            a["last"]=action["action"]
            a["last_target"]=action["target"]
            if action["action"]=="move" or (action["action"] in ("gather","drink","eat","hold","assist","share") and action["target"] and (action["dx"] or action["dz"])):
                scale=5/max(1,math.hypot(action["dx"],action["dz"]))
                a["x"]=round(clamp(a["x"]+scale*action["dx"],-48,48),2)
                a["z"]=round(clamp(a["z"]+scale*action["dz"],-48,48),2)
                a["energy"]-=2
        # Randomized order for contested resources, no AI decision inserted.
        order=list(decisions); self.rng.shuffle(order)
        for i in order:
            a=self.agents[i]; d=decisions[i]; act=d["action"]
            obj=next((r for r in self.resources+self.relays+self.agents if r["id"]==d["target"]),None)
            close=obj is not None and obj is not a and dist(a,obj)<=3
            if act=="hold" and close and obj.get("kind")=="relay":
                held.add(obj["id"]); a["energy"]-=2
            elif act=="rest":
                a["energy"]+=8
            elif act=="eat" and not d["target"] and a["food"]>0:
                a["food"]-=1; a["energy"]+=15
            elif act in ("drink","eat","gather") and close and obj.get("quantity",0)>0:
                kind=obj.get("kind")
                if act=="drink" and kind=="water":
                    obj["quantity"]-=1; a["water"]+=30
                elif act=="eat" and kind=="food":
                    obj["quantity"]-=1; a["energy"]+=20
                elif act=="gather" and kind in ("material","food"):
                    obj["quantity"]-=1; a["supplies" if kind=="material" else "food"]+=1
                else: a["last"]="resource/action mismatch"
            elif act=="share" and close and obj.get("alive") and a["food"]>0:
                a["food"]-=1; obj["food"]+=1; self.metrics["shares"]+=1
            elif act=="assist" and close and obj.get("alive") and a["supplies"]>0:
                a["supplies"]-=1; obj["health"]=clamp(obj["health"]+15); self.metrics["assists"]+=1
            elif act not in ("move","wait","rest"):
                a["last"]="failed "+act+(": target not visible/available" if obj is None else ": distance "+str(round(dist(a,obj),2))+"m, range 3m or incompatible inventory")
        if len(held)==3 and not self.open:
            self.open=True; self.metrics["gate_openings"]+=1
        # Explicit restricted channel. Gesture is separately visible by local observation.
        self.messages=[]
        for i,d in decisions.items():
            if not d["signal"]: continue
            sig=list(d["signal"]); self.metrics["signals"]+=1; self.vocab.add(tuple(sig))
            delivered=sig[:]
            control=self.cfg.get("control","normal")
            if control=="shuffled":
                # Independent random substitution disrupts even a one-symbol message.
                delivered=[self.rng.randrange(16) for _ in sig]
            msg={"from":self.agents[i]["id"],"signal":sig,"delivered":None if control=="silenced" else delivered}
            self.messages.append(msg)
            if control!="silenced":
                for j,b in enumerate(self.agents):
                    if i!=j and b["alive"] and (self.cfg.get("engine") not in ("genesis","chaos") or dist(self.agents[i],b)<=12):
                        b["inbox"]=(b["inbox"]+[{"from":msg["from"],"signal":delivered,"round":self.tick}])[-16:]
                        self.metrics["delivered"]+=1
        # Physiology advances only for agents with a valid decision; disconnected citizens freeze.
        for i,a in enumerate(self.agents):
            if i not in decisions or not a["alive"]: continue
            sheltered=self.open and dist(a,self.shelter)<8
            a["energy"]=clamp(a["energy"]-3)
            hot=self.hazard in ("heat","drought") or self.weather.get("temperature",22)>35
            a["water"]=clamp(a["water"]-(6 if hot else 3))
            damage=(7 if a["energy"]==0 or a["water"]==0 else 0)
            if not sheltered:
                damage+=4 if (self.hazard in ("storm","cold") or self.weather.get("wind",0)>45 or
                              self.weather.get("temperature",22)<3 or self.weather.get("rain",0)>8) else 0
            a["health"]=clamp(a["health"]-damage+(1 if sheltered and a["energy"]>30 else 0))
            if a["health"]<=0:
                a["alive"]=False; self.metrics["deaths"]+=1
                if self.cfg.get("death")=="replace":
                    self.agents[i]=self.spawn(i,a["generation"]+1,a)
            if self.cfg.get("memory")=="persistent":
                p=self.root/("memory-"+str(i)+".txt"); tmp=p.with_suffix(".tmp")
                tmp.write_text(self.agents[i]["memory"],encoding="utf-8"); tmp.replace(p)
        self.recent=([{"tick":self.tick,"hazard":self.hazard,"held":len(held),"signals":len(self.messages)}]+self.recent)[:12]
        if self.cfg.get("log_rounds",True): self.record("round", {"actions":{self.agents[i]["id"]:{k:v for k,v in d.items() if k!="memory"} for i,d in decisions.items()},
                              "held":sorted(held),"state":self.snapshot()})
        if int(self.cfg.get("rounds",0))>0 and self.tick>=int(self.cfg["rounds"]):
            self.finished,self.reason=True,"Round limit reached"
        if not any(a["alive"] for a in self.agents):
            self.finished,self.reason=True,"All citizens lost"
        if self.finished: self.record("finish",{"reason":self.reason})

    def challenge(self, hazard):
        if not self.cfg.get("manual") or hazard not in ("clear","storm","heat","cold","drought"):
            raise ValueError("Intervention not allowed")
        self.hazard=hazard
        self.manual_next=True
        self.record("intervention",{"hazard":hazard})

    def snapshot(self):
        return dict(seed=self.seed, tick=self.tick, agents=[{k:v for k,v in a.items() if k not in ("memory","inbox","retry")} for a in self.agents],
                    resources=self.resources, relays=self.relays, shelter=self.shelter, shelter_open=self.open,
                    weather=self.weather, hazard=self.hazard, metrics={**self.metrics,"distinct_signals":len(self.vocab)},
                    messages=self.messages, recent=self.recent, finished=self.finished, reason=self.reason)

EXPERIMENT=None
def start(config, directory):
    global EXPERIMENT
    cfg=json.loads(config)
    if cfg.get("engine")=="local":
        from local_brain import LocalLab
        cfg.pop("keys",None);cfg.pop("models",None)
        EXPERIMENT=LocalLab(cfg,directory,Experiment)
    elif cfg.get("engine") in ("origin","random","genesis","chaos"):
        from origin_brain import OriginLab
        cfg.pop("keys",None);cfg.pop("models",None)
        EXPERIMENT=OriginLab(cfg,directory,Experiment)
    else:
        EXPERIMENT=Experiment(cfg,directory)
    return json.dumps(EXPERIMENT.snapshot())
def step(images="{}"):
    return json.dumps(EXPERIMENT.step(json.loads(images)))
def train_batch(count=32):
    if not hasattr(EXPERIMENT,"batch"): raise ValueError("Local mode required")
    return json.dumps(EXPERIMENT.batch(count))
def checkpoint():
    if hasattr(EXPERIMENT,"save_progress"): EXPERIMENT.save_progress()
    return json.dumps(EXPERIMENT.snapshot())
def challenge(hazard):
    EXPERIMENT.challenge(hazard)
    return json.dumps(EXPERIMENT.snapshot())
def journal_path():
    return str(EXPERIMENT.log_path)
def close():
    global EXPERIMENT
    if hasattr(EXPERIMENT,"close"): EXPERIMENT.close()
    EXPERIMENT=None
