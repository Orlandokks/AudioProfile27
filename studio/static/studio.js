"use strict";
const $=id=>document.getElementById(id);
const state={catalog:null,assets:new Map(),rows:new Map(),picks:{},row:19,slot:null,draft:new Set(),tab:"pool",
             heroVersion:0,sheetVersion:0,libraryVersion:0,peaks:[],uploading:false,job:null,last:null,screen:"studio"};
const make=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e};
const button=(label,fn,cls="secondary")=>{const b=make("button",cls,label);b.type="button";b.addEventListener("click",fn);return b};
const option=(v,t)=>new Option(t,String(v));
const fmt=n=>Math.floor(n/60)+":"+String(Math.floor(n%60)).padStart(2,"0");
const query=obj=>new URLSearchParams(obj).toString();
function warn(msg){$("alerts").replaceChildren();if(msg){const d=make("div","alert",msg);d.setAttribute("role","alert");$("alerts").append(d)}}
function safe(fn){return (...args)=>Promise.resolve().then(()=>fn(...args)).catch(e=>warn(e.message||String(e)))}
async function api(path,config){const r=await fetch(path,config);let body;try{body=await r.json()}catch{throw Error("本地服务未返回数据，请重新打开工作台。")}if(!r.ok)throw Error(body.error||"本地请求失败");return body}
function jobStorageKey(){return state.catalog?.project ? "audio-studio-job-"+state.catalog.project : "audio-studio-job"}
function setCatalog(data){state.catalog=data;state.assets=new Map(data.assets.map(a=>[a.id,a]));state.rows=new Map(data.scenarios.map(r=>[r.id,r]));stats()}
function stats(){$("statRules").textContent=state.rows.size;$("statAssets").textContent=state.assets.size;$("statWavs").textContent=state.catalog.runs.reduce((n,b)=>n+b.count,0)}
const desc={
5:"从首帧到末帧保留整首器乐，筛除明显静音和口语段落。",6:"20–60 秒数字静音或微弱底噪，随后播放完整器乐。",7:"20–55 秒口语前奏，随后播放完整器乐。",8:"1–8 秒安静前奏，随后播放完整器乐。",9:"2–8 秒口语前奏，随后播放完整器乐。",
10:"从真实电影成片的原声中截取一个连续场景。",11:"电影对白、少于 60 秒的独立音乐，再回到对白。",12:"电影对白、60–119 秒的独立音乐，再回到对白。",13:"电影对白、120–236 秒的独立音乐，再回到对白；音乐结束后 30 秒设有回切检查点。",
14:"四次交替编排对白与短音乐段，最后回到对白。",15:"在电影原声上叠加离散游戏音效。",16:"在播客正文下铺设器乐，按活动语音测量两层电平。",17:"访谈对白与器乐同时播放，前景语音更响。",18:"以纪录片旁白为前景，叠加一条较轻的器乐配乐。",19:"语音与音乐同时播放，两层电平相差 −3 至 +3 dB。",20:"先播放音乐片头，随后进入连续的播客或访谈正文。",
21:"从真实电话通话中剪取无明显音乐的连续语段。",22:"从播客中选出语音活跃、音乐分数低的连续正文。",23:"编排脚步、交互或电子提示音，并与游戏配乐混合。",24:"只编排游戏拟音和电子音效，时间线保留事件之间的空隙。",
25:"从音乐活动处直接起播，可使用器乐或带歌声的音乐。",26:"从演员开口的位置直接起播。",27:"120 秒无配乐电影，接一首连续超过 5 分钟的音乐，再回到对白；回切检查点位于音乐结束后 30 秒。"};
const shortNames=["完整纯音乐","长安静前奏","长口语前奏","短安静前奏","短口语前奏","典型电影原声","电影 · 音乐少于 1 分钟","电影 · 音乐 1–2 分钟","电影 · 边界音乐段","短音乐与对白交替","电影叠加游戏音效","播客与背景音乐","访谈与背景音乐","纪录片旁白与音乐","语音与接近前景的配乐","音乐片头转语音","纯电话通话","无音乐播客","游戏配乐与音效","纯游戏音效","音乐起播","对白起播","无配乐电影接长音乐"];
const rowText=r=>"第 "+String(r).padStart(2,"0")+" 行 · "+shortNames[r-5];
function runText(b){if(b.key==="baseline_05_27")return "首批样本 · "+b.count+" 条";if(b.key==="expansion_05_27")return "扩充样本 · "+b.count+" 条";if(b.key.startsWith("studio_"))return "工作台 "+b.key.slice(7,15)+" "+b.key.slice(16,18)+":"+b.key.slice(18,20)+":"+b.key.slice(20,22)+" · "+b.count+" 条";return b.key+" · "+b.count+" 条"}
function picks(){return state.picks[state.row]||(state.picks[state.row]={})}
function renderSlots(){const box=$("slots");box.replaceChildren();
 for(const slot of state.catalog.byRow[state.row]){
  const spec=state.catalog.slots[slot],ids=picks()[slot]||[],roles=spec.roles;
  const speech=roles.some(r=>["podcast","interview","documentary_voice","dialogue_program","narration_reading","telephone"].includes(r));
  const fx=roles.some(r=>["electronic_sfx","game_foley","film_no_music","film_mix"].includes(r));
  const item=make("div","slot");item.append(make("span","role-icon "+(speech?"speech":fx?"fx":""),speech?"≋":fx?"▥":slot==="quiet"?"⌁":"♫"));
  const title=make("div","text");const name=slot==="bed"&&state.row===20?"片头音乐":spec.label;title.append(make("strong","",name));
  const note=ids.length?"已指定 "+ids.length+" 份 · "+ids.map(k=>state.assets.get(k)?.title||k).join("、"):"自动选材 · "+roles.map(r=>state.catalog.roles[r]).join(" / ");
  title.append(make("small","",note));title.title=note;item.append(title,button("选择素材",()=>openPicker(slot)));
  box.append(item);
 }}
