// node test/hub_header_auth_pill.test.mjs
// Verifies the SubX hub header pending "Signing in..." state, signed-in account pill,
// 390x844 and 320x568 zero-overflow/zero-collision layout, 44px touch targets, and
// Light + Deep Navy Dark WCAG 2.2 AA contrast in a real headless browser.
// Skips (exit 0) when Chrome is not installed (same pattern as test/wcag_dom.test.mjs).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const siteDir = path.join(root, 'hub', 'site');
const CHROME = process.env.CHROME || '/usr/bin/google-chrome';

let puppeteer = null;
try { if (fs.existsSync(CHROME)) puppeteer = (await import('puppeteer-core')).default; } catch { puppeteer = null; }
if (!puppeteer) {
  console.log('hub_header_auth_pill: skip (no Chrome at ' + CHROME + ')');
  process.exit(0);
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.webp': 'image/webp',
  '.ico': 'image/x-icon',
};

const server = http.createServer((req, res) => {
  const urlPath = (req.url || '/').split('?')[0];
  let rel = urlPath === '/' ? 'index.html' : urlPath.replace(/^\/+/, '');
  if (rel.endsWith('/')) rel += 'index.html';
  const filePath = path.resolve(siteDir, rel);
  if (!filePath.startsWith(siteDir) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
    res.writeHead(404);
    res.end('Not found');
    return;
  }
  const ext = path.extname(filePath).toLowerCase();
  res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
  fs.createReadStream(filePath).pipe(res);
});

await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const port = server.address().port;
const baseUrl = 'http://127.0.0.1:' + port;

function parseRgb(str) {
  const m = /rgba?\(\s*(\d+),\s*(\d+),\s*(\d+)/.exec(String(str || ''));
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : null;
}
function relLum([r, g, b]) {
  const f = (c) => { const s = c / 255; return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4); };
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
}
function contrast(fg, bg) {
  const l1 = relLum(fg), l2 = relLum(bg);
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox'],
});

