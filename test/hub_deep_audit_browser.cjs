'use strict';
// Deep audit 2026-12-29: tap targets at 390px, closed drawer and hero images. Local files only.
// Run: node test/hub_deep_audit_browser.cjs
// PLAYWRIGHT_MODULE may point at an installed playwright package; CHROMIUM_PATH at a Chromium binary.
const assert = require('assert');
const fs = require('fs');
const http = require('http');
const os = require('os');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const SITE = path.resolve(process.env.DEEP_AUDIT_SITE || path.join(ROOT, 'hub', 'site'));
const TYPES = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.txt': 'text/plain', '.xml': 'application/xml', '.ico': 'image/x-icon', '.woff2': 'font/woff2' };

async function launch() {
  let chromium;
  for (const name of [process.env.PLAYWRIGHT_MODULE, 'playwright', 'playwright-core'].filter(Boolean)) {
    try { chromium = require(name).chromium; break; } catch (_) { /* next */ }
  }
  if (!chromium) throw new Error('Playwright is not installed');
  try { return await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}); }
  catch (e) {
    const base = path.join(os.homedir(), '.cache', 'ms-playwright');
    if (fs.existsSync(base)) {
      for (const d of fs.readdirSync(base).filter((x) => /^chromium-[0-9]+$/.test(x)).sort().reverse()) {
        const exe = path.join(base, d, 'chrome-linux64', 'chrome');
        if (fs.existsSync(exe)) return chromium.launch({ executablePath: exe });
      }
    }
    throw e;
  }
}

