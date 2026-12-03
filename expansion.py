"""Add new works to the original pool, including speech-screened scenes from feature films."""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np
from common import POOL, ROOT, RATE, executable, read_json, write_json, write_csv, writer_lock
from prepare import AUDIO, META, inspect_media, register, slug, source_windows

SCREEN_ROLES = {"instrumental", "vocal_music", "podcast", "interview", "documentary_voice",
                "telephone", "dialogue_program", "narration_reading"}


def score(records):
    if not records:
        return {}
    worker = os.environ.get("SCREEN_PY") or sys.executable
    files = {a["sha256"]: ROOT/a["path"] for a in records}
    env = dict(os.environ, FFMPEG=executable("ffmpeg"))
    missing = [(d, p) for d, p in files.items() if not (META/"acoustic_cache"/(d+".json")).exists()]
    if missing:
        subprocess.run([worker, "-B", str(ROOT/"tools/score_files.py"),
                        *(d+"="+str(p) for d,p in missing)], check=True, env=env)
    return {a["id"]: read_json(META/"acoustic_cache"/(a["sha256"]+".json"))["scores"] for a in records}


def speech_ranges(scores, duration):
    # Each score covers a 0.975 s window at a 0.48 s hop. Leave a guard on both sides.
    arr = np.asarray(scores)
    bad = np.convolve(arr[:, 1], np.ones(3)/3, "same") > .075
    bad |= arr[:, 1] > .24
    indices = np.flatnonzero(np.diff(np.r_[False, ~bad, False]))
    found = []
    for left, right in zip(indices[::2], indices[1::2]):
        start, stop = round(left*.48+1.0, 3), round(min(duration, right*.48)-1.0, 3)
        if stop-start < 19 or arr[left:right, 0].mean() < .30:
            continue
        found.append((start, round(stop-start, 3)))
    return sorted(found, key=lambda item: -item[1])[:3]