function changeRow(){state.row=Number($("row").value);const r=state.rows.get(state.row);$("ruleTitle").textContent=r.expected_profile;
 $("profile").textContent="设备预期";
 $("ruleDesc").textContent=desc[r.id];$("parameterHolder").hidden=!r.values;
 if(r.values){const db=[16,17,18,19].includes(r.id);$("parameterLabel").textContent=db?"语音减音乐电平差":(r.id<=9?"前奏时长":r.id===20?"音乐片头时长":"独立音乐时长");
 $("parameter").replaceChildren(option("","按样本轮换"),...r.values.map(v=>option(v,(db&&v>0?"+":"")+v+(db?" dB":" 秒"))))}
 renderSlots();if(state.screen==="studio")safe(updateReference)()}
function setView(view){state.screen=view;const lib=view==="library";
 $("studioPanel").hidden=lib;$("libraryPanel").hidden=!lib;$("navLibrary").classList.toggle("active",lib);$("navStudio").classList.toggle("active",!lib);
 $("heading").textContent=lib?"生成样本库":"音频生成工作台";$("tagline").textContent=lib?"按批次与场景试听成品，查看剪辑点、来源和生成配方。":"按场景选择素材，生成可以试听和复现的音频样本。";
 history.replaceState(null,"",lib?"#library":"#studio");if(!lib)safe(updateReference)()}
function draw(){const can=$("wave"),rect=can.getBoundingClientRect();if(!rect.width)return;const dpr=window.devicePixelRatio||1,w=Math.round(rect.width*dpr),h=Math.round(rect.height*dpr);
 if(can.width!==w||can.height!==h){can.width=w;can.height=h}const g=can.getContext("2d");g.clearRect(0,0,w,h);
 const p=state.peaks;if(!p.length)return;const n=Math.min(p.length,Math.max(14,Math.floor(rect.width/3.3))),dx=w/n,f=Number($("seek").value)/1000;
 for(let i=0;i<n;i++){const lo=Math.floor(i*p.length/n),hi=Math.max(lo+1,Math.floor((i+1)*p.length/n));const v=Math.max(...p.slice(lo,hi));const bar=Math.max(2*dpr,v*h*.9);g.fillStyle=(i+.5)/n<=f?"#f2fcde":"#94cfad";g.fillRect(Math.round(i*dx),Math.round((h-bar)/2),Math.max(1,Math.floor(dx*.62)),Math.max(1,Math.round(bar)))}}
