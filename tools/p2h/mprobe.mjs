// node mprobe.mjs WIDTHS URL [URL...]   WIDTHS like 320,390,430
// For each URL and width: mobile-emulated headless Chrome, waits for a paper/essay article to be open in #post and reports
// whether #post (the fixed scroller) can be panned sideways: {url,w,cw,sw,docSW,vv,bad[],tx[],inner}
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const [widthsS, ...urls] = process.argv.slice(2);
if (!widthsS || !urls.length) { console.error('usage: node mprobe.mjs 320,390 URL...'); process.exit(2); }
const widths = widthsS.split(',').map(Number);
const CH = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const PORT = 9300 + Math.floor(Math.random() * 600);
const SCRATCH = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const ud = fs.mkdtempSync(path.join(SCRATCH, 'chud.'));
const proc = spawn(CH, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--hide-scrollbars', '--mute-audio', '--remote-allow-origins=*', `--remote-debugging-port=${PORT}`, `--user-data-dir=${ud}`,
  '--window-size=800,900', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function getWs() {
  for (let i = 0; i < 300; i++) {
    try { const r = await fetch(`http://127.0.0.1:${PORT}/json/version`); return (await r.json()).webSocketDebuggerUrl; } catch { await sleep(200); }
  }
  throw new Error('chrome did not start');
}
function cleanup() { try { proc.kill('SIGKILL'); } catch {} try { fs.rmSync(ud, { recursive: true, force: true }); } catch {} }
process.on('exit', cleanup);

const MEASURE = `(async function(){
  var t0=Date.now();
  while(Date.now()-t0<25000){ var a=document.querySelector('#ptext article:not([hidden])'); if(a && a.querySelector('h2') && !document.getElementById('post').hidden) break; await new Promise(function(r){setTimeout(r,200)}); }
  await new Promise(function(r){setTimeout(r,1500)});
  document.querySelectorAll('img[loading=lazy]').forEach(function(i){i.loading='eager';});
  try{ await document.fonts.ready; }catch(e){}
  await Promise.all(Array.from(document.images).map(function(i){return i.complete?1:new Promise(function(r){i.onload=i.onerror=r;});}));
  await new Promise(function(r){setTimeout(r,800)});
  var post=document.getElementById('post'), art=document.querySelector('#ptext article:not([hidden])');
  if(!art) return JSON.stringify({err:'no open article', url:location.href});
  var cw=post.clientWidth, sw=post.scrollWidth, bad=[], inner=0, tx=[];
  art.querySelectorAll('*').forEach(function(e){
    var r=e.getBoundingClientRect();
    if(e.scrollWidth>e.clientWidth+1 && e.clientWidth>0){ var o=getComputedStyle(e).overflowX; if(o==='auto'||o==='scroll') inner++; }
    if(r.width>0 && r.right>cw+1){
      var p=e.parentElement, inside=false;
      while(p && p!==post){var o2=getComputedStyle(p).overflowX; if(o2==='auto'||o2==='scroll'||o2==='hidden'){inside=true;break;} p=p.parentElement;}
      if(!inside && bad.length<10) bad.push(e.tagName.toLowerCase()+(typeof e.className==='string'&&e.className?'.'+e.className.split(' ')[0]:'')+' R='+Math.round(r.right)+' w='+Math.round(r.width)+' '+(e.textContent||'').trim().slice(0,36).replace(/\\s+/g,' '));
    }
  });
  var tw=document.createTreeWalker(art,NodeFilter.SHOW_TEXT),tn,rg=document.createRange();
  while((tn=tw.nextNode())&&tx.length<8){ if(!tn.nodeValue.trim())continue; var p2=tn.parentElement,ins=false; while(p2&&p2!==post){var o3=getComputedStyle(p2).overflowX; if(o3==='auto'||o3==='scroll'||o3==='hidden'){ins=true;break;} p2=p2.parentElement;} if(ins)continue; rg.selectNodeContents(tn); var rs=rg.getClientRects(); for(var q=0;q<rs.length;q++){ if(rs[q].width>0&&rs[q].right>cw+1){ tx.push(tn.parentElement.tagName.toLowerCase()+' R='+Math.round(rs[q].right)+' '+tn.nodeValue.trim().slice(0,40)); break; } } }
  var vv=window.visualViewport;
  return JSON.stringify({url:location.pathname+location.hash, cw:cw, sw:sw, over:sw-cw, docSW:document.documentElement.scrollWidth, iw:innerWidth, vv:vv?Math.round(vv.width):null, scale:vv?vv.scale:null, inner:inner, bad:bad, tx:tx, h:post.scrollHeight});
})()`;

try {
  const ws = new WebSocket(await getWs());
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let nextId = 1; const pending = new Map(); const listeners = [];
  ws.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.rej(new Error(JSON.stringify(m.error))) : p.res(m.result); }
    else for (const l of listeners) l(m);
  };
  const send = (method, params = {}, sessionId) => new Promise((res, rej) => {
    const id = nextId++; pending.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params, sessionId }));
  });
  const waitEvent = (name, sessionId, ms) => new Promise((res, rej) => {
    const t = setTimeout(() => { rm(); rej(new Error('timeout waiting ' + name)); }, ms);
    const l = m => { if (m.method === name && m.sessionId === sessionId) { rm(); res(m.params); } };
    const rm = () => { clearTimeout(t); const i = listeners.indexOf(l); if (i >= 0) listeners.splice(i, 1); };
    listeners.push(l);
  });
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  const { sessionId: sid } = await send('Target.attachToTarget', { targetId, flatten: true });
  await send('Page.enable', {}, sid);
  await send('Emulation.setUserAgentOverride', { userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1' }, sid);
  await send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 }, sid);
  for (const W of widths) {
    for (const url of urls) {
      await send('Emulation.setDeviceMetricsOverride', { width: W, height: 800, deviceScaleFactor: 2, mobile: true }, sid);
      try {
        const loaded = waitEvent('Page.loadEventFired', sid, 120000);
        await send('Page.navigate', { url: 'about:blank' }, sid);
        await sleep(100);
        await send('Page.navigate', { url }, sid);
        await loaded;
        const r = await send('Runtime.evaluate', { expression: MEASURE, awaitPromise: true, returnByValue: true }, sid);
        const o = JSON.parse(r.result.value); o.w = W; o.src = url;
        console.log(JSON.stringify(o));
      } catch (e) { console.log(JSON.stringify({ src: url, w: W, error: String(e && e.message || e) })); }
    }
  }
  ws.close();
} catch (e) {
  console.log(JSON.stringify({ error: String(e && e.message || e) })); process.exitCode = 1;
} finally { cleanup(); }
process.exit(process.exitCode || 0);
