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
<html lang="en">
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
function hostileHtml(extraCss, overlay) {
  return pageHtml(extraCss, overlay).replace('<html lang="en">', '<html data-subx-shell data-theme="light" lang="en">');
}

HOSTILE.forEach((row, i) => {
  const overlay = row[0] === 'overlay';
  pages.set(String(i), hostileHtml(row[1], overlay));
});

const serverRoot = roomDir ? path.resolve(roomDir) : factoryDir;
const server = await serve(path.resolve(factoryDir));
const port = server.address().port;
const browser = await chromium.launch();
const viewports = [{ width: 390, height: 844 }, { width: 1440, height: 900 }];
const themes = ['light', 'dark'];

for (let i = 0; i < HOSTILE.length; i++) {
  const page = await browser.newPage({ viewport: { width: 390, height: 500 } });
  await page.goto(`http://127.0.0.1:${port}/hostile.html?i=${i}`, { waitUntil: 'load' });
  const ok = await barOk(page);
  assert.equal(ok, false, 'hostile rule must fail the render check: ' + HOSTILE[i][0]);
  await page.close();
}
console.log('ok   %d hostile rules fail the render check', HOSTILE.length);

const rules = fs.readFileSync(path.join(root, 'RULES.md'), 'utf8');
assert.ok(rules.includes('The legal bar stays 37px after the stamp.'), 'RULES.md states the bar stays 37px after the stamp');
assert.ok(
  rules.includes('Render tests load real stamped pages and never inject shell attributes.'),
  'RULES.md states render tests load real stamped pages and never inject shell attributes',
);

async function barSpec(page) {
  return page.evaluate(() => {
    const el = document.querySelector('footer.legal-footer, .legal-footer');
    if (!el) return { missing: true };
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    function probe(node) {
      if (!node) return false;
      const box = node.getBoundingClientRect();
      const ncs = getComputedStyle(node);
      const parent = getComputedStyle(node.parentElement);
      if (ncs.display === 'none' || ncs.visibility === 'hidden' || parseFloat(ncs.opacity) === 0) return false;
      if (parent.display === 'none' || parent.visibility === 'hidden' || parent.contentVisibility === 'hidden') return false;
      if (box.width < 8 || box.height < 8) return false;
      if (box.top < 0 || box.left < 0 || box.bottom > innerHeight + 1 || box.right > innerWidth + 1) return false;
      const hit = document.elementFromPoint(box.left + box.width / 2, box.top + Math.min(box.height / 2, 8));
      return hit === node || (hit && node.contains(hit));
    }
    const links = [...el.querySelectorAll('a')];
    const terms = links.find((a) => /terms/i.test(a.textContent || ''));
    const privacy = links.find((a) => /privacy/i.test(a.textContent || ''));
    return {
      shell: document.documentElement.hasAttribute('data-subx-shell'),
      position: cs.position,
      h: r.height,
      padTop: parseFloat(cs.paddingTop),
      padRight: parseFloat(cs.paddingRight),
      padBottom: parseFloat(cs.paddingBottom),
      padLeft: parseFloat(cs.paddingLeft),
      inView: r.width > 8 && r.height > 8 && r.top >= -1 && r.left >= -1 && r.bottom <= innerHeight + 1 && r.right <= innerWidth + 1,
      terms: probe(terms),
      privacy: probe(privacy),
    };
  });
}

async function checkUrl(url) {
  for (const viewport of viewports) {
    for (const theme of themes) {
      const context = await browser.newContext({ viewport, javaScriptEnabled: false });
      const page = await context.newPage();
      await page.goto(url, { waitUntil: 'load' });
      await page.evaluate((themeName) => {
        document.documentElement.setAttribute('data-theme', themeName);
      }, theme);
      const spec = await barSpec(page);
      const where = viewport.width + 'x' + viewport.height + ' ' + theme + ' ' + url + ' ' + JSON.stringify(spec);
      assert.equal(spec.shell, true, 'stamped page has data-subx-shell in the file ' + where);
      assert.equal(spec.position, 'fixed', 'legal bar is position:fixed ' + where);
      assert.ok(Math.abs(spec.h - 37) <= 1, 'legal bar height 37±1 ' + where);
      assert.ok(spec.padTop >= 6 && spec.padBottom >= 6 && spec.padLeft >= 6 && spec.padRight >= 6, 'legal bar padding >= 6 ' + where);
      assert.equal(spec.inView, true, 'legal bar is in the viewport ' + where);
      assert.equal(spec.terms, true, 'Terms is hit-testable ' + where);
      assert.equal(spec.privacy, true, 'Privacy is hit-testable ' + where);
      await context.close();
    }
  }
}

function pagesWithFooter(dir) {
  const out = [];
  function walk(current, rel) {
    for (const name of fs.readdirSync(current)) {
      if (name === '.git' || name === 'node_modules') continue;
      const full = path.join(current, name);
      const st = fs.statSync(full);
      if (st.isDirectory()) walk(full, rel + name + '/');
      else if (name.endsWith('.html') && fs.readFileSync(full, 'utf8').includes('legal-footer')) out.push(rel + name);
    }
  }
  walk(dir, '');
  return out;
}

if (roomDir) {
  const roomServer = await serve(path.resolve(roomDir));
  const roomPort = roomServer.address().port;
  const pagesWithBar = pagesWithFooter(path.resolve(roomDir));
  assert.ok(pagesWithBar.length > 0, 'room has at least one page with a legal footer');
  for (const rel of pagesWithBar) {
    await checkUrl(`http://127.0.0.1:${roomPort}/${rel}`);
  }
  roomServer.close();
  console.log('ok   room legal bar on %d pages %s', pagesWithBar.length, path.resolve(roomDir));
}

await browser.close();
server.close();