async function hero(run,id,label){const ver=++state.heroVersion,a=$("heroAudio");a.pause();$("heroPlay").disabled=true;state.peaks=[];$("seek").value=0;draw();
 const [info,shape]=await Promise.all([api("/api/case?"+query({run,case:id})),api("/api/peaks?"+query({run,case:id}))]);if(ver!==state.heroVersion)return;
 $("monitorLabel").textContent=label;$("monitorId").textContent=id;$("monitorTitle").textContent=shortNames[info.row-5];$("heroDuration").textContent=fmt(info.duration);$("elapsed").textContent="0:00";
 state.peaks=shape;a.src=info.wav;$("heroPlay").disabled=false;draw()}
async function updateReference(){const row=state.row;const b=state.catalog.runs.find(x=>x.key==="expansion_05_27"&&x.rows.includes(row))||state.catalog.runs.find(x=>x.rows.includes(row));
 if(!b)return;const ids=await api("/api/cases?"+query({run:b.key,row}));if(row===state.row&&state.screen==="studio"&&ids.length)await hero(b.key,ids[0],"当前场景 · 参考试听")}
function tab(type){state.tab=type;$("panePool").hidden=type!=="pool";$("paneUpload").hidden=type!=="upload";$("pickPool").classList.toggle("sel",type==="pool");$("pickUpload").classList.toggle("sel",type==="upload")}
function openPicker(slot){state.slot=slot;state.draft=new Set(picks()[slot]||[]);const spec=state.catalog.slots[slot];
 $("pickerTitle").textContent=slot==="bed"&&state.row===20?"片头音乐":spec.label;$("query").value="";$("upRole").replaceChildren(...spec.roles.map(r=>option(r,state.catalog.roles[r])));
 const chosen=$("parameterHolder").hidden||$("parameter").value===""?null:Number($("parameter").value);
 const hints={whole:"将使用完整原曲。手动选材支持 3 秒至 12 分钟，第 5 行还会检查曲内停顿。",long:"需同一首器乐连续可用 "+(chosen||"301–360")+" 秒。",unscored:"需连续 120 秒无配乐的电影场景。",dialogue:"选择有活动对白、无明显配乐的电影原声或对白分轨。",effects:"这组音效将按事件编排。选多种声音可以减少重复。",doc:"请选择以旁白为主、无明显自带配乐的片段。",quiet:"数字静音要求采样全为零；有环境底噪的录音请选择房间底噪。"};
 $("slotHint").textContent=hints[slot]||"可指定多份素材轮换，同一作品的不同时段会显示原片位置。";
 $("upStatus").textContent="文件会导入此项目的本地素材池。";$("pickerPlayer").hidden=true;tab("pool");listChoices();$("picker").showModal()}
function pickCount(){$("pickTotal").textContent=state.draft.size?"已选 "+state.draft.size+" 份素材":"未指定 · 使用自动选材"}
function listChoices(){const allowed=state.catalog.slots[state.slot].roles,q=$("query").value.toLocaleLowerCase().trim();
 const matches=[...state.assets.values()].filter(a=>allowed.includes(a.role)&&[a.title,a.work,a.source,a.id,a.series].join(" ").toLocaleLowerCase().includes(q));
 matches.sort((a,b)=>Number(state.draft.has(b.id))-Number(state.draft.has(a.id))||Number(b.edition==="upload")-Number(a.edition==="upload")||a.title.localeCompare(b.title)||a.offset-b.offset);
 const box=$("choices");box.replaceChildren();$("found").textContent=matches.length+" 份匹配素材";
 for(const a of matches){const li=make("div","choice"),lab=make("label"),ck=make("input");ck.type="checkbox";ck.value=a.id;ck.checked=state.draft.has(a.id);
 ck.onchange=()=>{ck.checked?state.draft.add(a.id):state.draft.delete(a.id);pickCount()};
 const info=make("span");info.append(make("strong","",a.title),make("small","",(a.edition==="upload"?"我的上传 · ":"")+state.catalog.roles[a.role]+" · "+fmt(a.seconds)+(a.offset?" · 原片 "+fmt(a.offset):"")+" · "+a.source));lab.append(ck,info);
 const play=button("▶",()=>{const au=$("pickAudio");$("pickerPlayer").hidden=false;$("pickTrack").textContent=a.title;au.src=a.url;$("heroAudio").pause();au.play().catch(()=>{})},"audition");play.setAttribute("aria-label","试听 "+a.title);li.append(lab,play);box.append(li)}
 if(!matches.length)box.append(make("p","sub","没有匹配的素材。可换个关键词，或上传所需音频。"));pickCount()}
