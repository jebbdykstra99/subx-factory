#!/usr/bin/env node
// Email sign-up must keep a valid typed Display Name, and must not honor a
// reserved one. onAuthStateChanged fires applyFbUser before onRegister's
// ensurePublicProfile; the typed name is stashed in a factory.js closure (_pn)
// via host.setPendingName. applyFbUser reads it, clears it immediately, and
// passes it to memberIdentity only if nameOk(pend) is true; otherwise it
// falls back to Fan NNNN. Offline; reads committed files and exercises the
// identity helpers.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const factorySrc = fs.readFileSync(path.join(root, 'factory/factory.js'), 'utf8');
const signinSrc = fs.readFileSync(path.join(root, 'factory/factory-signin.js'), 'utf8');
const hubSignin = fs.readFileSync(path.join(root, 'hub/site/shell/v1.2.10/factory-signin.js'), 'utf8');
const hubFactory = fs.readFileSync(path.join(root, 'hub/site/shell/v1.2.10/factory.js'), 'utf8');
const v10 = fs.readFileSync(path.join(root, 'shell/v1.2.10/factory.js'), 'utf8');
const v12 = fs.readFileSync(path.join(root, 'shell/v1.2.12/factory.js'), 'utf8');

for (const [label, src] of [
  ['factory/factory.js', factorySrc],
  ['shell/v1.2.12/factory.js', v12],
  ['shell/v1.2.10/factory.js', v10],
  ['hub fork factory.js', hubFactory],
]) {
  assert.ok(!src.includes('__subxPendingName'), label + ' does not use a window pending-name global');
  assert.ok(src.includes("signinApi=null,signinP=null,_pn=''"), label + ' keeps the pending name in closure _pn');
  assert.ok(src.includes('setPendingName:function(n){_pn=n||\'\'}'), label + ' exposes host.setPendingName');
  assert.ok(
    src.includes("var p=_pn;_pn='';var idn=memberIdentity(user,nameOk(p)?p:'')"),
    label + ' applyFbUser clears _pn immediately and passes the name only if nameOk(p)'
  );
  const takeAt = src.indexOf("var p=_pn;_pn='';");
  const idnAt = src.indexOf("var idn=memberIdentity(user,nameOk(p)?p:'')");
  assert.ok(takeAt >= 0 && idnAt > takeAt, label + ' clears _pn before memberIdentity');
}

assert.ok(
  signinSrc.includes('host.setPendingName(name)') &&
    signinSrc.indexOf('host.setPendingName(name)') < signinSrc.indexOf('createUserWithEmailAndPassword'),
  'onRegister stashes the typed name via host.setPendingName before createUser'
);
assert.ok(signinSrc.includes("host.setPendingName('')"), 'onRegister clears the pending name if createUser fails');
assert.ok(!signinSrc.includes('__subxPendingName'), 'factory-signin.js does not use a window pending-name global');
assert.ok(
  hubSignin.includes('host.setPendingName(name)') &&
    hubSignin.indexOf('host.setPendingName(name)') < hubSignin.indexOf('createUserWithEmailAndPassword'),
  'hub fork onRegister stashes the typed name via host.setPendingName before createUser'
);

