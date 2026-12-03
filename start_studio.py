"""Start the local studio or check its dependencies after moving the project."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from common import POOL, ROOT, executable, hash_file, read_json

ENV_NAME = "audio-profile27"
INSTALL = "conda env create -f environment.yml"


def python_in(prefix):
    return prefix / ("python.exe" if os.name == "nt" else "bin/python")


def environment_python():
    override = os.environ.get("AUDIO_PY")
    if override:
        import shutil
        explicit = shutil.which(override)
        if not explicit:
            raise SystemExit("AUDIO_PY 指向的 Python 无法运行。请检查该路径。")
        return Path(explicit)
    current = Path(sys.executable)
    if Path(sys.prefix).name.lower() == ENV_NAME:
        return current
    roots = [ROOT / ".venv", Path(sys.prefix) / "envs" / ENV_NAME]
    registry = Path.home() / ".conda" / "environments.txt"
    if registry.is_file():
        for line in registry.read_text(encoding="utf-8", errors="replace").splitlines():
            prefix = Path(line.strip())
            if prefix.name.lower() == ENV_NAME:
                roots.append(prefix)
    for prefix in roots:
        candidate = python_in(prefix)
        if candidate.is_file():
            return candidate
    return current


def check_model():
    import numpy as np
    import onnxruntime as ort

    model = ROOT / "tools/quality_model/yamnet.onnx"
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
    output = session.run([session.get_outputs()[0].name],
                         {session.get_inputs()[0].name: np.zeros(15600, dtype=np.float32)})[0]
    if output.shape != (1, 521) or not np.isfinite(output).all():
        raise ValueError("YAMNet 未能返回有效分数")
    print("ONNX Runtime", ort.__version__, "· YAMNet CPU 推理通过。模型 SHA-256", hash_file(model))


def check_installation():
    """Check the delivered model, a real FLAC, the upload codecs and writable run storage."""
    import tempfile
    import numpy as np
    import soundfile as sf

    print("Python", sys.version.split()[0], "· NumPy", np.__version__, "· SoundFile", sf.__version__)
    for tool in ("ffmpeg", "ffprobe"):
        run = subprocess.run([executable(tool), "-version"], capture_output=True,
                             text=True, errors="replace", check=True, timeout=90)
        print(run.stdout.splitlines()[0])
    assets = read_json(POOL / "assets.json")
    with sf.SoundFile(ROOT / assets[0]["path"]) as wav:
        if wav.samplerate != 48000 or wav.channels != 2 or not len(wav.read(100)):
            raise ValueError("素材池中的参考 FLAC 格式异常")
    print("已解码素材池中的立体声 FLAC。素材索引条目", len(assets))
    worker = os.environ.get("SCREEN_PY")
    if worker:
        subprocess.run([worker, "-B", str(Path(__file__).resolve()), "--model-worker"], check=True, timeout=120)
    else:
        check_model()
    for folder in [ROOT / "runs", POOL, ROOT / "studio"]:
        with tempfile.NamedTemporaryFile(dir=folder, prefix=".studio-check-"):
            pass
    print("素材、网页任务和成品目录均可写。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--doctor", action="store_true", help="check audio, model and write access; then exit")
    parser.add_argument("--no-browser", action="store_true", help="print the address without opening a browser")
    parser.add_argument("--port", type=int, default=int(os.environ.get("STUDIO_PORT", "8765")))
    parser.add_argument("--in-environment", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--model-worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.model_worker:
        check_model()
        return 0
    if not args.in_environment:
        interpreter = environment_python()
        prefix = interpreter.parent if os.name == "nt" else interpreter.parent.parent
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
        bin_paths = [prefix / "Library/bin", prefix / "Scripts", prefix] if os.name == "nt" else [prefix / "bin"]
        env["PATH"] = os.pathsep.join([*(str(p) for p in bin_paths), env.get("PATH", "")])
        command = [str(interpreter), "-B", str(Path(__file__).resolve()), "--in-environment", *sys.argv[1:]]
        # On Unix preserve the process ID so Ctrl-C or an external stop reaches the server.
        if os.name != "nt":
            os.execve(str(interpreter), command, env)
        return subprocess.call(command, env=env)

    try:
        if args.doctor:
            check_installation()
            return 0
        import studio_server
    except (ImportError, RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"运行环境检查未通过。{exc}\n请在项目目录完成首次安装\n  {INSTALL}\n"
              "随后再运行启动器。已有音频可以直接打开 runs 中的 listen.html。", file=sys.stderr)
        return 1
    sys.argv = ["studio_server.py", "--port", str(args.port), "--reuse"]
    if not args.no_browser:
        sys.argv.append("--open")
    studio_server.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
