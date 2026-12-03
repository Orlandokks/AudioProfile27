"""Render, resume, and replay the table's audio cases entirely from the local pool."""
import argparse
import json
import platform
import re
from pathlib import Path

import numpy as np
import soundfile as sf

from common import (ROOT, POOL, RATE, hash_file, read_json, staged,
                    writer_lock, write_csv, write_json)
from recipes import Builder, Library
from catalog import make_catalog

BLOCK=2400  # 50 ms
PEAK_CEILING=10**(-1.5/20)


def block_power(x):
    use=len(x)//BLOCK*BLOCK
    if not use:
        return np.array([np.mean(x*x,dtype=np.float64)])
    a=x[:use].reshape(-1,BLOCK*2)
    return np.einsum("ij,ij->i",a,a,dtype=np.float64,optimize=False)/(BLOCK*2)


def to_db(power):
    return float(10*np.log10(max(float(power),1e-14)))


def active_mask(power):
    # Keep energetic frames by a relative gate. Sparse Foley and voice pauses retain dynamics.
    significant=power[power>1e-9]
    ref=np.percentile(significant,80) if len(significant) else 0.
    mask=power>=max(ref*10**(-18/10),1e-10)
    if not np.any(mask):
        mask[np.argmax(power)]=True
    return mask


def render(plan,assets,path):
    mix=np.zeros((plan["frames"],2),np.float32)
    detail=[]
    measure=None
    speech_mask=None
    foreground_db=None
    for e in plan["events"]:
        a=assets[e["asset"]]
        if a["sha256"]!=e["source_sha256"]:
            raise ValueError(f"source manifest changed: {a['id']}")
        with sf.SoundFile(ROOT/a["path"]) as src:
            src.seek(e["source_frame"])
            x=src.read(e["frames"],dtype="float32",always_2d=True)
        if len(x)!=e["frames"]:
            raise ValueError("source ended early: "+a["id"])
        ramp=min(int(RATE*e["fade_ms"]/1000),len(x)//2)
        if ramp>1:
            fade=np.linspace(0.,1.,ramp,dtype=np.float32)[:,None]
            x[:ramp]*=fade
            x[-ramp:]*=fade[::-1]
        power=block_power(x)
        mask=active_mask(power)
        original=to_db(np.mean(power[mask]))
        gain=1.
        if e["target_active_dbfs"] is not None:
            gain=10**((e["target_active_dbfs"]-original)/20)
        if e["kind"]=="foreground_speech":
            speech_mask=mask
            foreground_db=to_db(np.mean(power[mask])*gain**2)
        if e["kind"]=="background_music":
            if speech_mask is None or len(speech_mask)!=len(power):
                raise ValueError("unaligned speech and backing track")
            music_db=to_db(np.mean(power[speech_mask]))
            gain=10**((foreground_db-plan["speech_minus_music_db"]-music_db)/20)
            measure=foreground_db-to_db(np.mean(power[speech_mask])*gain**2)
        x*=np.float32(gain)
        start=e["output_frame"]
        mix[start:start+len(x)]+=x
        detail.append({"asset":a["id"],"gain_linear":float(gain),"source_active_dbfs":round(original,3)})
    peak=float(max(np.max(mix),-np.min(mix)))
    master=min(1.,PEAK_CEILING/max(peak,1e-12))
    with staged(path) as tmp,sf.SoundFile(tmp,"w",RATE,2,format="WAV",subtype="PCM_16") as f:
        for n in range(0,len(mix),RATE*5):
            pcm=np.rint(mix[n:n+RATE*5]*np.float32(master*32768)).clip(-32768,32767).astype("int16")
            f.write(pcm)
    return {"event_gains":detail,"master_gain_linear":master,"sample_peak_dbfs":round(to_db((peak*master)**2),4),
            "speech_minus_music_db_measured":None if measure is None else round(measure,3),
            "wav_sha256":hash_file(path)}


def parse_rows(text):
    out=set()
    for token in text.split(","):
        ends=[int(x) for x in token.strip().split("-")]
        if len(ends)>2 or min(ends)<5 or max(ends)>27 or ends[0]>ends[-1]:
            raise ValueError(f"invalid row selection: {token}")
        out.update(range(ends[0],ends[-1]+1))
    return sorted(out)


def write_indices(folder,settings,records,assets,rules):
    cases,segments,edits,profiles=[],[],[],[]
    for r in records:
        p=r["plan"]; result=r["render"]; case=p["id"]; row=p["row"]; rule=rules[row]
        roles=set();sources=set()
        for e,g in zip(p["events"],result["event_gains"]):
            a=assets[e["asset"]];roles.add(a["role"]);sources.update(a["raw_ids"])
            edits.append({"case":case,"row":row,"layer":e["kind"],"asset":a["id"],
                "output_start_s":round(e["output_frame"]/RATE,6),"output_end_s":round((e["output_frame"]+e["frames"])/RATE,6),
                "prepared_start_s":round(e["source_frame"]/RATE,6),"raw_start_s":round(a["raw_start_seconds"]+e["source_frame"]/RATE,6),
                "duration_s":round(e["frames"]/RATE,6),"raw_ids":" | ".join(a["raw_ids"]),
                "archive_member":a["archive_member"],"gain_linear":g["gain_linear"],
                "master_gain_linear":result["master_gain_linear"],"fade_ms":e["fade_ms"]})
        for s in p["sections"]:
            segments.append(dict(case=case,row=row,kind=s["kind"],start_s=s["start"]/RATE,end_s=s["end"]/RATE))
        for x in p["expected"]:
            profiles.append(dict(case=case,row=row,start_s=x["start"]/RATE,end_s=x["end"]/RATE,
                                 allowed=" | ".join(x["allowed"]),note=x.get("meaning") or x.get("typical_profile") or x.get("aggregate_note","")))
        cases.append({"case":case,"row":row,"category":rule["category"],"material":rule["material"],
                      "expected_profile":rule["expected_profile"],"rule_source":rule["source"],
                      "duration_s":round(p["frames"]/RATE,6),"roles":" | ".join(sorted(roles)),
                      "source_ids":" | ".join(sorted(sources)),"speech_minus_music_db":p["speech_minus_music_db"],
                      "wave":r["wav"],"recipe":"recipes/"+case+".json","sha256":result["wav_sha256"]})
    for name,rows in [("index",cases),("sections",segments),("edits",edits),("expected_profiles",profiles)]:
        write_csv(folder/(name+".csv"),rows,list(rows[0]))
    with staged(folder/"manifest.jsonl") as temp,temp.open("w",encoding="utf-8") as out:
        for r in records:
            out.write(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n")
    write_json(folder/"summary.json",{"rows":settings["rows"],"examples":len(records),
            "variants_per_row":settings["variants"],"hours":sum(r["plan"]["frames"] for r in records)/RATE/3600,
            "wav_bytes":sum((folder/r["wav"]).stat().st_size for r in records),"seed":settings["seed"],
            "sample_rate":RATE,"channels":2,"pcm_bits":16,"used_raw_ids":sorted({s for row in cases for s in row["source_ids"].split(" | ") if s})})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows",default="5-27")
    parser.add_argument("--variants",type=int,default=6)
    parser.add_argument("--seed",type=int,default=20261130)
    parser.add_argument("--run",help="name of a subdirectory of runs/")
    parser.add_argument("--replay",type=Path,help="recreate one saved recipe")
    parser.add_argument("--output",type=Path,help="WAV destination for --replay")
    args=parser.parse_args()
    if args.replay:
        if not args.output or args.output.exists():
            parser.error("--replay requires a new --output WAV file")
        rec=read_json(args.replay)
        assets={a["id"]:a for a in read_json(POOL/"assets.json")}
        from studio_library import load_uploads
        for uploaded in load_uploads():
            a=uploaded["asset"]; assets[a["id"]]=a
        for k in {e["asset"] for e in rec["plan"]["events"]}:
            if hash_file(ROOT/assets[k]["path"])!=assets[k]["sha256"]:
                raise SystemExit("prepared audio hash mismatch: "+k)
        result=render(rec["plan"],assets,args.output)
        if result["wav_sha256"]!=rec["render"]["wav_sha256"]:
            raise SystemExit("replayed PCM file differs from the stored result")
        print("Identical WAV SHA-256",result["wav_sha256"]);return
    ids=parse_rows(args.rows)
    if args.variants<1:
        parser.error("--variants must be positive")
    rules={r["id"]:r for r in read_json(ROOT/"config/scenarios.json")}
    name=args.run or f"rows{'-'.join(map(str,[ids[0],ids[-1]]))}_seed{args.seed}_n{args.variants}"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*",name):
        parser.error("invalid run name")
    folder=ROOT/"runs"/name
    with writer_lock(folder):
        lib=Library()
        settings={"rows":ids,"variants":args.variants,"seed":args.seed,"rate":RATE,
                  "sources":hash_file(POOL/"assets.json"),"screen":hash_file(POOL/"metadata/screen.json"),
                  "levels":hash_file(POOL/"metadata/levels_100ms.json"),"rules":hash_file(ROOT/"config/scenarios.json"),
                  "planner":hash_file(ROOT/"recipes.py"),"renderer":hash_file(Path(__file__)),
                  "python":platform.python_version(),"numpy":np.__version__,"pysoundfile":sf.__version__}
        if (folder/"settings.json").exists() and read_json(folder/"settings.json")!=settings:
            raise SystemExit("This run was built with different inputs or settings. Choose another --run name.")
        write_json(folder/"settings.json",settings)
        records=[]
        for row in ids:
            for v in range(args.variants):
                case=f"R{row:02d}_{v+1:03d}"
                wave=folder/"audio"/f"R{row:02d}_{rules[row]['slug']}"/(case+".wav")
                recipe=folder/"recipes"/(case+".json")
                if wave.exists() and recipe.exists():
                    rec=read_json(recipe)
                    if hash_file(wave)!=rec["render"]["wav_sha256"]:
                        raise ValueError(f"output differs from recipe: {case}")
                else:
                    plan=Builder(lib,rules[row],v,args.seed).build()
                    result=render(plan,lib.assets,wave)
                    rec={"plan":plan,"render":result,"wav":wave.relative_to(folder).as_posix()}
                    write_json(recipe,rec)
                records.append(rec)
                print(case,round(rec["plan"]["frames"]/RATE,2),"seconds",flush=True)
        write_indices(folder,settings,records,lib.assets,rules)
        make_catalog(folder,records,lib.assets,rules)
        print("Completed",len(records),"files in",folder,flush=True)


if __name__=="__main__":
    main()
