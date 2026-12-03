"""Serve the local Audio Profile Studio and render real WAV files on the project drive."""
import argparse
import errno
import hashlib
import functools
import json
import mimetypes
import os
import re
import secrets
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import ProxyHandler, build_opener

import numpy as np
import soundfile as sf

from catalog import LABELS
from common import POOL, RATE, ROOT, read_json, write_json
from generate_more import RULES, run_batch, validate_options
from studio_library import BY_ROW, ROLE_NAMES, SLOTS, StudioLibrary, record_key
from studio_uploads import MAX_BYTES, import_stream

PROJECT_ID = hashlib.sha256(os.path.normcase(str(ROOT)).encode("utf-8")).hexdigest()[:20]
STATIC=ROOT/"studio/static"
STATE=ROOT/"studio/state/jobs"
WORKER=ThreadPoolExecutor(max_workers=1)
TOKEN=secrets.token_urlsafe(32)
MUTEX=threading.RLock()
CATALOG=None
STAMP=None

def catalog(refresh=False):
    global CATALOG,STAMP
    stamp=(POOL/"assets.json").stat().st_mtime_ns
    with MUTEX:
        if refresh or CATALOG is None or stamp!=STAMP:
            CATALOG=StudioLibrary()
            STAMP=stamp
        return CATALOG

def batches():
    found=[]
    for p in (ROOT/"runs").glob("*/summary.json"):
        if p.parent.name.startswith("."):continue
        s=read_json(p)
        found.append(dict(key=p.parent.name,rows=s["rows"],count=s["examples"],variants=s["variants_per_row"],
                          seconds=round(s["hours"]*3600),time=p.stat().st_mtime,diversity=(p.parent/"diversity.csv").is_file()))
    return sorted(found,key=lambda r:-r["time"])

def batch(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}",name):raise ValueError("批次名无效")
    folder=ROOT/"runs"/name
    if not (folder/"summary.json").is_file():raise FileNotFoundError("找不到该批次")
    return folder

def get_case(run,case):
    if not re.fullmatch(r"R\d{2}_\d{3}",case):raise ValueError("样本编号无效")
    folder=batch(run)
    return folder,read_json(folder/"recipes"/(case+".json"))

def media_url(**kw):return "/api/media?"+urlencode(kw)

def asset_info(a,lib):
    k=a["id"];sid,member=record_key(a);src=lib.sources.get(sid,{})
    title=src.get("title","数字静音")
    if member and a["role"] in {"electronic_sfx","game_foley","instrumental"}:
        title=Path(member).stem
    start=a["raw_start_seconds"]
    return dict(id=k,role=a["role"],title=title,seconds=a["seconds"],work=lib.work(a),
        source=src.get("credit","本地生成"),page=src.get("page",""),license=src.get("license",""),
        series=src.get("series",""),offset=start,edition=a.get("edition","baseline"),
        method=a.get("selection_method",""),url=media_url(asset=k))

def scenario_info():
    lib=catalog(); lib.selection={}
    assets=[asset_info(a,lib) for a in lib.assets.values() if a["role"] in ROLE_NAMES]
    return dict(token=TOKEN,project=PROJECT_ID,roles=ROLE_NAMES,assets=assets,scenarios=list(RULES.values()),
                slots={k:dict(label=l,roles=r) for k,(l,r) in SLOTS.items()},byRow=BY_ROW,runs=batches(),
                rate=RATE,channels=2)

def case_info(run,case):
    folder,rec=get_case(run,case)
    p=rec["plan"]; rule=RULES[p["row"]]; lib=catalog()
    credits={}
    for e in p["events"]:
        a=lib.assets[e["asset"]];k=lib.work(a)
        if k not in credits:credits[k]=asset_info(a,lib)
    sections=[dict(title=LABELS.get(s["kind"],s["kind"]),start=s["start"]/RATE,end=s["end"]/RATE)
              for s in p["sections"]]
    if p["row"] in (13,27):
        sections.append(dict(title="回到 Movie 的检查点",start=p["expected"][-1]["start"]/RATE,end=p["frames"]/RATE))
    return dict(id=case,row=p["row"],material=rule["material"],profile=rule["expected_profile"],
                duration=p["frames"]/RATE,sections=sections,sources=list(credits.values()),
                wav=media_url(run=run,case=case),recipe=media_url(run=run,case=case,kind="recipe"),
                seed=p["seed"],db=rec["render"]["speech_minus_music_db_measured"])

