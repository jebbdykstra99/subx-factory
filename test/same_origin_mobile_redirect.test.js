import fs from 'fs';
import path from 'path';
import assert from 'assert';
import vm from 'vm';
import crypto from 'crypto';
import { fileURLToPath } from 'url';

/*
 * Samwise guard: subx.it same-origin Google sign-in on mobile + cache-busting (2026-12-22).
 *
 * PR #135/#136 patched the popup path while live subx.it still used the cross-origin
 * authDomain subx-skins.firebaseapp.com, and Jebb's phone kept looping in Safari AND
 * Chrome. This guard locks the root-cause fix:
 *  (a) hub/site/site.json sets "sameOriginAuth": true (factory.js then uses
 *      authDomain = location.hostname).
 *  (b) On mobile browsers (iOS Safari, iOS Chrome CriOS, iOS Firefox FxiOS, iPadOS
 *      desktop mode, Android) with authDomain === location.hostname === 'subx.it',
 *      onGoogleClick() calls signInWithRedirect directly: 0 window.open, 0 signInWithPopup.
 *      Desktop keeps popup-first with the PR #136 reservation. Cross-origin authDomain
 *      on mobile keeps popup-first and never redirects.
 *  (c) Fail-closed single attempt: getRedirectResult() === null with the pending
 *      redirect marker set stops, clears the marker, shows the recovery sheet with the
 *      email fallback, and never starts another redirect.
 *  (d) hub/firebase.json sends Cache-Control: no-cache for / and /index.html and
 *      /site.json; hub shell pages load factory.js?v=<combined hash of hub factory.js +
 *      factory-signin.js> with the exact sha384 SRI.
 */
const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const SIGNIN_FILES = [
  'factory/factory-signin.js',
  'shell/v1.2.10/factory-signin.js',
  'shell/v1.2.12/factory-signin.js',
  'hub/site/shell/v1.2.10/factory-signin.js'
];
const HANDLER = 'https://subx.it/__/auth/handler?apiKey=x&authType=signInViaPopup';
const UA = {
  iosSafari: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1',
  iosChrome: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0.6778.73 Mobile/15E148 Safari/604.1',
  iosFirefox: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) FxiOS/133.0 Mobile/15E148 Safari/605.1.15',
  ipadOSDesktop: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15',
  androidChrome: 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
  desktopChrome: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
  desktopSafari: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15'
};

function makeEl(id, extra) {
  const o = Object.assign({
    id, attrs: {}, textContent: '', value: '', hidden: false, style: {}, parentNode: null, children: [],
    classList: { _s: new Set(), add(c) { this._s.add(c); }, remove(c) { this._s.delete(c); }, contains(c) { return this._s.has(c); } },
    getAttribute(k) { return o.attrs[k]; },
    setAttribute(k, v) { o.attrs[k] = v; },
    appendChild(n) { n.parentNode = o; o.children.push(n); return n; },
    insertBefore(n, ref) { n.parentNode = o; const i = o.children.indexOf(ref); o.children.splice(i < 0 ? o.children.length : i, 0, n); return n; },
    querySelector() { return null; },
    closest() { return o; },
    _listeners: {},
    addEventListener(ev, fn) { (o._listeners[ev] || (o._listeners[ev] = [])).push(fn); },
    click() { (o._listeners.click || []).forEach((fn) => fn({ preventDefault() {} })); }
  }, extra || {});
  return o;
}

