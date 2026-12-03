"""Measure each complete delivered section of row 27 with the pinned local acoustic model."""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort

from screen import MODEL, LABELS, analyze
from common import RATE, read_json, write_csv


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    folder=parser.parse_args().run.resolve()
    opts=ort.SessionOptions();opts.intra_op_num_threads=3;opts.inter_op_num_threads=1
    session=ort.InferenceSession(str(MODEL),sess_options=opts,providers=["CPUExecutionProvider"])
    with LABELS.open() as src:
        idx={r["display_name"]:int(r["index"]) for r in csv.DictReader(src)}
    rows=[]
    for path in sorted((folder/"recipes").glob("R27_*.json")):
        rec=read_json(path)
        for section in rec["plan"]["sections"]:
            start,end=[section[key]/RATE for key in ("start","end")]
            values=np.array(analyze(session,[idx["Speech"],idx["Music"]],folder/rec["wav"],start,end-start))
            rows.append(dict(case=rec["plan"]["id"],kind=section["kind"],start_s=start,end_s=end,windows=len(values),
                             speech_mean=round(float(values[:,0].mean()),4),music_mean=round(float(values[:,1].mean()),4),
                             music_p95=round(float(np.quantile(values[:,1],.95)),4),
                             fraction_music_above_0_4=round(float(np.mean(values[:,1]>.4)),4)))
    write_csv(folder/"long_scene_acoustics.csv",rows,list(rows[0]))
    print(len(rows),"complete rendered sections screened")


if __name__=="__main__":main()
