"""Generate source-aware audio batches from the original row templates, or a user's material choices."""
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from catalog import make_catalog
from common import ROOT, POOL, RATE, fingerprint, hash_file, read_json, write_json, write_csv, writer_lock
from generate import parse_rows, render, write_indices
from studio_library import BY_ROW, SLOTS, StudioBuilder, StudioLibrary, record_key, slot_for

RULES = {r["id"]:r for r in read_json(ROOT/"config/scenarios.json")}
DEFAULT_HISTORY = "baseline_05_27"


def read_history(folders):
    for folder in folders:
        with (Path(folder)/"manifest.jsonl").open(encoding="utf-8") as f:
            for line in f:
                yield json.loads(line)["plan"]


def validate_options(lib, rows, selections, values):
    for row, slots in selections.items():
        if row not in rows or not isinstance(slots,dict):raise ValueError("选择的素材不属于当前场景")
        for slot, ids in slots.items():
            if slot not in BY_ROW[row] or not isinstance(ids,list):raise ValueError("素材位置无效")
            if len(ids)!=len(set(ids)):raise ValueError("同一素材被重复指定")
            for k in ids:
                if k not in lib.assets or lib.assets[k]["role"] not in SLOTS[slot][1]:
                    raise ValueError("素材与该位置类型不兼容")
    for row,value in values.items():
        if row not in rows or value not in RULES[row].get("values",[]):raise ValueError("参数不在该行的可选范围内")


def diversity(folder, lib, previous, plans):
    def inventory(items):
        groups=defaultdict(set);cuts=defaultdict(set);cases=Counter()
        for p in items:
            slots=set()
            for e in p["events"]:
                a=lib.assets[e["asset"]]; key=(p["row"],slot_for(p["row"],e["kind"]))
                groups[key].add(lib.work(a));slots.add(key)
                cuts[key].add((record_key(a),round(a["raw_start_seconds"]*RATE)+e["source_frame"],e["frames"]))
            cases.update(slots)
        return groups,cuts,cases
    old,before,_=inventory(previous);now,after,n=inventory(plans)
    heard=defaultdict(list)
    overlap_seconds=Counter(); duration_seconds=Counter()
    for collection,measure in [(previous,False),(plans,True)]:
        for p in collection:
            for e in p["events"]:
                a=lib.assets[e["asset"]]; slot=slot_for(p["row"],e["kind"]); key=(p["row"],slot)
                origin=(key,record_key(a)); start=round(a["raw_start_seconds"]*RATE)+e["source_frame"]
                end=start+e["frames"]; intervals=heard[origin]
                if measure:
                    duration_seconds[key]+=e["frames"]/RATE
                    overlap_seconds[key]+=sum(max(0,min(end,b)-max(start,i)) for i,b in intervals)/RATE
                merged=[]
                for i,b in sorted(intervals+[(start,end)]):
                    if merged and merged[-1][1]>=i:merged[-1]=(merged[-1][0],max(merged[-1][1],b))
                    else:merged.append((i,b))
                heard[origin]=merged
    rows=[]
    for key,works in sorted(now.items()):
        rows.append(dict(row=key[0],slot=key[1],slot_name=SLOTS[key[1]][0],new_samples=n[key],
                         unique_works_or_effects=len(works),works_new_to_this_row_slot=len(works-old[key]),
                         combined_unique=len(works|old[key]),distinct_source_edits=len(after[key]),
                         used_source_seconds=round(duration_seconds[key],3),reused_source_seconds=round(overlap_seconds[key],3),
                         reused_percent=round(100*overlap_seconds[key]/duration_seconds[key],2),
                         exact_edits_also_in_history=len(after[key]&before[key]),
                         work_ids=" | ".join(sorted(works))))
    write_csv(folder/"diversity.csv",rows,list(rows[0]))