function setup(rel, opts) {
  opts = opts || {};
  const els = {};
  const put = (id, extra) => (els[id] = makeEl(id, extra));
  put('cv-panel-login');
  const loginErr = put('cv-login-err');
  put('cv-google-age', { checked: opts.ageChecked !== false });
  put('cv-google-login');
  const document = {
    getElementById(id) { return els[id] || null; },
    documentElement: { classList: { contains() { return false; } } },
    createElement(tag) {
      const n = makeEl('tmp');
      Object.defineProperty(n, 'id', { get() { return n._id; }, set(v) { n._id = v; els[v] = n; } });
      n.tag = tag;
      return n;
    },
    head: { appendChild(n) { return n; } },
    addEventListener() {}, removeEventListener() {}
  };
  const mem = (blocked) => { const d = Object.create(null); return {
    setItem(k, v) { if (blocked) throw new Error('storage blocked'); d[k] = String(v); },
    getItem(k) { if (blocked) throw new Error('storage blocked'); return Object.prototype.hasOwnProperty.call(d, k) ? d[k] : null; },
    removeItem(k) { delete d[k]; }
  }; };
  const sessionStorage = mem(opts.storageBlocked);
  const localStorage = mem(opts.storageBlocked);
  const browser = { openCalls: 0 };
  const windowObj = {
    __subxSigninHost: null,
    open() { browser.openCalls++; return { closed: false, location: {}, close() {}, focus() {} }; },
    addEventListener() {}, removeEventListener() {}
  };
  const calls = { popup: 0, redirect: 0, redirectResult: 0, authOpen: 0 };
  const fbAuth = {
    app: { options: { authDomain: opts.authDomain || 'subx.it' } },
    currentUser: null,
    signInWithPopup() {
      calls.popup++;
      return new Promise((resolve) => setTimeout(resolve, 5)).then(() => {
        windowObj.open(HANDLER, '1234567890', 'width=500,height=600');
        return { user: { uid: 'u1' } };
      });
    },
    signInWithRedirect() { calls.redirect++; return opts.redirectRejects ? Promise.reject({ code: 'auth/network-request-failed' }) : Promise.resolve(); },
    signOut() { return Promise.resolve(); },
    getRedirectResult() {
      calls.redirectResult++;
      if (opts.redirectResultThrows) return Promise.reject({ code: 'auth/internal-error' });
      return Promise.resolve(opts.redirectResult === undefined ? null : opts.redirectResult);
    }
  };
  let installed = null;
  const host = {
    install(api) { installed = api; },
    fbAuth,
    fbDb: null,
    ADMIN_UID: 'admin',
    ACC_CLOSED: 'closed',
    accountsOpen() { return true; },
    ageGateMessage() { return 'Confirm you are 18 or older.'; },
    markAuthLand() {},
    ensurePublicProfile() { return Promise.resolve(); },
    runWithAuth(err, fn) { fn(); },
    authPersistPromise: Promise.resolve(),
    nameOk() { return true; },
    composeErr() {},
    setAuthOpenWhenReady() { calls.authOpen++; }
  };
  windowObj.__subxSigninHost = host;
  const ctx = {
    window: windowObj, location: { hostname: opts.hostname || 'subx.it' }, document,
    navigator: { userAgent: opts.ua || UA.desktopChrome, maxTouchPoints: opts.maxTouchPoints || 0 },
    sessionStorage, localStorage,
    firebase: { auth: { GoogleAuthProvider: function () {} }, firestore: { FieldValue: { serverTimestamp() { return 'ts'; } } } },
    console, Promise, Error, Array, Set, Date, String, URL, setTimeout, clearTimeout
  };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(root, rel), 'utf8'), ctx, { filename: rel });
  assert.ok(installed, rel + ': factory-signin.js installed');
  return { els, loginErr, browser, calls, api: installed, windowObj, sessionStorage };
}

const settle = () => new Promise((r) => setTimeout(r, 40));
const read = (rel) => fs.readFileSync(path.join(root, rel));

// (a) hub site.json opts in to same-origin auth; factory.js maps it to location.hostname.
{
  const site = JSON.parse(read('hub/site/site.json').toString('utf8'));
  assert.strictEqual(site.sameOriginAuth, true, 'hub/site/site.json must set "sameOriginAuth": true');
  const fj = read('hub/site/shell/v1.2.10/factory.js').toString('utf8');
  assert.ok(fj.includes('authDomain: (sc && sc.sameOriginAuth === true && location.hostname) ? location.hostname : cfg.authDomain'),
    'hub factory.js must set authDomain = location.hostname when site.json sameOriginAuth === true');
  console.log('ok   (a) hub/site/site.json sameOriginAuth true; factory.js same-origin authDomain mapping present');
}

