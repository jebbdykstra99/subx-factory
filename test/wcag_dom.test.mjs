// node test/wcag_dom.test.mjs
// Wave 3 (2026-12-01) WCAG 2.2 AA in a real browser: test/fixtures/wcag_room.html is a Shared
// Shell room with the legacy small sizes a room styles.css ships, plus factory/styles.css
// (factory-shell.css) and factory/factory-md.js. Checks the section 6.1 type scale, the
// layout guard (no horizontal overflow, no left-rail clipping, no column overlap at 1200x800,
// 1440x900 and 390x844), 4.5:1 text contrast in Light and Dark, the 13px floor, 24px targets,
// visible focus, skip link, landmarks and ARIA states. Skips (exit 0) without Chrome, like
// test/whomark.test.js; CHROME=/path/to/chrome overrides /usr/bin/google-chrome.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const fixture = pathToFileURL(path.join(root, 'test', 'fixtures', 'wcag_room.html')).href;
const CHROME = process.env.CHROME || '/usr/bin/google-chrome';
let puppeteer = null;
try { if (fs.existsSync(CHROME)) puppeteer = (await import('puppeteer-core')).default; } catch { puppeteer = null; }
if (!puppeteer) { console.log('skip Chrome WCAG check (no puppeteer-core/Chrome)'); process.exit(0); }

let pass = 0;
function ok(name) { pass += 1; console.log('ok   ' + name); }

