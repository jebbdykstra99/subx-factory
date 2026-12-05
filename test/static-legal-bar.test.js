// Static legal pages, as stamped. No shell attribute is injected.
// node test/static-legal-bar.test.js [--room DIR --factory DIR]
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
function arg(name) {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : '';
}
const roomDir = arg('--room');

const rules = fs.readFileSync(path.join(root, 'RULES.md'), 'utf8');
assert.ok(
  rules.includes('Render tests load real stamped pages and never inject shell attributes.'),
  'RULES.md forbids injecting shell attributes',
);
assert.ok(
  rules.includes('defaults to light'),
  'RULES.md states static legal pages default to light',
);
if (!roomDir) {
  console.log('ok   static legal bar rules (no room)');
  process.exit(0);
}

function serve(rootDir) {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    const rel = decodeURIComponent(url.pathname).replace(/^\/+/, '');
    const file = path.normalize(path.join(rootDir, rel || 'index.html'));
    if (!file.startsWith(rootDir) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
      res.statusCode = 404;
      res.end('missing');
      return;
    }
    res.end(fs.readFileSync(file));
  });
  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server)));
}

function pages(dir) {
  const out = [];
  function walk(current, rel) {
    for (const name of fs.readdirSync(current)) {
      if (name === '.git' || name === 'node_modules') continue;
      const full = path.join(current, name);
      if (fs.statSync(full).isDirectory()) walk(full, rel + name + '/');
      else if (name.endsWith('.html')) {
        const text = fs.readFileSync(full, 'utf8');
        if (!text.includes('legal-doc') && !text.includes('legal-footer')) continue;
        if (rel + name === 'index.html') continue;
        out.push({ rel: rel + name, text });
      }
    }
  }
  walk(dir, '');
  return out;
}

const room = path.resolve(roomDir);
const targets = pages(room);
assert.ok(targets.length > 0, 'room has a non-index legal page');
for (const item of targets) {
  const styles = [...item.text.matchAll(/<style\b[^>]*>([\s\S]*?)<\/style>/gi)].map((m) => m[1].replace(/\s+/g, ''));
  assert.ok(!styles.some((s) => s.includes('legal-footer{') || s.includes('bottom:34px')), item.rel + ' keeps a dead bar style');
  assert.ok(/<html\b[^>]*\bdata-subx-shell\s*=\s*["']1["']/i.test(item.text), item.rel + ' html lacks data-subx-shell="1"');
  assert.ok(!/<html\b[^>]*\bdata-theme\s*=\s*["']dark["']/i.test(item.text), item.rel + ' defaults to dark');
  const href = (item.text.match(/href="([^"]*factory-shell\.css[^"]*)"/) || [])[1];
  assert.ok(href, item.rel + ' missing factory-shell.css');
  const file = path.resolve(path.dirname(path.join(room, item.rel)), href.split('?')[0]);
  assert.ok(file.startsWith(room) && fs.existsSync(file), item.rel + ' factory-shell.css does not resolve');
}

const server = await serve(room);
const port = server.address().port;
const browser = await chromium.launch();
const viewports = [{ width: 390, height: 844 }, { width: 1440, height: 900 }];

async function measure(page) {
  return page.evaluate(() => {
    function lum(rgb) {
      const nums = (rgb || '').match(/[\d.]+/g);
      if (!nums || nums.length < 3) return 1;
      const lin = nums.slice(0, 3).map((n) => {
        const c = Number(n) / 255;
        return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
    }
    const bar = document.querySelector('footer.legal-footer, .legal-footer');
    const cs = bar ? getComputedStyle(bar) : null;
    const r = bar ? bar.getBoundingClientRect() : null;
    const scroller = document.scrollingElement || document.documentElement;
    scroller.style.scrollBehavior = 'auto';
    scroller.scrollTop = scroller.scrollHeight;
    const barAfter = bar ? bar.getBoundingClientRect() : null;
    const texts = [...document.querySelectorAll('p, li, h1, h2, h3')].filter((n) => {
      return bar && !bar.contains(n) && (n.innerText || '').trim();
    });
    const last = texts[texts.length - 1];
    const lastBox = last ? last.getBoundingClientRect() : null;
    const bg = getComputedStyle(document.body).backgroundColor;
    return {
      shell: document.documentElement.getAttribute('data-subx-shell'),
      position: cs && cs.position,
      h: r && r.height,
      pad: cs && parseFloat(cs.paddingTop),
      light: lum(bg),
      bg,
      gap: lastBox && barAfter ? barAfter.top - lastBox.bottom : null,
    };
  });
}

for (const item of targets) {
  for (const viewport of viewports) {
    const context = await browser.newContext({ viewport, javaScriptEnabled: false });
    const page = await context.newPage();
    await page.goto('http://127.0.0.1:' + port + '/' + item.rel, { waitUntil: 'load' });
    const spec = await measure(page);
    const where = viewport.width + ' ' + item.rel + ' ' + JSON.stringify(spec);
    assert.equal(spec.shell, '1', 'data-subx-shell comes from the file ' + where);
    assert.equal(spec.position, 'fixed', 'legal bar is position:fixed ' + where);
    assert.ok(Math.abs(spec.h - 37) <= 1, 'legal bar height 37±1 ' + where);
    assert.ok(spec.pad >= 6, 'legal bar padding >= 6 ' + where);
    assert.ok(spec.light > 0.5, 'light is the default ' + where);
    if (spec.gap !== null) assert.ok(spec.gap >= 8, 'last text clears the bar by 8px ' + where);
    await context.close();
  }
}
console.log('ok   static legal bar on %d pages %s', targets.length, room);

const roomName = path.basename(room);
if (roomName === 'gpchat' || roomName === 'airlineschat') {
  const context = await browser.newContext({ viewport: { width: 720, height: 450 } });
  const page = await context.newPage();
  await page.goto('http://127.0.0.1:' + port + '/index.html', { waitUntil: 'load' });
  await page.waitForFunction(() => {
    const v = getComputedStyle(document.documentElement).getPropertyValue('--subx-legal-footer-h').trim();
    return v && v !== '0px';
  });
  const box = await page.evaluate(() => {
    const ov = document.getElementById('cv-auth-overlay');
    ov.classList.add('open');
    ov.scrollTop = ov.scrollHeight;
    const guest = document.getElementById('cv-guest-login');
    const bar = document.querySelector('.legal-footer');
    const gr = guest.getBoundingClientRect();
    const br = bar.getBoundingClientRect();
    const hit = document.elementFromPoint(gr.left + gr.width / 2, Math.min(gr.bottom - 2, gr.top + 8));
    return { gap: br.top - gr.bottom, hit: !!(hit && (hit === guest || guest.contains(hit))), barH: br.height };
  });
  assert.ok(Math.abs(box.barH - 37) <= 1, roomName + ' bar is 37px at 720x450 ' + JSON.stringify(box));
  assert.ok(box.gap >= 0, roomName + ' guest button clears the bar after scrolling the overlay ' + JSON.stringify(box));
  assert.equal(box.hit, true, roomName + ' guest button is hit-testable ' + JSON.stringify(box));
  await context.close();
  console.log('ok   %s guest button clears the 37px bar at 720x450', roomName);
}

await browser.close();
server.close();
