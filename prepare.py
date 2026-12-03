"""Convert downloaded recordings and production stems into a seekable, lossless pool."""
import argparse
import json
import re
import shutil
import subprocess
import struct
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf

from common import (POOL, RATE, ROOT, executable, fingerprint, hash_file, read_json,
                    staged, write_csv, write_json, writer_lock)

PREP = POOL / "prepared"
META = POOL / "metadata"
AUDIO = {".wav", ".flac", ".ogg", ".aif", ".aiff", ".mp3", ".m4a"}
VERSION = 3


def inspect_media(path):
    data = subprocess.check_output([executable("ffprobe"), "-v", "error", "-select_streams",
                                    "a:0", "-show_entries", "stream=sample_rate,channels,duration:format=duration",
                                    "-of", "json", str(path)])
    record = json.loads(data)
    stream = record["streams"][0]
    return float(stream.get("duration") or record["format"]["duration"]), int(stream["sample_rate"]), int(stream["channels"])


def levels(path):
    pieces = []
    hop = RATE // 10
    with sf.SoundFile(path) as src:
        for block in src.blocks(blocksize=hop*100, dtype="float32", always_2d=True):
            if len(block) % hop:
                block = np.pad(block, ((0, hop-len(block) % hop), (0,0)))
            energy = np.mean(block.reshape(-1,hop,2)**2, axis=(1,2), dtype=np.float64)
            pieces.extend(np.round(10*np.log10(np.maximum(energy,1e-12)),1).tolist())
    return pieces


