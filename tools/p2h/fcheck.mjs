// node fcheck.mjs WIDTH URL [URL...]   desktop-ish load of each page; reports article state, broken images, links, failed requests, console errors
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const [widthS, ...urls] = process.argv.slice(2);
if (!widthS || !urls.length) { console.error('usage: node fcheck.mjs 1100 URL...'); process.exit(2); }
const W = Number(widthS);
const CH = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const PORT = 9300 + Math.floor(Math.random() * 600);
const SCRATCH = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const ud = fs.mkdtempSync(path.join(SCRATCH, 'chud.'));
const proc = spawn(CH, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--hide-scrollbars', '--mute-audio', '--remote-allow-origins=*', `--remote-debugging-port=${PORT}`, `--user-data-dir=${ud}`,
  '--window-size=1100,900', 'about:blank'], { stdio: 'ignore' });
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
  // wait until a data-full article has its text (fragment) or give up
  var art=document.querySelector('#ptext article:not([hidden])');
  if(!art) return JSON.stringify({err:'no open article', url:location.href});
  var full=art.getAttribute('data-full');
  var t1=Date.now();
  while(full!==null && full!=='' && Date.now()-t1<30000 && art.querySelectorAll('p').length<8){ await new Promise(function(r){setTimeout(r,200)}); }
  await new Promise(function(r){setTimeout(r,800)});
  document.querySelectorAll('img[loading=lazy]').forEach(function(i){i.loading='eager';});
  try{ await document.fonts.ready; }catch(e){}
  await Promise.all(Array.from(document.images).map(function(i){return i.complete?1:new Promise(function(r){i.onload=i.onerror=r;});}));
  await new Promise(function(r){setTimeout(r,600)});
  var imgs=Array.from(art.querySelectorAll('img')), broken=imgs.filter(function(i){return !(i.naturalWidth>0);}).map(function(i){return i.getAttribute('src');});
  var links={}; art.querySelectorAll('a[href]').forEach(function(a){ var h=a.getAttribute('href'); links[h]=(a.textContent||'').trim().slice(0,30); });
  var heads=Array.from(art.querySelectorAll('h2,h3')).map(function(h){return h.textContent.trim().slice(0,50);});
  var meta=art.querySelector('.meta,.pm,.by');
  return JSON.stringify({url:location.pathname+location.hash, id:art.id, full:full, title:document.title, h2:(art.querySelector('h2')||{}).textContent, nP:art.querySelectorAll('p').length, nFig:art.querySelectorAll('figure').length, nTbl:art.querySelectorAll('figure.tbl').length, nImg:imgs.length, broken:broken, nMath:art.querySelectorAll('math').length, links:links, nHeads:heads.length, heads:heads.slice(0,4), words:(art.textContent||'').split(/\\s+/).length, readTime:(art.querySelector('.rt,.read')||{}).textContent||null});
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
  await send('Network.enable', {}, sid);
  await send('Runtime.enable', {}, sid);
  await send('Log.enable', {}, sid);
  const net = []; const cons = []; const reqUrl = new Map();
  listeners.push(m => {
    if (m.sessionId !== sid) return;
    if (m.method === 'Network.requestWillBeSent') reqUrl.set(m.params.requestId, m.params.request.url);
    if (m.method === 'Network.responseReceived' && m.params.response.status >= 400) net.push(m.params.response.status + ' ' + m.params.response.url);
    if (m.method === 'Network.loadingFailed' && !m.params.canceled) net.push('FAILED ' + (reqUrl.get(m.params.requestId) || m.params.requestId) + ' ' + m.params.errorText);
    if (m.method === 'Runtime.exceptionThrown') cons.push('EXC ' + JSON.stringify(m.params.exceptionDetails.text + ' ' + (m.params.exceptionDetails.exception && m.params.exceptionDetails.exception.description || '')).slice(0, 200));
    if (m.method === 'Runtime.consoleAPICalled' && (m.params.type === 'error' || m.params.type === 'warning')) cons.push(m.params.type + ' ' + m.params.args.map(a => a.value || a.description || '').join(' ').slice(0, 200));
    if (m.method === 'Log.entryAdded' && (m.params.entry.level === 'error')) cons.push('log ' + m.params.entry.text.slice(0, 160) + ' ' + (m.params.entry.url || ''));
  });
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: 900, deviceScaleFactor: 1, mobile: false }, sid);
  for (const url of urls) {
    net.length = 0; cons.length = 0;
    try {
      const loaded = waitEvent('Page.loadEventFired', sid, 120000);
      await send('Page.navigate', { url: 'about:blank' }, sid);
      await sleep(100);
      await send('Page.navigate', { url }, sid);
      await loaded;
      const r = await send('Runtime.evaluate', { expression: MEASURE, awaitPromise: true, returnByValue: true }, sid);
      const o = JSON.parse(r.result.value); o.src = url; o.net = net.slice(0, 12); o.cons = cons.slice(0, 8);
      console.log(JSON.stringify(o));
    } catch (e) { console.log(JSON.stringify({ src: url, error: String(e && e.message || e) })); }
  }
  ws.close();
} catch (e) {
  console.log(JSON.stringify({ error: String(e && e.message || e) })); process.exitCode = 1;
} finally { cleanup(); }
process.exit(process.exitCode || 0);