async function upload(files){if(state.uploading||!files.length)return;state.uploading=true;$("apply").disabled=true;$("files").disabled=true;let lastError="",existing=0,completed=0;
 try{for(const [i,file] of Array.from(files).entries()){
  const role=$("upRole").value;if(file.size>1024**3){lastError=file.name+" 超过 1 GiB";continue}
  $("upStatus").textContent="正在导入并分析 "+(i+1)+"/"+files.length+" · "+file.name;
  try{const d=await api("/api/upload?"+query({name:file.name,role,credit:$("upCredit").value,rights:$("upRights").value}),{method:"POST",headers:{"X-Studio-Token":state.catalog.token},body:file});
  state.assets.set(d.asset.id,d.asset);state.draft.add(d.asset.id);existing+=Number(d.duplicate);completed++;pickCount();stats()}
  catch(e){lastError=file.name+" · "+e.message}}
  const summary="已勾选 "+completed+" 份素材"+(existing?"，其中 "+existing+" 份复用了已有录音":"")+"。";
  $("upStatus").textContent=summary+(lastError?" "+lastError:"点击「应用选择」即可使用。");listChoices();
 }finally{state.uploading=false;$("apply").disabled=false;$("files").disabled=false;$("files").value=""}}
async function refreshRuns(){state.catalog.runs=await api("/api/runs");stats()}
function batchOptions(selected){const all=state.catalog.runs;$("run").replaceChildren(...all.map(b=>option(b.key,runText(b))));if(selected&&all.some(b=>b.key===selected))$("run").value=selected}
async function loadRows(row,id){const b=state.catalog.runs.find(x=>x.key===$("run").value);if(!b)return;
 $("libRow").replaceChildren(...b.rows.map(r=>option(r,rowText(r))));if(b.rows.includes(row))$("libRow").value=row;
 $("batchIndex").href="/api/media?"+query({run:b.key,kind:"index",download:1});await loadCases(id)}
async function loadCases(id){const version=++state.libraryVersion,run=$("run").value,row=$("libRow").value;
 const ids=await api("/api/cases?"+query({run,row}));if(version!==state.libraryVersion)return;
 $("case").replaceChildren(...ids.map(k=>option(k,k)));if(ids.includes(id))$("case").value=id;if(ids.length)await showCase()}
