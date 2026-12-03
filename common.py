"""Shared project paths and lossless audio conventions."""
import csv
import hashlib
import json
import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POOL = ROOT / "pool"
RATE = 48000


def read_json(path):
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream)


def hash_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for data in iter(lambda: stream.read(2**20), b""):
            h.update(data)
    return h.hexdigest()


def fingerprint(obj):
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(data).hexdigest()


@contextmanager
def staged(path):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".build-", suffix=path.suffix)
    os.close(fd)
    temp = Path(temp)
    try:
        yield temp
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, obj, indent=2):
    with staged(path) as temp:
        temp.write_text(json.dumps(obj, ensure_ascii=False, indent=indent, allow_nan=False) + "\n",
                        encoding="utf-8")


def write_csv(path, rows, columns):
    with staged(path) as temp, temp.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def executable(name):
    candidate = os.environ.get(name.upper()) or shutil.which(name)
    if candidate:
        return str(candidate)
    filename = name + ".exe" if os.name == "nt" else name
    for directory in (Path(sys.executable).parent, Path(sys.prefix) / "Library" / "bin",
                      Path(sys.prefix) / "bin"):
        program = directory / filename
        if program.is_file():
            return str(program)
    raise RuntimeError(f"Put {name} on PATH or set {name.upper()} to its executable")


@contextmanager
def writer_lock(directory, name=".writer.lock", *, wait=False):
    """Keep independent writers out using a process-owned lock released on close."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    with path.open("a+b") as handle:
        if os.name == "nt":
            import errno
            import msvcrt
            import time

            # The first byte can be locked beyond EOF. All callers use the same range.
            while True:
                handle.seek(0)
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                        raise
                    if not wait:
                        raise RuntimeError(f"a writer is already running in {directory}") from exc
                    time.sleep(0.1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            flags = fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB
            try:
                fcntl.flock(handle.fileno(), flags)
            except BlockingIOError as exc:
                raise RuntimeError(f"a writer is already running in {directory}") from exc
            yield
