// Render a page that streams its content after load (e.g. Blazor Server over a websocket):
// launch headless Chrome with the DevTools protocol, load the URL, wait until the DOM stops
// growing, print the final HTML. Usage: node render_live.mjs <url> <userAgent> [maxWaitMs]
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [url, ua, maxWait = '30000'] = process.argv.slice(2);
const chrome = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const profile = mkdtempSync(join(tmpdir(), 'render-live-'));
const proc = spawn(chrome, ['--headless=new', '--disable-gpu', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
  `--user-agent=${ua}`, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });

const wsUrl = await new Promise((resolve, reject) => {
  let buf = '';
  proc.stderr.on('data', (d) => { buf += d; const m = buf.match(/DevTools listening on (ws:\/\/\S+)/); if (m) resolve(m[1]); });
  setTimeout(() => reject(new Error('chrome did not start')), 15000);
});
const port = new URL(wsUrl).port;
const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
const page = targets.find((t) => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let id = 0; const pending = new Map();
ws.addEventListener('message', (e) => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); } });
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

await send('Page.enable');
await send('Page.navigate', { url });
const evalLen = async () => (await send('Runtime.evaluate', { expression: 'document.documentElement.outerHTML.length' })).result.value;
let last = -1; let stable = 0; const start = Date.now();
await sleep(3000);
while (Date.now() - start < Number(maxWait)) {
  const len = await evalLen();
  stable = len === last ? stable + 1 : 0; last = len;
  if (stable >= 3) break;
  await sleep(1500);
}
const html = (await send('Runtime.evaluate', { expression: 'document.documentElement.outerHTML' })).result.value;
process.stdout.write(html);
ws.close(); proc.kill(); await new Promise((r) => proc.on("exit", r)); try { rmSync(profile, { recursive: true, force: true }); } catch {}
process.exit(0);
