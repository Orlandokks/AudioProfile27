"""Measure speech, music, and singing in pool assets using a pinned, local YAMNet."""
import argparse
import csv
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import ROOT, POOL, executable, hash_file, read_json, write_json, writer_lock

MODEL = ROOT/"tools/quality_model/yamnet.onnx"
LABELS = MODEL.with_name("yamnet_class_map.csv")
HOP = 7680
PATCH = 15600
BATCH = 24
ROLES = {"podcast","interview","narration_reading","documentary_voice","dialogue_program","telephone",
         "vocal_music","instrumental"}


def analyze(session, indices, path, start=None, duration=None):
    cmd=[executable("ffmpeg"),"-loglevel","error","-nostdin"]
    if start is not None:cmd += ["-ss",str(start)]
    cmd += ["-i",str(path)]
    if duration is not None:cmd += ["-t",str(duration)]
    cmd+=["-map","0:a:0","-ac","1","-ar","16000","-f","f32le","pipe:1"]
    output=[]
    block_bytes=4*((BATCH-1)*HOP+PATCH)
    tail=b""
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as process:
        while True:
            fresh=process.stdout.read(block_bytes-len(tail))
            if not fresh and output:break
            block=tail+fresh
            x=np.frombuffer(block,dtype="<f4")
            count=max(1,math.ceil(max(0,len(x)-PATCH)/HOP)+1)
            size=(count-1)*HOP+PATCH
            if len(x)<size:x=np.pad(x,(0,size-len(x)))
            y=session.run([session.get_outputs()[0].name],{session.get_inputs()[0].name:x})[0]
            if len(y)<count:raise ValueError("unexpected model frame count")
            output.append(y[:count,indices])
            if len(block)<block_bytes:break
            # Adjacent 0.975 s patches overlap by PATCH-HOP samples.
            tail=block[4*BATCH*HOP:]
        if process.wait():raise subprocess.CalledProcessError(process.returncode,cmd)
    return np.round(np.concatenate(output).astype(np.float64),3).tolist()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roles",nargs="+",default=sorted(ROLES))
    args=parser.parse_args()
    folder=POOL/"metadata/screen"
    with writer_lock(folder):
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=3
        opts.inter_op_num_threads=1
        session=ort.InferenceSession(str(MODEL),sess_options=opts,providers=["CPUExecutionProvider"])
        with LABELS.open() as stream:
            ids={x["display_name"]:int(x["index"]) for x in csv.DictReader(stream)}
        names=["Speech","Music","Singing"]
        indices=[ids[n] for n in names]
        model_hash=hash_file(MODEL)
        assets=read_json(POOL/"assets.json")
        previous=POOL/"metadata/screen.json"
        prior=read_json(previous) if previous.exists() else {}
        active_ids={a["id"] for a in assets if a["role"] not in args.roles}
        summary={k:v for k,v in prior.get("assets",{}).items() if k in active_ids} if prior.get("model_sha256")==model_hash else {}
        for asset in assets:
            if asset["role"] not in args.roles:
                continue
            path=folder/(asset["id"]+".json")
            cached=read_json(path) if path.exists() else {}
            if cached.get("asset_sha256")!=asset["sha256"] or cached.get("model_sha256")!=model_hash:
                scores=analyze(session,indices,ROOT/asset["path"])
                cached={"asset_sha256":asset["sha256"],"model_sha256":model_hash,
                        "columns":names,"hop_seconds":0.48,"scores":scores}
                write_json(path,cached,None)
            summary[asset["id"]]=cached["scores"]
            print(asset["id"],len(cached["scores"]),flush=True)
        write_json(POOL/"metadata/screen.json",{"model_sha256":model_hash,"columns":names,
                   "hop_seconds":0.48,"assets":summary},None)


if __name__=="__main__":
    main()
