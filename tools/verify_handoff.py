"""Check that a complete AudioProfile27 delivery survived a folder copy or LFS checkout."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "handoff_manifest.json"
BLOCK = 4 * 1024 * 1024
SKIP_DIRS = {".git", ".venv", "__pycache__", "_scratch", "node_modules"}
KEEP_DOTFILES = {".gitattributes", ".gitignore"}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(BLOCK), b""):
            digest.update(data)
    return digest.hexdigest()


def source_checksums(root):
    """Prefer the original download, normalization and rendering records for media."""
    def load(path):
        return json.loads(path.read_text(encoding="utf-8"))
    expected = {}
    def record(path, digest):
        if expected.setdefault(path, digest) != digest:
            raise ValueError(f"conflicting published checksums: {path}")

    for item in load(root / "pool/downloads.lock.json").values():
        record(item["path"], item["sha256"])
    for item in load(root / "pool/assets.json"):
        record(item["path"], item["sha256"])
    for manifest in sorted((root / "runs").glob("*/manifest.jsonl")):
        with manifest.open(encoding="utf-8") as lines:
            for line in lines:
                item = json.loads(line)
                path = (manifest.parent / item["wav"]).relative_to(root).as_posix()
                record(path, item["render"]["wav_sha256"])
    return expected


def project_files(root):
    for folder, dirs, files in os.walk(root):
        base = Path(folder)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                         and (base / d).relative_to(root).as_posix() != "studio/state")
        for name in dirs:
            if (base / name).is_symlink():
                raise ValueError(f"replace linked directory before handoff: {base / name}")
        for name in sorted(files):
            if name == MANIFEST or (name.startswith(".") and name not in KEEP_DOTFILES):
                continue
            if name in ("Thumbs.db", "desktop.ini") or name.endswith((".pyc", ".pyo")):
                continue
            path = base / name
            if path.is_symlink():
                raise ValueError(f"replace external file links with real files before handoff: {path}")
            yield path


def build(root):
    expected = source_checksums(root)
    files = []
    for path in project_files(root):
        relative = path.relative_to(root).as_posix()
        digest = expected.pop(relative, None) or sha256(path)
        files.append({"path": relative, "bytes": path.stat().st_size, "sha256": digest})
    if expected:
        raise ValueError("indexed media missing from source: " + ", ".join(sorted(expected)[:10]))
    files.sort(key=lambda item: item["path"])
    data = {"format": 1, "file_count": len(files), "total_bytes": sum(f["bytes"] for f in files), "files": files}
    target = root / MANIFEST
    scratch = target.with_name("." + target.name + ".tmp")
    scratch.write_bytes((json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    os.replace(scratch, target)
    print(f"{target.name}: {len(files)} files, {data['total_bytes']:,} bytes")


def verify(root, quick):
    summary = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    items = summary["files"]
    if summary["format"] != 1 or summary["file_count"] != len(items) or summary["total_bytes"] != sum(i["bytes"] for i in items):
        raise ValueError("manifest totals do not agree")
    seen = set()
    errors = []
    scanned = 0
    checked_dirs = set()
    for i, item in enumerate(items, 1):
        rel = item["path"]
        portable = PurePosixPath(rel)
        if (not portable.parts or portable.is_absolute() or ".." in portable.parts or "\\" in rel
                or ":" in rel or rel in seen):
            raise ValueError("invalid or duplicate manifest path: " + rel)
        seen.add(rel)
        path = root.joinpath(*portable.parts)
        try:
            if path.is_symlink() or not path.is_file():
                raise FileNotFoundError(f"missing regular file: {rel}")
            parent = path.parent
            while parent != root and parent not in checked_dirs:
                if parent.is_symlink():
                    raise ValueError("linked directory in delivery: " + str(parent.relative_to(root)))
                checked_dirs.add(parent)
                parent = parent.parent
            size = path.stat().st_size
            if size != item["bytes"]:
                with path.open("rb") as f:
                    pointer = f.read(80).startswith(b"version https://git-lfs.github.com/spec/v1")
                reason = "Git LFS pointer; run git lfs pull" if pointer else f"expected {item['bytes']} bytes, got {size}"
                errors.append(f"{rel}: {reason}")
            elif not quick and sha256(path) != item["sha256"]:
                errors.append(f"{rel}: SHA-256 mismatch")
            scanned += size
        except OSError as exc:
            errors.append(f"{rel}: {exc.strerror or exc}")
        if not quick and i % 500 == 0:
            print(f"{i}/{len(items)} files, {scanned / 1e9:.2f} GB", flush=True)
    mode = "paths + sizes" if quick else "paths + sizes + SHA-256"
    for problem in errors:
        print(problem, file=sys.stderr)
    print(f"{'FAIL' if errors else 'PASS'} · {mode} · {len(items)} files · {len(errors)} errors", flush=True)
    return int(bool(errors))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--quick", action="store_true", help="check presence and size without hashing")
    modes.add_argument("--build", action="store_true", help="maintainer: replace the source folder's release manifest")
    args = p.parse_args()
    try:
        if args.build:
            build(ROOT)
            return 0
        return verify(ROOT, args.quick)
    except (KeyError, OSError, TypeError, ValueError) as exc:
        print(f"Unable to check the delivery: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
