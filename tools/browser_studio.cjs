// System Chrome tests the same local HTML and Python routes as the user. No browser package required.
const fs=require("node:fs"), os=require("node:os"), path=require("node:path");
const crypto=require("node:crypto"),{spawn}=require("node:child_process");
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const [url,file,speech,out,qa,movie]=process.argv.slice(2);
async function main(){
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"audio-studio-browser-"));
 const chrome=process.env.CHROME||"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
 const proc=spawn(chrome,["--headless","--mute-audio","--autoplay-policy=no-user-gesture-required",
 "--no-first-run","--no-default-browser-check","--disable-background-networking","--disable-sync",
 "--disable-component-update","--remote-debugging-port=0","--user-data-dir="+tmp,"about:blank"],{stdio:"ignore"});
 let socket;
 try{
  for(let i=0;i<160&&!fs.existsSync(path.join(tmp,"DevToolsActivePort"));i++)await delay(120);
  const port=fs.readFileSync(path.join(tmp,"DevToolsActivePort"),"utf8").split("\n")[0];
  const target=(await(await fetch("http://127.0.0.1:"+port+"/json/list")).json()).find(t=>t.type==="page");
  socket=new WebSocket(target.webSocketDebuggerUrl);await new Promise((ok,no)=>{socket.onopen=ok;socket.onerror=no});
  const waiting=new Map();let seq=0;
  socket.onmessage=e=>{const m=JSON.parse(e.data);if(waiting.has(m.id)){waiting.get(m.id)(m);waiting.delete(m.id)}};
  async function send(method,params={}){const m=await new Promise(ok=>{const id=++seq;waiting.set(id,ok);socket.send(JSON.stringify({id,method,params}))});if(m.error)throw Error(JSON.stringify(m.error));return m.result}
  async function js(expression){const r=await send("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true,userGesture:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result?.value}
  async function until(expression,seconds=30){for(let i=0;i<seconds*5;i++){if(await js(expression))return;await delay(200)}throw Error("timeout "+expression+" / "+await js("document.body.innerText.slice(-1900)"))}
  const shot=async name=>{const r=await send("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});fs.writeFileSync(path.join(qa,name),Buffer.from(r.data,"base64"))};
  const metrics=(width,height)=>send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
  await send("Page.enable");await metrics(1400,950);await send("Page.navigate",{url});
  await until("document.querySelector('#row')?.options.length===23 && !document.querySelector('#heroPlay').disabled");
  await shot("studio-desktop.png");
  const desktop=await js("({rows:$('row').options.length,assets:state.assets.size,waveBins:state.peaks.length,samples:Number($('statWavs').textContent)})");
  await metrics(390,844);await delay(200);await shot("studio-mobile.png");
  const mobile=await js("({width:innerWidth,content:document.documentElement.scrollWidth})");
  if(mobile.content>mobile.width||desktop.waveBins<80)throw Error("Layout or waveform failure "+JSON.stringify({desktop,mobile,overflow:await js("[...document.querySelectorAll('main *, header *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).map(e=>[e.tagName,e.id,e.className,e.getBoundingClientRect().right]).slice(0,12)") }));
  await metrics(1400,950);
  await js("$('slots').children[0].querySelector('button').click()");
  await js("$('query').value="+JSON.stringify(speech)+";$('query').dispatchEvent(new Event('input'));$('choices input').click()".replace("$('choices input')","document.querySelector('#choices input')"));
  await js("$('apply').click();$('slots').children[1].querySelector('button').click();$('pickUpload').click();$('upCredit').value='Kevin MacLeod';$('upRights').value='CC BY 4.0'");
  const doc=await send("DOM.getDocument");const node=(await send("DOM.querySelector",{nodeId:doc.root.nodeId,selector:"#files"})).nodeId;
  await send("DOM.setFileInputFiles",{nodeId:node,files:[file]});
  await until("state.draft.size===1 && !state.uploading",90);
  const uploaded=await js("[...state.draft][0]");
  await send("DOM.setFileInputFiles",{nodeId:node,files:[file]});
  await until("!state.uploading && $('upStatus').textContent.includes('复用')",60);
  const duplicateReused=await js("state.draft.size===1 && state.assets.size===Number($('statAssets').textContent)");
  if(!duplicateReused)throw Error("duplicate upload was not reused");
  await js("$('apply').click();$('seed').value='112233';$('parameter').value='1';$('generate').click()");
  await until("state.last && state.last.state==='done'",100);
  const job=await js("state.last.key");
  await js("$('viewResults').click()");
  await until("document.querySelector('#caseSheet audio')?.readyState>=1");
  await js("document.querySelector('#caseSheet .chip').click()");
  await until("document.querySelector('#caseSheet audio').currentTime>.12");
  const play=await js("document.querySelector('#caseSheet audio').currentTime");
  const links=await js("[...document.querySelectorAll('#caseSheet .actions a')].map(a=>a.href)");
  async function digest(u){const r=await fetch(u);if(r.status!==200||!r.headers.get('content-disposition'))throw Error('download');return crypto.createHash('sha256').update(Buffer.from(await r.arrayBuffer())).digest("hex")}
  const wav=await digest(links[0]),recipe=await digest(links[1]);const range=await fetch(links[0],{headers:{Range:"bytes=0-43"}});
  if(range.status!==206||Buffer.from(await range.arrayBuffer()).subarray(0,4).toString()!=="RIFF")throw Error("WAV range");
  await js("$('navStudio').click();$('row').value='27';$('row').dispatchEvent(new Event('change'));$('slots').children[1].querySelector('button').click();$('query').value='Studio QA';$('query').dispatchEvent(new Event('input'));document.querySelector('#choices input').click();$('apply').click();$('generate').click()");
  await until("!state.job && $('jobText').textContent==='生成未完成'",70);
  const shortMessage=await js("$('jobMeta').textContent");if(!shortMessage.includes("301"))throw Error("missing duration feedback: "+shortMessage);
  await js("$('row').value='10';$('row').dispatchEvent(new Event('change'));$('slots').children[0].querySelector('button').click();$('pickUpload').click()");
  await send("DOM.setFileInputFiles",{nodeId:node,files:[movie]});
  await until("state.draft.size===1 && !state.uploading",80);const videoAsset=await js("[...state.draft][0]");
  await js("$('apply').click();$('generate').click()");await until("state.last?.row===10 && state.last.state==='done'",90);
  const videoJob=await js("state.last.key");
  const rejection=await fetch(new URL("/api/generate",url),{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});
  if(rejection.status!==403)throw Error("missing write protection");
  const localPage=require("node:url").pathToFileURL(path.resolve(__dirname,"../studio/static/index.html")).href;
  await send("Page.navigate",{url:localPage});await until("document.querySelector('.hero h1')?.textContent==='声样工作台'");
  const fileEntry=await js("[...document.querySelectorAll('.actions a')].map(a=>a.textContent)");
  if(fileEntry.length!==3)throw Error("HTML launch guide");
  const offlinePlayback={};
  for(const [batch,count,caseId,seconds] of [["baseline_05_27",6,"R27_006",548],["expansion_05_27",10,"R27_016",510]]){
    const page=require("node:url").pathToFileURL(path.resolve(__dirname,"../runs",batch,"listen.html")).href;
    await send("Page.navigate",{url:page});
    await until("document.querySelector('#row')?.options.length===23");
    await js("const r=document.getElementById('row');r.value='27';r.dispatchEvent(new Event('change'));const s=document.getElementById('sample');s.value="+JSON.stringify(caseId)+";s.dispatchEvent(new Event('change'))");
    await until("document.getElementById('audio').duration==="+seconds);
    const items=await js("document.getElementById('sample').options.length");
    if(items!==count)throw Error("offline batch count "+batch);
    await js("document.getElementById('audio').currentTime=5;document.getElementById('audio').play().catch(()=>{})");
    await until("document.getElementById('audio').currentTime>5.05");
    offlinePlayback[batch]={case:caseId,seconds,filesInRow:items,played:true};
  }
  fs.writeFileSync(out,JSON.stringify({desktop,mobile,uploaded,duplicateReused,fileEntry,offlinePlayback,videoAsset,videoJob,job,download_hash:wav,recipe_hash:recipe,playhead:play,
    range_http_status:range.status,too_short_message:shortMessage,untrusted_write_status:rejection.status}));
 }finally{
  if(socket)socket.close();proc.kill("SIGTERM");
  if(proc.exitCode===null)await Promise.race([new Promise(r=>proc.once("exit",r)),delay(2300)]);
  fs.rmSync(tmp,{recursive:true,force:true,maxRetries:3,retryDelay:150});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1});
