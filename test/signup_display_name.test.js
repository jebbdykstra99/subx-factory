#!/usr/bin/env node
// Email sign-up must keep the typed Display Name. onAuthStateChanged fires
// applyFbUser before onRegister's ensurePublicProfile runs; without a pending
// name, memberIdentity mints "Fan NNNN" and persistMintedName wins the write.
// Offline; reads committed files and exercises the identity helpers.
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

assert.match(signinSrc, /window\.__subxPendingName = name/,
  'onRegister stashes the typed name on window.__subxPendingName before createUser');
assert.ok(
  signinSrc.indexOf("window.__subxPendingName = name") < signinSrc.indexOf('createUserWithEmailAndPassword'),
  'the pending-name stash is before createUserWithEmailAndPassword'
);
assert.match(signinSrc, /window\.__subxPendingName = ''/,
  'onRegister clears the pending name if createUser fails');

assert.match(factorySrc, /memberIdentity\(user, window\.__subxPendingName\)/,
  'applyFbUser passes window.__subxPendingName into memberIdentity');
assert.match(factorySrc, /window\.__subxPendingName = '';/,
  'applyFbUser clears the pending name after reading it');

assert.ok(hubFactory.includes('memberIdentity(user, window.__subxPendingName)'),
  'hub fork applyFbUser also consumes the pending name');
assert.ok(
  hubSignin.includes('window.__subxPendingName = name') &&
    hubSignin.indexOf("window.__subxPendingName = name") < hubSignin.indexOf('createUserWithEmailAndPassword'),
  'hub fork onRegister stashes the typed name before createUser'
);

// Evaluate the identity helpers in a sandbox (same logic applyFbUser uses).
const start = factorySrc.indexOf('  function handleFromName(');
const end = factorySrc.indexOf('  function authorForWrite(');
assert.ok(start > 0 && end > start, 'found handleFromName..memberIdentity in factory.js');
const store = {};
const context = {
  window: {},
  HANDLE_EXACT: { mod: 1, mods: 1, staff: 1, support: 1, steward: 1, system: 1, root: 1, team: 1 },
  localStorage: {
    getItem: (k) => (Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
  },
  fourDigits: () => '4182',
  nameOk: function (n) {
    if (typeof n !== 'string') return false;
    const s = n.trim();
    if (!s || s.length > 50) return false;
    if (/\b(admin|administrator|moderator|mod team|official|staff|support team|steward)\b/i.test(s)) return false;
    return true;
  },
  handleOk: function (h) {
    return typeof h === 'string' && /^[a-z0-9_]{1,15}$/.test(h) && !this.HANDLE_EXACT[h];
  },
};
// handleOk references HANDLE_EXACT on this; bind a copy that uses the sandbox const
context.handleOk = function (h) {
  return typeof h === 'string'
    && /^[a-z0-9_]{1,15}$/.test(h)
    && !context.HANDLE_EXACT[h]
    && !/^(admin|moderator|official|subx|jebb)/.test(h);
};
vm.createContext(context);
vm.runInContext(factorySrc.slice(start, end), context);

const typed = 'QA Test 1206';
const user = { uid: 'uid-qa-1206', displayName: '', email: 'qa1206@example.com' };

// The bug: no pending name, empty Auth displayName -> minted Fan name.
const minted = context.memberIdentity(user);
assert.equal(minted.name, 'Fan 4182');
assert.equal(minted.handle, 'fan4182');
assert.equal(minted.minted, true);

// The fix: applyFbUser reads and clears the pending typed name.
context.window.__subxPendingName = typed;
const pending = context.window.__subxPendingName;
context.window.__subxPendingName = '';
const kept = context.memberIdentity(user, pending);
assert.equal(kept.name, typed);
assert.equal(kept.handle, 'qatest1206');
assert.equal(kept.minted, false);
assert.equal(context.window.__subxPendingName, '');

// After the pending name is consumed, a later applyFbUser without displayName
// must not still see it (would leak onto a different account).
const later = context.memberIdentity({ uid: 'uid-other', displayName: '', email: 'other@example.com' }, context.window.__subxPendingName);
assert.equal(later.minted, true);
assert.match(later.name, /^Fan /);

console.log('ok   signup_display_name');
