// Terms and Privacy must be inside the first viewport.
//   node tools/legal_footer_viewport.mjs
// Static CSS check always runs. The viewport pass needs Chrome
// (CHROME= or /usr/bin/google-chrome) and puppeteer-core.
// The page is the scaffold shell contract: factory/styles.css
// (stamped as factory-shell.css) and a footer.legal-footer.
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const cssPath = path.join(root, 'factory', 'styles.css');

export function chromePath() {
  const candidates = [process.env.CHROME, '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser'];
  return candidates.find((p) => p && fs.existsSync(p)) || '';
}

function stripComments(css) {
  return css.replace(/\/\*[\s\S]*?\*\//g, '');
}

function rulesOf(css) {
  const out = [];
  const s = stripComments(css);
  let i = 0;
  while (i < s.length) {
    const open = s.indexOf('{', i);
    if (open < 0) break;
    const sel = s.slice(i, open).trim();
    let depth = 1;
    let j = open + 1;
    while (j < s.length && depth) {
      if (s[j] === '{') depth += 1;
      else if (s[j] === '}') depth -= 1;
      j += 1;
    }
    const body = s.slice(open + 1, j - 1);
    if (/^@media\b/.test(sel) || /^@supports\b/.test(sel)) rulesOf(body).forEach((r) => out.push(r));
    else if (sel && sel[0] !== '@') out.push({ sel, body });
    i = j;
  }
  return out;
}

function isFooterBox(selector) {
  return selector.split(',').some((part) => {
    const s = part.trim();
    if (!s.includes('legal-footer')) return false;
    return /(?:^|[\s>+~])\.legal-footer$/.test(s) || /footer\.legal-footer$/.test(s);
  });
}

export function staticProblems(css) {
  const problems = [];
  const banned = [
    [/display\s*:\s*none\b/i, 'display:none'],
    [/visibility\s*:\s*hidden\b/i, 'visibility:hidden'],
    [/position\s*:\s*static\b/i, 'position:static']
  ];
  rulesOf(css).forEach((rule) => {
    if (!isFooterBox(rule.sel)) return;
    banned.forEach(([re, label]) => {
      if (re.test(rule.body)) problems.push(label + ' on ' + rule.sel.replace(/\s+/g, ' ').slice(0, 120));
    });
  });
  return problems;
}

function pageHtml() {
  return `<!DOCTYPE html>
<html data-subx-shell data-theme="light" lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>scaffold legal footer</title>
<link rel="stylesheet" href="/factory/styles.css">
<style>
  body { margin: 0; }
  .feed { height: 2400px; }
</style>
</head>
<body>
<main class="main" id="main"><div class="feed">Scaffold room feed.</div></main>
<footer class="legal-footer" role="contentinfo" aria-label="Legal">
  <a href="/terms.html">Terms</a>
  <a href="/privacy.html">Privacy</a>
</footer>
</body>
</html>`;
}

const PROBE = (labels) => {
  function box(el) {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    const shown = cs.display !== 'none' && cs.visibility !== 'hidden' && Number(cs.opacity) !== 0 && r.width >= 1 && r.height >= 1;
    const inView = shown && r.top >= -1 && r.left >= -1 && r.bottom <= window.innerHeight + 1 && r.right <= window.innerWidth + 1;
    return { text: el.textContent.trim(), inView, display: cs.display, position: cs.position, top: r.top, bottom: r.bottom, w: r.width, h: r.height };
  }
  const foot = document.querySelector('footer.legal-footer');
  const links = {};
  labels.forEach((label) => {
    const a = [...document.querySelectorAll('footer.legal-footer a')].find((el) => el.textContent.trim() === label);
    links[label] = a ? box(a) : null;
  });
  const fcs = foot ? getComputedStyle(foot) : null;
  return {
    theme: document.documentElement.getAttribute('data-theme'),
    footer: foot ? { display: fcs.display, visibility: fcs.visibility, position: fcs.position } : null,
    links
  };
};

export async function runViewport() {
  const chrome = chromePath();
  if (!chrome) return { skipped: true, reason: 'no Chrome', problems: [] };
  const puppeteer = (await import('puppeteer-core')).default;
  const html = pageHtml();
  const server = http.createServer((req, res) => {
    const url = req.url.split('?')[0];
    if (url === '/factory/styles.css') {
      res.writeHead(200, { 'content-type': 'text/css' });
      res.end(fs.readFileSync(cssPath));
      return;
    }
    res.writeHead(200, { 'content-type': 'text/html' });
    res.end(html);
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  const browser = await puppeteer.launch({ executablePath: chrome, headless: 'new', args: ['--no-sandbox'] });
  const problems = [];
  try {
    const page = await browser.newPage();
    const sizes = [[1440, 900], [390, 844]];
    const themes = ['light', 'dark'];
    for (const [w, h] of sizes) {
      await page.setViewport({ width: w, height: h });
      for (const theme of themes) {
        await page.goto('http://127.0.0.1:' + port + '/', { waitUntil: 'load' });
        await page.evaluate((t) => document.documentElement.setAttribute('data-theme', t), theme);
        const info = await page.evaluate(PROBE, ['Terms', 'Privacy']);
        ['Terms', 'Privacy'].forEach((label) => {
          const link = info.links[label];
          if (!link || !link.inView) {
            problems.push(w + 'x' + h + ' ' + theme + ' ' + label + ' not in the first viewport ' + JSON.stringify(link || info.footer));
          }
        });
      }
    }
  } finally {
    await browser.close();
    server.close();
  }
  return { skipped: false, problems };
}

async function main() {
  const css = fs.readFileSync(cssPath, 'utf8');
  const shell = fs.readFileSync(path.join(root, 'shell', 'v1.2.12', 'styles.css'), 'utf8');
  const problems = [];
  if (css !== shell) problems.push('factory/styles.css is not byte-identical to shell/v1.2.12/styles.css');
  staticProblems(css).forEach((p) => problems.push('css: ' + p));
  const view = await runViewport();
  if (view.skipped) console.log('skip viewport (' + view.reason + ')');
  else view.problems.forEach((p) => problems.push('viewport: ' + p));
  problems.forEach((p) => console.log('FAIL ' + p));
  if (!problems.length) console.log('ok   Terms and Privacy are in the first viewport');
  process.exit(problems.length ? 1 : 0);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main();
}
