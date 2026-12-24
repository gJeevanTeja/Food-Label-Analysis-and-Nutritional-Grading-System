// CDP-based screenshot + layout diagnostics (true device emulation).
// Usage: node reports/_cdp_shot.js <url> <outPng> [width] [height] [full]
// Requires Chrome started with: --remote-debugging-port=9229 --headless=new
// Prints JSON diagnostics (scrollWidth, overflowing elements) to stdout.
'use strict';

const width = parseInt(process.argv[4] || '390', 10);
const height = parseInt(process.argv[5] || '844', 10);
const full = (process.argv[6] || 'full') === 'full';
const url = process.argv[2];
const out = process.argv[3];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  const res = await fetch('http://127.0.0.1:9229/json/new?about:blank', { method: 'PUT' });
  const target = await res.json();
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  let id = 0;
  const pending = new Map();
  const events = [];
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const msgId = ++id;
      pending.set(msgId, { resolve, reject });
      ws.send(JSON.stringify({ id: msgId, method, params }));
    });
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
    } else if (msg.method) {
      events.push(msg.method);
    }
  };
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = reject;
  });

  await send('Page.enable');
  await send('Runtime.enable');
  await send('Network.enable');
  await send('Network.setCacheDisabled', { cacheDisabled: true });
  await send('Emulation.setDeviceMetricsOverride', {
    width,
    height,
    deviceScaleFactor: 2,
    mobile: true,
  });
  await send('Page.navigate', { url });
  // Wait for load event.
  const loadPromise = new Promise((resolve) => {
    const t = setInterval(() => {
      if (events.includes('Page.loadEventFired')) {
        clearInterval(t);
        resolve();
      }
    }, 100);
    setTimeout(() => {
      clearInterval(t);
      resolve();
    }, 15000);
  });
  await loadPromise;
  await sleep(1500); // let fonts/scripts/demo render

  const diagExpr = `(() => {
    const de = document.documentElement;
    const over = [];
    for (const el of document.querySelectorAll('*')) {
      const r = el.getBoundingClientRect();
      if (r.right > de.clientWidth + 1 && r.width > 0) {
        over.push((el.tagName + (el.id ? '#' + el.id : '') + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\\s+/).join('.') : '')).slice(0, 80) + ' right=' + Math.round(r.right) + ' w=' + Math.round(r.width));
      }
    }
    return JSON.stringify({
      innerW: window.innerWidth,
      clientW: de.clientWidth,
      scrollW: de.scrollWidth,
      bodyScrollW: document.body ? document.body.scrollWidth : -1,
      docHeight: de.scrollHeight,
      overflowingCount: over.length,
      overflowing: over.slice(0, 20),
      title: document.title,
      text: (document.body ? document.body.innerText : '').slice(0, 400),
    });
  })()`;
  const diagRaw = await send('Runtime.evaluate', { expression: diagExpr, returnByValue: true });
  const diag = JSON.parse(diagRaw.result.value);

  const shotParams = { format: 'png', captureBeyondViewport: full };
  if (full) {
    const metrics = await send('Page.getLayoutMetrics');
    const { width: cw, height: ch } = metrics.cssContentSize || metrics.contentSize;
    shotParams.clip = { x: 0, y: 0, width: cw, height: Math.min(ch, 20000), scale: 1 };
    shotParams.captureBeyondViewport = true;
  }
  const shot = await send('Page.captureScreenshot', shotParams);
  require('fs').writeFileSync(out, Buffer.from(shot.data, 'base64'));

  diag.screenshot = out;
  console.log(JSON.stringify(diag, null, 2));

  try {
    await fetch('http://127.0.0.1:9229/json/close/' + target.id);
  } catch (_) {}
  ws.close();
  process.exit(0);
}

main().catch((e) => {
  console.error('ERROR: ' + e.message);
  process.exit(1);
});
