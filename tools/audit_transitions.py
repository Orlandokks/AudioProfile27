"""Sample final WAVs around the music transitions. Scores describe acoustics, not device profiles."""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import ROOT, RATE, read_json, write_csv
from screen import MODEL, LABELS
import subprocess
from common import executable


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    args=p.parse_args(); folder=args.run.resolve()
    opts=ort.SessionOptions();opts.intra_op_num_threads=3;opts.inter_op_num_threads=1
    model=ort.InferenceSession(str(MODEL),sess_options=opts,providers=["CPUExecutionProvider"])
    with LABELS.open() as f:
        ix={r["display_name"]:int(r["index"]) for r in csv.DictReader(f)}
    rows=[]
    for path in sorted((folder/"recipes").glob("R*.json")):
        r=read_json(path);plan=r["plan"]
        if plan["row"] not in (11,12,13,27):
            continue
        cue=next(s for s in plan["sections"] if s["kind"]=="music_only")
        a,b=cue["start"]/RATE,cue["end"]/RATE
        offsets=[("before",max(0,a-6)),("music_mid",(a+b)/2-3),
                 ("after_music",b+3),("after_deadline",b+32)]
        for tag,t in offsets:
            pcm=subprocess.check_output([executable("ffmpeg"),"-loglevel","error","-nostdin","-ss",str(t),
                  "-i",str(folder/r["wav"]),"-t","6","-ac","1","-ar","16000","-f","f32le","pipe:1"])
            x=np.frombuffer(pcm,dtype="<f4")
            scores=model.run([model.get_outputs()[0].name],{model.get_inputs()[0].name:x})[0]
            rows.append({"case":plan["id"],"location":tag,"start_s":round(t,6),"seconds":6,
                         "speech_mean":round(float(np.mean(scores[:,ix["Speech"]])),4),
                         "music_mean":round(float(np.mean(scores[:,ix["Music"]])),4)})
    write_csv(folder/"transition_acoustics.csv",rows,list(rows[0]))
    print(len(rows),"six-second WAV excerpts screened")


if __name__=="__main__":
    main()