try {
  const page = await browser.newPage();
  await page.setRequestInterception(true);
  page.on('request', (req) => {
    const u = req.url();
    if (u.startsWith(baseUrl) || u.startsWith('data:')) req.continue();
    else req.abort();
  });

  // 1. Pending redirect state on page load (390x844 mobile)
  await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2 });
  await page.goto(baseUrl + '/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#hub-join-btn');
  // Simulate factory-signin.js marking data-auth-pending="1" when subx.googleRedirect === '1'
  await page.evaluate(() => { document.documentElement.setAttribute('data-auth-pending', '1'); });
  await page.waitForFunction(() => document.getElementById('hub-join-btn')?.textContent === 'Signing in\u2026');

  const pendingState = await page.evaluate(() => {
    const join = document.getElementById('hub-join-btn');
    const acct = document.getElementById('hub-account-btn');
    const brand = document.querySelector('.hub-brand');
    const arena = document.querySelector('.arn-hub-pill');
    return {
      joinHidden: join.hidden,
      joinText: join.textContent,
      joinDisabled: join.disabled,
      joinBusy: join.getAttribute('aria-busy'),
      acctHidden: acct.hidden,
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      brandRect: brand.getBoundingClientRect().toJSON(),
      arenaRect: arena.getBoundingClientRect().toJSON(),
      joinRect: join.getBoundingClientRect().toJSON(),
    };
  });
  assert.strictEqual(pendingState.joinHidden, false, 'pending: #hub-join-btn visible');
  assert.strictEqual(pendingState.joinText, 'Signing in\u2026', 'pending: shows Signing in...');
  assert.strictEqual(pendingState.joinDisabled, true, 'pending: button disabled');
  assert.strictEqual(pendingState.joinBusy, 'true', 'pending: aria-busy="true"');
  assert.strictEqual(pendingState.acctHidden, true, 'pending: #hub-account-btn hidden');
  assert.ok(pendingState.scrollWidth <= pendingState.innerWidth, 'pending 390px: zero horizontal overflow (' + pendingState.scrollWidth + ' <= ' + pendingState.innerWidth + ')');
  assert.ok(pendingState.joinRect.right <= pendingState.innerWidth + 0.5, 'pending 390px: Signing in button inside viewport');
  assert.ok(pendingState.arenaRect.right <= pendingState.joinRect.left + 1, 'pending 390px: no collision between The Arena and Signing in...');

  // 2. Clearing pending marker without sign-in reverts to "Sign in"
  await page.evaluate(() => { document.documentElement.removeAttribute('data-auth-pending'); });
  await page.waitForFunction(() => document.getElementById('hub-join-btn')?.textContent === 'Sign in', { timeout: 2000 });
  const clearedState = await page.evaluate(() => {
    const join = document.getElementById('hub-join-btn');
    return { text: join.textContent, disabled: join.disabled, busy: join.getAttribute('aria-busy') };
  });
  assert.deepStrictEqual(clearedState, { text: 'Sign in', disabled: false, busy: null }, 'clearing subx.googleRedirect restores Sign in');

  // 3. Signed-in state: #sidebar-auth renders signed-in user -> #hub-account-btn appears
  await page.evaluate(() => {
    const sa = document.getElementById('sidebar-auth');
    sa.innerHTML = '<div class="sidebar-auth-user"><div class="sidebar-auth-avatar">JD</div><div class="sidebar-auth-name">@jebbdykstra</div></div><button class="sidebar-auth-btn" id="auth-signout" type="button">Sign out</button>';
  });
  await page.waitForFunction(() => !document.getElementById('hub-account-btn').hidden);

  // Check layout at 390x844, 320x568, and 1200x800
  for (const vp of [
    { name: '390x844', width: 390, height: 844, expectHandleVisible: true },
    { name: '320x568', width: 320, height: 568, expectHandleVisible: false },
    { name: '1200x800', width: 1200, height: 800, expectHandleVisible: true },
  ]) {
    await page.setViewport({ width: vp.width, height: vp.height, deviceScaleFactor: 2 });
    const m = await page.evaluate(() => {
      const join = document.getElementById('hub-join-btn');
      const acct = document.getElementById('hub-account-btn');
      const av = acct.querySelector('.hub-account-avatar');
      const handle = acct.querySelector('.hub-account-handle');
      const brand = document.querySelector('.hub-brand');
      const arena = document.querySelector('.arn-hub-pill');
      const handleCs = window.getComputedStyle(handle);
      return {
        joinHidden: join.hidden,
        acctHidden: acct.hidden,
        avText: av.textContent,
        handleText: handle.textContent,
        handleDisplay: handleCs.display,
        ariaLabel: acct.getAttribute('aria-label'),
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
        brandRect: brand.getBoundingClientRect().toJSON(),
        arenaRect: arena.getBoundingClientRect().toJSON(),
        acctRect: acct.getBoundingClientRect().toJSON(),
      };
    });
    assert.strictEqual(m.joinHidden, true, vp.name + ': #hub-join-btn hidden when signed in');
    assert.strictEqual(m.acctHidden, false, vp.name + ': #hub-account-btn visible when signed in');
    assert.strictEqual(m.avText, 'JD', vp.name + ': avatar initials match');
    assert.strictEqual(m.handleText, '@jebbdykstra', vp.name + ': handle matches');
    assert.ok(m.ariaLabel.includes('@jebbdykstra'), vp.name + ': aria-label names user handle');
    assert.ok(m.acctRect.height >= 44, vp.name + ': pill height >= 44px (' + m.acctRect.height + ')');
    assert.ok(m.acctRect.width >= 44, vp.name + ': pill width >= 44px (' + m.acctRect.width + ')');
    assert.ok(m.scrollWidth <= m.innerWidth, vp.name + ': zero horizontal overflow (' + m.scrollWidth + ' <= ' + m.innerWidth + ')');
    assert.ok(m.acctRect.right <= m.innerWidth + 0.5, vp.name + ': pill inside viewport (' + m.acctRect.right + ' <= ' + m.innerWidth + ')');
    assert.ok(m.arenaRect.right <= m.acctRect.left + 1, vp.name + ': no collision between The Arena (' + m.arenaRect.right + ') and account pill (' + m.acctRect.left + ')');
    if (vp.width <= 900) {
      assert.ok(m.brandRect.right <= m.arenaRect.left + 1, vp.name + ': no collision between SubX brand (' + m.brandRect.right + ') and The Arena (' + m.arenaRect.left + ')');
      assert.ok(Math.abs(m.arenaRect.top - m.acctRect.top) < 6, vp.name + ': Arena pill and account pill stay on one row');
    }
    if (vp.expectHandleVisible) assert.notStrictEqual(m.handleDisplay, 'none', vp.name + ': handle visible');
    else assert.strictEqual(m.handleDisplay, 'none', vp.name + ': avatar-only compact pill on 320px');
    console.log('ok  ', vp.name, 'layout: scrollW=' + m.scrollWidth + '/' + m.innerWidth + ', acct=' + Math.round(m.acctRect.width) + 'x' + Math.round(m.acctRect.height) + ', arenaR=' + Math.round(m.arenaRect.right) + ', acctL=' + Math.round(m.acctRect.left));
  }

  // 4. Light Mode and Deep Navy Dark Mode WCAG 2.2 AA contrast + zero pure #000000
  await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2 });
  for (const theme of ['light', 'dark']) {
    await page.evaluate((t) => {
      if (t === 'dark') {
        document.documentElement.setAttribute('data-theme', 'dark');
        document.documentElement.setAttribute('data-hub-theme', 'dark');
      } else {
        document.documentElement.setAttribute('data-theme', 'light');
        document.documentElement.setAttribute('data-hub-theme', 'light');
      }
    }, theme);
    const colors = await page.evaluate(() => {
      const acct = document.getElementById('hub-account-btn');
      const av = acct.querySelector('.hub-account-avatar');
      const cs = window.getComputedStyle(acct);
      const avCs = window.getComputedStyle(av);
      return { pillBg: cs.backgroundColor, pillFg: cs.color, avBg: avCs.backgroundColor, avFg: avCs.color };
    });
    const pillBg = parseRgb(colors.pillBg), pillFg = parseRgb(colors.pillFg);
    const avBg = parseRgb(colors.avBg), avFg = parseRgb(colors.avFg);
    for (const [k, c] of Object.entries({ pillBg, pillFg, avBg, avFg })) {
      assert.ok(c, theme + ': parsed ' + k);
      assert.ok(!(c[0] === 0 && c[1] === 0 && c[2] === 0), theme + ': ' + k + ' must not be pure #000000');
    }
    const pillRatio = contrast(pillFg, pillBg);
    const avRatio = contrast(avFg, avBg);
    assert.ok(pillRatio >= 4.5, theme + ': pill contrast >= 4.5:1 (got ' + pillRatio.toFixed(2) + ')');
    assert.ok(avRatio >= 4.5, theme + ': avatar contrast >= 4.5:1 (got ' + avRatio.toFixed(2) + ')');
    console.log('ok  ', theme, 'mode contrast: pill=' + pillRatio.toFixed(2) + ':1, avatar=' + avRatio.toFixed(2) + ':1');
  }

  // 5. Clicking #hub-account-btn on mobile clicks #hamburger; on desktop clicks #nav-profile
  await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2 });
  const mobileClicks = await page.evaluate(() => {
    let hamClicked = 0;
    document.getElementById('hamburger').addEventListener('click', () => { hamClicked++; });
    document.getElementById('hub-account-btn').click();
    return hamClicked;
  });
  assert.strictEqual(mobileClicks, 1, 'mobile: tapping account pill opens hamburger drawer');

  await page.setViewport({ width: 1200, height: 800, deviceScaleFactor: 2 });
  const desktopClicks = await page.evaluate(() => {
    let profClicked = 0;
    document.getElementById('nav-profile').addEventListener('click', (e) => { e.preventDefault(); profClicked++; });
    document.getElementById('hub-account-btn').click();
    return profClicked;
  });
  assert.strictEqual(desktopClicks, 1, 'desktop: clicking account pill opens profile');

  console.log('hub_header_auth_pill: ok');
} finally {
  await browser.close();
  server.close();
}
