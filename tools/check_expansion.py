"""Audit cross-release file identity, row coverage and source diversity for the expansion."""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import ROOT, POOL, RATE, hash_file, read_json, write_json
from studio_library import StudioLibrary, ROLE_NAMES


def records(folder):
    import json
    with (folder/"manifest.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def audit(folder,baseline):
    lib=StudioLibrary(False)
    old,new=records(baseline),records(folder)
    seen_ids=set();byrow=Counter()
    all_hashes=[]
    for run,batch in [(baseline,old),(folder,new)]:
        hashes=[]
        for rec in batch:
            p=rec["plan"]
            if p["id"] in seen_ids:raise ValueError("duplicate release sample ID: "+p["id"])
            seen_ids.add(p["id"]);byrow[p["row"]]+=1
            digest=hash_file(run/rec["wav"])
            if digest!=rec["render"]["wav_sha256"]:raise ValueError("WAV differs: "+p["id"])
            hashes.append(digest)
        all_hashes.append(hashes)
    old_hash,new_hash=map(set,all_hashes)
    duplicates=len(old_hash&new_hash)
    if duplicates or len(new_hash)!=len(new):raise ValueError("duplicate new output audio")
    config=read_json(folder/"settings.json")
    old_config=read_json(baseline/"settings.json")
    if set(byrow)!=set(config["rows"]) or set(byrow.values())!={config["variants"]+old_config["variants"]}:
        raise ValueError("incomplete combined coverage")
    expanded={k for k,s in lib.sources.items() if s.get("edition")=="expansion"}
    additions=[a for a in lib.assets.values() if a.get("edition")=="expansion"]
    by_type=Counter(a["role"] for a in additions)
    used={s for rec in new for e in rec["plan"]["events"] for s in lib.assets[e["asset"]]["raw_ids"]}
    with (folder/"diversity.csv").open(encoding="utf-8-sig") as f:div=list(csv.DictReader(f))
    with (folder/"qa.csv").open(encoding="utf-8-sig") as f:qa=list(csv.DictReader(f))
    if len(qa)!=len(new) or any(q["status"]!="PASS" for q in qa):raise ValueError("incomplete acoustic QA")
    types={r:len({lib.work(a) for a in lib.assets.values() if a["role"]==r}) for r in ROLE_NAMES}
    duration=[sum(r["plan"]["frames"] for r in batch)/RATE for batch in (old,new)]
    summary=dict(new_count=len(new),baseline_count=len(old),total_count=len(seen_ids),
        combined_count_each=dict(sorted(byrow.items())),new_seconds=duration[1],combined_seconds=sum(duration),
        new_wav_bytes=sum((folder/r["wav"]).stat().st_size for r in new),
        duplicate_new_wav_hashes=len(new)-len(new_hash),new_wavs_matching_baseline=duplicates,
        raw_downloads=len(read_json(POOL/"downloads.lock.json")),added_raw=len(expanded),
        prepared_count=len(lib.assets),new_prepared_count=len(additions),new_prepared_by_role=by_type,
        distinct_prepared_files=len({a["path"] for a in lib.assets.values()}),
        directly_selectable=sum(a["role"] in ROLE_NAMES for a in lib.assets.values()),
        works_per_material_role=types,raw_sources_used_by_new=len(used),new_raw_sources_used=len(used&expanded),
        all_wavs_rehashed=True,new_rows_passed=len(qa),
        max_boundary_error_pcm_lsb=max(int(q["boundary_error_pcm_lsb"]) for q in qa),
        saturated_samples=sum(int(q["saturated_samples"]) for q in qa),
        per_slot_diversity=[{k:r[k] for k in ("row","slot","unique_works_or_effects",
              "works_new_to_this_row_slot","combined_unique","reused_percent")} for r in div],
        device_profile_measured=False)
    write_json(folder/"release_audit.json",summary)
    print({k:v for k,v in summary.items() if k not in ("per_slot_diversity","combined_count_each","new_prepared_by_role","works_per_material_role")})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",default="expansion_05_27");p.add_argument("--baseline",default="baseline_05_27")
    args=p.parse_args();audit(ROOT/"runs"/args.run,ROOT/"runs"/args.baseline)
