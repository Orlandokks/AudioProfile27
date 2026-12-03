"""Audit the exported PCM, source provenance, edits and row-specific expectations."""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np
import soundfile as sf

from common import ROOT, POOL, RATE, hash_file, read_json, write_csv, write_json


def insist(condition, message):
    if not condition:
        raise ValueError(message)


def pcm_metrics(path, leading=0):
    first=None
    peak=clips=0
    offset=0
    energy=[]
    intro_energy=0.
    intro_peak=0.
    hop=RATE//10
    with sf.SoundFile(path) as src:
        for a in src.blocks(blocksize=hop*60,dtype="int16",always_2d=True):
            loud=np.max(np.abs(a.astype(np.int32)),axis=1)
            peak=max(peak,int(loud.max()))
            clips+=int(np.count_nonzero((a==32767)|(a==-32768)))
            if first is None:
                indices=np.flatnonzero(loud>103)  # about -50 dBFS
                if indices.size:
                    first=offset+int(indices[0])
            x=a.astype(np.float32)/32768.
            if offset<leading:
                p=x[:min(len(x),leading-offset)]
                intro_energy+=float(np.sum(p*p,dtype=np.float64))
                intro_peak=max(intro_peak,float(np.max(np.abs(p))))
            if len(x)%hop:
                x=np.pad(x,((0,hop-len(x)%hop),(0,0)))
            q=np.mean(x.reshape(-1,2*hop)**2,axis=1,dtype=np.float64)
            energy.extend(q.tolist())
            offset+=len(a)
    return (peak,clips,first,np.array(energy),10*np.log10(max(1e-14,intro_energy/max(2*leading,1))),intro_peak)


