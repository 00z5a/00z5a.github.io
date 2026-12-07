// node shoot.mjs URL OUTPREFIX WIDTH [SLICE_H=1600] [DSF=1] [SETTLE_MS=2500] [MOBILE=0]
// Full-page screenshot of URL in headless Chrome, cut into OUTPREFIX-01.png, -02.png ... (SLICE_H css px each).
// Prints one JSON line: {h, w, scrollW, clientW, slices, overflow:[...elements wider than the viewport]}
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const [url, outPrefix, widthS, sliceS, dsfS, settleS, mobileS] = process.argv.slice(2);
if (!url || !outPrefix) { console.error('usage: node shoot.mjs URL OUTPREFIX WIDTH [SLICE_H] [DSF] [SETTLE_MS] [MOBILE]'); process.exit(2); }
const W = parseInt(widthS || '1000'), SL = parseInt(sliceS === undefined ? '1600' : sliceS), DSF = parseFloat(dsfS || '1'), SETTLE = parseInt(settleS || '2500'), MOBILE = mobileS === '1';
const CH = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const PORT = 9300 + Math.floor(Math.random() * 600);
const SCRATCH = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const ud = fs.mkdtempSync(path.join(SCRATCH, 'chud.'));
const proc = spawn(CH, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--hide-scrollbars', '--mute-audio', '--remote-allow-origins=*', `--remote-debugging-port=${PORT}`, `--user-data-dir=${ud}`,
  `--window-size=${W},900`, 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function getWs() {
  for (let i = 0; i < 300; i++) {
    try { const r = await fetch(`http://127.0.0.1:${PORT}/json/version`); return (await r.json()).webSocketDebuggerUrl; } catch { await sleep(200); }
  }
  throw new Error('chrome did not start');
}
function cleanup() { try { proc.kill('SIGKILL'); } catch {} try { fs.rmSync(ud, { recursive: true, force: true }); } catch {} }
process.on('exit', cleanup);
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
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: 900, deviceScaleFactor: DSF, mobile: MOBILE }, sid);
  const loaded = waitEvent('Page.loadEventFired', sid, 180000);
  await send('Page.navigate', { url }, sid);
  await loaded;
  const PREP = `(async function(){
    document.querySelectorAll('img[loading=lazy]').forEach(function(i){i.loading='eager';});
    try{ await document.fonts.ready; }catch(e){}
    await Promise.all(Array.from(document.images).map(function(i){return i.complete?1:new Promise(function(r){i.onload=i.onerror=r;});}));
    await new Promise(function(r){setTimeout(r,${SETTLE})});
    var de=document.documentElement, cw=de.clientWidth, bad=[];
    document.querySelectorAll('body *').forEach(function(e){
      var r=e.getBoundingClientRect();
      if(r.width>0 && r.right>cw+1){
        var p=e.parentElement, inside=false;
        while(p && p!==document.body){var o=getComputedStyle(p).overflowX; if(o==='auto'||o==='scroll'||o==='hidden'){inside=true;break;} p=p.parentElement;}
        if(!inside) bad.push((e.tagName.toLowerCase()+(e.className&&typeof e.className==='string'?'.'+e.className.split(' ')[0]:''))+' right='+Math.round(r.right)+' w='+Math.round(r.width)+' '+(e.textContent||'').trim().slice(0,40).replace(/\\s+/g,' '));
      }
    });
    var tw=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT),tn,rg=document.createRange(),tx=[];
    while((tn=tw.nextNode())&&tx.length<12){ if(!tn.nodeValue.trim())continue; rg.selectNodeContents(tn); var rs=rg.getClientRects(); for(var q=0;q<rs.length;q++){ if(rs[q].width>0&&rs[q].right>cw+1){ tx.push(tn.parentElement.tagName.toLowerCase()+' R='+Math.round(rs[q].right)+' '+tn.nodeValue.trim().slice(0,50)); break; } } }
    var big=[];document.querySelectorAll('body *').forEach(function(e){ if(e.scrollWidth>e.clientWidth+1 && e.clientWidth>0 && big.length<10){ var o=getComputedStyle(e).overflowX; big.push(e.tagName.toLowerCase()+(typeof e.className==='string'&&e.className?'.'+e.className.split(' ')[0]:'')+' sw='+e.scrollWidth+' cw='+e.clientWidth+' ov='+o); } });
    var wide=[];document.querySelectorAll('body *').forEach(function(e){var r=e.getBoundingClientRect();if(r.width>0&&r.right>cw+1&&wide.length<14){wide.push(e.tagName.toLowerCase()+(typeof e.className==='string'&&e.className?'.'+e.className.split(' ')[0]:'')+(e.id?'#'+e.id:'')+' L='+Math.round(r.left)+' R='+Math.round(r.right)+' ov='+getComputedStyle(e).overflowX);}});
    return JSON.stringify({tx:tx,big:big,wide:wide,h:Math.max(de.scrollHeight,document.body.scrollHeight), scrollW:de.scrollWidth, clientW:cw, overflow:bad.slice(0,12), nOverflow:bad.length});
  })()`;
  const r = await send('Runtime.evaluate', { expression: PREP, awaitPromise: true, returnByValue: true }, sid);
  const o = JSON.parse(r.result.value);
  const n = SL > 0 ? Math.min(60, Math.ceil(o.h / SL)) : 0;
  for (let i = 0; i < n; i++) {
    const y = i * SL, h = Math.min(SL, o.h - y);
    const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y, width: W, height: h, scale: 1 } }, sid);
    fs.writeFileSync(`${outPrefix}-${String(i + 1).padStart(2, '0')}.png`, Buffer.from(shot.data, 'base64'));
  }
  console.log(JSON.stringify({ ...o, w: W, slices: n }));
  ws.close();
} catch (e) {
  console.log(JSON.stringify({ error: String(e && e.message || e) })); process.exitCode = 1;
} finally { cleanup(); }
process.exit(process.exitCode || 0);
