import fs from 'fs';
import path from 'path';
import assert from 'assert';
import vm from 'vm';
import { fileURLToPath } from 'url';

/*
 * Samwise guard: iPhone Safari Google popup must be opened inside the tap (2026-12-22).
 *
 * Jebb's real iPhone Safari (subx.it, 9:49 AM GMT+0) showed the "Allow pop-ups" sheet
 * right after tapping Continue with Google, even though PR #135 made our own click
 * path synchronous. Firebase compat 10.12.2 calls window.open() only after several
 * awaits (resolver init, selectUnderlyingResolver, _getAppCheckToken), so the
 * window.open happens after the tap's call stack has returned and iOS Safari blocks it.
 *
 * The fix reserves a blank popup synchronously in the tap and hands it to Firebase
 * when the SDK calls window.open() later. This test models Firebase's delayed
 * window.open and asserts the reservation happens before the click dispatch returns.
 */
const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const SIGNIN_FILES = [
  'factory/factory-signin.js',
  'shell/v1.2.10/factory-signin.js',
  'shell/v1.2.12/factory-signin.js',
  'hub/site/shell/v1.2.10/factory-signin.js'
];
const HANDLER = 'https://subx-skins.firebaseapp.com/__/auth/handler?apiKey=x&authType=signInViaPopup';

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
  const panel = put('cv-panel-login');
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
  const mem = () => { const d = Object.create(null); return { setItem(k, v) { d[k] = String(v); }, getItem(k) { return Object.prototype.hasOwnProperty.call(d, k) ? d[k] : null; }, removeItem(k) { delete d[k]; } }; };

  // Browser model. realOpens counts windows the browser actually created.
  const browser = { realOpens: 0, popups: [], blockAll: !!opts.blockAll, inTap: false, opensDuringTap: 0, sdkSawDuringTap: null };
  function makePopup() {
    const p = { closed: false, navigatedTo: null, location: {}, close() { p.closed = true; }, focus() {} };
    Object.defineProperty(p.location, 'href', { set(v) { p.navigatedTo = String(v); }, get() { return p.navigatedTo || 'about:blank'; } });
    browser.popups.push(p);
    return p;
  }
  const windowObj = {
    __subxSigninHost: null,
    open(url) {
      if (browser.blockAll) return null;
      browser.realOpens++;
      if (browser.inTap) browser.opensDuringTap++;
      return makePopup();
    },
    addEventListener() {}, removeEventListener() {}
  };
  const calls = { popup: 0, redirect: 0, sdkOpenReturned: [] };
  // Firebase compat 10.12.2 model: signInWithPopup returns at once, but the SDK's
  // window.open() runs only after async resolver init + App Check token awaits.
  function delayedSdkOpen() {
    return new Promise((resolve) => setTimeout(resolve, 5)).then(() => {
      browser.sdkSawDuringTap = browser.inTap;
      const w = windowObj.open(HANDLER, '1234567890', 'width=500,height=600');
      calls.sdkOpenReturned.push(w);
      if (!w) return Promise.reject({ code: 'auth/popup-blocked' });
      return { user: { uid: 'u1' } };
    });
  }
  const fbAuth = {
    app: { options: { authDomain: opts.authDomain || 'subx-skins.firebaseapp.com' } },
    signInWithPopup() { calls.popup++; return delayedSdkOpen(); },
    signInWithRedirect() { calls.redirect++; return Promise.resolve(); },
    signOut() { return Promise.resolve(); },
    getRedirectResult() { return Promise.resolve({ user: null }); }
  };
  if (opts.noAuth) { /* leave fbAuth null below */ }
  let installed = null;
  const host = {
    install(api) { installed = api; },
    fbAuth: opts.noAuth ? null : fbAuth,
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
    setAuthOpenWhenReady() {}
  };
  windowObj.__subxSigninHost = host;
  const ctx = {
    window: windowObj, location: { hostname: 'subx.it' }, document,
    sessionStorage: mem(), localStorage: mem(),
    firebase: { auth: { GoogleAuthProvider: function () {} }, firestore: { FieldValue: { serverTimestamp() { return 'ts'; } } } },
    console, Promise, Error, Array, Set, Date, setTimeout, clearTimeout, String
  };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(root, rel), 'utf8'), ctx, { filename: rel });
  assert.ok(installed, rel + ': factory-signin.js installed');
  // Model a tap: inTap is true only while the click dispatch is on the stack.
  function tap(fn) {
    browser.inTap = true;
    try { fn(); } finally { browser.inTap = false; }
  }
  return { els, panel, loginErr, browser, calls, api: installed, windowObj, tap, fbAuthRef: fbAuth };
}

const settle = () => new Promise((r) => setTimeout(r, 40));

