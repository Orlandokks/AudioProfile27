"""Build sample-accurate edit decision lists from the 23 original table rows."""
import hashlib
import random
from collections import defaultdict

import numpy as np
import soundfile as sf

from common import POOL, RATE, ROOT, read_json


def stable_random(*keys):
    key = "|".join(map(str,keys)).encode()
    return random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8],"big"))


def frames(seconds):
    return int(round(seconds*RATE))


class Library:
    def __init__(self):
        self.assets = {a["id"]:a for a in read_json(POOL/"assets.json")}
        self.levels = {k:np.array(v) for k,v in read_json(POOL/"metadata/levels_100ms.json").items()}
        s = read_json(POOL/"metadata/screen.json")
        self.scores = {k:np.array(v) for k,v in s["assets"].items()}
        self.hop = s["hop_seconds"]
        self.cache = {}

    def windows(self, asset, n, mode):
        key=(asset["id"],n,mode)
        if key in self.cache:
            return self.cache[key]
        last=(asset["frames"]-n)/RATE
        if last<0:
            return []
        db=self.levels[asset["id"]]
        scores=self.scores.get(asset["id"])
        if mode in ("speech","phone","speech_start","singing") and scores is None:
            return []
        gate=max(-54,float(np.percentile(db,85))-28)
        length=n/RATE
        candidate=np.linspace(0,last,min(450,max(1,int(last/1.2)+1))) if last else [0.]
        options=[]
        for t in candidate:
            i=min(len(db)-1,int(t*10))
            j=min(len(db),max(i+1,int((t+length)*10)))
            piece=db[i:j]
            active=np.mean(piece>gate)
            near=float(np.max(piece[:max(1,min(4,len(piece)))]))
            value=float(active)
            if mode in ("speech","phone","speech_start","singing") and scores is not None:
                a=min(len(scores)-1,int(t/self.hop))
                b=min(len(scores),max(a+1,int((t+length)/self.hop)))
                sp,mu,vo=scores[a:b].T
                if mode=="singing":
                    value=float(np.mean(np.maximum(vo,mu*.2)))+0.3*active
                else:
                    music_fraction=float(np.mean(mu>.4))
                    if music_fraction > (.025 if mode=="phone" else .035):
                        continue
                    threshold=.12 if mode=="phone" else .35
                    if np.mean(sp) < threshold or np.mean(mu)>.12:
                        continue
                    if mode=="speech_start" and (np.max(sp[:2])<.65 or near<-40):
                        continue
                    value=float(np.mean(sp)-1.6*np.mean(mu))+.25*active
            elif mode in ("music_start","scene") and (active < .50 or near < -48):
                continue
            if mode=="music_start" and (near < -37 or np.max(piece[-5:]) < -42):
                continue
            if mode=="singing" and near < -40:
                continue
            options.append((value,frames(t)))
        if options:
            best=max(v for v,_ in options)
            options=[x for x in options if x[0]>=best-(.22 if mode in ("speech","phone","speech_start") else .14)]
        self.cache[key]=options
        return options

    def pick(self, roles, n, mode, seed, row, v, label, rng, subset=None):
        if isinstance(roles,str):
            roles=[roles]
        groups=defaultdict(list)
        for asset in self.assets.values():
            if asset["role"] not in roles or (subset and not subset(asset)):
                continue
            choices=self.windows(asset,n,mode)
            if choices:
                group=(asset["raw_ids"] or [asset["id"]])[0]
                groups[group].append((asset,choices))
        if not groups:
            raise ValueError(f"R{row}: no suitable {roles} window of {n/RATE:.2f}s ({mode}, {label})")
        names=sorted(groups)
        stable_random(seed,row,label).shuffle(names)
        group=names[v%len(names)]
        entries=sorted(groups[group],key=lambda x:x[0]["id"])
        stable_random(seed,row,label,group).shuffle(entries)
        asset,choices=entries[(v//len(names))%len(entries)]
        _,start=rng.choice(choices)
        if mode in ("speech_start","music_start","singing"):
            peek=min(frames(.45),asset["frames"]-start-n+1)
            if peek>1:
                with sf.SoundFile(ROOT/asset["path"]) as stream:
                    stream.seek(start)
                    audio=stream.read(peek,dtype="float32",always_2d=True)
                hits=np.flatnonzero(np.max(np.abs(audio),axis=1)>.006)
                if len(hits):
                    start+=max(0,int(hits[0])-frames(.002))
        return asset,start

    def long_tracks(self,durations,seed,cycle):
        # Assign scarce long pieces first, so one release can use six different recordings.
        key=("long_track_assignment",tuple(durations),seed,cycle)
        if key not in self.cache:
            ordered=sorted((a for a in self.assets.values() if a["role"]=="instrumental"),key=lambda a:a["id"])
            stable_random(seed,27,"long_tracks",cycle).shuffle(ordered)
            assigned={}
            for i in sorted(range(len(durations)),key=lambda j:-durations[j]):
                candidates=[a["id"] for a in ordered if self.windows(a,frames(durations[i]),"music_start")]
                fresh=[k for k in candidates if k not in assigned.values()]
                if not candidates:
                    raise ValueError(f"no continuous music at {durations[i]} seconds")
                assigned[i]=(fresh or candidates)[0]
            self.cache[key]=assigned
        return self.cache[key]

    def whole_candidates(self,clean):
        candidates=[]
        for a in self.assets.values():
            if a["role"]!="instrumental" or not 55<a["seconds"]<420:
                continue
            db=self.levels[a["id"]]
            threshold=max(-52.,float(np.percentile(db,80))-32.)
            on=np.flatnonzero(db>threshold)
            if not len(on):
                continue
            if clean:
                sil=np.diff(on).max(initial=1)*.1
                if sil>1.45 or on[0]>13 or len(db)-1-on[-1]>36:
                    continue
                scores=self.scores.get(a["id"])
                if scores is not None and np.mean(scores[:,0]>.6)>.02:
                    continue
            candidates.append(a)
        return candidates

    def full_instrumental(self,seed,row,v,clean):
        candidates=self.whole_candidates(clean)
        if not candidates:
            raise ValueError("no whole instrumental track meeting the continuity rule")
        candidates.sort(key=lambda a:a["id"])
        stable_random(seed,row,"whole").shuffle(candidates)
        return candidates[v%len(candidates)]


class Builder:
    def __init__(self,lib,rule,v,seed):
        self.lib,self.rule,self.v,self.seed=lib,rule,v,seed
        self.row=rule["id"]
        self.rng=stable_random(seed,self.row,v)
        self.events=[]
        self.sections=[]
        self.cursor=0
        self.ratio=None

    def section(self,kind,n):
        start=self.cursor
        self.sections.append({"kind":kind,"start":start,"end":start+n})
        self.cursor+=n
        return start

    def event(self,asset,src,dst,n,kind,level=-21.,fade_ms=12):
        if not (n>0 and src>=0 and src+n<=asset["frames"] and dst>=0):
            raise ValueError(f"out-of-bounds edit: {asset['id']} {src} {n}")
        self.events.append({"asset":asset["id"],"source_sha256":asset["sha256"],"source_frame":src,
                            "output_frame":dst,"frames":n,"kind":kind,
                            "target_active_dbfs":level,"fade_ms":fade_ms})

    def clip(self,roles,n,kind,mode="any",label=None,level=-21.,dst=None,subset=None,fade_ms=12):
        asset,start=self.lib.pick(roles,n,mode,self.seed,self.row,self.v,label or kind,self.rng,subset)
        if dst is None:
            dst=self.section(kind,n)
        self.event(asset,start,dst,n,kind,level,fade_ms)
        return asset

    def dialogue(self,n,label):
        # The prepared dialogue program combines the actors' real, synchronised production tracks.
        self.clip("dialogue_program",n,"film_dialogue","speech",label)

    def effects(self,start,n):
        all_fx=[a for a in self.lib.assets.values() if a["role"] in {"game_foley","electronic_sfx"}]
        if hasattr(self.lib,"effect_pool"):
            all_fx=self.lib.effect_pool(all_fx,self.row,self.v,self.rng)
        footsteps=[a for a in all_fx if "footstep" in a["id"]]
        cues=[a for a in all_fx if a["role"]=="electronic_sfx"]
        foley=[a for a in all_fx if a["role"]=="game_foley"]
        if not all_fx:
            raise ValueError("没有可用的游戏或电子音效")
        cues=cues or all_fx
        foley=foley or all_fx
        index=0
        t=frames(.12)
        while t<n-frames(.35):
            if index%4==0 and footsteps:
                count=min(len(footsteps),self.rng.randint(2,4))
                series=(self.lib.draw_effects(footsteps,count,self.rng) if hasattr(self.lib,"draw_effects")
                        else self.rng.sample(footsteps,count))
                gap=self.rng.uniform(.32,.54)
            else:
                pool=cues if index%3 else foley
                series=(self.lib.draw_effects(pool,1,self.rng) if hasattr(self.lib,"draw_effects")
                        else [self.rng.choice(pool)])
                gap=self.rng.uniform(.18,.6)
            for a in series:
                length=min(a["frames"],n-t)
                if length<=0:
                    break
                self.event(a,0,start+t,length,"game_effect",self.rng.uniform(-26,-18),3)
                t+=frames(gap)
            index+=1
            t+=frames(self.rng.uniform(.32,1.7))

    def build(self):
        r,v=self.row,self.v
        p=self.rule.get("values",[0])[v%len(self.rule.get("values",[0]))]
        if r==5:
            a=self.lib.full_instrumental(self.seed,r,v,True)
            self.event(a,0,self.section("complete_instrumental",a["frames"]),a["frames"],"complete_instrumental",fade_ms=0)
        elif r in (6,7,8,9):
            n=frames(p)
            if r in (6,8):
                if v%2:
                    self.clip("room_tone",n,"quiet_intro",level=-58.)
                else:
                    self.clip("silence",n,"digital_silence",level=None)
            else:
                self.clip(["podcast","narration_reading"],n,"spoken_intro","speech")
            a=self.lib.full_instrumental(self.seed,r,v,False)
            self.event(a,0,self.section("complete_instrumental",a["frames"]),a["frames"],"complete_instrumental")
        elif r==10:
            self.clip("film_mix",frames(55+8*(v%6)),"original_movie_mix","scene")
        elif r in (11,12,13):
            self.dialogue(frames(12+v%6*2),"opening")
            sung=v%3==1
            self.clip("vocal_music" if sung else "instrumental",frames(p),"music_only","singing" if sung else "music_start")
            self.dialogue(frames(48+v%6*4),"return")
        elif r==14:
            for i in range(4):
                self.dialogue(frames(self.rng.randint(6,13)),f"line_{i}")
                sung=(v+i)%4==1
                self.clip("vocal_music" if sung else "instrumental",frames(self.rng.randint(5,16)),
                          "music_only","singing" if sung else "music_start",f"cue_{i}")
            self.dialogue(frames(18),"last_exchange")
        elif r==15:
            n=frames(40+4*(v%6))
            self.clip("film_mix",n,"movie_with_game_effects","scene",level=-23.)
            self.effects(0,n)
        elif r in (16,17,18,19):
            roles={16:"podcast",17:"interview",18:"documentary_voice",
                   19:["podcast","interview","documentary_voice"]}[r]
            n=frames(34+4*(v%6))
            pos=self.section("speech_with_music",n)
            self.clip(roles,n,"foreground_speech","speech",dst=pos)
            self.clip("instrumental",n,"background_music","music_start",dst=pos,fade_ms=140)
            self.ratio=p
        elif r==20:
            self.clip("instrumental",frames(p),"music_intro","music_start")
            self.clip("interview" if v%2 else "podcast",frames(46+3*(v%6)),"speech_only","speech")
        elif r==21:
            # Preserve short calls and their original telephone channel.
            n=frames(18+2*(v%4))
            self.clip("telephone",n,"telephone_only","phone")
        elif r==22:
            self.clip("podcast",frames(38+4*(v%6)),"podcast_only","speech")
        elif r in (23,24):
            n=frames(34+4*(v%6))
            pos=self.section("game_with_music" if r==23 else "game_effects_only",n)
            if r==23:
                self.clip("instrumental",n,"game_music","music_start",dst=pos,level=-25.,
                          subset=self.lib.game_music if hasattr(self.lib,"game_music") else lambda a:any(s in a["id"] for s in ("8bit","sneaky","monkeys","pamgaea","carefree","wallpaper")))
            self.effects(pos,n)
        elif r==25:
            ro="vocal_music" if v%2 else "instrumental"
            self.clip(ro,frames(27+v%6*2),"music_from_start","singing" if v%2 else "music_start",fade_ms=3)
        elif r==26:
            self.clip("dialogue_program",frames(19+v%6*2),"dialogue_from_start","speech_start",fade_ms=3)
        elif r==27:
            self.clip("film_no_music",frames(120),"unscored_film","scene")
            durations=self.rule["values"]
            if hasattr(self.lib,"effect_pool"):
                self.clip("instrumental",frames(p),"music_only","music_start")
            else:
                selected=self.lib.long_tracks(durations,self.seed,v//len(durations))[v%len(durations)]
                self.clip("instrumental",frames(p),"music_only","music_start",subset=lambda a:a["id"]==selected)
            self.dialogue(frames(48+v%6*4),"return")
        else:
            raise ValueError(f"unhandled row {r}")
        default="Music" if r in (5,6,7,8,9,25) else "Movie"
        if r in (13,27):
            cue=next(s for s in self.sections if s["kind"]=="music_only")
            deadline=cue["end"]+30*RATE
            expected=[{"start":0,"end":cue["start"],"allowed":["Movie"]},
                      {"start":cue["start"],"end":cue["end"],"allowed":["Movie","Music"],"meaning":"music switch optional"},
                      {"start":cue["end"],"end":deadline,"allowed":["Movie","Music"],"meaning":"return grace interval"},
                      {"start":deadline,"end":self.cursor,"allowed":["Movie"]}]
        else:
            expected=[{"start":0,"end":self.cursor,"allowed":["non-music"] if r==24 else [default]}]
            if r==24:
                expected[0]["typical_profile"]="Movie"
            if r==15:
                expected[0]["aggregate_note"]="少数失败容忍度由测试方确定"
        return {"id":f"R{r:02d}_{v+1:03d}","row":r,"variant":v+1,"seed":self.seed,
                "rate":RATE,"channels":2,"frames":self.cursor,"sections":self.sections,
                "events":self.events,"speech_minus_music_db":self.ratio,"expected":expected}