const PROBE = () => {
  const cv = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  function rgb(c) {
    // Paint the computed color (hex, rgb, oklch, color-mix) on one pixel and read it back as sRGB.
    const m = /rgba?\(([^)]+)\)/.exec(c);
    const alpha = m ? (m[1].split(/[ ,/]+/).filter(Boolean).map(Number)[3] ?? 1) : (/ \/ ([0-9.]+)\)$/.exec(c) ? Number(/ \/ ([0-9.]+)\)$/.exec(c)[1]) : 1);
    cv.clearRect(0, 0, 1, 1); cv.fillStyle = '#000'; cv.fillStyle = c; cv.fillRect(0, 0, 1, 1);
    const d = cv.getImageData(0, 0, 1, 1).data;
    return d[3] === 0 ? { r: 0, g: 0, b: 0, a: 0 } : { r: Math.round(d[0] * 255 / d[3]), g: Math.round(d[1] * 255 / d[3]), b: Math.round(d[2] * 255 / d[3]), a: alpha };
  }
  function lum(c) { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); }
  function ratio(a, b) { const x = lum(a); const y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
  function bgOf(e) {
    for (let p = e; p; p = p.parentElement) { const c = rgb(getComputedStyle(p).backgroundColor); if (c.a >= 1) return c; }
    return rgb(getComputedStyle(document.documentElement).backgroundColor || '#fff');
  }
  function shown(e) { for (let p = e; p; p = p.parentElement) { const c = getComputedStyle(p); if (c.display === 'none' || c.visibility === 'hidden') return false; } const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }
  const fs = (s) => { const e = document.querySelector(s); return e ? parseFloat(getComputedStyle(e).fontSize) : null; };
  const out = {
    theme: document.documentElement.getAttribute('data-theme'),
    size: {
      body: fs('.post-text'), lh: parseFloat(getComputedStyle(document.querySelector('.post-text')).lineHeight) / fs('.post-text'),
      nav: fs('#nav-home'), nest: fs('.nav-nest-child'), nestLink: fs('a[data-nest]'), name: fs('.post-name'), handle: fs('.post-handle'),
      time: fs('.post-time'), action: fs('.post-action'), railHead: fs('.news-item-headline'), railSnippet: fs('.news-item-snippet'),
      tab: fs('.thoughts-tab'), label: fs('.nav-soon'), pill: fs('.post-steward-pill'), legal: fs('.nav-legal a')
    },
    small: [], contrast: [], targets: []
  };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const n = w.currentNode; const e = n.parentElement;
    if (!n.textContent.trim() || !shown(e) || e.closest('svg, .skip-link, .hamburger')) continue;
    const c = getComputedStyle(e); const f = parseFloat(c.fontSize);
    if (f < 13) out.small.push(e.className + ':' + f);
    const r = ratio(rgb(c.color), bgOf(e));
    if (r < 4.5) out.contrast.push(e.className + ' "' + n.textContent.trim().slice(0, 16) + '" ' + r.toFixed(2));
  }
  document.querySelectorAll('a[href], button, [role="tab"], [tabindex="0"]').forEach((e) => {
    if (!shown(e) || e.closest('.skip-link')) return; const r = e.getBoundingClientRect();
    if (r.width < 24 || r.height < 24) out.targets.push((e.className || e.tagName) + ' ' + r.width.toFixed(1) + 'x' + r.height.toFixed(1));
  });
  const inp = document.getElementById('thoughts-compose-input');
  out.inputBorder = ratio(rgb(getComputedStyle(inp).borderTopColor), bgOf(inp.parentElement));
  const av = document.querySelector('.thoughts-compose-avatar'); const avc = getComputedStyle(av);
  out.avatar = ratio(rgb(avc.color), rgb(avc.backgroundColor));
  const box = (s) => { const e = document.querySelector(s); if (!e || !shown(e)) return null; const r = e.getBoundingClientRect(); return { l: r.left, r: r.right }; };
  out.sidebar = box('.sidebar'); out.main = box('.main'); out.right = box('.right-panel');
  out.clip = [];
  if (out.sidebar) document.querySelectorAll('.sidebar a.nav-social-link, .sidebar .brand-title, .sidebar-post-btn').forEach((e) => {
    const r = e.getBoundingClientRect(); if (e.scrollWidth > e.clientWidth + 1 || r.right > out.sidebar.r + 0.5) out.clip.push(e.textContent.trim().slice(0, 20));
  });
  out.scrollWidth = document.documentElement.scrollWidth; out.innerWidth = innerWidth;
  out.a11y = {
    skip: !!document.querySelector('body > a.skip-link[href="#main"]') && document.body.firstElementChild.classList.contains('skip-link'),
    main: document.querySelector('main') && document.querySelector('main').id === 'main' && document.querySelector('main').getAttribute('tabindex') === '-1',
    header: !!document.querySelector('.sidebar header .sidebar-brand'),
    h1: [...document.querySelectorAll('h1, [role="heading"]')].filter((h) => (h.getAttribute('aria-level') || (h.tagName === 'H1' ? '1' : '')) === '1').map((h) => h.textContent.trim()),
    tabs: [...document.querySelectorAll('.thoughts-tab')].map((t) => t.getAttribute('aria-selected') + (t.getAttribute('aria-disabled') === 'true' ? '/disabled' : '')),
    labels: ['thoughts-compose-input', 'explore-search-input'].map((id) => document.getElementById(id).getAttribute('aria-label')),
    svgs: [...document.querySelectorAll('svg')].filter((s) => s.getAttribute('aria-hidden') !== 'true').length,
    nameLink: document.querySelector('.post-name-link').getAttribute('tabindex') + '/' + document.querySelector('.post-name-link').getAttribute('role'),
    alt: document.querySelector('.post-image img').getAttribute('alt')
  };
  return out;
};