for (const rel of SIGNIN_FILES) {
  // (b) Mobile + same-origin authDomain: direct signInWithRedirect, no popup at all.
  const mobile = [
    ['iOS Safari', { ua: UA.iosSafari }],
    ['iOS Chrome CriOS', { ua: UA.iosChrome }],
    ['iOS Firefox FxiOS', { ua: UA.iosFirefox }],
    ['iPadOS desktop mode', { ua: UA.ipadOSDesktop, maxTouchPoints: 5 }],
    ['Android Chrome', { ua: UA.androidChrome }]
  ];
  for (const [name, o] of mobile) {
    const t = setup(rel, o);
    t.api.onGoogleClick();
    await settle();
    assert.strictEqual(t.calls.redirect, 1, rel + ' ' + name + ': onGoogleClick must call signInWithRedirect directly');
    assert.strictEqual(t.calls.popup, 0, rel + ' ' + name + ': signInWithPopup must not be called on mobile with same-origin auth');
    assert.strictEqual(t.browser.openCalls, 0, rel + ' ' + name + ': no window.open (no reserved popup) on mobile with same-origin auth');
    assert.strictEqual(t.sessionStorage.getItem('subx.googleRedirect'), '1', rel + ' ' + name + ': pending redirect marker stored before redirect');
    assert.strictEqual(t.loginErr.textContent, 'Continuing with Google\u2026', rel + ' ' + name + ': direct mobile redirect shows clean status copy, never popup-blocked copy');
    assert.ok(!/popup/i.test(t.loginErr.textContent), rel + ' ' + name + ': direct mobile redirect status must not mention popups');
  }

  // (b2) 18+ gate still runs before the mobile redirect.
  {
    const t = setup(rel, { ua: UA.iosSafari, ageChecked: false });
    t.api.onGoogleClick();
    await settle();
    assert.strictEqual(t.calls.redirect, 0, rel + ': unchecked 18+ never redirects');
    assert.strictEqual(t.loginErr.textContent, 'Confirm you are 18 or older.', rel + ': 18+ message unchanged');
  }

  // (b3) Desktop + same-origin keeps popup-first (PR #136 reservation intact).
  for (const [name, o] of [['desktop Chrome', { ua: UA.desktopChrome }], ['desktop Safari', { ua: UA.desktopSafari, maxTouchPoints: 0 }]]) {
    const t = setup(rel, o);
    t.api.onGoogleClick();
    assert.strictEqual(t.browser.openCalls, 1, rel + ' ' + name + ': desktop reserves the popup inside the tap');
    assert.strictEqual(t.calls.popup, 1, rel + ' ' + name + ': desktop calls signInWithPopup');
    assert.strictEqual(t.calls.redirect, 0, rel + ' ' + name + ': desktop does not redirect directly');
    await settle();
  }

  // (b4) Mobile + cross-origin authDomain (rooms not opted in): popup-first, never redirect.
  {
    const t = setup(rel, { ua: UA.iosSafari, authDomain: 'subx-skins.firebaseapp.com' });
    t.api.onGoogleClick();
    assert.strictEqual(t.calls.popup, 1, rel + ': mobile with cross-origin authDomain keeps popup-first');
    await settle();
    assert.strictEqual(t.calls.redirect, 0, rel + ': mobile with cross-origin authDomain never calls signInWithRedirect');
  }

  // (b5) Mobile + same-origin but sessionStorage blocked: fail closed, no redirect.
  {
    const t = setup(rel, { ua: UA.iosChrome, storageBlocked: true });
    t.api.onGoogleClick();
    await settle();
    assert.strictEqual(t.calls.redirect, 0, rel + ': blocked sessionStorage must not start a redirect');
    assert.ok(t.els['cv-google-blocked'] && !t.els['cv-google-blocked'].hidden, rel + ': blocked sessionStorage shows the recovery sheet');
    assert.strictEqual(t.loginErr.textContent, 'Google sign-in did not finish. Tap Try Google again, or sign in with email below.', rel + ': mobile redirect recovery copy does not mention pop-ups');
    assert.ok(!/pop-?ups?/i.test(t.loginErr.textContent), rel + ': mobile redirect recovery copy must not tell user to allow pop-ups');
  }

  // (c) Returning from redirect with null result and pending marker: stop, clear, show fallback, no loop.
  {
    const t = setup(rel, { ua: UA.iosSafari, redirectResult: null });
    t.sessionStorage.setItem('subx.googleRedirect', '1');
    await t.api.handleRedirectResult();
    await settle();
    assert.strictEqual(t.calls.redirectResult, 1, rel + ': getRedirectResult called once');
    assert.strictEqual(t.calls.redirect, 0, rel + ': null redirect result must not start another signInWithRedirect');
    assert.strictEqual(t.calls.popup, 0, rel + ': null redirect result must not start signInWithPopup');
    assert.strictEqual(t.browser.openCalls, 0, rel + ': null redirect result opens no popup');
    assert.strictEqual(t.sessionStorage.getItem('subx.googleRedirect'), null, rel + ': pending redirect marker cleared');
    const sheet = t.els['cv-google-blocked'];
    assert.ok(sheet && !sheet.hidden, rel + ': recovery sheet shown after empty redirect return');
    assert.strictEqual(t.loginErr.textContent, 'Google sign-in did not finish. Tap Try Google again, or sign in with email below.', rel + ': mobile empty-return recovery copy is redirect-appropriate');
    assert.ok(!/pop-?ups?/i.test(t.loginErr.textContent), rel + ': mobile empty-return recovery copy must not tell user to allow pop-ups');
    assert.ok(t.els['cv-google-use-email'], rel + ': email fallback offered');
    assert.strictEqual(t.calls.authOpen, 1, rel + ': sign-in sheet reopened so the user sees the error');
    // Reload again: marker is gone, so nothing happens and nothing loops.
    await t.api.handleRedirectResult();
    await settle();
    assert.strictEqual(t.calls.redirect, 0, rel + ': second load after empty return still does not redirect');
  }

  // (c2) Successful redirect return clears the marker and finishes sign-in.
  {
    const t = setup(rel, { ua: UA.iosSafari, redirectResult: { user: { uid: 'u1' } } });
    t.sessionStorage.setItem('subx.googleRedirect', '1');
    await t.api.handleRedirectResult();
    await settle();
    assert.strictEqual(t.sessionStorage.getItem('subx.googleRedirect'), null, rel + ': successful redirect clears marker');
    assert.ok(!t.els['cv-google-blocked'] || t.els['cv-google-blocked'].hidden, rel + ': no recovery sheet on successful redirect');
    assert.strictEqual(t.calls.redirect, 0, rel + ': successful redirect never re-redirects');
  }
  console.log('ok  ', rel);
}

