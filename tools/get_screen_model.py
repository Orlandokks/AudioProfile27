"""Acquire the exact, optional source-screening model used for this release."""
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path

DEST = Path(__file__).resolve().parent / "quality_model"
BASE = "https://huggingface.co/audiomagic/yamnet-onnx/resolve/f25b741c2f0bdc6d7e6db24b5fddda23347dbafd/"
DEST.mkdir(parents=True, exist_ok=True)
for name in ["yamnet.onnx", "yamnet_class_map.csv", "LICENSE", "README.md"]:
    target = DEST/name
    if not target.is_file():
        with tempfile.NamedTemporaryFile(dir=DEST,delete=False) as f:
            tmp=Path(f.name)
        try:
            subprocess.run(["curl","-fsSL","--retry","2","--max-time","240",BASE+name,"-o",str(tmp)],check=True)
            os.replace(tmp,target)
        finally:
            tmp.unlink(missing_ok=True)
    print(name, hashlib.sha256(target.read_bytes()).hexdigest())