def run_batch(name, rows, count, first, seed, history=(), selections=None, values=None,
              include_uploads=False, progress=None, check=False):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}",name):raise ValueError("批次名无效")
    if not rows or any(r not in RULES for r in rows) or not 1<=count<=500 or not 1<=first<=999 or first+count>1000:
        raise ValueError("样本数量或编号超出范围")
    if not isinstance(seed,int) or not 0<=seed<2**63:raise ValueError("随机种子超出范围")
    log=progress or (lambda stage,done,total,case:print(stage,done,"/",total,case,flush=True))
    selections=selections or {};values=values or {}
    folder=ROOT/"runs"/name
    paths=[Path(h).resolve() for h in history]
    if folder.resolve() in paths:raise ValueError("当前批次不能作为自己的历史")
    with writer_lock(folder):
        lib=StudioLibrary(include_uploads)
        validate_options(lib,rows,selections,values)
        inputs={k:a["sha256"] for k,a in lib.assets.items() if k.startswith("up_")}
        history_digest={h.name:hash_file(h/"manifest.jsonl") for h in paths}
        settings=dict(rows=rows,variants=count,first_variant=first,seed=seed,rate=RATE,
            sources=hash_file(POOL/"assets.json"),screen=hash_file(POOL/"metadata/screen.json"),
            rules=hash_file(ROOT/"config/scenarios.json"),engine=fingerprint([hash_file(ROOT/f) for f in
                ["generate_more.py","studio_library.py","generate.py","recipes.py"]]),history=history_digest,
            uploads=inputs,selections={str(r):s for r,s in selections.items()},values={str(r):v for r,v in values.items()})
        if (folder/"settings.json").is_file() and read_json(folder/"settings.json")!=settings:
            raise ValueError("该批次已有不同设置，请使用新的批次名")
        write_json(folder/"settings.json",settings)
        previous=list(read_history(paths))
        for p in previous:lib.remember(p,historical=True)
        total=len(rows)*count; plans=[]
        for row in rows:
            rule=RULES[row] if row not in values else dict(RULES[row],values=[values[row]])
            for v in range(first-1,first+count-1):
                lib.reset_case(row,selections.get(row,{}))
                plan=StudioBuilder(lib,rule,v,seed).build()
                lib.remember(plan)
                plans.append(plan)
                log("plan",len(plans),total,plan["id"])
        records=[]
        qa=[]
        if check:
            from verify import validate_case
        for plan in plans:
            case=plan["id"];r=plan["row"]
            wave=folder/"audio"/f"R{r:02d}_{RULES[r]['slug']}"/(case+".wav")
            recipe=folder/"recipes"/(case+".json")
            if recipe.exists() and wave.exists():
                rec=read_json(recipe)
                if rec["plan"]!=plan or hash_file(wave)!=rec["render"]["wav_sha256"]:
                    raise ValueError("已有文件与配方不相符："+case)
            else:
                result=render(plan,lib.assets,wave)
                rec=dict(plan=plan,render=result,wav=wave.relative_to(folder).as_posix())
                write_json(recipe,rec)
            if check:qa.append(validate_case(folder,rec,lib.assets,lib.scores))
            records.append(rec)
            log("render",len(records),total,case)
        if qa:
            write_csv(folder/"qa.csv",qa,list(qa[0]))
            write_json(folder/"qa.json",dict(expected=total,passed=len(qa),errors=[],device_profile_measured=False))
        write_indices(folder,settings,records,lib.assets,RULES)
        diversity(folder,lib,previous,plans)
        make_catalog(folder,records,lib.assets,RULES,lib.upload_sources if include_uploads else None)
        return folder


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rows",default="5-27");p.add_argument("--count",type=int,default=10)
    p.add_argument("--first",type=int,default=7);p.add_argument("--seed",type=int,default=20261202)
    p.add_argument("--run",required=True);p.add_argument("--history",nargs="*",default=[DEFAULT_HISTORY])
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    print(run_batch(a.run,parse_rows(a.rows),a.count,a.first,a.seed,[ROOT/"runs"/h for h in a.history],check=a.check))