@functools.lru_cache(maxsize=96)
def peaks(path):
    with sf.SoundFile(path) as src:
        bins=144; width=max(1,(len(src)+bins-1)//bins)
        shape=[]
        for x in src.blocks(blocksize=width,dtype="float32",always_2d=True):
            shape.append(float(np.sqrt(np.mean(x*x,dtype=np.float64))))
    top=max(max(shape,default=0.),1e-9)
    return [round(min(1.,(s/top)**1.45),4) for s in shape]

def update_job(job_id,**fields):
    with MUTEX:
        p=STATE/(job_id+".json")
        job=read_json(p) if p.exists() else {}
        job.update(fields)
        write_json(p,job,None)

def start_job(body):
    if not isinstance(body,dict):raise ValueError("请求格式无效")
    row=body.get("row");count=body.get("count");seed=body.get("seed")
    if type(row) is not int or row not in RULES or type(count) is not int or not 1<=count<=24:
        raise ValueError("选择一个场景，每批可生成 1–24 条")
    if seed is None:seed=secrets.randbelow(2**31)
    if type(seed) is not int or not 0<=seed<=2**53-1:raise ValueError("种子须为非负安全整数")
    selection=body.get("selection") or {}
    values={} if body.get("value") is None else {row:body["value"]}
    validate_options(catalog(),[row],{row:selection},values)
    key="studio_"+datetime.now().strftime("%Y%m%d_%H%M%S")+"_"+secrets.token_hex(3)
    update_job(key,key=key,state="queued",done=0,total=count,row=row,seed=seed)
    def task():
        try:
            history=[ROOT/"runs"/r["key"] for r in batches()]
            def progress(stage,done,total,case):update_job(key,state=stage,done=done,total=total,case=case)
            update_job(key,state="plan")
            run_batch(key,[row],count,1,seed,history,{row:selection},values,True,progress,check=True)
            update_job(key,state="done",done=count)
        except Exception as err:
            update_job(key,state="error",error=str(err)[:900])
    WORKER.submit(task)
    return {"job":key}

class Handler(BaseHTTPRequestHandler):
    server_version="AudioProfileStudio/1"
    def request_args(self):
        url=urlsplit(self.path)
        args={k:v[0] for k,v in parse_qs(url.query,keep_blank_values=True).items()}
        if self.headers.get("Host","") not in self.server.hosts:raise PermissionError("仅接受本机工作台访问")
        return url.path,args

    def json(self,code,value,head=False):
        data=json.dumps(value,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(code);self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        if not head:self.wfile.write(data)

    def file(self,path,download=False,head=False):
        if not path.is_file():raise FileNotFoundError("文件不存在")
        total=path.stat().st_size;start=0;end=total-1
        r=self.headers.get("Range")
        if r:
            m=re.fullmatch(r"bytes=(\d*)-(\d*)",r)
            if not m or not any(m.groups()):
                start=total
            elif m[1]:
                start=int(m[1]); end=min(end,int(m[2])) if m[2] else end
            else:start=max(0,total-int(m[2]))
            if start>end or start>=total:
                self.send_response(416);self.send_header("Content-Range",f"bytes */{total}");self.end_headers();return
        self.send_response(206 if r else 200)
        mime={".flac":"audio/flac",".wav":"audio/wav",".js":"text/javascript",".csv":"text/csv"}.get(
            path.suffix,mimetypes.guess_type(str(path))[0] or "application/octet-stream")
        self.send_header("Content-Type",mime)
        self.send_header("Accept-Ranges","bytes")
        if r:self.send_header("Content-Range",f"bytes {start}-{end}/{total}")
        if download:self.send_header("Content-Disposition",'attachment; filename="'+path.name+'"')
        self.send_header("Content-Length",str(end-start+1));self.end_headers()
        if head:return
        with path.open("rb") as f:
            f.seek(start);left=end-start+1
            while left:
                data=f.read(min(left,256*1024))
                if not data:break
                self.wfile.write(data);left-=len(data)

    def get(self,head=False):
        path,q=self.request_args()
        if path in ("/","/index.html","/studio.js","/studio.css","/mark.svg"):
            return self.file(STATIC/("index.html" if path=="/" else path[1:]),head=head)
        if path=="/api/health":return self.json(200,{"app":"audio-profile-studio","project":PROJECT_ID},head)
        if path=="/api/catalog":return self.json(200,scenario_info(),head)
        if path=="/api/runs":return self.json(200,batches(),head)
        if path=="/api/cases":
            folder=batch(q.get("run",""));row=int(q.get("row","0"))
            ids=[p.stem for p in sorted((folder/"recipes").glob(f"R{row:02d}_*.json"))]
            return self.json(200,ids,head)
        if path=="/api/case":return self.json(200,case_info(q.get("run",""),q.get("case","")),head)
        if path=="/api/job":
            key=q.get("id","")
            if not re.fullmatch(r"studio_\d{8}_\d{6}_[a-f0-9]{6}",key):raise ValueError("任务编号无效")
            return self.json(200,read_json(STATE/(key+".json")),head)
        if path in ("/api/media","/api/peaks"):
            if "asset" in q:
                a=catalog().assets.get(q["asset"])
                if not a or a["role"] not in ROLE_NAMES:raise FileNotFoundError("没有该素材")
                f=ROOT/a["path"]
            elif "case" in q:
                folder,rec=get_case(q.get("run",""),q["case"])
                f=(folder/"recipes"/(q["case"]+".json")) if q.get("kind")=="recipe" else folder/rec["wav"]
            elif q.get("kind") in {"index","edits","expected_profiles","diversity","attribution","sections","qa"}:
                f=batch(q.get("run",""))/(q["kind"]+".csv")
            else:raise ValueError("缺少媒体编号")
            if path=="/api/peaks":
                if f.suffix.lower() not in (".wav",".flac"):raise ValueError("请选择音频")
                return self.json(200,peaks(f),head)
            return self.file(f,download=q.get("download")=="1",head=head)
        raise FileNotFoundError("未找到页面")

    def post(self):
        path,q=self.request_args()
        origin=self.headers.get("Origin","")
        if (origin and origin not in self.server.origins) or not secrets.compare_digest(self.headers.get("X-Studio-Token",""),TOKEN):
            raise PermissionError("页面连接已更新，请刷新后再试")
        length=int(self.headers.get("Content-Length","0"))
        if path=="/api/upload":
            if not 0<length<=MAX_BYTES:raise ValueError("单个文件上限 1 GiB")
            item,duplicate=import_stream(self.rfile,length,q.get("name",""),q.get("role",""),
                                         q.get("credit",""),q.get("rights",""))
            lib=catalog(refresh=True)
            return self.json(200,dict(asset=asset_info(item["asset"],lib),duplicate=duplicate))
        if path=="/api/generate":
            if not 0<length<=36000:raise ValueError("请求大小无效")
            return self.json(202,start_job(json.loads(self.rfile.read(length))))
        raise FileNotFoundError("未找到接口")

    def dispatch(self,method):
        try:method()
        except (BrokenPipeError,ConnectionResetError):pass
        except PermissionError as e:self.json(403,{"error":str(e)})
        except FileNotFoundError:self.json(404,{"error":"请求的文件或记录不存在"})
        except (KeyError,ValueError,TypeError,RuntimeError) as e:self.json(400,{"error":str(e)})
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.json(500,{"error":"本机处理失败："+str(e)[:400]})

    def do_GET(self):self.dispatch(self.get)
    def do_HEAD(self):self.dispatch(lambda:self.get(True))
    def do_POST(self):self.dispatch(self.post)
    def log_message(self,fmt,*args):
        if args and isinstance(args[0],str) and "/api/job?" in args[0]:return
        super().log_message(fmt,*args)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=int(os.environ.get("STUDIO_PORT", "8765")))
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--reuse", action="store_true", help="reuse this folder's server or find a free port")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = os.name != "nt"

    portable = args.reuse or args.open
    ports = [args.port]
    if args.port and portable:
        ports = [*range(args.port, min(65536, args.port + 10)), 0]
    for candidate in ports:
        try:
            httpd = Server(("127.0.0.1", candidate), Handler)
            break
        except OSError as exc:
            occupied = exc.errno == errno.EADDRINUSE or getattr(exc, "winerror", 0) == 10013
            if not portable or not occupied or not candidate:
                raise
        address = f"http://127.0.0.1:{candidate}/"
        try:
            opener = build_opener(ProxyHandler({}))
            with opener.open(address + "api/health", timeout=0.6) as response:
                health = json.loads(response.read(4096))
        except (OSError, ValueError):
            continue
        if isinstance(health, dict) and health.get("project") == PROJECT_ID:
            print(address, flush=True)
            if args.open:
                webbrowser.open(address)
            return
    port = httpd.server_port
    httpd.hosts={f"127.0.0.1:{port}",f"localhost:{port}"}
    httpd.origins={"http://"+h for h in httpd.hosts}
    for f in STATE.glob("studio_*.json"):
        job=read_json(f)
        if job["state"] not in ("done","error"):
            update_job(job["key"],state="error",error="上次工作台在生成完成前关闭，保留了已写入的配方。请重新生成。")
    link=f"http://127.0.0.1:{port}/"
    print(link,flush=True)
    if args.open:webbrowser.open(link)
    try:httpd.serve_forever()
    except KeyboardInterrupt:pass
    finally:httpd.server_close()


if __name__=="__main__":
    main()