// Evaluate the identity helpers (including the real nameOk) in a sandbox.
const start = factorySrc.indexOf('  function nameOk(');
const end = factorySrc.indexOf('  function authorForWrite(');
assert.ok(start > 0 && end > start, 'found nameOk..memberIdentity in factory.js');
const store = {};
const context = {
  window: {},
  HANDLE_EXACT: { mod: 1, mods: 1, staff: 1, support: 1, steward: 1, system: 1, root: 1, team: 1 },
  localStorage: {
    getItem: (k) => (Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
  },
  fourDigits: () => '4182',
};
context.handleOk = function (h) {
  return typeof h === 'string'
    && /^[a-z0-9_]{1,15}$/.test(h)
    && !context.HANDLE_EXACT[h]
    && !/^(admin|moderator|official|subx|jebb)/.test(h);
};
vm.createContext(context);
vm.runInContext(factorySrc.slice(start, end), context);
// factory.js defines fourDigits in this slice; restore the stub so Fan names are stable.
context.fourDigits = () => '4182';
assert.equal(typeof context.nameOk, 'function');
assert.equal(typeof context.memberIdentity, 'function');
assert.equal(context.nameOk('QA Test 1206'), true);
assert.equal(context.nameOk('SubX Admin'), false);

function applyPending(user, pending) {
  // Same order as applyFbUser: read, clear immediately, validate, then memberIdentity.
  let _pn = pending;
  const p = _pn;
  _pn = '';
  const idn = context.memberIdentity(user, context.nameOk(p) ? p : '');
  return { idn, leftover: _pn };
}

const typedUser = { uid: 'uid-qa-1206', displayName: '', email: 'qa1206@example.com' };

// Valid typed name is kept, not minted.
const kept = applyPending(typedUser, 'QA Test 1206');
assert.equal(kept.idn.name, 'QA Test 1206');
assert.equal(kept.idn.handle, 'qatest1206');
assert.equal(kept.idn.minted, false);
assert.equal(kept.leftover, '');

// Reserved typed name (nameOk rejects) falls back to Fan NNNN.
const reserved = applyPending({ uid: 'uid-reserved', displayName: '', email: 'res@example.com' }, 'SubX Admin');
assert.equal(context.nameOk('SubX Admin'), false);
assert.equal(reserved.idn.name, 'Fan 4182');
assert.equal(reserved.idn.handle, 'fan4182');
assert.equal(reserved.idn.minted, true);
assert.equal(reserved.leftover, '');

// No pending name, empty Auth displayName -> minted Fan name (the original race).
const minted = context.memberIdentity(typedUser);
assert.equal(minted.name, 'Fan 4182');
assert.equal(minted.handle, 'fan4182');
assert.equal(minted.minted, true);

// ---- Sign-up display-name guard (onRegister in factory-signin.js) ----
// Runs the real onRegister from every shipped copy against a fake host + fake DOM (no network, no Firebase),
// using the real nameOk from factory.js. Rules:
//  - the typed name has zero-width/invisible characters (U+200B-U+200D, U+2060, U+FEFF) stripped, then is trimmed;
//  - if nothing is left (empty, spaces, tab, NBSP, zero-width-only) sign-up stops with "Enter a display name." and no account is created;
//  - a name with an embedded zero-width character that still has visible text is CLEANED and accepted: "Ja\u200bne Doe" is stored
//    as "Jane Doe"; the cleaned name is what nameOk checks, so "ad\u200bmin" is rejected as reserved, not smuggled past nameOk.
async function runRegister(src, typed) {
  const els = {};
  const mk = (id) => (els[id] = {
    id, value: '', checked: false, textContent: '', style: {}, parentNode: null,
    classList: { s: new Set(), add(c) { this.s.add(c); }, remove(c) { this.s.delete(c); }, contains(c) { return this.s.has(c); } },
    appendChild() {}, setAttribute() {}, addEventListener() {},
  });
  ['cv-reg-name', 'cv-reg-email', 'cv-reg-pw', 'cv-reg-age', 'cv-reg-err', 'cv-login-email', 'cv-login-pw', 'cv-login-err'].forEach(mk);
  const calls = { create: 0, pending: [], profile: [], signIn: 0 };
  const host = {
    fbAuth: {
      createUserWithEmailAndPassword() { calls.create++; return Promise.resolve({ user: { sendEmailVerification: () => Promise.resolve() } }); },
      signInWithEmailAndPassword() { calls.signIn++; return Promise.resolve({}); },
    },
    authPersistPromise: Promise.resolve(), ACC_CLOSED: 'closed', ADMIN_UID: 'x',
    accountsOpen: () => true, ageGateMessage: () => 'age', isLiveUser: () => false, closeAuth() {},
    runWithAuth: (e, fn) => fn(), markAuthLand() {}, composeErr() {}, setAuthOpenWhenReady() {},
    setPendingName: (n) => calls.pending.push(n),
    nameOk: (n) => context.nameOk(n),
    ensurePublicProfile: (u, n) => { calls.profile.push(n); return Promise.resolve(); },
    fbDb: {}, install(o) { host._api = o; },
  };
  const sandbox = {
    window: { __subxSigninHost: host, addEventListener() {}, removeEventListener() {}, location: { href: 'http://x/', search: '' } },
    document: { getElementById: (id) => els[id] || null, createElement: () => mk('_' + Math.random()), querySelector: () => null, querySelectorAll: () => [], addEventListener() {}, body: { appendChild() {} } },
    sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    firebase: { firestore: { FieldValue: { serverTimestamp: () => 'ts' } }, auth: { GoogleAuthProvider: function () {} } },
    console, setTimeout, clearTimeout, navigator: { userAgent: 'test' },
  };
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox);
  assert.ok(host._api && typeof host._api.onRegister === 'function', 'factory-signin installs onRegister');
  els['cv-reg-name'].value = typed;
  els['cv-reg-email'].value = 'qa@example.invalid';
  els['cv-reg-pw'].value = 'secret12';
  els['cv-reg-age'].checked = true;
  host._api.onRegister();
  await new Promise((r) => setTimeout(r, 10));
  const err = els['cv-reg-err'];
  return { created: calls.create > 0, shown: err.classList.contains('show'), msg: err.textContent, pending: calls.pending, profile: calls.profile };
}

