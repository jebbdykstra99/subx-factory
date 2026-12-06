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

console.log('ok   signup_display_name');
