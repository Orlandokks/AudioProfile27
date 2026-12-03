"""Material selection shared by the Studio and the source-aware batch generator."""
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from common import POOL, ROOT, RATE, read_json
from recipes import Builder, Library, frames, stable_random

ROLE_NAMES = {
    "instrumental":"器乐曲", "vocal_music":"带歌声音乐", "film_mix":"电影原声",
    "film_no_music":"无配乐电影", "dialogue_program":"电影对白", "documentary_voice":"纪录片旁白",
    "podcast":"播客", "interview":"访谈", "telephone":"电话通话", "narration_reading":"口语朗读",
    "electronic_sfx":"电子音效", "game_foley":"游戏拟音", "room_tone":"房间底噪", "silence":"数字静音"}
SLOTS = {
    "whole": ("完整器乐曲", ["instrumental"]), "quiet": ("安静前奏", ["silence","room_tone"]),
    "intro": ("口语前奏", ["podcast","narration_reading"]),
    "film": ("电影场景", ["film_mix"]), "dialogue": ("电影对白", ["dialogue_program"]),
    "music": ("独立音乐", ["instrumental","vocal_music"]), "bed": ("背景音乐", ["instrumental"]),
    "podcast": ("播客正文", ["podcast"]), "interview": ("访谈正文", ["interview"]),
    "doc": ("纪录片旁白", ["documentary_voice"]), "voice": ("前景语音", ["podcast","interview","documentary_voice"]),
    "talk": ("节目正文", ["podcast","interview"]), "phone": ("电话录音", ["telephone"]),
    "game": ("游戏配乐", ["instrumental"]), "effects": ("游戏音效", ["electronic_sfx","game_foley"]),
    "unscored": ("无配乐电影场景", ["film_no_music"]), "long": ("连续长音乐", ["instrumental"])}
BY_ROW = {5:["whole"],6:["quiet","whole"],7:["intro","whole"],8:["quiet","whole"],9:["intro","whole"],
    10:["film"],11:["dialogue","music"],12:["dialogue","music"],13:["dialogue","music"],
    14:["dialogue","music"],15:["film","effects"],16:["podcast","bed"],17:["interview","bed"],
    18:["doc","bed"],19:["voice","bed"],20:["bed","talk"],21:["phone"],22:["podcast"],
    23:["game","effects"],24:["effects"],25:["music"],26:["dialogue"],27:["unscored","long","dialogue"]}
KIND_SLOT = {"complete_instrumental":"whole","quiet_intro":"quiet","digital_silence":"quiet",
    "spoken_intro":"intro","original_movie_mix":"film","movie_with_game_effects":"film",
    "film_dialogue":"dialogue","dialogue_from_start":"dialogue","music_only":"music",
    "music_from_start":"music","background_music":"bed","music_intro":"bed","telephone_only":"phone",
    "podcast_only":"podcast","game_music":"game","game_effect":"effects","unscored_film":"unscored",
    "speech_only":"talk"}


def load_uploads():
    return [read_json(p) for p in sorted((POOL/"uploads/entries").glob("up_*.json"))]


def slot_for(row, kind):
    if kind=="foreground_speech":
        return {16:"podcast",17:"interview",18:"doc",19:"voice"}[row]
    if kind=="music_only" and row==27:
        return "long"
    return KIND_SLOT[kind]


def record_key(a):
    return (a["raw_ids"] or [a["id"]])[0], a.get("archive_member") or ""