async function main() {
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, 'http://127.0.0.1');
    let f = path.join(SITE, decodeURIComponent(u.pathname));
    if (f !== SITE && !f.startsWith(SITE + path.sep)) { res.writeHead(403); return res.end(); }
    if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, 'index.html');
    if (!fs.existsSync(f)) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
    fs.createReadStream(f).pipe(res);
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const base = 'http://127.0.0.1:' + server.address().port;
  const browser = await launch();

  async function open(width, theme, coarse) {
    const ctx = await browser.newContext({ viewport: { width, height: 844 }, colorScheme: theme, isMobile: !!coarse, hasTouch: !!coarse, serviceWorkers: 'block' });
    const page = await ctx.newPage();
    await page.route('**/*', (r) => r.request().url().startsWith(base) ? r.continue() : r.abort());
    await page.goto(base + '/', { waitUntil: 'load' });
    await page.waitForSelector('article.hub-card', { state: 'attached' });
    await page.waitForTimeout(300);
    return { ctx, page };
  }

  try {
    for (const theme of ['light', 'dark']) {
      for (const coarse of [false, true]) {
        const { ctx, page } = await open(390, theme, coarse);
        const tag = theme + (coarse ? ' coarse' : ' fine');
        const res = await page.evaluate(() => {
          const all = Array.from(document.querySelectorAll('a, button, input:not([type="hidden"]), select, textarea, [role="button"], [role="tab"]'));
          const small = [], allowed = [];
          let visible = 0;
          for (const el of all) {
            const cs = getComputedStyle(el);
            if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') continue;
            const r = el.getBoundingClientRect();
            if (!r.width || !r.height) continue;
            visible++;
            if (r.width >= 43.5 && r.height >= 43.5) continue;
            const desc = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + '.' + String(el.className || '') + ' ' + r.width.toFixed(1) + 'x' + r.height.toFixed(1);
            // Photo credit lines keep their exact inline text; an invisible ::before overlay is 44px tall.
            if (el.matches('.feat-credit a, .topic-room-credit a')) {
              const b = getComputedStyle(el, '::before');
              if (parseFloat(b.height) >= 44) { allowed.push(desc); continue; }
            }
            // Hidden radios are operated through their label.
            if (el.matches('input[type="radio"], input[type="checkbox"]')) {
              const label = el.closest('label') || (el.id && document.querySelector('label[for="' + CSS.escape(el.id) + '"]'));
              const l = label && label.getBoundingClientRect();
              if (l && l.width >= 43.5 && l.height >= 43.5) { allowed.push(desc); continue; }
            }
            // Sign-in modal controls are out of scope for this change.
            if (el.closest('#cv-auth-overlay, .conv-modal-overlay, [class*="conv-modal"]')) { allowed.push(desc); continue; }
            small.push(desc);
          }
          const side = document.getElementById('sidebar');
          const heroes = Array.from(document.querySelectorAll('.hero-primary .hub-feat')).map((c) => {
            const im = c.querySelector('.feat-media img');
            return { hidden: c.hidden, loading: im && im.getAttribute('loading'), priority: im && im.getAttribute('fetchpriority'),
              width: im && im.getAttribute('width'), height: im && im.getAttribute('height'), current: im && im.currentSrc };
          });
          return { visible, small, allowed: allowed.length, heroes,
            drawer: { inert: side.hasAttribute('inert'), aria: side.getAttribute('aria-hidden') },
            modalInDrawer: !!side.querySelector('#cv-auth-overlay'),
            overflow: document.documentElement.scrollWidth - innerWidth };
        });
        console.log(tag + ': ' + res.visible + ' visible controls, ' + res.small.length + ' under 44px, ' + res.allowed + ' allowed exceptions');
        assert.deepStrictEqual(res.small, [], tag + ' tap targets');
        assert.deepStrictEqual(res.drawer, { inert: true, aria: 'true' }, tag + ' closed drawer');
        assert.strictEqual(res.modalInDrawer, false, 'sign-in modal is outside the drawer');
        assert.ok(res.overflow <= 1, tag + ' horizontal overflow ' + res.overflow);

        const shown = res.heroes.filter((h) => !h.hidden);
        assert.strictEqual(shown.length, 1, 'one visible hero');
        assert.strictEqual(shown[0].loading, 'eager');
        assert.strictEqual(shown[0].priority, 'high');
        for (const h of res.heroes) {
          assert.ok(h.width && h.height, 'hero dimensions');
          if (h.hidden) assert.strictEqual(h.loading, 'lazy');
        }

        for (let i = 0; i < 25; i++) {
          await page.keyboard.press('Tab');
          const inside = await page.evaluate(() => !!document.activeElement.closest('#sidebar'));
          assert.strictEqual(inside, false, tag + ' Tab entered the closed drawer');
        }
        await page.click('#hamburger');
        await page.waitForFunction(() => document.body.classList.contains('nav-open'));
        await page.waitForFunction(() => !document.getElementById('sidebar').hasAttribute('inert'));
        const openDrawer = await page.evaluate(() => {
          const s = document.getElementById('sidebar');
          const rows = Array.from(s.querySelectorAll('a.nav-social-link')).filter((e) => e.getBoundingClientRect().height > 0);
          return { aria: s.getAttribute('aria-hidden'), rows: rows.length, short: rows.filter((e) => e.getBoundingClientRect().height < 43.5).length };
        });
        assert.strictEqual(openDrawer.aria, null, 'open drawer is exposed');
        assert.ok(openDrawer.rows > 0 && openDrawer.short === 0, 'drawer rows are at least 44px');
        await page.click('#hamburger');
        await page.waitForFunction(() => document.getElementById('sidebar').hasAttribute('inert'));
        assert.strictEqual(await page.evaluate(() => document.getElementById('sidebar').getAttribute('aria-hidden')), 'true');
        await ctx.close();
      }
    }
    const { ctx, page } = await open(1280, 'light', false);
    assert.deepStrictEqual(await page.evaluate(() => {
      const s = document.getElementById('sidebar');
      return [s.hasAttribute('inert'), s.getAttribute('aria-hidden')];
    }), [false, null], 'desktop sidebar stays available');
    await ctx.close();
    console.log('hub deep-audit browser: OK');
  } finally {
    await browser.close();
    server.close();
  }
}
main().catch((e) => { console.error(e); process.exit(1); });