// (d) Cache-Control + ?v= cache-buster + SRI.
{
  const fb = JSON.parse(read('hub/firebase.json').toString('utf8'));
  const rules = fb.hosting.headers;
  const cc = (src) => {
    const vals = [];
    for (const r of rules) if (r.source === src) for (const h of r.headers) if (h.key.toLowerCase() === 'cache-control') vals.push(h.value);
    return vals;
  };
  for (const src of ['/', '/index.html', '/site.json', '**/index.html', '/t/**', '**/site.json']) {
    assert.deepStrictEqual(cc(src), ['no-cache'], 'hub/firebase.json: ' + src + ' must send Cache-Control: no-cache');
  }
  const star = rules.find((r) => r.source === '**');
  const hdr = Object.fromEntries(star.headers.map((h) => [h.key, h.value]));
  assert.strictEqual(hdr['Cross-Origin-Opener-Policy'], 'same-origin-allow-popups', 'COOP unchanged');
  assert.ok(!hdr['Content-Security-Policy'].includes("'unsafe-"), 'CSP keeps no unsafe-*');
  assert.ok(hdr['Content-Security-Policy'].includes("frame-src 'self'"), "CSP keeps frame-src 'self'");

  const hubFactory = read('hub/site/shell/v1.2.10/factory.js');
  const hubSignin = read('hub/site/shell/v1.2.10/factory-signin.js');
  const want = crypto.createHash('sha256').update(Buffer.concat([hubFactory, Buffer.from('\n'), hubSignin])).digest('hex').slice(0, 10);
  const sri = 'sha384-' + crypto.createHash('sha384').update(hubFactory).digest('base64');
  const pages = ['hub/site/index.html'].concat(fs.readdirSync(path.join(root, 'hub/site/t'), { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name).map((d) => 'hub/site/t/' + d + '/index.html'));
  let checked = 0;
  for (const p of pages) {
    const html = read(p).toString('utf8');
    const tags = html.match(/<script src="\/shell\/v1\.2\.10\/factory\.js[^"]*"[^>]*><\/script>/g) || [];
    if (!tags.length) continue;
    assert.strictEqual(tags.length, 1, p + ': exactly one factory.js script tag');
    assert.strictEqual(tags[0], '<script src="/shell/v1.2.10/factory.js?v=' + want + '" integrity="' + sri + '" crossorigin="anonymous" data-site="' + (tags[0].match(/data-site="([^"]+)"/) || [])[1] + '"><\/script>',
      p + ': factory.js must load with ?v=' + want + ' (combined hub factory.js + factory-signin.js hash) and exact sha384 SRI');
    checked++;
  }
  assert.ok(checked >= 1, 'at least the hub index loads factory.js');
  // factory.js forwards its own query string to factory-signin.js, so one ?v= busts both.
  assert.ok(hubFactory.toString('utf8').includes("FACTORY_SRC.replace(/factory\\.js(\\?[^#]*)?(#.*)?$/i, 'factory-signin.js$1$2')"),
    'hub factory.js forwards its ?v= query to factory-signin.js');
  console.log('ok   (d) no-cache on /, /index.html, /site.json, **/index.html, /t/**, **/site.json; ?v=' + want + ' + SRI on ' + checked + ' hub shell pages');
}

// (e) Hub header pending 'Signing in...' state + signed-in account pill + mobile 390px/320px layout guard.
{
  const hubHtml = read('hub/site/index.html').toString('utf8');
  const hubJs = read('hub/site/hub.js').toString('utf8');
  const hubCss = read('hub/site/hub.css').toString('utf8');
  assert.ok(hubHtml.includes('id="hub-account-btn"') && hubHtml.includes('hub-account-avatar') && hubHtml.includes('hub-account-handle'),
    'hub/site/index.html: contains #hub-account-btn pill markup');
  assert.ok(hubJs.includes("data-auth-pending") && hubJs.includes('Signing in\\u2026') && hubJs.includes('hub-account-btn'),
    'hub/site/hub.js: wires pending Signing in... state (via data-auth-pending) and #hub-account-btn pill');
  assert.ok(read('factory/factory-signin.js').toString('utf8').includes('data-auth-pending'),
    'factory-signin.js: sets/clears data-auth-pending from subx.googleRedirect');
  assert.ok(hubCss.includes('.hub-account-pill') && !/\.hub-account-[\s\S]*?#000000/i.test(hubCss),
    'hub/site/hub.css: styles .hub-account-pill without pure #000000');
  console.log('ok   (e) hub header pending state + signed-in pill static checks');
}
console.log('same_origin_mobile_redirect: ok');