class StudioLibrary(Library):
    def __init__(self, include_uploads=True):
        super().__init__()
        self.sources={s["id"]:s for s in read_json(ROOT/"config/sources.json")}
        self.upload_sources={}
        for item in load_uploads() if include_uploads else []:
            a=item["asset"]; k=a["id"]
            self.assets[k]=a
            self.levels[k]=np.array(item["levels"])
            if item.get("scores"): self.scores[k]=np.array(item["scores"])
            self.upload_sources[k]=item["source"]
        self.sources.update(self.upload_sources)
        self.usage=Counter()
        self.batch_usage=Counter()
        self.total=Counter()
        self.intervals=defaultdict(list)
        self.row_spans=defaultdict(list)
        self.selection={}
        self.row=None

    def reset_case(self, row, selection):
        self.row=row
        self.selection=selection
        self.slot=None
        self.film_key=None
        self.current=defaultdict(list)
        self.current_works=Counter()

    def work(self,a):
        raw,member=record_key(a)
        src=self.sources.get(raw,{})
        if src.get("work_key"):return src["work_key"]
        if raw in ("sintel_mix","sintel_me","sintel_trailer"):return "sintel"
        if raw in ("tos_mix","tos_me"):return "tears_of_steel"
        if raw.startswith("cosmos_"):return "cosmos_laundromat"
        if member and a["role"] in {"instrumental","game_foley","electronic_sfx"}:
            return raw+"|"+member
        return raw

    def remember(self,plan,historical=False):
        used=set()
        for e in plan["events"]:
            a=self.assets.get(e["asset"])
            if not a:continue
            slot=slot_for(plan["row"],e["kind"])
            group=self.work(a)
            used.add((slot,group))
            key=record_key(a)
            start=round(a["raw_start_seconds"]*RATE)+e["source_frame"]
            span=(start,start+e["frames"])
            self.intervals[key].append(span)
            self.row_spans[(plan["row"],key)].append(span)
        for slot,work in used:
            key=(plan["row"],slot,work)
            self.usage[key]+=1
            if not historical:self.batch_usage[key]+=1
            self.total[work]+=1

    def reserve(self,a,start,n,kind):
        slot=slot_for(self.row,kind)
        group=self.work(a)
        self.current_works[(slot,group)]+=1
        origin=round(a["raw_start_seconds"]*RATE)+start
        self.current[record_key(a)].append((origin,origin+n))
        if slot in ("dialogue","unscored") and self.film_key is None:
            self.film_key=group

    def game_music(self,a):
        if self.selection.get("game"):return a["id"] in self.selection["game"]
        source=self.sources.get(record_key(a)[0],{})
        return "game_music" in (a.get("tags") or [])+(source.get("tags") or []) or any(
            w in a["id"] for w in ("8bit","sneaky","monkeys","pamgaea","carefree","wallpaper"))

    def permitted(self,a):
        picks=self.selection.get(self.slot)
        return not picks or a["id"] in picks

    def candidates_for(self,groups,seed,v,label):
        tie=stable_random(seed,self.row,v,label)
        ranks={g:tie.random() for g in sorted(groups)}
        return sorted(groups, key=lambda g:(
            0 if self.slot=="dialogue" and g==self.film_key else 1,
            self.current_works[(self.slot,g)], self.batch_usage[(self.row,self.slot,g)],
            self.usage[(self.row,self.slot,g)], self.total[g], ranks[g]))

    def pick(self, roles,n,mode,seed,row,v,label,rng,subset=None):
        roles={roles} if isinstance(roles,str) else set(roles)
        groups=defaultdict(list)
        for a in self.assets.values():
            if a["role"] in roles and a["frames"]>=n and self.permitted(a) and (subset is None or subset(a)):
                groups[self.work(a)].append(a)
        for group in self.candidates_for(groups,seed,v,label):
            options=[]
            for a in groups[group]:
                wins=self.windows(a,n,mode)
                if not wins:continue
                key=record_key(a)
                offset=round(a["raw_start_seconds"]*RATE)
                for value,start in rng.sample(wins,min(len(wins),52)):
                    if a["role"]=="film_no_music" and a.get("edition")=="upload":
                        scores=self.scores.get(a["id"])
                        if scores is None:continue
                        i=int(start/RATE/self.hop);j=max(i+1,int((start+n)/RATE/self.hop))
                        music=scores[i:j,1]
                        if not music.size or np.mean(music)>.055 or np.mean(music>.28)>.015:continue
                    if mode=="singing":
                        segment=self.scores[a["id"]][int(start/RATE/self.hop):max(int(start/RATE/self.hop)+1,int((start+n)/RATE/self.hop))]
                        # Vocal+instrumental mixes often have lower generic Singing scores than solo voices.
                        # Use evidence relative to this credited vocal recording; keep an absolute floor.
                        threshold_key=("vocal_gate",a["id"])
                        if threshold_key not in self.cache:
                            self.cache[threshold_key]=max(.02,min(.13,float(np.quantile(self.scores[a["id"]][:,2],.90))))
                        if not len(segment) or np.max(segment[:,2])<self.cache[threshold_key]:continue
                    begin=offset+start
                    def overlap(span):
                        return sum(max(0,min(end,begin+n)-max(lo,begin)) for lo,end in span)
                    previous=self.current[key]
                    forward=bool(self.slot=="dialogue" and previous and begin<previous[-1][1])
                    cost=(overlap(previous),forward,overlap(self.row_spans[(row,key)]),
                          overlap(self.intervals[key]),rng.random())
                    options.append((cost,a,start))
            if options:
                _,a,start=min(options,key=lambda o:o[0])
                if mode in ("music_start","speech_start","singing"):
                    import soundfile as sf
                    size=min(frames(.45),a["frames"]-start-n+1)
                    if size>1:
                        with sf.SoundFile(ROOT/a["path"]) as src:
                            src.seek(start)
                            data=src.read(size,always_2d=True,dtype="float32")
                        hits=np.flatnonzero(np.max(np.abs(data),axis=1)>.006)
                        if hits.size:start+=max(0,int(hits[0])-frames(.002))
                return a,start
        raise ValueError(f"第 {row} 行的「{SLOTS[self.slot][0]}」缺少可用的 {n/RATE:g} 秒连续片段。可增加素材、缩短该行可调时长，或改为自动选材。")

    def full_instrumental(self,seed,row,v,clean):
        self.slot="whole"
        cachekey=("all_whole",clean)
        if cachekey not in self.cache:self.cache[cachekey]=self.whole_candidates(clean)
        candidates=self.cache[cachekey]
        if self.selection.get("whole"):
            candidates=[]
            for key in self.selection["whole"]:
                a=self.assets[key]
                if a["role"]!="instrumental" or not 3<=a["seconds"]<=720:continue
                db=self.levels[key]
                audible=np.flatnonzero(db>max(-52.,float(np.percentile(db,80))-32))
                if not audible.size:continue
                if clean and (np.diff(audible).max(initial=1)*.1>1.45 or audible[0]>13 or len(db)-1-audible[-1]>36):continue
                s=self.scores.get(key)
                if clean and s is not None and np.mean(s[:,0]>.6)>.02:continue
                candidates.append(a)
        groups=defaultdict(list)
        for a in candidates:
            if self.permitted(a):groups[self.work(a)].append(a)
        if not groups:raise ValueError("所选完整器乐曲未满足时长或连续性要求。整曲可指定 3 秒至 12 分钟，第 5 行需要无明显停顿的器乐。")
        name=self.candidates_for(groups,seed,v,"whole")[0]
        return groups[name][0]

    def effect_pool(self,assets,row,v,rng):
        self.slot="effects"
        active=[a for a in assets if self.permitted(a)]
        if self.selection.get("effects"):return active
        # A different palette for each game scene; rank previously unused individual sounds first.
        tie={a["id"]:rng.random() for a in active}
        if row==24:
            active=[a for a in active if not any(t in a["id"] for t in ("fanfare","jingle"))]
        active.sort(key=lambda a:(self.batch_usage[(row,"effects",self.work(a))],
            self.usage[(row,"effects",self.work(a))],self.total[self.work(a)],tie[a["id"]]))
        feet=[a for a in active if "footstep" in a["id"]][:15]
        foley=[a for a in active if a["role"]=="game_foley" and a not in feet][:20]
        cues=[a for a in active if a["role"]=="electronic_sfx" and a not in feet][:32]
        return feet+foley+cues

    def draw_effects(self,assets,count,rng):
        tie={a["id"]:rng.random() for a in assets}
        def order(a):
            work=self.work(a);key=(self.row,"effects",work)
            return self.current_works[("effects",work)],self.batch_usage[key],self.usage[key],self.total[work],tie[a["id"]]
        return sorted(assets,key=order)[:count]


class StudioBuilder(Builder):
    def event(self,asset,src,dst,n,kind,level=-21.,fade_ms=12):
        super().event(asset,src,dst,n,kind,level,fade_ms)
        self.lib.reserve(asset,src,n,kind)

    def clip(self,roles,n,kind,mode="any",label=None,level=-21.,dst=None,subset=None,fade_ms=12):
        slot=slot_for(self.row,kind)
        self.lib.slot=slot
        if self.lib.selection.get(slot):
            available={self.lib.assets[k]["role"] for k in self.lib.selection[slot]}
            if slot in ("music","talk","intro","voice","quiet"):
                default={roles} if isinstance(roles,str) else set(roles)
                roles=sorted(default & available or available)
                if len(roles)==1 and slot=="music":
                    mode="singing" if roles[0]=="vocal_music" else "music_start"
                if slot=="quiet":
                    kind="digital_silence" if roles==["silence"] else "quiet_intro"
                    level=None if kind=="digital_silence" else -58.
        return super().clip(roles,n,kind,mode,label,level,dst,subset,fade_ms)