def register(asset_id, role, raw, raw_ids, member, begin, length, raw_rate, raw_ch, records, envs, extra=None):
    signature = fingerprint([VERSION, asset_id, role, raw_ids, member, begin, length, raw_rate, raw_ch] + ([] if extra is None else [extra]))
    meta = META / "entries" / (asset_id + ".json")
    target = PREP / role / (asset_id + ".flac")
    if meta.exists() and target.is_file():
        cached = read_json(meta)
        if cached.get("signature") == signature and target.stat().st_size == cached["bytes"]:
            envs[asset_id] = cached.pop("rms_db_100ms")
            records.append(cached)
            return
    with staged(target) as temp:
        if role == "silence":
            with sf.SoundFile(temp, "w", RATE, 2, format="FLAC", subtype="PCM_16") as out:
                zero = np.zeros((RATE,2), np.int16)
                for _ in range(int(length)):
                    out.write(zero)
        else:
            cmd = [executable("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
            if begin:
                cmd += ["-ss", f"{begin:.6f}"]
            cmd += ["-i", str(raw), "-map", "0:a:0", "-vn", "-sn", "-dn", "-map_metadata", "-1"]
            if length is not None:
                cmd += ["-t", f"{length:.6f}"]
            cmd += ["-ar", str(RATE), "-ac", "2", "-c:a", "flac", "-sample_fmt", "s16",
                    "-compression_level", "3", str(temp)]
            subprocess.run(cmd, check=True)
    info = sf.info(target)
    if info.frames == 0 or info.samplerate != RATE or info.channels != 2:
        raise ValueError(f"invalid converted audio: {asset_id}")
    db = levels(target)
    if role != "silence" and max(db) < -75:
        raise ValueError(f"silent source: {asset_id}")
    rec = {"id": asset_id, "role": role, "path": target.relative_to(ROOT).as_posix(),
           "frames": info.frames, "seconds": round(info.frames/RATE,6), "sha256": hash_file(target),
           "bytes": target.stat().st_size, "raw_ids": list(raw_ids),
           "raw_sha256": list(raw_ids.values()), "archive_member": member,
           "raw_start_seconds": begin, "raw_sample_rate": raw_rate, "raw_channels": raw_ch,
           "signature": signature}
    write_json(meta, dict(rec,rms_db_100ms=db), None)
    records.append(rec)
    envs[asset_id] = db


def source_windows(duration, role):
    if role in {"podcast", "interview", "narration_reading"}:
        # Bypass theme, credits and program announcements. Take distinct parts of each program.
        margin = min(80., duration*.17)
        useful = duration-2*margin
        count = max(1,min(4,int(useful//65)))
        length = min(95., useful/count)
        for frac in np.linspace(.08,.92,count):
            yield round(margin+float(frac)*(useful-length),3), round(length,3)
    elif role == "documentary_voice" and duration > 180:
        length = min(120.,duration*.15)
        for frac in np.linspace(.07,.90,8):
            yield round(float(frac)*(duration-length),3),length
    else:
        yield 0.,None


def slug(s):
    return re.sub(r"[^a-z0-9]+","_",s.lower()).strip("_")


def zip_role(item, member):
    name = Path(member).stem.lower()
    if item["role"] == "electronic_sfx_pack":
        return "electronic_sfx"
    if item["role"] == "game_foley_pack":
        return "game_foley"
    if item["id"] == "spring_fx":
        return "film_no_music"
    if item["role"] == "documentary_stem_pack":
        if re.search(r"narr|voice|locuci|narrat|vocal|(?:^|[ _-])vo(?:[ _.-]|$)", name):
            return "documentary_voice"
        return None
    if item["id"] == "cosmos_stems":
        if re.match(r"fran[ck]+\s|victor\s", name): return "dialogue_track"
        if re.match(r"(?:amb (?:2|5|13)|fx (?:8|10|20|33))_01$",name): return "scene_component"
        if name.startswith(("amb ","fx ")): return None
        if re.search("dialog|voice|speech",name): return "dialogue"
        if re.search("effect|foley|(?:^|[_ -])(?:sfx|fx)(?:$|[_ -])",name): return "film_effects"
        if re.search("full|master|final.?mix|stereo.?mix",name): return "film_mix"
    return None


def bwf_anchor(path):
    with path.open("rb") as f:
        f.seek(12)
        while (header:=f.read(8)) and len(header)==8:
            key,length=struct.unpack("<4sI",header)
            if key==b"bext" and length>=346:
                f.seek(338,1)
                return struct.unpack("<Q",f.read(8))[0]
            if key==b"data":
                break
            f.seek(length+(length%2),1)
    return None


def combine_cast(records, envs, scratch):
    from contextlib import ExitStack
    voices=sorted((a for a in records if a["role"]=="dialogue_track"),key=lambda a:a["id"])
    parts=sorted((a for a in records if a["role"]=="scene_component"),key=lambda a:a["id"])
    if not voices:
        return
    anchors={a.get("bwf_time_reference_samples") for a in voices+parts}
    if None in anchors or len(anchors)!=1:
        raise ValueError(f"inconsistent production time references: {anchors}")
    # All original actors' WAV tracks share a common start in the production timeline.
    if max(a["frames"] for a in voices)-min(a["frames"] for a in voices)>RATE:
        raise ValueError("actor stem alignment requires review")
    specifications=[("cosmos_cast","dialogue_program",[(a,1.0) for a in voices]),
                    ("cosmos_no_score","film_no_music",[(a,1.0) for a in voices]+[(a,.28) for a in parts])]
    for key,role,inputs in specifications:
        cache=META/"entries"/(key+".json")
        signature=fingerprint([(a["sha256"],g) for a,g in inputs])
        if cache.exists() and (PREP/role/(key+".flac")).is_file():
            row=read_json(cache)
            if row.get("mix_signature")==signature:
                envs[key]=row.pop("rms_db_100ms");records.append(row);continue
        total=max(a["frames"] for a,g in inputs)
        target=scratch/(key+".wav")
        peak=0.
        with ExitStack() as stack,sf.SoundFile(target,"w",RATE,2,format="WAV",subtype="FLOAT") as out:
            streams=[(stack.enter_context(sf.SoundFile(ROOT/a["path"])),g) for a,g in inputs]
            for start in range(0,total,RATE*4):
                mix=np.zeros((min(RATE*4,total-start),2),np.float32)
                for stream,g in streams:
                    audio=stream.read(len(mix),dtype="float32",always_2d=True)
                    mix[:len(audio)]+=audio*g
                peak=max(peak,float(np.max(np.abs(mix))))
                out.write(mix)
        gain=min(1.,.86/max(peak,1e-12))
        with sf.SoundFile(target,"r+") as out:
            for start in range(0,total,RATE*4):
                out.seek(start)
                x=out.read(min(RATE*4,total-start),dtype="float32",always_2d=True)
                out.seek(start)
                out.write(x*gain)
        rid={"cosmos_stems":voices[0]["raw_sha256"][0]}
        register(key,role,target,rid,"synchronised production stems",0.,None,RATE,2,records,envs,extra=signature)
        rec=records[-1]
        rec["bwf_time_reference_samples"]=next(iter(anchors))
        rec["inputs"]=[{"asset":a["id"],"archive_member":a["archive_member"],"gain":g*gain,
                        "source_frame":0,"output_frame":0} for a,g in inputs]
        rec["mix_signature"]=signature
        write_json(cache,dict(rec,rms_db_100ms=envs[key]),None)
        target.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--available", action="store_true", help="prepare sources fetched so far")
    args = parser.parse_args()
    items = read_json(ROOT/"config/sources.json")
    items = [a for a in items if a.get("edition") != "expansion"]
    locked = read_json(POOL/"downloads.lock.json")
    missing = [a["id"] for a in items if a["id"] not in locked]
    if missing and not args.available:
        raise SystemExit(f"Run tools/fetch.py first. Missing {missing}")
    scratch = POOL/"_scratch"
    scratch.mkdir(exist_ok=True)
    records, envs = [], {}
    with writer_lock(PREP), tempfile.TemporaryDirectory(dir=scratch) as tmp:
        for item in items:
            ident = item["id"]
            if ident not in locked or item.get("usage")=="archive_only":
                continue
            origin = locked[ident]
            raw = ROOT/origin["path"]
            rid = {ident:origin["sha256"]}
            def convert(path, key, role, member=None):
                duration, rate, channels = inspect_media(path)
                windows = list(source_windows(duration,role))
                for j,(begin,length) in enumerate(windows):
                    label = key if len(windows)==1 else f"{key}_p{j+1:02}"
                    register(label,role,path,rid,member,begin,length,rate,channels,records,envs)
            if item["ext"] != "zip":
                convert(raw, ident, item["role"])
            else:
                before = len(records)
                with zipfile.ZipFile(raw) as z:
                    seen = set()
                    for name in sorted(z.namelist()):
                        path = Path(name)
                        if path.suffix.lower() not in AUDIO or any(x.startswith((".","__MACOSX")) for x in path.parts):
                            continue
                        role = zip_role(item,name)
                        if not role:
                            continue
                        key = ident + "_" + slug(path.stem)
                        if key in seen:
                            continue
                        seen.add(key)
                        temp = Path(tmp)/("member"+path.suffix)
                        with z.open(name) as src,temp.open("wb") as dst:
                            shutil.copyfileobj(src,dst,1024*1024)
                        convert(temp,key,role,name)
                        if role in ("dialogue_track","scene_component"):
                            row=records[-1]
                            row["bwf_time_reference_samples"]=bwf_anchor(temp)
                            write_json(META/"entries"/(key+".json"),dict(row,rms_db_100ms=envs[key]),None)
                        temp.unlink()
                if before == len(records):
                    raise ValueError(f"No usable member in {ident}; inspect its filenames")
            print(f"{ident}: pool now contains {len(records)} assets",flush=True)
        combine_cast(records,envs,Path(tmp))
        for seconds in [3,8,20,35,50,65]:
            register(f"silence_{seconds:02}s", "silence",None,{},None,0.,seconds,RATE,2,records,envs)
        # Refreshing the baseline in an existing project keeps already-published extension assets.
        previous_index=POOL/"assets.json"
        if previous_index.exists() and (META/"levels_100ms.json").exists():
            extensions=[a for a in read_json(previous_index) if a.get("edition")=="expansion"]
            if extensions:
                old_levels=read_json(META/"levels_100ms.json")
                records.extend(extensions)
                envs.update({a["id"]:old_levels[a["id"]] for a in extensions})
        if len(records) != len({x["id"] for x in records}):
            raise ValueError("duplicate prepared asset identifiers")
        records.sort(key=lambda x:x["id"])
        write_json(POOL/"assets.json",records)
        write_json(META/"levels_100ms.json",envs,None)
        write_csv(POOL/"asset_index.csv",records,["id","role","seconds","raw_ids","raw_start_seconds",
                  "archive_member","raw_sample_rate","raw_channels","sha256","path"])
        print(f"{len(records)} lossless assets prepared",flush=True)


if __name__ == "__main__":
    main()
