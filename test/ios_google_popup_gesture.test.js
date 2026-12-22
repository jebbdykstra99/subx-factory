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
  // Browser model of named windows: window.open(url, name) with the name of a
  // live window REUSES that window (and navigates it to url, or blanks it to
  // about:blank when url is empty), exactly like real browsers.
  const browser = { realOpens: 0, popups: [], blockAll: !!opts.blockAll, inTap: false, opensDuringTap: 0, sdkSawDuringTap: null, byName: {}, openCalls: [] };
  function makePopup() {
    const p = { closed: false, navigatedTo: null, location: {}, focused: 0, close() { p.closed = true; }, focus() { p.focused++; } };
    Object.defineProperty(p.location, 'href', { set(v) { p.navigatedTo = String(v); }, get() { return p.navigatedTo || 'about:blank'; } });
    browser.popups.push(p);
    return p;
  }
  const windowObj = {
    __subxSigninHost: null,
    open(url, name) {
      browser.openCalls.push({ url: url == null ? '' : String(url), name: name == null ? '' : String(name) });
      if (browser.blockAll) return null;
      if (name && name !== '_blank' && browser.byName[name] && !browser.byName[name].closed) {
        const existing = browser.byName[name];
        existing.navigatedTo = url ? String(url) : 'about:blank';
        existing.reused = (existing.reused || 0) + 1;
        return existing;
      }
      browser.realOpens++;
      if (browser.inTap) browser.opensDuringTap++;
      const p = makePopup();
      if (url) p.navigatedTo = String(url);
      if (name && name !== '_blank') browser.byName[name] = p;
      return p;
    },
    addEventListener() {}, removeEventListener() {}
  };
  const calls = { popup: 0, redirect: 0, sdkOpenReturned: [] };
  // Firebase compat 10.12.2 model: signInWithPopup returns at once, but the SDK's
  // window.open() runs only after async resolver init + App Check token awaits.
  function delayedSdkOpen() {
    if (opts.sdkNeverOpens) return new Promise(() => {});
    return new Promise((resolve) => setTimeout(resolve, 5)).then(() => {
      browser.sdkSawDuringTap = browser.inTap;
      const w = windowObj.open(HANDLER, '1234567890', 'width=500,height=600');
      calls.sdkOpenReturned.push(w);
      if (!w) return Promise.reject({ code: 'auth/popup-blocked' });
      // hangAfterOpen: popup handed to Firebase, user has not finished sign-in yet.
      if (opts.hangAfterOpen) return new Promise(() => {});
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
    console, Promise, Error, Array, Set, Date, String, URL,
    setTimeout(fn, ms) {
      // Let the hard-restore timeout (>= 5000 ms) be fired manually by tests.
      if (opts.manualLongTimers && ms >= 5000) {
        const id = { long: true, fn, ms, cleared: false };
        longTimers.push(id);
        return id;
      }
      return setTimeout(fn, ms);
    },
    clearTimeout(id) {
      if (id && id.long) { id.cleared = true; return; }
      clearTimeout(id);
    }
  };
  const longTimers = [];
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(root, rel), 'utf8'), ctx, { filename: rel });
  assert.ok(installed, rel + ': factory-signin.js installed');
  // Model a tap: inTap is true only while the click dispatch is on the stack.
  function tap(fn) {
    browser.inTap = true;
    try { fn(); } finally { browser.inTap = false; }
  }
  return { els, panel, loginErr, browser, calls, api: installed, windowObj, tap, fbAuthRef: fbAuth, longTimers };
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
    const i = src.indexOf('var releaseReservedPopup = reserveGooglePopupForTap(attempt);');
    const j = src.indexOf('popupPromise = fbAuth.signInWithPopup(provider);');
    assert.ok(i > 0 && j > i, rel + ': reserveGooglePopupForTap() runs before signInWithPopup');
    assert.ok(!/\bawait\b/.test(src.slice(i, j)), rel + ': no await between reservation and signInWithPopup');
    const h = src.indexOf('function reserveGooglePopupForTap(attempt)');
    const body = src.slice(h, src.indexOf('\n  }\n', h));
    assert.ok(/w\.open\('', popupName\)/.test(body) && /var popupName = 'subx-google-signin-' \+ \(\+\+googlePopupSeq\);/.test(body), rel + ': reservation calls window.open directly with a unique window name');
    assert.ok(!/\bawait\b|\.then\(|Promise/.test(body), rel + ': reservation helper is fully synchronous (no await/then/Promise)');
    assert.ok(body.indexOf("w.open('', popupName)") < body.indexOf('setTimeout('), rel + ': reservation window.open runs before the hard-restore timer is scheduled');
    assert.ok(!/noopener/.test(body), rel + ': reserved popup keeps window.opener for Firebase postMessage');
  }

  // 7. Aegis K1 must-fix: second tap while the first Google popup attempt is in
  //    flight must not blank/navigate the live Firebase popup, must not open a
  //    second reservation, and an unrelated window.open() must open its own window.
  {
    const t = setup(rel, { hangAfterOpen: true });
    const origOpen = t.windowObj.open;
    t.tap(() => t.api.onGoogleClick());
    await new Promise((r) => setTimeout(r, 20)); // Firebase hand-off happens
    const first = t.browser.popups[0];
    assert.strictEqual(t.calls.sdkOpenReturned[0], first, rel + ': first attempt handed the reserved popup to Firebase');
    assert.strictEqual(first.navigatedTo, HANDLER, rel + ': first popup is at the Firebase handler URL');
    assert.strictEqual(t.windowObj.open, origOpen, rel + ': window.open restored after hand-off');
    assert.strictEqual(t.els['cv-google-login'].disabled, true, rel + ': Google button disabled while attempt in flight');
    const opensBefore = t.browser.realOpens;
    const popupsBefore = t.browser.popups.length;
    t.tap(() => t.api.onGoogleClick()); // second tap while in flight
    assert.strictEqual(t.calls.popup, 1, rel + ': second tap while in flight does not start another signInWithPopup');
    assert.strictEqual(t.browser.popups.length, popupsBefore, rel + ': (b) second tap opens no second reservation');
    assert.strictEqual(first.reused || 0, 0, rel + ': second tap does not reuse the first popup by name');
    const other = t.windowObj.open('https://example.org/x');
    assert.ok(other && other !== first, rel + ': (c) unrelated window.open opens its own separate window via the real window.open');
    assert.strictEqual(other.navigatedTo, 'https://example.org/x', rel + ': unrelated window carries its own URL');
    assert.strictEqual(t.browser.realOpens, opensBefore + 1, rel + ': unrelated window.open created exactly one new window');
    assert.strictEqual(first.navigatedTo, HANDLER, rel + ': (a) first popup is NOT blanked or navigated away');
    assert.strictEqual(first.closed, false, rel + ': first popup stays open for Google sign-in');
    assert.ok(first.focused >= 1, rel + ': second tap focuses the in-flight popup');
  }

  // 7b. Unique window names: after an attempt settles, a later attempt uses a new name.
  {
    const t = setup(rel);
    t.tap(() => t.api.onGoogleClick());
    await settle();
    t.tap(() => t.api.onGoogleClick());
    await settle();
    const names = t.browser.openCalls.filter((c) => c.url === '').map((c) => c.name);
    assert.strictEqual(names.length, 2, rel + ': two reservations made');
    assert.ok(/^subx-google-signin-\d+$/.test(names[0]) && /^subx-google-signin-\d+$/.test(names[1]), rel + ': reservations use subx-google-signin-<seq> names, got ' + names.join(','));
    assert.notStrictEqual(names[0], names[1], rel + ': each reservation uses a unique window name');
    assert.strictEqual(t.els['cv-google-login'].disabled, false, rel + ': Google button re-enabled after settle');
  }

  // 8. URL allowlist: while the shim is armed, an unrelated window.open() passes
  //    straight through to the original window.open and the reserved popup is
  //    still handed to the later Firebase handler call.
  {
    const t = setup(rel, { sdkNeverOpens: true });
    t.tap(() => t.api.onGoogleClick());
    const reserved = t.browser.popups[0];
    assert.strictEqual(t.browser.opensDuringTap, 1, rel + ': reservation made in the tap');
    assert.notStrictEqual(t.windowObj.open, reserved, rel + ': sanity');
    const armed = t.windowObj.open;
    for (const bad of ['https://example.org/other', 'javascript:alert(1)', '/__/auth/handler', '', 'http://subx-skins.firebaseapp.com/__/auth/handler', 'https://evil.example/__/auth/handler?x=1', 'https://subx-skins.firebaseapp.com/__/auth/iframe']) {
      const w = t.windowObj.open(bad, '_blank');
      assert.ok(w && w !== reserved, rel + ': unrelated window.open(' + JSON.stringify(bad) + ') passes through to the original window.open');
      assert.strictEqual(reserved.navigatedTo, null, rel + ': reserved popup untouched by unrelated window.open(' + JSON.stringify(bad) + ')');
      assert.strictEqual(reserved.closed, false, rel + ': reserved popup still open');
      assert.strictEqual(t.windowObj.open, armed, rel + ': shim stays armed after unrelated window.open');
    }
    const sdkWin = t.windowObj.open(HANDLER, '1234567890', 'width=500,height=600');
    assert.strictEqual(sdkWin, reserved, rel + ': Firebase handler call still receives the reserved popup');
    assert.strictEqual(reserved.navigatedTo, HANDLER, rel + ': reserved popup navigated to the handler');
  }

  // 9. Hard restore timeout: Firebase hangs without calling window.open or
  //    settling; after 5 s window.open is restored, the unused blank popup is
  //    closed, and the in-flight guard is cleared.
  {
    const t = setup(rel, { sdkNeverOpens: true, manualLongTimers: true });
    const origOpen = t.windowObj.open;
    t.tap(() => t.api.onGoogleClick());
    const reserved = t.browser.popups[0];
    assert.notStrictEqual(t.windowObj.open, origOpen, rel + ': shim armed');
    const timers = t.longTimers.filter((x) => !x.cleared);
    assert.strictEqual(timers.length, 1, rel + ': exactly one hard restore timer armed');
    assert.ok(timers[0].ms <= 15000 && timers[0].ms >= 1000, rel + ': hard timeout is a few seconds');
    timers[0].fn();
    assert.strictEqual(t.windowObj.open, origOpen, rel + ': window.open restored after hard timeout');
    assert.strictEqual(reserved.closed, true, rel + ': unused blank popup closed after hard timeout');
    assert.strictEqual(t.els['cv-google-login'].disabled, false, rel + ': Google button re-enabled after hard timeout');
    const before = t.browser.popups.length;
    t.tap(() => t.api.onGoogleClick());
    assert.strictEqual(t.calls.popup, 2, rel + ': in-flight guard cleared, a new tap can start Google sign-in');
    assert.strictEqual(t.browser.popups.length, before + 1, rel + ': new tap reserves a fresh popup');
    const later = t.windowObj.open('https://example.org/share');
    assert.ok(later && later !== t.browser.popups[before], rel + ': later unrelated window.open is not captured after timeout');
  }

  // 9b. Hard timer is cleared when Firebase hands off (never closes the live popup).
  {
    const t = setup(rel, { hangAfterOpen: true, manualLongTimers: true });
    t.tap(() => t.api.onGoogleClick());
    await new Promise((r) => setTimeout(r, 20));
    assert.strictEqual(t.longTimers.length, 1, rel + ': hard timer armed');
    assert.strictEqual(t.longTimers[0].cleared, true, rel + ': hard timer cleared on hand-off');
    t.longTimers[0].fn();
    assert.strictEqual(t.browser.popups[0].closed, false, rel + ': handed-off popup is never closed by the timeout');
  }
  console.log('ok  ', rel);
}
console.log('ios_google_popup_gesture: ok (popup reserved synchronously in the tap for Continue with Google and Try Google again; blocked sheet and no-redirect invariants hold)');