const guardCopies = [
  ['factory/factory-signin.js', signinSrc],
  ['shell/v1.2.12/factory-signin.js', fs.readFileSync(path.join(root, 'shell/v1.2.12/factory-signin.js'), 'utf8')],
  ['shell/v1.2.10/factory-signin.js', fs.readFileSync(path.join(root, 'shell/v1.2.10/factory-signin.js'), 'utf8')],
  ['hub/site/shell/v1.2.10/factory-signin.js', hubSignin],
];
const blank = [
  ['empty', ''], ['spaces', '    '], ['tab', '\t'], ['newline', '\n'], ['NBSP', '\u00a0'],
  ['U+200B', '\u200b'], ['U+200C', '\u200c'], ['U+200D', '\u200d'], ['U+2060', '\u2060'], ['U+FEFF', '\ufeff'],
  ['zero-width mixed with spaces and NBSP', ' \u200b\u00a0\u200c\u2060\ufeff\u200d \t'],
];
for (const [label, src] of guardCopies) {
  for (const [what, typed] of blank) {
    const r = await runRegister(src, typed);
    assert.equal(r.created, false, label + ': ' + what + '-only name must not create an account');
    assert.equal(r.shown, true, label + ': ' + what + '-only name shows the inline error');
    assert.equal(r.msg, 'Enter a display name.', label + ': ' + what + ' error text');
    assert.deepEqual(r.pending, [], label + ': ' + what + ' never stashes a pending name');
  }
  for (const typed of ['admin', 'adm1n']) {
    const r = await runRegister(src, typed);
    assert.equal(context.nameOk(typed), false, 'nameOk still reserves ' + typed);
    assert.equal(r.created, false, label + ': reserved ' + typed + ' creates no account');
    assert.equal(r.msg, 'That display name is reserved.', label + ': reserved ' + typed + ' message');
  }
  // Zero-width characters cannot smuggle a reserved name past nameOk.
  for (const typed of ['ad\u200bmin', 'adm\u200d1n', '\ufeffadmin']) {
    const r = await runRegister(src, typed);
    assert.equal(r.created, false, label + ': zero-width-split reserved name creates no account');
    assert.equal(r.msg, 'That display name is reserved.', label + ': zero-width-split reserved name message');
  }
  // A normal name passes untouched.
  const ok = await runRegister(src, 'Jane Doe');
  assert.equal(ok.created, true, label + ': "Jane Doe" creates the account');
  assert.equal(ok.shown, false, label + ': "Jane Doe" shows no error');
  assert.deepEqual(ok.pending, ['Jane Doe'], label + ': "Jane Doe" stashed as typed');
  // Embedded zero-width characters with visible text: cleaned, then accepted.
  const emb = await runRegister(src, 'Ja\u200bne\u200d \u2060Doe\ufeff');
  assert.equal(emb.created, true, label + ': visible text with embedded zero-width characters is accepted');
  assert.deepEqual(emb.pending, ['Jane Doe'], label + ': embedded zero-width characters are stripped before the name is stashed');
  assert.deepEqual(emb.profile, ['Jane Doe'], label + ': the cleaned name is what ensurePublicProfile receives');
}