const b = await puppeteer.launch({ executablePath: CHROME, headless: 'new', args: ['--no-sandbox', '--allow-file-access-from-files'] });
try {
  for (const theme of ['light', 'dark', 'unset']) {
    for (const [W, H] of [[1440, 900], [1200, 800], [390, 844]]) {
      const page = await b.newPage();
      await page.setViewport({ width: W, height: H, hasTouch: W < 600, isMobile: false });
      await page.setRequestInterception(true);
      page.on('request', (r) => (r.url().startsWith('file:') ? r.continue() : r.abort()));
      await page.evaluateOnNewDocument((t) => { try { localStorage.clear(); if (t !== 'unset') localStorage.setItem('subx_theme', t); } catch (e) { /* file: */ } }, theme);
      await page.goto(fixture, { waitUntil: 'load' });
      await new Promise((r) => setTimeout(r, 150));
      const m = await page.evaluate(PROBE);
      const tag = `${theme} ${W}x${H}`;
      assert.equal(m.theme, theme === 'unset' ? 'light' : theme, `${tag}: theme (no stored choice means Light)`);
      const s = m.size;
      assert.deepEqual([s.body, s.nav, s.nest, s.nestLink, s.name, s.handle, s.time, s.action, s.railHead, s.railSnippet, s.tab, s.label, s.pill, s.legal],
        [16, 19, 15, 15, 16, 14, 14, 14, 16, 15, 15, 13, 13, 13], `${tag}: section 6.1 type scale ${JSON.stringify(s)}`);
      assert.ok(s.lh >= 1.5, `${tag}: body line-height ${s.lh} >= 1.5`);
      assert.deepEqual(m.small, [], `${tag}: no visible text under 13px`);
      assert.deepEqual(m.contrast, [], `${tag}: every visible text pair >= 4.5:1`);
      assert.ok(m.inputBorder >= 3, `${tag}: composer border ${m.inputBorder.toFixed(2)}:1 >= 3:1 (SC 1.4.11)`);
      assert.ok(m.avatar >= 4.5, `${tag}: composer avatar initials ${m.avatar.toFixed(2)}:1`);
      assert.deepEqual(m.targets, [], `${tag}: every target >= 24x24 (SC 2.5.8)`);
      assert.ok(m.scrollWidth <= m.innerWidth, `${tag}: no horizontal overflow (${m.scrollWidth} > ${m.innerWidth})`);
      assert.deepEqual(m.clip, [], `${tag}: nothing clips in the 240px left rail`);
      if (W > 1100) {
        assert.ok(Math.abs(m.sidebar.r - m.sidebar.l - 240) < 0.5, `${tag}: left rail is 240px`);
        assert.ok(m.main.l >= m.sidebar.r - 0.5 && m.main.r <= m.right.l + 0.5, `${tag}: .main never overlaps .sidebar or .right-panel`);
      }
      const a = m.a11y;
      assert.ok(a.skip && a.main && a.header, `${tag}: skip link first, <main id="main" tabindex="-1">, <header> around the brand`);
      assert.deepEqual(a.h1, ['behindtheblackwall'], `${tag}: the room name is the only level 1 heading`);
      assert.deepEqual(a.tabs, ['true', 'false/disabled', 'false', 'false'], `${tag}: aria-selected and aria-disabled on feed tabs`);
      assert.ok(a.labels.every((x) => x && x.length > 6), `${tag}: composer and search inputs have names`);
      assert.equal(a.svgs, 0, `${tag}: decorative svg icons are aria-hidden`);
      assert.equal(a.nameLink, '0/link', `${tag}: author name that opens a profile is keyboard reachable`);
      assert.equal(a.alt, 'Oxyuranus microlepidotus in Queensland, Australia', `${tag}: empty post photo alt filled from the photo file title`);
      if (W === 1440) {
        // Real Tab traversal: the first stop is the skip link and every stop shows a 2px ring.
        await page.focus('body');
        const stops = [];
        for (let i = 0; i < 14; i++) {
          await page.keyboard.press('Tab');
          stops.push(await page.evaluate(() => { const e = document.activeElement; const c = getComputedStyle(e); return { cls: e.className || e.tagName, ring: c.outlineStyle === 'solid' && parseFloat(c.outlineWidth) >= 2 }; }));
        }
        assert.equal(stops[0].cls, 'skip-link', `${tag}: first Tab stop is the skip link`);
        assert.deepEqual(stops.filter((x) => !x.ring), [], `${tag}: every Tab stop has a visible 2px focus ring (incl. .nav-nest-add)`);
        assert.ok(stops.some((x) => x.cls === 'nav-nest-add'), `${tag}: .nav-nest-add is reached by Tab`);
        await page.click('.thoughts-tab[data-thoughts-tab="hot"]');
        await page.evaluate(() => { document.querySelectorAll('.thoughts-tab').forEach((t) => t.classList.toggle('active', t.dataset.thoughtsTab === 'hot')); });
        await new Promise((r) => setTimeout(r, 50));
        const sel = await page.evaluate(() => [...document.querySelectorAll('.thoughts-tab')].map((t) => t.getAttribute('aria-selected')));
        assert.deepEqual(sel, ['false', 'false', 'true', 'false'], `${tag}: aria-selected follows the active tab`);
      }
      ok(`${tag}: type scale, contrast, targets, layout guard, landmarks and ARIA`);
      await page.close();
    }
  }
} finally {
  await b.close();
}
console.log(`\n${pass} checks passed`);
