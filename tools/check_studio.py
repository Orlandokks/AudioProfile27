"""Exercise upload, selection, export and replay in an isolated copy of the local workspace."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from common import ROOT, POOL, executable, hash_file, read_json, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path, default=ROOT/"studio/qa", help="write browser evidence here")
    qa = parser.parse_args().report_dir.resolve()
    qa.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="audio-profile-studio-qa-") as td:
        test=Path(td);(test/"tools").mkdir()
        for f in ROOT.glob("[a-z]*.py"):shutil.copyfile(f,test/f.name)
        for name in ["screen.py","score_files.py"]:shutil.copyfile(ROOT/"tools"/name,test/"tools"/name)
        (test/"tools/quality_model").symlink_to(ROOT/"tools/quality_model")
        (test/"config").symlink_to(ROOT/"config")
        (test/"studio").mkdir();(test/"studio/static").symlink_to(ROOT/"studio/static")
        (test/"pool/metadata").mkdir(parents=True);(test/"runs").mkdir()
        for run in ["baseline_05_27","expansion_05_27"]:
            if (ROOT/"runs"/run/"summary.json").exists():(test/"runs"/run).symlink_to(ROOT/"runs"/run)
        assets=read_json(POOL/"assets.json")
        for a in assets:a["path"]=str(ROOT/a["path"])
        write_json(test/"pool/assets.json",assets)
        for f in ["downloads.lock.json","metadata/levels_100ms.json","metadata/screen.json"]:
            (test/"pool"/f).symlink_to(POOL/f)
        speech=read_json(ROOT/"runs/baseline_05_27/recipes/R19_001.json")["plan"]["events"][0]["asset"]
        music=test/"Studio QA - Funkorama.flac"
        raw=ROOT/read_json(POOL/"downloads.lock.json")["km_funkorama"]["path"]
        subprocess.run([executable("ffmpeg"),"-loglevel","error","-nostdin","-y","-ss","15","-i",str(raw),
                        "-t","72","-c:a","flac",str(music)],check=True)
        movie=test/"Studio QA - film container.mp4"
        film=next(a for a in assets if a["id"]=="sintel_mix")
        subprocess.run([executable("ffmpeg"),"-loglevel","error","-nostdin","-y","-f","lavfi","-i",
                        "color=size=32x24:rate=1","-ss","90","-i",film["path"],"-t","67","-map","0:v:0",
                        "-map","1:a:0","-c:v","mpeg4","-c:a","aac",str(movie)],check=True)
        env=dict(os.environ,FFMPEG=executable("ffmpeg"),FFPROBE=executable("ffprobe"),PYTHONDONTWRITEBYTECODE="1")
        with (test/"server.log").open("w") as log:
            server=subprocess.Popen([sys.executable,"-Bu","studio_server.py","--port","0"],cwd=test,env=env,
                                    stdout=subprocess.PIPE,stderr=log,text=True)
            try:
                address=server.stdout.readline().strip()
                if not address.startswith("http://127.0.0.1:"):raise ValueError("UI fixture failed")
                resultfile=test/"browser.json"
                subprocess.run(["node",str(ROOT/"tools/browser_studio.cjs"),address,str(music),
                                speech,str(resultfile),str(qa),str(movie)],cwd=ROOT,check=True,env=env)
                result=read_json(resultfile)
                folder=test/"runs"/result["job"]
                rec=read_json(folder/"recipes/R19_001.json")
                edited=rec["plan"]["events"]
                assert edited[0]["asset"]==speech and edited[1]["asset"]==result["uploaded"]
                assert rec["render"]["speech_minus_music_db_measured"]==1
                assert rec["render"]["wav_sha256"]==result["download_hash"]
                assert result["recipe_hash"]==hash_file(folder/"recipes/R19_001.json")
                replay=test/"replayed.wav"
                subprocess.run([sys.executable,"-B","generate.py","--replay",str(folder/"recipes/R19_001.json"),
                                "--output",str(replay)],cwd=test,env=env,check=True)
                filmrec=read_json(test/"runs"/result["videoJob"]/"recipes/R10_001.json")
                assert filmrec["plan"]["events"][0]["asset"]==result["videoAsset"]
                result.update(video_seconds=filmrec["plan"]["frames"]/48000,
                              replayed_identically=hash_file(replay)==result["download_hash"],
                              generated_qa=read_json(folder/"qa.json"),tested_separately=True)
                write_json(qa/"browser_check.json",result)
                print(json.dumps(result,ensure_ascii=False,indent=2))
            finally:
                server.terminate()
                server.wait(timeout=15)


if __name__=="__main__":main()