// ---- Aegis K1 must-fix: invisible/ignorable characters beyond zero-width ----
// The typed name is NFKC-normalised, every Default_Ignorable_Code_Point is removed (this already includes
// U+115F, U+1160 and U+3164), then trimmed. Each character below, alone, must be rejected as a blank name, and each one
// inserted inside "admin" or "adm1n" must be rejected as reserved. The existing cases above are kept.
const ignorable = [
  ['U+00AD', 0x00ad], ['U+180E', 0x180e],
  ['U+200B', 0x200b], ['U+200C', 0x200c], ['U+200D', 0x200d], ['U+200E', 0x200e], ['U+200F', 0x200f],
  ['U+2060', 0x2060], ['U+2061', 0x2061], ['U+2062', 0x2062], ['U+2063', 0x2063], ['U+2064', 0x2064],
  ['U+FEFF', 0xfeff], ['U+034F', 0x034f], ['U+115F', 0x115f], ['U+1160', 0x1160], ['U+3164', 0x3164],
];
for (const [label, src] of guardCopies) {
  for (const [what, cp] of ignorable) {
    const ch = String.fromCodePoint(cp);
    const r = await runRegister(src, ch);
    assert.equal(r.created, false, label + ': ' + what + '-only name must not create an account');
    assert.equal(r.shown, true, label + ': ' + what + '-only name shows the inline error');
    assert.equal(r.msg, 'Enter a display name.', label + ': ' + what + '-only error text');
    assert.deepEqual(r.pending, [], label + ': ' + what + '-only never stashes a pending name');
    for (const [word, split] of [['admin', 'ad' + ch + 'min'], ['adm1n', 'adm' + ch + '1n']]) {
      const s = await runRegister(src, split);
      assert.equal(s.created, false, label + ': ' + what + '-split reserved ' + word + ' creates no account');
      assert.equal(s.msg, 'That display name is reserved.', label + ': ' + what + '-split reserved ' + word + ' message');
      assert.deepEqual(s.pending, [], label + ': ' + what + '-split reserved ' + word + ' never stashes a pending name');
    }
  }
  // NFKC: compatibility forms of reserved names are folded before the reserved check.
  const fw = await runRegister(src, '\uff41\uff44\uff4d\uff49\uff4e');
  assert.equal(fw.created, false, label + ': fullwidth "admin" is rejected as reserved');
  assert.equal(fw.msg, 'That display name is reserved.', label + ': fullwidth "admin" message');
  // A normal name with accents/compatibility characters is stored NFKC-normalised but otherwise intact.
  const acc = await runRegister(src, 'Ren\u00e9e');
  assert.equal(acc.created, true, label + ': accented normal name is accepted');
  assert.deepEqual(acc.pending, ['Ren\u00e9e'], label + ': accented normal name kept');
}

