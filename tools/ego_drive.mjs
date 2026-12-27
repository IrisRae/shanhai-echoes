// Drive the running ego/Chromium instance over CDP.
// usage: node ego_drive.mjs <url> [shotPath] [--text=...]
import { writeFileSync } from 'node:fs';

const [url, shot, ...rest] = process.argv.slice(2);
const textArg = rest.find(a => a.startsWith('--text='));
const ENDPOINT = 'http://127.0.0.1:9222';
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function list() { return (await (await fetch(`${ENDPOINT}/json/list`)).json()); }
async function newTab(u) { return (await (await fetch(`${ENDPOINT}/json/new?${encodeURIComponent(u)}`, { method: 'PUT' })).json()); }

const tabs = await list();
const page = tabs.find(t => t.type === 'page' && !t.url.startsWith('chrome://'));
const target = page ?? await newTab('about:blank');
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
let id = 0; const pending = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });

await send('Page.enable');
await send('Runtime.enable');
await send('Page.navigate', { url });
await sleep(6500);

const probe = `JSON.stringify((()=>{
  const q = s => document.querySelector(s);
  const vis = el => !!(el && el.offsetParent !== null);
  const txt = (document.body.innerText || '').slice(0, 400);
  const editables = [...document.querySelectorAll('textarea,[contenteditable="true"]')].filter(vis).length;
  return {
    title: document.title, href: location.href,
    hasLoginWord: /log in|sign in|登录|登入/i.test(txt),
    editables, buttons: [...document.querySelectorAll('button')].slice(0,8).map(b => (b.innerText||'').trim().slice(0,20)).filter(Boolean)
  };
})())`;
const r = await send('Runtime.evaluate', { expression: probe, returnByValue: true });
console.log(r.result?.result?.value ?? JSON.stringify(r.result));

if (shot) {
  const s = await send('Page.captureScreenshot', { format: 'png' });
  writeFileSync(shot, Buffer.from(s.result.data, 'base64'));
  console.log('shot -> ' + shot);
}

if (textArg) {
  const text = textArg.slice('--text='.length);
  const fill = `JSON.stringify((()=>{
    const el = [...document.querySelectorAll('textarea,[contenteditable="true"]')].find(e => e.offsetParent !== null);
    if (!el) return {ok:false, why:'no composer'};
    el.focus();
    if (el.tagName === 'TEXTAREA') {
      const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set;
      setter.call(el, ${JSON.stringify(text)});
      el.dispatchEvent(new Event('input', {bubbles:true}));
    } else {
      el.textContent = ${JSON.stringify(text)};
      el.dispatchEvent(new InputEvent('input', {bubbles:true, data: ${JSON.stringify(text)}}));
    }
    return {ok:true, tag: el.tagName};
  })())`;
  const f = await send('Runtime.evaluate', { expression: fill, returnByValue: true });
  console.log('fill -> ' + (f.result?.result?.value ?? 'n/a'));
}
ws.close();
process.exit(0);