for (const rel of SIGNIN_FILES) {
  // 1. Continue with Google: a popup window is created DURING the tap, and the
  //    SDK's later window.open() reuses it instead of opening a new one.
  {
    const t = setup(rel);
    const origOpen = t.windowObj.open;
    t.tap(() => t.api.onGoogleClick());
    assert.strictEqual(t.calls.popup, 1, rel + ': signInWithPopup called in the tap');
    assert.strictEqual(t.browser.opensDuringTap, 1, rel + ': a popup window must be opened synchronously inside the Google tap (iOS Safari blocks later window.open)');
    await settle();
    assert.strictEqual(t.browser.sdkSawDuringTap, false, rel + ': model check: Firebase opens its popup after the tap stack returns');
    assert.strictEqual(t.browser.realOpens, 1, rel + ': Firebase reuses the reserved popup, no second window');
    const sdkWin = t.calls.sdkOpenReturned[0];
    assert.ok(sdkWin && sdkWin === t.browser.popups[0], rel + ': SDK receives the popup reserved in the tap');
    assert.strictEqual(sdkWin.navigatedTo, HANDLER, rel + ': reserved popup is navigated to the Firebase auth handler URL');
    assert.strictEqual(sdkWin.closed, false, rel + ': handed-off popup stays open for Google sign-in');
    assert.strictEqual(t.windowObj.open, origOpen, rel + ': window.open restored after hand-off');
    assert.ok(!t.els['cv-google-blocked'] || t.els['cv-google-blocked'].hidden, rel + ': no blocked sheet on success');
  }

  // 2. Try Google again (recovery sheet retry) gets the same synchronous reservation.
  {
    const t = setup(rel, { blockAll: true });
    t.tap(() => t.api.onGoogleClick());
    await settle();
    const retry = t.els['cv-google-retry'];
    assert.ok(retry && t.els['cv-google-blocked'] && !t.els['cv-google-blocked'].hidden, rel + ': genuinely blocked popup still shows the recovery sheet');
    assert.strictEqual(t.calls.redirect, 0, rel + ': cross-origin authDomain never falls back to signInWithRedirect');
    t.browser.blockAll = false;
    t.browser.opensDuringTap = 0;
    t.tap(() => retry.click());
    assert.strictEqual(t.calls.popup, 2, rel + ': Try Google again calls signInWithPopup');
    assert.strictEqual(t.browser.opensDuringTap, 1, rel + ': Try Google again must open the popup synchronously inside its tap');
    await settle();
    assert.strictEqual(t.calls.sdkOpenReturned[1], t.browser.popups[0], rel + ': retry hands the reserved popup to Firebase');
    assert.strictEqual(t.browser.popups[0].navigatedTo, HANDLER, rel + ': retry reserved popup navigates to handler');
  }

  // 3. Popup blocked at the browser level: nothing reserved, Firebase reports
  //    popup-blocked, recovery sheet shows, no redirect loop, window.open restored.
  {
    const t = setup(rel, { blockAll: true });
    const origOpen = t.windowObj.open;
    t.tap(() => t.api.onGoogleClick());
    await settle();
    assert.strictEqual(t.browser.realOpens, 0, rel + ': blocked browser creates no window');
    assert.ok(t.els['cv-google-blocked'] && !t.els['cv-google-blocked'].hidden, rel + ': recovery sheet visible when popups are blocked');
    assert.strictEqual(t.loginErr.textContent, 'Allow pop-ups for this site in Safari and tap Try Google again, or sign in with email below.', rel + ': recovery copy unchanged');
    assert.strictEqual(t.calls.redirect, 0, rel + ': no signInWithRedirect on cross-origin authDomain');
    assert.strictEqual(t.windowObj.open, origOpen, rel + ': window.open restored after blocked attempt');
  }

  // 4. Gates: unchecked 18+ or auth not ready never opens a popup and never calls signInWithPopup.
  for (const opts of [{ ageChecked: false }, { noAuth: true }]) {
    const t = setup(rel, opts);
    t.tap(() => t.api.onGoogleClick());
    await settle();
    assert.strictEqual(t.calls.popup, 0, rel + ': gated tap does not call signInWithPopup ' + JSON.stringify(opts));
    assert.strictEqual(t.browser.realOpens, 0, rel + ': gated tap does not open a popup ' + JSON.stringify(opts));
  }

  // 5. Firebase fails before opening its popup (e.g. auth/operation-not-allowed):
  //    the reserved blank popup is closed and window.open is restored.
  {
    const t = setup(rel);
    const origOpen = t.windowObj.open;
    t.fbAuthRef.signInWithPopup = function () { t.calls.popup++; return Promise.reject({ code: 'auth/operation-not-allowed' }); };
    t.tap(() => t.api.onGoogleClick());
    assert.strictEqual(t.browser.opensDuringTap, 1, rel + ': reservation still happens in the tap');
    await settle();
    assert.strictEqual(t.browser.popups[0].closed, true, rel + ': unused reserved popup is closed when Firebase fails early');
    assert.strictEqual(t.windowObj.open, origOpen, rel + ': window.open restored after early failure');
    assert.strictEqual(t.loginErr.textContent, 'Google sign-in is not available right now. Use email.', rel + ': early failure message unchanged');
  }

  // 6. Static: reservation is made before signInWithPopup in onGoogleClick, with no await/then between.
  {
    const src = fs.readFileSync(path.join(root, rel), 'utf8');
    const i = src.indexOf('var releaseReservedPopup = reserveGooglePopupForTap();');
    const j = src.indexOf('popupPromise = fbAuth.signInWithPopup(provider);');
    assert.ok(i > 0 && j > i, rel + ': reserveGooglePopupForTap() runs before signInWithPopup');
    assert.ok(!/\bawait\b/.test(src.slice(i, j)), rel + ': no await between reservation and signInWithPopup');
    const h = src.indexOf('function reserveGooglePopupForTap()');
    const body = src.slice(h, src.indexOf('\n  }\n', h));
    assert.ok(/w\.open\('', 'subx-google-signin'\)/.test(body), rel + ': reservation calls window.open directly');
    assert.ok(!/\bawait\b|\.then\(|setTimeout|Promise/.test(body), rel + ': reservation helper is fully synchronous');
    assert.ok(!/noopener/.test(body), rel + ': reserved popup keeps window.opener for Firebase postMessage');
  }
  console.log('ok  ', rel);
}
console.log('ios_google_popup_gesture: ok (popup reserved synchronously in the tap for Continue with Google and Try Google again; blocked sheet and no-redirect invariants hold)');
