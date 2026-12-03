// Verify the offline audition page with an isolated, muted Chromium session.
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawn } = require("node:child_process");
const { pathToFileURL } = require("node:url");
const pause = ms => new Promise(resolve => setTimeout(resolve,ms));

async function main() {
  const folder=path.resolve(process.argv[2] || "runs/baseline_05_27");
  const website=pathToFileURL(path.join(folder,"listen.html")).href;
  const chrome=process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"profile-audio-ui-"));
  const proc=spawn(chrome,["--headless","--mute-audio","--autoplay-policy=no-user-gesture-required","--no-first-run","--no-default-browser-check",
    "--disable-background-networking","--disable-component-update","--disable-sync",
    "--remote-debugging-address=127.0.0.1","--remote-debugging-port=0","--user-data-dir="+tmp,"about:blank"],
    {stdio:"ignore"});
  let socket;
  try {
    let port;
    for(let attempt=0; attempt<120; attempt++) {
      if(fs.existsSync(path.join(tmp,"DevToolsActivePort"))){
        port=fs.readFileSync(path.join(tmp,"DevToolsActivePort"),"utf8").split("\n")[0]; break;
      }
      await pause(100);
    }
    if(!port)throw Error("Chrome startup timed out");
    const tabs=await (await fetch("http://127.0.0.1:"+port+"/json/list")).json();
    const tab=tabs.find(t=>t.type==="page" && t.url==="about:blank") || tabs.find(t=>t.type==="page");
    socket=new WebSocket(tab.webSocketDebuggerUrl);
    await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject});
    const waiting=new Map();let index=0;
    socket.onmessage=e=>{const m=JSON.parse(e.data);if(waiting.has(m.id)){waiting.get(m.id)(m);waiting.delete(m.id)}};
    const send=(method,params={})=>new Promise(resolve=>{const id=++index;waiting.set(id,resolve);socket.send(JSON.stringify({id,method,params}))});
    const run=async expression=>{
      const m=await send("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true,userGesture:true});
      if(m.result?.exceptionDetails)throw Error(m.result.exceptionDetails.exception?.description || m.result.exceptionDetails.text);
      return m.result?.result?.value;
    };
    await send("Page.enable");
    const nav=await send("Page.navigate",{url:website});
    if(nav.result?.errorText)throw Error(nav.result.errorText);
    let ready=false;
    for(let i=0;i<160;i++){
      if(await run("Boolean(document.querySelector('#row')?.options.length && document.querySelector('#audio')?.src)")){ready=true;break}
      await pause(100);
    }
    if(!ready)throw Error(await run("JSON.stringify({url:location.href, title:document.title, body:document.body?.innerText.slice(0,240)})"));
    const result=await run("(async()=>{const row=document.getElementById('row'),sample=document.getElementById('sample'),a=document.getElementById('audio');row.value='27';row.onchange();sample.value='R27_006';sample.onchange();for(let i=0;i<160 && a.readyState<1;i++)await new Promise(r=>setTimeout(r,80));if(a.readyState<1)throw Error('WAV metadata failed: '+JSON.stringify(a.error?.message));const last=[...document.querySelectorAll('#points button')].at(-1);a.muted=true;last.click();await a.play();for(let i=0;i<100 && a.currentTime<510.12;i++)await new Promise(r=>setTimeout(r,70));a.pause();return {rows:row.options.length,variants:sample.options.length,sample:sample.value,seconds:a.duration,jump_label:last.textContent,observed_playhead_seconds:a.currentTime,audio_ready_state:a.readyState}})()");
    if(result.rows!==23 || result.variants!==6 || result.sample!=="R27_006" ||
       result.seconds!==548 || (result.observed_playhead_seconds<510.08 || result.observed_playhead_seconds>512 || result.audio_ready_state<2))throw Error(JSON.stringify(result));
    fs.writeFileSync(path.join(folder,"listening_page_check.json"),JSON.stringify(result,null,2)+"\n");
    console.log(result);
  } finally {
    if(socket)socket.close();
    proc.kill("SIGTERM");
    if(proc.exitCode===null)await Promise.race([new Promise(r=>proc.once("exit",r)),pause(2500)]);
    fs.rmSync(tmp,{recursive:true,force:true,maxRetries:3,retryDelay:150});
  }
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
