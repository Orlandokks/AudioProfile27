"""Cache pinned YAMNet scores by normalized file hash for the pool and local uploads."""
import argparse
import csv
import sys
from pathlib import Path

from screen import MODEL, LABELS, analyze
import onnxruntime as ort

from common import POOL, ROOT, hash_file, read_json, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="+", help="SHA256=absolute audio path")
    args = parser.parse_args()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    opts.inter_op_num_threads = 1
    model_hash = hash_file(MODEL)
    with LABELS.open() as src:
        ids = {r["display_name"]: int(r["index"]) for r in csv.DictReader(src)}
    names = ["Speech", "Music", "Singing"]
    session = None
    for pair in args.file:
        digest, location = pair.split("=", 1)
        out = POOL/"metadata/acoustic_cache"/(digest+".json")
        if out.exists() and read_json(out)["model_sha256"] == model_hash:
            continue
        if session is None:
            session = ort.InferenceSession(str(MODEL), sess_options=opts, providers=["CPUExecutionProvider"])
        scores = analyze(session, [ids[name] for name in names], Path(location))
        write_json(out, dict(asset_sha256=digest, model_sha256=model_hash, columns=names,
                             hop_seconds=.48, scores=scores), None)


if __name__ == "__main__":
    main()