def compare_windows(path,plan,gains,assets):
    # Reconstruct samples at the joins and in section interiors from the lossless inputs.
    anchors={0,max(0,plan["frames"]-4096)}
    for s in plan["sections"]:
        anchors.update([max(0,s["start"]-2048),(s["start"]+s["end"])//2])
    worst=0
    with sf.SoundFile(path) as result:
        for start in sorted(anchors):
            size=min(4096,plan["frames"]-start)
            expected=np.zeros((size,2),np.float32)
            for event,scale in zip(plan["events"],gains["event_gains"]):
                dst=event["output_frame"];count=event["frames"]
                lo=max(start,dst);hi=min(start+size,dst+count)
                if hi<=lo:
                    continue
                relative=lo-dst
                with sf.SoundFile(ROOT/assets[event["asset"]]["path"]) as source:
                    source.seek(event["source_frame"]+relative)
                    x=source.read(hi-lo,dtype="float32",always_2d=True)
                ramp=min(int(RATE*event["fade_ms"]/1000),count//2)
                if ramp>1:
                    i=np.arange(relative,relative+len(x))
                    window=np.minimum(np.minimum(i,count-1-i)/(ramp-1),1.).astype(np.float32)
                    x*=window[:,None]
                x*=np.float32(scale["gain_linear"])
                expected[lo-start:hi-start]+=x
            ref=np.rint(expected*np.float32(gains["master_gain_linear"]*32768)).astype(np.int32)
            result.seek(start)
            got=result.read(size,dtype="int16",always_2d=True).astype(np.int32)
            worst=max(worst,int(np.max(np.abs(got-ref))))
    return worst


def validate_case(folder,rec,assets,screen):
    p=rec["plan"];e=p["events"];s=p["sections"];r=p["row"];rate=p["rate"]
    wave=folder/rec["wav"]
    info=sf.info(wave)
    insist((info.format,info.subtype,info.samplerate,info.channels,info.frames)==
           ("WAV","PCM_16",RATE,2,p["frames"]),"PCM format or length")
    tr=rec["render"]
    insist(hash_file(wave)==tr["wav_sha256"],"WAV hash")
    for timeline in [s,p["expected"]]:
        insist(timeline[0]["start"]==0 and timeline[-1]["end"]==info.frames and
               all(x["end"]>x["start"] for x in timeline) and
               all(x["end"]==y["start"] for x,y in zip(timeline,timeline[1:])),"time coverage")
    for item in e:
        asset=assets[item["asset"]]
        insist(item["source_sha256"]==asset["sha256"] and 0<=item["source_frame"] and
               item["source_frame"]+item["frames"]<=asset["frames"] and
               0<=item["output_frame"]<=info.frames-item["frames"],"edit bounds/provenance")
    roles=[assets[x["asset"]]["role"] for x in e]
    kinds=[x["kind"] for x in s]
    intro=(s[0]["end"] if r in (6,8) else 0)
    peak,clip,first,energy,intro_db,intro_pk=pcm_metrics(wave,intro)
    insist(peak>500 and clip==0 and peak<=27580,"unexpected peaks or silence")
    maxerr=compare_windows(wave,p,tr,assets)
    insist(maxerr<=1,"reconstructed audio differs at sampled edit boundaries")
    cue_len=tail=gap=None
    spmean=mumax=None
    if r==5:
        insist(len(e)==1 and roles==["instrumental"] and e[0]["source_frame"]==0 and
               e[0]["frames"]==assets[e[0]["asset"]]["frames"],"incomplete song")
        db=10*np.log10(np.maximum(energy,1e-12))
        on=np.flatnonzero(db>max(-56,np.percentile(db,80)-32))
        gap=(np.diff(on).max(initial=1)-1)*.1
        insist(gap<=1.5,"extended internal quiet in complete music")
    if r in (6,7,8,9):
        length=(s[0]["end"]-s[0]["start"])/rate
        insist((20<=length<=60) if r in (6,7) else (1<=length<=8),"intro duration")
        insist(kinds[-1]=="complete_instrumental","music body")
        if r in (6,8):
            insist(intro_db<-48,"quiet introduction level")
            if kinds[0]=="digital_silence":insist(intro_pk==0,"digital silence is nonzero")
        else:insist(kinds[0]=="spoken_intro","spoken introduction")
    if r==10:insist(roles==["film_mix"],"movie mix")
    if r in (11,12,13,27):
        cue=next(x for x in s if x["kind"]=="music_only")
        cue_len=(cue["end"]-cue["start"])/rate
        tail=(s[-1]["end"]-s[-1]["start"])/rate
        insist(kinds[-1]=="film_dialogue" and tail>30,"dialogue observation tail")
        if r==11:insist(0<cue_len<60,"<1-minute case")
        if r==12:insist(60<=cue_len<120,"1–2 minute case")
        if r==13:insist(120<=cue_len<=300,"boundary case")
        if r==27:
            insist(kinds[0]=="unscored_film" and roles[0]=="film_no_music" and
                   s[0]["end"]==120*RATE and cue_len>300 and
                   len([x for x in e if x["kind"]=="music_only"])==1,"120 s scene / continuous long music")
        if r in (13,27):
            expect=p["expected"]
            insist(expect[1]["allowed"]==["Movie","Music"] and
                   expect[-1]["start"]==cue["end"]+30*rate and expect[-1]["allowed"]==["Movie"],
                   "optional switch and return deadline")
    if r==14:
        insist(kinds==["film_dialogue","music_only"]*4+["film_dialogue"],"alternations")
    if r==15:insist("film_mix" in roles and bool({"electronic_sfx","game_foley"}&set(roles)),"film/game overlap")
    if r in (16,17,18,19):
        target={16:["podcast"],17:["interview"],18:["documentary_voice"],
                19:["podcast","interview","documentary_voice"]}[r]
        insist(roles[0] in target and roles[1]=="instrumental" and
               e[0]["output_frame"]==e[1]["output_frame"] and e[0]["frames"]==e[1]["frames"],"unaligned speech/bed")
        diff=tr["speech_minus_music_db_measured"]
        insist(abs(diff-p["speech_minus_music_db"])<.05 and
               (-3<=diff<=3 if r==19 else diff>=8),"speech–music level difference")
    if r==20:insist(kinds==["music_intro","speech_only"] and roles[1] in ("interview","podcast"),"podcast intro")
    if r in (21,22):
        insist(len(roles)==1 and roles[0]==("telephone" if r==21 else "podcast"),"speech provenance")
        a=e[0];score=screen[a["asset"]]
        ix=int(a["source_frame"]/RATE/.48)
        end=max(ix+1,int((a["source_frame"]+a["frames"])/RATE/.48))
        y=np.array(score[ix:end])
        spmean=float(y[:,0].mean());mumax=float(y[:,1].max())
        insist(float(np.mean(y[:,1]>.4))<.04 and y[:,1].mean()<.12,"source music screen")
    if r==23:insist("instrumental" in roles and len(e)>4,"missing game music or events")
    if r==24:insist(set(roles)<={"electronic_sfx","game_foley"} and len(e)>4,"music in SFX-only plan")
    if r in (25,26):
        insist(first is not None and first/rate<=.05,"cold start exceeds 50 ms")
        insist(roles[0] in (("instrumental","vocal_music") if r==25 else ("dialogue_program",)),"wrong startup material")
    if r not in (13,27):
        allowed="non-music" if r==24 else ("Music" if r in (5,6,7,8,9,25) else "Movie")
        insist(len(p["expected"])==1 and p["expected"][0]["allowed"]==[allowed],"static profile expectation")
    return dict(case=p["id"],row=r,seconds=round(info.duration,6),status="PASS",sha256=tr["wav_sha256"],
                peak_dbfs=round(20*np.log10(peak/32768),3),saturated_samples=clip,
                first_active_ms=round(first/rate*1000,2) if first is not None else None,
                longest_internal_quiet_s=gap,intro_rms_dbfs=round(float(intro_db),2) if intro else None,
                music_interval_s=cue_len,return_observation_s=tail,speech_minus_music_db=tr["speech_minus_music_db_measured"],
                input_speech_mean=spmean,input_music_max=mumax,boundary_error_pcm_lsb=maxerr)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("--all-inputs",action="store_true",help="also hash every raw download and prepared file")
    args=parser.parse_args();folder=args.run.resolve()
    settings=read_json(folder/"settings.json")
    assets={a["id"]:a for a in read_json(POOL/"assets.json")}
    screen=read_json(POOL/"metadata/screen.json")["assets"]
    from studio_library import load_uploads
    for uploaded in load_uploads():
        a=uploaded["asset"]; assets[a["id"]]=a
        if uploaded.get("scores"):
            screen[a["id"]]=uploaded["scores"]
    files=sorted((folder/"recipes").glob("R*.json"))
    first=settings.get("first_variant",1)
    expected={(r,v) for r in settings["rows"] for v in range(first,first+settings["variants"])}
    ins=read_json(POOL/"downloads.lock.json")
    if args.all_inputs:
        for a in [*ins.values(),*assets.values()]:
            insist(hash_file(ROOT/a["path"])==a["sha256"],"source hash mismatch: "+a["path"])
    rows=[];seen=set();errors=[]
    for path in files:
        rec=read_json(path);p=rec["plan"]
        try:
            rows.append(validate_case(folder,rec,assets,screen));seen.add((p["row"],p["variant"]))
        except Exception as err:
            errors.append({"case":p["id"],"error":str(err)})
    if seen!=expected:
        errors.append({"coverage":sorted(expected-seen)})
    waves=list((folder/"audio").glob("R*/R*.wav"))
    if len(waves)!=len(expected) or len({x["sha256"] for x in rows})!=len(rows):
        errors.append({"count_or_duplicate_issue":len(waves)})
    if rows:
        write_csv(folder/"qa.csv",rows,list(rows[0]))
    report={"expected":len(expected),"passed":len(rows),"errors":errors,
            "by_row":dict(sorted(Counter(r["row"] for r in rows).items())),
            "raw_and_prepared_hashes_verified":args.all_inputs,
            "device_profile_measured":False,
            "scope":"PCM/file integrity, source provenance, sampled reconstruction, input screening and row construction"}
    write_json(folder/"qa.json",report)
    print(report,flush=True)
    if errors:
        raise SystemExit(1)


if __name__=="__main__":
    main()
