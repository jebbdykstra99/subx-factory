// Real render of the legal bar. Hostile rules at higher specificity must fail.
// node test/legal-bar-render.test.js [--room DIR --factory DIR]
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
const factoryDir = arg('--factory') || root;

const HOSTILE = [
  ['margin-bottom', 'html[data-subx-shell] body footer.legal-footer{margin-bottom:100vh!important}'],
  ['translate', 'html[data-subx-shell] body footer.legal-footer{translate:0 100vh!important}'],
  ['content-visibility', 'html[data-subx-shell] body footer.legal-footer{content-visibility:hidden!important}'],
  ['link opacity', 'html[data-subx-shell] body footer.legal-footer a{opacity:0!important}'],
  ['link visibility', 'html[data-subx-shell] body footer.legal-footer a{visibility:hidden!important}'],
  ['link display', 'html[data-subx-shell] body footer.legal-footer a{display:none!important}'],
  ['link pointer-events', 'html[data-subx-shell] body footer.legal-footer a{pointer-events:none!important}'],
  ['link transform', 'html[data-subx-shell] body footer.legal-footer a{transform:translateY(100vh)!important}'],
  ['link clip-path', 'html[data-subx-shell] body footer.legal-footer a{clip-path:inset(50%)!important}'],
  ['overlay', ''],
];

function pageHtml(extraCss, overlay) {
  return `<!DOCTYPE html>
<html data-subx-shell data-theme="light" lang="en">
<head>
<meta charset="utf-8">
<link rel="stylesheet" href="/factory/styles.css">
<style>${extraCss}</style>
</head>
<body>
${overlay ? '<div id="hostile-overlay" style="position:fixed;left:0;right:0;bottom:0;height:80px;z-index:2147483002;background:red"></div>' : ''}
<footer class="legal-footer" role="contentinfo" aria-label="Legal">
  <a href="/terms.html">Terms</a>
  <a href="/privacy.html">Privacy</a>
</footer>
</body>
</html>`;
}

function serve(rootDir) {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    if (url.pathname === '/hostile.html') {
      res.setHeader('content-type', 'text/html; charset=utf-8');
      res.end(pages.get(url.searchParams.get('i') || '0') || 'missing');
      return;
    }
    const rel = decodeURIComponent(url.pathname).replace(/^\/+/, '');
    const file = path.normalize(path.join(rootDir, rel));
    if (!file.startsWith(rootDir) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
      res.statusCode = 404;
      res.end('missing');
      return;
    }
    res.end(fs.readFileSync(file));
  });
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

async function barOk(page) {
  return page.evaluate(() => {
    function probe(el) {
      if (!el) return false;
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      const parent = getComputedStyle(el.parentElement);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) return false;
      if (parent.display === 'none' || parent.visibility === 'hidden' || parent.contentVisibility === 'hidden') return false;
      if (r.width < 8 || r.height < 8) return false;
      if (r.top < 0 || r.left < 0 || r.bottom > innerHeight + 1 || r.right > innerWidth + 1) return false;
      const hit = document.elementFromPoint(r.left + r.width / 2, r.top + Math.min(r.height / 2, 8));
      return hit === el || (hit && el.contains(hit));
    }
    const links = [...document.querySelectorAll('footer.legal-footer a, .legal-footer a')];
    const terms = links.find((a) => /terms/i.test(a.textContent || ''));
    const privacy = links.find((a) => /privacy/i.test(a.textContent || ''));
    return probe(terms) && probe(privacy);
  });
}

const pages = new Map();
HOSTILE.forEach((row, i) => {
  const overlay = row[0] === 'overlay';
  pages.set(String(i), pageHtml(row[1], overlay));
});

const serverRoot = roomDir ? path.resolve(roomDir) : factoryDir;
const server = await serve(path.resolve(factoryDir));
const port = server.address().port;
const browser = await chromium.launch();
const viewports = [{ width: 390, height: 500 }, { width: 1440, height: 900 }];
const themes = ['light', 'dark'];

for (let i = 0; i < HOSTILE.length; i++) {
  const page = await browser.newPage({ viewport: { width: 390, height: 500 } });
  await page.goto(`http://127.0.0.1:${port}/hostile.html?i=${i}`, { waitUntil: 'load' });
  const ok = await barOk(page);
  assert.equal(ok, false, 'hostile rule must fail the render check: ' + HOSTILE[i][0]);
  await page.close();
}
console.log('ok   %d hostile rules fail the render check', HOSTILE.length);

async function checkUrl(url) {
  for (const viewport of viewports) {
    for (const theme of themes) {
      const page = await browser.newPage({ viewport });
      await page.goto(url, { waitUntil: 'load' });
      await page.evaluate((themeName) => {
        document.documentElement.setAttribute('data-subx-shell', '1');
        document.documentElement.setAttribute('data-theme', themeName);
      }, theme);
      const ok = await barOk(page);
      assert.equal(ok, true, 'Terms and Privacy visible at ' + viewport.width + 'x' + viewport.height + ' ' + theme + ' ' + url);
      await page.close();
    }
  }
}

if (roomDir) {
  const roomServer = await serve(path.resolve(roomDir));
  const roomPort = roomServer.address().port;
  await checkUrl(`http://127.0.0.1:${roomPort}/index.html`);
  roomServer.close();
  console.log('ok   room legal bar ' + path.resolve(roomDir));
}

await browser.close();
server.close();
