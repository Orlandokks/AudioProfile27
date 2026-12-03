"""Download the files listed in config/sources.json. Existing files are hash-checked."""
import argparse
import concurrent.futures
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
import sys
from zip_members import subset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common import read_json, writer_lock

POOL = ROOT / "pool"
LOCK = POOL / "downloads.lock.json"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(2**20), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     delete=False) as f:
        json.dump(value, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(f.name, path)


def fetch_one(item, previous):
    name = item["id"]
    target = POOL / "raw" / item["role"] / (name + "." + item["ext"])
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and previous:
        if sha256(target) != previous["sha256"]:
            raise ValueError(f"{name}: cached file differs from the lock")
        return previous
    errors = []
    for url in item["urls"]:
        with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as f:
            tmp = Path(f.name)
        try:
            details = {}
            if item.get("zip_select"):
                details = subset(url, item["zip_select"], tmp)
            else:
                subprocess.run(["curl", "--silent", "--show-error", "--fail", "--location",
                                "--retry", "2", "--connect-timeout", "12", "--max-time", "1200",
                                "--max-filesize", str(item.get("max_bytes", 480000000)), "--output", str(tmp), url], check=True)
            if tmp.stat().st_size < item.get("min_bytes", 10000):
                raise ValueError("unexpected short response")
            with tmp.open("rb") as f:
                if b"<html" in f.read(400).lower():
                    raise ValueError("received HTML instead of media")
            digest = sha256(tmp)
            if previous and digest != previous["sha256"]:
                raise ValueError("source no longer matches locked SHA-256")
            if target.exists() and sha256(target) != digest:
                raise ValueError("a different local file already exists")
            os.replace(tmp, target)
            return {"id": name, "path": target.relative_to(ROOT).as_posix(),
                    "bytes": target.stat().st_size, "sha256": digest, "url": url, **details}
        except (OSError, ValueError, subprocess.SubprocessError) as err:
            errors.append(str(err))
        finally:
            tmp.unlink(missing_ok=True)
    raise RuntimeError(name + ": " + " | ".join(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="+", help="source IDs, default all")
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    items = read_json(ROOT / "config/sources.json")
    if args.only:
        wanted = set(args.only)
        unknown = wanted - {x["id"] for x in items}
        if unknown:
            parser.error(f"unknown IDs: {sorted(unknown)}")
        items = [x for x in items if x["id"] in wanted]
    lock = read_json(LOCK) if LOCK.exists() else {}
    entry_dir = POOL / "metadata/downloads"
    entry_dir.mkdir(parents=True, exist_ok=True)
    for item in items:
        entry = entry_dir / (item["id"]+".json")
        if entry.exists():
            lock[item["id"]] = read_json(entry)
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as workers:
        jobs = {workers.submit(fetch_one, x, lock.get(x["id"])): x["id"] for x in items}
        for job in concurrent.futures.as_completed(jobs):
            key = jobs[job]
            try:
                lock[key] = job.result()
                atomic_json(entry_dir / (key+".json"),lock[key])
                with writer_lock(POOL, ".downloads.writer.lock", wait=True):
                    current = read_json(LOCK) if LOCK.exists() else {}
                    current[key] = lock[key]
                    atomic_json(LOCK, dict(sorted(current.items())))
                print(f"{key:24} {lock[key]['bytes']/1e6:7.2f} MB", flush=True)
            except Exception as err:
                errors.append(str(err))
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    main()
