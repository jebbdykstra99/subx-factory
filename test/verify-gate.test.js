// EMAIL VERIFY GATE (2026-12-06): client half of rules_unverified_write_denied.
// Loads factory/factory-signin.js in a vm sandbox (no network, no Firebase) and checks:
//  - verify-link continueUrl only for https subx.it and every rooms.json domain, nothing else;
//  - VERIFY_HOSTS lists exactly subx.it + every rooms.json domain (a new room must be added here);
//  - resend is throttled to 3 per rolling hour;
//  - Google sign-ins count as verified, unverified email/password does not.
import fs from 'fs';
import vm from 'vm';
import path from 'path';
import assert from 'assert';
import { fileURLToPath } from 'url';
const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const src = fs.readFileSync(path.join(root, 'factory/factory-signin.js'), 'utf8');
let fails = 0;
function t(name, fn) { try { fn(); console.log('PASS ' + name); } catch (e) { fails++; console.log('FAIL ' + name + ' :: ' + e.message); } }
function load() {
  const store = {};
  const ls = { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: (k) => { delete store[k]; } };
  const win = { __subxVerifyTest: {}, location: { hostname: 'subx.it', protocol: 'https:' } };
  win.__subxSigninHost = { install: () => {}, fbAuth: null };
  const ctx = { window: win, localStorage: ls, sessionStorage: ls, console, setTimeout: () => 0, document: {} };
  vm.createContext(ctx);
  vm.runInContext(src, ctx);
  return { api: win.__subxVerifyTest.api, store };
}
const { api, store } = load();
t('test hook installed', () => assert.ok(api && typeof api.verifyContinueSettings === 'function'));
const rooms = JSON.parse(fs.readFileSync(path.join(root, 'rooms.json'), 'utf8')).rooms.map((r) => r.domain.toLowerCase());
t('VERIFY_HOSTS == subx.it + every rooms.json domain', () => {
  const want = ['subx.it'].concat(rooms).sort();
  assert.deepStrictEqual(Array.from(api.VERIFY_HOSTS).slice().sort(), want);
});
const cs = (hostname, protocol = 'https:') => api.verifyContinueSettings({ hostname, protocol });
t('subx.it gets https continueUrl', () => assert.strictEqual(cs('subx.it').url, 'https://subx.it/'));
t('www.gpchat.com allowed, keeps its own host', () => assert.strictEqual(cs('www.gpchat.com').url, 'https://www.gpchat.com/'));
for (const d of rooms) t('room ' + d + ' allowed', () => assert.ok(cs(d)));
t('http denied', () => assert.strictEqual(cs('subx.it', 'http:'), null));
t('unknown host denied', () => assert.strictEqual(cs('evil.example'), null));
t('lookalike suffix denied', () => assert.strictEqual(cs('subx.it.evil.example'), null));
t('lookalike prefix denied', () => assert.strictEqual(cs('notgpchat.com'), null));
t('firebaseapp preview host denied', () => assert.strictEqual(cs('subx-skins.web.app'), null));
let sent = 0;
const user = { sendEmailVerification: () => { sent++; return Promise.resolve(); } };
const results = [];
for (let i = 0; i < 4; i++) results.push(api.sendVerify(user).then(() => 'ok', (e) => e.code));
Promise.all(results).then((r) => {
  t('resend throttle: 3 sends then subx/verify-throttled', () => { assert.deepStrictEqual(r, ['ok', 'ok', 'ok', 'subx/verify-throttled']); assert.strictEqual(sent, 3); });
  t('sends older than 1 hour drop out of the window', () => {
    store['subx.verifySends'] = JSON.stringify([Date.now() - 61 * 60 * 1000, Date.now() - 2 * 60 * 1000]);
    return api.sendVerify(user);
  });
  t('Google provider counts as verified', () => assert.strictEqual(api.isVerifiedUser({ emailVerified: false, providerData: [{ providerId: 'google.com' }] }), true));
  t('unverified password user is not verified', () => assert.strictEqual(api.isVerifiedUser({ emailVerified: false, providerData: [{ providerId: 'password' }] }), false));
  t('verified password user is verified', () => assert.strictEqual(api.isVerifiedUser({ emailVerified: true, providerData: [{ providerId: 'password' }] }), true));
  t('signed-out is not verified', () => assert.strictEqual(api.isVerifiedUser(null), false));
  console.log(fails ? `\n${fails} FAILED` : '\nverify-gate client: ALL PASS');
  process.exit(fails ? 1 : 0);
});
