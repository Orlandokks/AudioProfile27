"""Import a local audio file into the private, persistent pool used by the Studio."""
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from common import POOL, ROOT, executable, hash_file, read_json, write_json, writer_lock
from expansion import score, SCREEN_ROLES
from prepare import register
from studio_library import ROLE_NAMES

MAX_BYTES = 1024**3
MAX_SECONDS = 120*60
EXTENSIONS = {".mp3",".wav",".flac",".ogg",".m4a",".aac",".aif",".aiff",".opus",".mp4",".mov",".mkv",".webm"}
FORMATS = "wav,flac,ogg,mp3,mov,mp4,aiff,aac,matroska,webm"
UPLOAD = POOL/"uploads"


def import_stream(reader, size, name, role, credit="", rights=""):
    name = Path(name.replace("\\","/")).name.strip()[:170]
    ext=Path(name).suffix.lower()
    if role not in ROLE_NAMES or ext not in EXTENSIONS:
        raise ValueError("请选择有效的素材类型及音频文件格式")
    if not 0<size<=MAX_BYTES:raise ValueError("每个文件最多 1 GiB")
    rawdir=UPLOAD/"raw";rawdir.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=rawdir,suffix=ext,delete=False) as f:
        temp=Path(f.name)
    try:
        digest=hashlib.sha256()
        with temp.open("wb") as f:
            remain=size
            while remain:
                data=reader.read(min(remain,1024**2))
                if not data:raise ValueError("文件传输中断，请重新上传")
                digest.update(data);f.write(data);remain-=len(data)
        sha=digest.hexdigest();key="up_"+sha[:24]+"_"+role
        entry=UPLOAD/"entries"/(key+".json")
        with writer_lock(UPLOAD):
            if entry.is_file():
                return read_json(entry),True
            result=subprocess.run([executable("ffprobe"),"-v","error","-protocol_whitelist","file,pipe",
                 "-format_whitelist",FORMATS,"-select_streams","a:0","-show_entries",
                 "stream=sample_rate,channels,duration:format=duration","-of","json",str(temp)],
                 capture_output=True,timeout=30)
            if result.returncode:raise ValueError("无法读取音轨，请检查文件编码，并确认视频包含音频")
            info=json.loads(result.stdout);streams=info.get("streams") or []
            if not streams:raise ValueError("文件中没有可读取的音轨")
            st=streams[0]; duration=float(st.get("duration") or info["format"]["duration"])
            if not 0<duration<=MAX_SECONDS:raise ValueError("单份上传素材最长 120 分钟")
            raw=rawdir/(sha+ext)
            if raw.exists():
                if hash_file(raw)!=sha:raise ValueError("已保存的原件校验失败")
            source_file=raw if raw.exists() else temp
            assets=[];lev={}
            if role=="silence":
                # Preserve and verify the user's own digital silence, including fractional duration.
                import soundfile as sf
                from common import staged, RATE
                from prepare import levels
                path=UPLOAD/"prepared"/(key+".flac")
                with staged(path) as dest:
                    subprocess.run([executable("ffmpeg"),"-v","error","-nostdin","-y","-i",str(source_file),
                        "-map","0:a:0","-ar",str(RATE),"-ac","2","-sample_fmt","s16",str(dest)],check=True)
                    with sf.SoundFile(dest) as src:
                        if any(block.any() for block in src.blocks(blocksize=RATE,dtype="int16")):
                            raise ValueError("数字静音需要所有采样为零。有底噪的安静录音可归为房间底噪。")
                n=sf.info(path).frames
                a=dict(id=key,role=role,path=path.relative_to(ROOT).as_posix(),frames=n,seconds=n/RATE,
                       sha256=hash_file(path),bytes=path.stat().st_size,raw_ids=[key],raw_sha256=[sha],
                       archive_member=None,raw_start_seconds=0,raw_sample_rate=int(st["sample_rate"]),
                       raw_channels=int(st["channels"]))
                lev[key]=levels(path)
            else:
                register(key,role,source_file,{key:sha},None,0.,None,int(st["sample_rate"]),int(st["channels"]),assets,lev)
                a=assets[0]
            a["edition"]="upload"
            source=dict(id=key,role=role,title=name,credit=credit.strip()[:160] or "用户上传",
                        license=rights.strip()[:180] or "用户提供，授权信息未填写",page="",
                        raw_path=raw.relative_to(ROOT).as_posix(),sha256=sha)
            scores=score([a]).get(key,[]) if role in SCREEN_ROLES or role=="film_no_music" else []
            item=dict(asset=a,levels=lev[key],scores=scores,source=source)
            if not raw.exists():os.replace(temp,raw)
            write_json(entry,item,None)
            return item,False
    finally:
        temp.unlink(missing_ok=True)