def convert_item(item, origin, scratch):
    raw = ROOT/origin["path"]
    rid = {item["id"]:origin["sha256"]}
    ident, role = item["id"], item["role"]
    records, levels, scores = [], {}, {}
    def add(key, kind, source, begin, length, rate, ch, member=None, **extra):
        register(key, kind, source, rid, member, begin, length, rate, ch, records, levels)
        a = records[-1]
        a.update(edition="expansion", **extra)
        return a

    if role in {"archive_feature", "archive_documentary"}:
        duration, rate, ch = inspect_media(raw)
        feature = role == "archive_feature"
        length = min(205 if feature else 110, duration*.40)
        count = 6 if feature else min(5, max(2, int(duration//110)))
        starts = np.linspace(duration*.09, duration*.92-length, count)
        candidates = []
        for j, begin in enumerate(starts, 1):
            start = round(float(begin), 3)
            a = add(f"{ident}_s{j:02d}", "film_mix" if feature else "documentary_mix",
                    raw, start, length, rate, ch)
            candidates.append(a)
        candidate_scores = score(candidates)
        for a in candidates:
            for j,(relative, size) in enumerate(speech_ranges(candidate_scores[a["id"]], a["seconds"]), 1):
                begin = round(a["raw_start_seconds"]+relative, 3)
                speech = add(a["id"]+f"_speech{j}", "dialogue_program" if feature else "documentary_voice",
                             raw, begin, size, rate, ch, selection_method="screened original soundtrack")
                if feature and size >= 120.01:
                    alias = dict(speech, id=speech["id"]+"_unscored", role="film_no_music",
                                 alias_of=speech["id"], selection_method="continuous low-music original soundtrack")
                    records.append(alias)
                    levels[alias["id"]] = levels[speech["id"]]
        scores.update(candidate_scores)
    elif item["ext"] == "zip":
        with zipfile.ZipFile(raw) as archive:
            names = sorted(n for n in archive.namelist() if Path(n).suffix.lower() in AUDIO and
                           not any(p.startswith((".", "__MACOSX")) for p in Path(n).parts))
            # Retro set contains multiple numbered takes. Keep three per sound family.
            if role == "retro_effects_pack":
                from collections import Counter
                seen = Counter()
                kept = []
                for name in names:
                    family = re.sub(r"[\s_\d-]+$", "", Path(name).stem.lower())
                    group = str(Path(name).parent)+"/"+family
                    if seen[group] < 3:
                        kept.append(name)
                    seen[group] += 1
                names = kept
            keys = set()
            for name in names:
                key = ident+"_"+slug(Path(name).stem)
                if key in keys:
                    continue
                keys.add(key)
                f = scratch/("media"+Path(name).suffix)
                with archive.open(name) as src, f.open("wb") as dest:
                    shutil.copyfileobj(src, dest)
                duration, rate, ch = inspect_media(f)
                kind = "electronic_sfx" if role == "retro_effects_pack" else "instrumental"
                add(key, kind, f, 0., None, rate, ch, name, tags=["game_music"] if kind=="instrumental" else [])
                f.unlink()
    else:
        duration, rate, ch = inspect_media(raw)
        windows = list(source_windows(duration, role))
        for j,(begin, length) in enumerate(windows, 1):
            key = ident if len(windows) == 1 else ident+f"_p{j:02d}"
            add(key, role, raw, begin, length, rate, ch)
    if not records:
        raise ValueError(f"{ident} contained no usable audio")
    scores.update(score([a for a in records if a["role"] in SCREEN_ROLES]))
    return records, levels, scores


def extend(wait=False):
    items = [i for i in read_json(ROOT/"config/sources.json") if i.get("edition") == "expansion"]
    assets = [a for a in read_json(POOL/"assets.json") if a.get("edition") != "expansion"]
    base_ids = {a["id"] for a in assets}
    levels = {k:v for k,v in read_json(META/"levels_100ms.json").items() if k in base_ids}
    screen = read_json(META/"screen.json")
    scores = {k:v for k,v in screen["assets"].items() if k in base_ids}
    pending = {i["id"]:i for i in items}
    scratch_root = POOL / "_scratch"
    scratch_root.mkdir(exist_ok=True)
    with writer_lock(POOL/"prepared"), tempfile.TemporaryDirectory(dir=scratch_root) as temp:
        scratch = Path(temp)
        while pending:
            lock = read_json(POOL/"downloads.lock.json")
            ready = [k for k in pending if k in lock]
            if not ready and not wait:
                raise ValueError("Download missing sources first: "+", ".join(pending))
            if not ready:
                time.sleep(4)
                continue
            for k in ready:
                item = pending.pop(k)
                cache = META/"expansion_entries"/(k+".json")
                cached = read_json(cache) if cache.exists() else {}
                if cached.get("raw_sha256") != lock[k]["sha256"] or cached.get("version") != 1:
                    a, lev, scr = convert_item(item, lock[k], scratch)
                    cached = dict(version=1, raw_sha256=lock[k]["sha256"], assets=a, levels=lev, scores=scr)
                    write_json(cache, cached, None)
                assets.extend(cached["assets"])
                levels.update(cached["levels"])
                scores.update(cached["scores"])
                print(k, len(cached["assets"]), "prepared;", len(pending), "sources left", flush=True)
        assets.sort(key=lambda a:a["id"])
        if len({a["id"] for a in assets}) != len(assets):
            raise ValueError("Conflicting normalized asset IDs")
        write_json(META/"levels_100ms.json", levels, None)
        write_json(META/"screen.json", dict(screen, assets=scores), None)
        write_json(POOL/"assets.json", assets)
        write_csv(POOL/"asset_index.csv", assets, ["id","role","seconds","raw_ids","raw_start_seconds",
                  "archive_member","raw_sample_rate","raw_channels","sha256","path","edition","selection_method"])
        print("Ready:",len(assets),"assets", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wait", action="store_true", help="process completed downloads while fetch runs")
    extend(parser.parse_args().wait)