function link(label,url){const a=make("a","secondary",label);a.href=url;return a}
async function showCase(){const version=++state.sheetVersion,run=$("run").value,id=$("case").value;if(!id)return;
 const d=await api("/api/case?"+query({run,case:id}));if(version!==state.sheetVersion)return;
 if(state.screen==="library")safe(hero)(run,id,"所选成品 · 波形试听");
 const box=$("caseSheet");box.replaceChildren();const wrap=make("div","case-sheet"),meta=make("div","case-meta");
 meta.append(make("strong","mono",id),make("span","profile",fmt(d.duration)),make("span","meta","预期 "+d.profile+(d.db===null?"":" · 语音减音乐 "+d.db+" dB")+" · 种子 "+d.seed));
 const player=make("audio");player.controls=true;player.preload="metadata";player.src=d.wav;player.onplay=()=>{$("heroAudio").pause()};
 const actions=make("div","actions");actions.append(link("下载 WAV",d.wav+"&download=1"),link("下载剪辑配方",d.recipe+"&download=1"),
 link("批次剪辑明细","/api/media?"+query({run,kind:"edits",download:1})),link("批次署名","/api/media?"+query({run,kind:"attribution",download:1})));
 if(state.catalog.runs.find(b=>b.key===run)?.diversity)actions.append(link("素材复用统计","/api/media?"+query({run,kind:"diversity",download:1})));
 const jumps=make("div","track-list");for(const s of d.sections){jumps.append(button(fmt(s.start)+" "+s.title,()=>{player.currentTime=s.start;player.play().catch(()=>{})},"chip"))}
 const details=make("details"),sum=make("summary","",d.sources.length+" 个作品或声音来源"),ul=make("ul");for(const a of d.sources){const li=make("li");li.append(document.createTextNode(a.title+" · "+a.source+(a.license?" · "+a.license:"")));if(/^https?:\/\//.test(a.page)){const l=link(" 来源页",a.page);l.className="";l.target="_blank";l.rel="noopener";li.append(l)}ul.append(li)}details.append(sum,ul);
 wrap.append(meta,player,actions,make("h3","","剪辑点"),jumps,details);box.append(wrap)}
async function openLibrary(run,row,id){setView("library");await refreshRuns();batchOptions(run);await loadRows(row,id)}
async function generate(){if(state.job)return;warn("");const count=Number($("count").value),raw=$("seed").value.trim(),seed=raw===""?null:Number(raw);
 if(!Number.isInteger(count)||count<1||count>24)throw Error("每批可生成 1–24 条样本。");
 if(raw&&(!/^\d+$/.test(raw)||!Number.isSafeInteger(seed)))throw Error("随机种子须为非负整数。");
 $("result").hidden=true;state.last=null;$("generate").disabled=true;$("jobbox").hidden=false;$("jobText").textContent="正在建立任务";$("jobMeta").textContent="";$("progress").value=0;
 try{const value=$("parameterHolder").hidden||$("parameter").value===""?null:Number($("parameter").value);
 const d=await api("/api/generate",{method:"POST",headers:{"Content-Type":"application/json","X-Studio-Token":state.catalog.token},
 body:JSON.stringify({row:state.row,count,seed,selection:picks(),value})});state.job=d.job;localStorage.setItem(jobStorageKey(),d.job);await follow(d.job)}
 catch(e){if(!state.job){$("generate").disabled=false;$("jobText").textContent=e.message}throw e}}
function showResults(j){state.last=j;$("result").hidden=false;const box=$("resultLinks");box.replaceChildren();
 box.append(make("p","sub",j.total+" 条 WAV 已保存并通过文件与场景核验。随机种子 "+j.seed+"。"));const links=make("div","result-list");
 for(let i=1;i<=j.total;i++){const id="R"+String(j.row).padStart(2,"0")+"_"+String(i).padStart(3,"0");links.append(button(id,()=>safe(openLibrary)(j.key,j.row,id),"chip"))}box.append(links)}
async function follow(key){state.job=key;$("generate").disabled=true;$("jobbox").hidden=false;
 let failures=0;while(state.job===key){let j;try{j=await api("/api/job?"+query({id:key}));failures=0}catch(e){if(++failures<4){await new Promise(r=>setTimeout(r,900));continue}state.job=null;$("generate").disabled=false;$("jobText").textContent="连接中断，刷新后可恢复任务状态。";throw e}
 const label={queued:"等待生成",plan:"正在选择素材与剪辑点",render:"正在渲染并核验",done:"生成完成",error:"生成未完成"}[j.state]||"正在处理";
 $("jobText").textContent=label;$("progress").value=j.state==="done"?100:j.state==="render"?20+80*j.done/j.total:j.state==="plan"?20*j.done/j.total:0;
 $("jobMeta").textContent=j.error||([j.case,j.done+" / "+j.total,"种子 "+j.seed].filter(Boolean).join(" · "));
 if(["done","error"].includes(j.state)){state.job=null;localStorage.removeItem(jobStorageKey());$("generate").disabled=false;if(j.state==="done"){await refreshRuns();showResults(j)}return}
 await new Promise(r=>setTimeout(r,500))}}
function bind(){const a=$("heroAudio");$("heroPlay").onclick=safe(async()=>{if(a.paused){document.querySelectorAll("audio").forEach(x=>{if(x!==a)x.pause()});await a.play()}else a.pause()});
 a.onplay=()=>{$("heroPlay").classList.add("playing");$("heroPlay").setAttribute("aria-label","暂停参考音频")};a.onpause=()=>{$("heroPlay").classList.remove("playing");$("heroPlay").setAttribute("aria-label","播放参考音频")};
 a.ontimeupdate=()=>{if(!Number.isFinite(a.duration))return;$("elapsed").textContent=fmt(a.currentTime);$("seek").setAttribute("aria-valuetext",fmt(a.currentTime)+" / "+fmt(a.duration));$("seek").value=Math.round(a.currentTime/a.duration*1000);draw()};
 $("seek").oninput=()=>{if(Number.isFinite(a.duration))a.currentTime=Number($("seek").value)*a.duration/1000};new ResizeObserver(draw).observe($("wave"));
 $("row").onchange=changeRow;$("resetSelection").onclick=()=>{state.picks[state.row]={};renderSlots()};$("minus").onclick=()=>{$("count").value=Math.max(1,Math.min(24,Number($("count").value)||1)-1)};$("plus").onclick=()=>{$("count").value=Math.min(24,Math.max(1,Number($("count").value)||1)+1)};
 $("generate").onclick=safe(generate);$("navStudio").onclick=()=>setView("studio");$("navLibrary").onclick=safe(()=>openLibrary(undefined,state.row));$("navHelp").onclick=()=>$("help").showModal();
 document.querySelector(".brand").onclick=e=>{e.preventDefault();setView("studio")};
 for(const b of document.querySelectorAll("[data-close]"))b.onclick=()=>{if(b.dataset.close!=="picker"||!state.uploading)$(b.dataset.close).close()};
 $("picker").oncancel=e=>{if(state.uploading)e.preventDefault()};$("picker").onclose=()=>{$("pickAudio").pause()};$("pickPool").onclick=()=>tab("pool");$("pickUpload").onclick=()=>tab("upload");$("query").oninput=listChoices;
 $("apply").onclick=()=>{picks()[state.slot]=[...state.draft];renderSlots();$("picker").close()};$("clearPicks").onclick=()=>{state.draft.clear();listChoices()};
 $("files").onchange=safe(()=>upload($("files").files));const drop=$("drop");drop.tabIndex=0;drop.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();$("files").click()}};
 drop.ondragover=e=>{e.preventDefault();drop.classList.add("over")};drop.ondragleave=()=>drop.classList.remove("over");drop.ondrop=e=>{e.preventDefault();drop.classList.remove("over");safe(upload)(e.dataTransfer.files)};
 $("run").onchange=safe(()=>loadRows(state.row));$("libRow").onchange=safe(()=>loadCases());$("case").onchange=safe(showCase);$("viewResults").onclick=safe(()=>openLibrary(state.last.key,state.last.row))}