// ---- Juno K2 note: joined emoji ----
// A U+200D is kept only when it joins emoji (the nearest character on each side, skipping emoji modifiers and
// variation selectors, is Extended_Pictographic). Every other U+200D is stripped, so "ad\u200Dmin" is still reserved.
for (const [label, src] of guardCopies) {
  const fam = '\u{1F468}\u200D\u{1F469}\u200D\u{1F467}';
  const f = await runRegister(src, fam);
  assert.equal(f.created, true, label + ': family emoji name is accepted');
  assert.deepEqual(f.pending, [fam], label + ': family emoji survives cleaning unchanged (pending name)');
  assert.deepEqual(f.profile, [fam], label + ': family emoji survives cleaning unchanged (public profile)');
  const skin = '\u{1F468}\u{1F3FB}\u200D\u{1F4BB}';
  const sk = await runRegister(src, skin);
  assert.deepEqual(sk.pending, [skin], label + ': skin-tone joined emoji survives cleaning unchanged');
  for (const typed of ['ad\u200Dmin', 'adm\u200D1n']) {
    const z = await runRegister(src, typed);
    assert.equal(z.created, false, label + ': U+200D-split reserved name creates no account');
    assert.equal(z.msg, 'That display name is reserved.', label + ': U+200D-split reserved name message');
  }
  const mix = await runRegister(src, 'Ja\u200Dne Doe');
  assert.deepEqual(mix.pending, ['Jane Doe'], label + ': U+200D between letters is stripped');
  const only = await runRegister(src, '\u200D\u200D');
  assert.equal(only.created, false, label + ': U+200D-only name is rejected as blank');
}

// ---- Round 5 (Aegis K1 + Juno K2) ----
// U+FE0F is kept only directly after an Extended_Pictographic character; U+2800 (braille blank) is dropped.
// The reserved check runs on a skeleton of the cleaned name with U+200D and U+FE0F removed; the stored
// display name keeps the cleaned form.
for (const [label, src] of guardCopies) {
  // "admin" wrapped in emoji with a ZWJ is rejected as reserved.
  for (const typed of ['\u{1F468}\u200Dadmin\u200D\u{1F469}', '\u{1F600}\u200Dadmin', 'admin\u200D\u{1F600}']) {
    const w = await runRegister(src, typed);
    assert.equal(w.created, false, label + ': admin wrapped in emoji with ZWJ creates no account');
    assert.equal(w.msg, 'That display name is reserved.', label + ': admin wrapped in emoji with ZWJ is reserved');
  }
  // "🏳️‍🌈 Jane" keeps its display form byte-identical.
  const flag = '\u{1F3F3}\uFE0F\u200D\u{1F308} Jane';
  const f = await runRegister(src, flag);
  assert.equal(f.created, true, label + ': rainbow-flag name is accepted');
  assert.deepEqual(f.pending, [flag], label + ': rainbow-flag name keeps its display form byte-identical (pending)');
  assert.deepEqual(f.profile, [flag], label + ': rainbow-flag name keeps its display form byte-identical (profile)');
  // A U+FE0F inside "admin" is rejected as reserved.
  for (const typed of ['ad\uFE0Fmin', 'adm\uFE0Fin', '\uFE0Fadmin']) {
    const v = await runRegister(src, typed);
    assert.equal(v.created, false, label + ': FE0F inside admin creates no account');
    assert.equal(v.msg, 'That display name is reserved.', label + ': FE0F inside admin is reserved');
  }
  // A lone U+FE0F is blank.
  const lone = await runRegister(src, '\uFE0F');
  assert.equal(lone.created, false, label + ': FE0F-only name is rejected as blank');
  // ❤️ keeps its FE0F.
  const heart = '\u2764\uFE0F';
  const h = await runRegister(src, heart);
  assert.equal(h.created, true, label + ': heart emoji name is accepted');
  assert.deepEqual(h.pending, [heart], label + ': heart emoji keeps its FE0F (pending)');
  assert.deepEqual(h.profile, [heart], label + ': heart emoji keeps its FE0F (profile)');
  // U+2800 (braille blank) only is rejected as blank; embedded U+2800 is dropped.
  for (const typed of ['\u2800', '\u2800\u2800', ' \u2800\u00a0']) {
    const b = await runRegister(src, typed);
    assert.equal(b.created, false, label + ': braille-blank-only name creates no account');
    assert.equal(b.msg, 'Enter a display name.', label + ': braille-blank-only name is rejected as blank');
  }
  const bb = await runRegister(src, 'ad\u2800min');
  assert.equal(bb.created, false, label + ': braille blank inside admin is reserved');
  const bn = await runRegister(src, 'Jane\u2800 Doe');
  assert.deepEqual(bn.pending, ['Jane Doe'], label + ': embedded braille blank is dropped');
}

console.log('ok   signup_display_name');
