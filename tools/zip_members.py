"""Fetch original, CRC-verified WAV stems from a remote public ZIP using HTTP byte ranges."""
import concurrent.futures
import re
import struct
import subprocess
import tempfile
import zipfile
import zlib
from pathlib import Path


def byte_range(url, spec, limit, scratch):
    # An explicit range query also avoids stale shared CDN range caches.
    uri = url + ("&" if "?" in url else "?") + "audio_range=" + spec
    with tempfile.NamedTemporaryFile(dir=scratch, delete=False) as stream:
        headers = Path(stream.name)
    try:
        data = subprocess.check_output(["curl","-fsSL","--retry","3","--connect-timeout","12",
                   "--max-time","240","--max-filesize",str(limit),"-r",spec,
                   "-D",str(headers),uri])
        lines = headers.read_text(encoding="latin-1")
    finally:
        headers.unlink(missing_ok=True)
    matches = re.findall(r"(?im)^content-range:\s*bytes\s+(\d+)-(\d+)/(\d+)",lines)
    if not matches:
        raise ValueError("server did not honor the requested byte range")
    start,end,total=map(int,matches[-1])
    expect_start = max(0,total-int(spec[1:])) if spec.startswith("-") else int(spec.split("-")[0])
    expect_end = total-1 if spec.startswith("-") else int(spec.split("-")[1])
    if (start,end)!=(expect_start,expect_end) or len(data)!=end-start+1:
        raise ValueError(f"wrong HTTP range {start}-{end} for {spec}")
    return data,start,total


def directory(url, scratch):
    tail, base, total = byte_range(url,"-131072",131072,scratch)
    pos=tail.rfind(b"PK\x05\x06")
    if pos<0:
        raise ValueError("missing ZIP directory")
    _,_,_,_,count,size,offset,_=struct.unpack_from("<4s4H2IH",tail,pos)
    if offset>=base:
        central=tail[offset-base:offset-base+size]
    else:
        central=byte_range(url,f"{offset}-{offset+size-1}",size,scratch)[0]
    entries=[]
    cur=0
    for _ in range(count):
        h=struct.unpack_from("<4s6H3I5H2I",central,cur)
        if h[0]!=b"PK\x01\x02":
            raise ValueError("invalid central directory")
        n,e,c=h[10:13]
        name=central[cur+46:cur+46+n].decode("utf8")
        entries.append(dict(name=name,method=h[4],crc=h[7],compressed=h[8],size=h[9],offset=h[16]))
        cur+=46+n+e+c
    return total,entries


def subset(url, pattern, save_to):
    scratch=save_to.parent
    total, all_entries=directory(url,scratch)
    chosen=[e for e in all_entries if re.search(pattern,e["name"],re.I) and "__MACOSX" not in e["name"]]
    if not chosen:
        raise ValueError("no matching ZIP stems: "+pattern)
    verified=[]
    with zipfile.ZipFile(save_to,"w") as archive, concurrent.futures.ThreadPoolExecutor(6) as workers:
        for e in sorted(chosen,key=lambda x:x["name"]):
            off=e["offset"]
            local=byte_range(url,f"{off}-{off+29}",30,scratch)[0]
            h=struct.unpack("<4s5H3I2H",local)
            if h[0]!=b"PK\x03\x04":
                raise ValueError("invalid local header")
            start=off+30+h[-2]+h[-1]
            end=start+e["compressed"]
            chunk=4*1024*1024
            spans=[(i,min(i+chunk,end)) for i in range(start,end,chunk)]
            deco=zlib.decompressobj(-15) if e["method"]==zipfile.ZIP_DEFLATED else None
            if e["method"] not in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED):
                raise ValueError("unsupported ZIP compression")
            crc=0
            length=0
            info=zipfile.ZipInfo(e["name"],date_time=(1980,1,1,0,0,0))
            with archive.open(info,"w",force_zip64=True) as out:
                for group in range(0,len(spans),6):
                    tasks=[workers.submit(byte_range,url,f"{a}-{b-1}",b-a,scratch) for a,b in spans[group:group+6]]
                    for task in tasks:
                        packed=task.result()[0]
                        data=deco.decompress(packed) if deco else packed
                        out.write(data)
                        crc=zlib.crc32(data,crc)
                        length+=len(data)
                if deco:
                    data=deco.flush()
                    out.write(data)
                    crc=zlib.crc32(data,crc)
                    length+=len(data)
            if length!=e["size"] or crc!=e["crc"]:
                raise ValueError("upstream ZIP CRC/length mismatch: "+e["name"])
            verified.append({"member":e["name"],"bytes":length,"crc32":format(crc,"08x")})
            print("  verified",e["name"],length,flush=True)
    return {"source_archive_bytes":total,"selected_members":verified}