function localEntry(){
 const main=document.querySelector("main");document.querySelector("header").hidden=true;main.replaceChildren();
 const card=make("section","hero"),copy=make("div","hero-copy");copy.append(make("h1","","声样工作台"),make("p","","首次使用按项目 README 安装环境。随后双击 macOS 的 Start Audio Studio.command 或 Windows 的 Start Audio Studio.cmd。Linux 在终端运行同目录的启动脚本。"));
 const panel=make("div","card");panel.append(make("h2","","打开本机项目"),make("p","sub","启动器会打开这份项目的工作台。也可在下方直接试听两个批次的成品。"));
 const links=make("div","actions");links.append(link("安装与启动说明","../../README.md"),link("扩充样本试听","../../runs/expansion_05_27/listen.html"),link("首批样本试听","../../runs/baseline_05_27/listen.html"));panel.style.color="var(--ink)";panel.append(links);card.append(copy,panel);main.append(card)
}
async function init(){if(location.protocol==="file:"){localEntry();return}setCatalog(await api("/api/catalog"));bind();$("connection").classList.add("online");$("connection").lastElementChild.textContent="本机已连接";
 const grouped=new Map();for(const r of state.rows.values()){if(!grouped.has(r.category)){const g=make("optgroup");g.label=r.category;grouped.set(r.category,g);$("row").append(g)}grouped.get(r.category).append(option(r.id,rowText(r.id)))}
 $("row").value=String(state.row);changeRow();if(location.hash==="#library")await openLibrary(undefined,state.row);const last=localStorage.getItem(jobStorageKey());if(last)safe(follow)(last)}
init().catch(e=>{warn(e.message+" 请从项目根目录启动本机服务。");$("connection").lastElementChild.textContent="尚未连接";$("generate").disabled=true});
