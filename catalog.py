"""Make an offline listening index and case-level credits from the generated records."""
import json
from common import ROOT, POOL, RATE, staged, read_json, write_csv

LABELS={"complete_instrumental":"完整器乐曲","digital_silence":"数字静音","quiet_intro":"安静前奏",
        "spoken_intro":"口语前奏","original_movie_mix":"电影原声","film_dialogue":"电影对白",
        "music_only":"独立音乐段","movie_with_game_effects":"电影与游戏音效","speech_with_music":"语音与配乐",
        "music_intro":"片头音乐","speech_only":"节目正文","telephone_only":"电话通话","podcast_only":"纯语音播客",
        "game_with_music":"游戏音效与配乐","game_effects_only":"纯游戏音效","music_from_start":"音乐起播",
        "dialogue_from_start":"对白起播","unscored_film":"无配乐电影场景"}


def license_url(a):
    lic=a["license"]
    if lic.startswith("CC BY-SA 3"): return "https://creativecommons.org/licenses/by-sa/3.0/"
    if a.get("rights_url") and not lic.startswith("CC"): return a["rights_url"]
    if lic.startswith("CC0"): return "https://creativecommons.org/publicdomain/zero/1.0/"
    if lic.startswith("CC BY-SA 4"): return "https://creativecommons.org/licenses/by-sa/4.0/"
    if lic.startswith("CC BY 4"): return "https://creativecommons.org/licenses/by/4.0/"
    if lic.startswith("CC BY 3.0 US"): return "https://creativecommons.org/licenses/by/3.0/us/"
    if lic.startswith("CC BY 3"): return "https://creativecommons.org/licenses/by/3.0/"
    if lic.startswith("LibriVox"): return "https://librivox.org/pages/public-domain/"
    return a["page"]


def make_catalog(folder,records,assets,rules,extra_sources=None):
    sources={a["id"]:a for a in read_json(ROOT/"config/sources.json")}
    lock=read_json(POOL/"downloads.lock.json")
    source_rows=[]
    for k,a in sources.items():
        if k not in lock: continue
        v=lock[k]
        source_rows.append(dict(id=k,role=a["role"],title=a["title"],credit=a["credit"],license=a["license"],
            license_url=license_url(a),source_page=a["page"],download_url=v["url"],raw_file=v["path"],
            bytes=v["bytes"],sha256=v["sha256"],usage=a.get("usage","pool"),
            selected_members=" | ".join(x["member"] for x in v.get("selected_members",[]))))
    if extra_sources is None:
        write_csv(POOL/"source_credits.csv",source_rows,list(source_rows[0]))
    else:
        sources.update(extra_sources)
    attribution=[];items=[]
    for rec in records:
        p=rec["plan"];r=rules[p["row"]]
        raw=sorted({sid for e in p["events"] for sid in assets[e["asset"]]["raw_ids"]})
        for sid in raw:
            a=sources[sid]
            attribution.append(dict(case=p["id"],source_id=sid,title=a["title"],credit=a["credit"],
                license=a["license"],license_url=license_url(a),source_page=a["page"],
                edits_file="edits.csv",changes="Time selection / format conversion / level setting; edits and layers in recipe"))
        markers=[[s["start"]/RATE,LABELS[s["kind"]]] for s in p["sections"]]
        if p["row"] in (13,27):
            markers.append([p["expected"][-1]["start"]/RATE,"回到 Movie 的检查点"])
        items.append(dict(id=p["id"],row=p["row"],variant=p["variant"],title=r["material"],
              profile=r["expected_profile"],path=rec["wav"],duration=p["frames"]/RATE,
              markers=sorted(markers),credits=[sources[k]["title"]+" · "+sources[k]["credit"] for k in raw]))
    write_csv(folder/"attribution.csv",attribution,["case","source_id","title","credit","license","license_url","source_page","edits_file","changes"])
    payload=json.dumps(items,ensure_ascii=False).replace("<","\\u003c").replace("&","\\u0026")
    with staged(folder/"listen.html") as temp:
        temp.write_text(HTML.replace("/*DATA*/[]",payload),encoding="utf-8")


HTML="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>音频测试集试听</title><style>
:root{font:16px/1.6 system-ui,sans-serif;color:#1f2930;background:#f6f7f5}main{max-width:860px;margin:6vh auto;padding:28px;background:#fff;border:1px solid #dde2dc;border-radius:12px}
h1{font-size:1.6rem;margin:0 0 1rem}h2{font-size:1.05rem;margin:1.6rem 0 .5rem}select,button{font:inherit;border:1px solid #a9b7ae;border-radius:5px;padding:.28rem .5rem;background:white;color:inherit}
nav{display:flex;flex-wrap:wrap;gap:.8rem}select{max-width:100%}audio{display:block;width:100%;margin:1rem 0}.jumps{display:flex;flex-wrap:wrap;gap:.45rem}.jumps button{cursor:pointer}a{color:#255d49}p{margin:.6rem 0}ul{padding-left:1.4rem}body{margin:12px}
</style><main><h1>音频测试集试听</h1><nav><label>表格序号 <select id="row"></select></label><label>样本 <select id="sample"></select></label></nav>
<h2 id="title"></h2><p id="profile"></p><audio id="audio" controls preload="metadata"></audio><p><a id="openwave">打开 WAV</a> · <a id="recipe">剪辑配方</a></p><h2>时间定位</h2><div class="jumps" id="points"></div><h2>本条录音来源</h2><ul id="credits"></ul></main>
<script>
const data=/*DATA*/[];const el=id=>document.getElementById(id);const audio=el("audio");
function option(select,value,label){const o=document.createElement("option");o.value=value;o.textContent=label;select.append(o)}
function time(s){return Math.floor(s/60)+":"+String(Math.floor(s%60)).padStart(2,"0")}
for(const id of [...new Set(data.map(d=>d.row))])option(el("row"),id,"第 "+id+" 行");
function setRow(){el("sample").replaceChildren();for(const d of data.filter(x=>x.row==el("row").value))option(el("sample"),d.id,d.id);setCase()}
function setCase(){const d=data.find(x=>x.id===el("sample").value);audio.src=d.path;el("title").textContent=d.title;el("profile").textContent="预期 Profile　"+d.profile+"　·　"+time(d.duration);el("openwave").href=d.path;el("recipe").href="recipes/"+d.id+".json";
el("points").replaceChildren();for(const [s,name] of d.markers){const b=document.createElement("button");b.textContent=time(s)+"　"+name;b.onclick=()=>{audio.currentTime=Math.min(s,d.duration);audio.play().catch(()=>{})};el("points").append(b)}
el("credits").replaceChildren();for(const c of d.credits){const li=document.createElement("li");li.textContent=c;el("credits").append(li)}}
el("row").onchange=setRow;el("sample").onchange=setCase;setRow();
</script></html>"""
