// Storage rules tests (local emulators only, demo-* project; never touches prod).
// Run: npm run test:storage            (proposed: room list from config/allowedSites, uploads-off rooms denied)
//      npm run test:storage:baseline   (box copy of deployed rules: hardcoded 15-room list, no uploads-off list)
// The proposed factorySiteId() reads Firestore (cross-service), so both emulators run and the allowlist is seeded.
import { initializeTestEnvironment, assertSucceeds, assertFails } from '@firebase/rules-unit-testing';
import fs from 'fs';
import { allowedDocs, seedAllowed, clearAllowed } from './seed_allowed.mjs';
const BASELINE = process.env.MODE === 'baseline';
const FS_DENY = "rules_version = '2';\nservice cloud.firestore { match /databases/{database}/documents { match /{p=**} { allow read, write: if false; } } }\n";
const env = await initializeTestEnvironment({ projectId: 'demo-subx-storage',
  firestore: { rules: FS_DENY, host: '127.0.0.1', port: 8080 },
  storage: { rules: fs.readFileSync(process.env.RULES, 'utf8'), host: '127.0.0.1', port: 9199 } });
const st = (uid, verified = true) => env.authenticatedContext(uid, { email_verified: verified, email: uid + '@x.com' }).storage();
const bytes = (n) => new Uint8Array(n);
const MB = 1024 * 1024;
const DOCS = allowedDocs();
// Canonical room siteIds (each room's site.json siteId) from the seed plan: 22 rooms.
const ROOMS = DOCS.filter((d) => d.source === 'rooms.json').map((d) => d.siteId);
const ALIASES = DOCS.filter((d) => d.source === 'alias').map((d) => d.siteId);
// Baseline (deployed box copy) hardcodes 15 rooms and has no uploads-off list.
const BASE15 = ['samochat', 'bartchat', '415chat', 'gpchat', '27chat', '808chat', 'buffettchat', 'gaichat', 'popechat', 'recruitchat',
  'booze', 'buffet', 'boyfriend', 'cia', 'cobra'];
// Proposed uploads-off rooms (uploadsAllowed() in storage.rules.proposed; unchanged by the allowlist PR).
const NO_UPLOADS = ['gpchat', '311chat', 'booze', 'popechat', 'faachat', 'upsetchat'];
const canUpload = (sid) => (BASELINE ? BASE15.includes(sid) : !NO_UPLOADS.includes(sid));
const results = []; let failN = 0;
async function t(name, p) { try { await p; results.push('PASS ' + name); } catch (e) { failN++; results.push('FAIL ' + name + ' :: ' + String(e.message || e).slice(0, 160)); } }
const up = (s, path, n, type) => s.ref(path).put(bytes(n), { contentType: type });
const setSite = (sid, data) => env.withSecurityRulesDisabled((c) => c.firestore().doc('config/allowedSites/sites/' + sid).set(data));

await env.clearFirestore();
await env.clearStorage();
await seedAllowed(env, DOCS);
if (ROOMS.length !== 22) { failN++; results.push('FAIL seed plan has ' + ROOMS.length + ' canonical rooms, expected 22'); }

for (const sid of ROOMS) {
  const ok = canUpload(sid);
  await t(`post image ${sid} ${ok ? 'ok' : 'denied'}`, (ok ? assertSucceeds : assertFails)(up(st('u1'), `posts/${sid}/u1/1.jpg`, 1000, 'image/jpeg')));
  await t(`story video ${sid} ${ok ? 'ok' : 'denied'}`, (ok ? assertSucceeds : assertFails)(up(st('u1'), `stories/${sid}/u1/s1.mp4`, 1000, 'video/mp4')));
}
for (const sid of ROOMS) {
  await t(`${sid}: 5 MB post image denied`, assertFails(up(st('u2'), `posts/${sid}/u2/big.jpg`, 5 * MB, 'image/jpeg')));
  await t(`${sid}: non-image post denied`, assertFails(up(st('u2'), `posts/${sid}/u2/x.html`, 100, 'text/html')));
  await t(`${sid}: upload into another uid folder denied`, assertFails(up(st('u2'), `posts/${sid}/u3/1.jpg`, 100, 'image/png')));
  await t(`${sid}: unverified email post image denied`, assertFails(up(st('u4', false), `posts/${sid}/u4/1.jpg`, 100, 'image/png')));
  await t(`${sid}: signed-out upload denied`, assertFails(env.unauthenticatedContext().storage().ref(`posts/${sid}/u5/1.jpg`).put(bytes(10), { contentType: 'image/png' })));
  await t(`${sid}: 8 MB story denied`, assertFails(up(st('u2'), `stories/${sid}/u2/big.mp4`, 8 * MB, 'video/mp4')));
}
await t('unknown room denied', assertFails(up(st('u1'), 'posts/notarealsite/u1/1.jpg', 100, 'image/png')));
for (const a of ALIASES) {
  await t(`short alias "${a}" denied in storage (rooms upload with the full siteId)`, assertFails(up(st('u1'), `posts/${a}/u1/1.jpg`, 100, 'image/png')));
}
await t("hub id 'subx' upload denied", assertFails(up(st('u1'), 'posts/subx/u1/1.jpg', 100, 'image/png')));
await t('public read of a post image ok', assertSucceeds(env.unauthenticatedContext().storage().ref('posts/27chat/u1/1.jpg').getMetadata()));
await t('own file delete ok', assertSucceeds(st('u1').ref('posts/27chat/u1/1.jpg').delete()));
if (!BASELINE) {
  // EMAIL VERIFY GATE (rules_unverified_write_denied): stories and deletes need a verified email or Google too.
  await t('verify gate: unverified story upload denied', assertFails(up(st('u6', false), 'stories/samochat/u6/s1.mp4', 100, 'video/mp4')));
  await t('verify gate: verified story upload ok', assertSucceeds(up(st('u7'), 'stories/samochat/u7/s1.mp4', 100, 'video/mp4')));
  await t('verify gate: Google sign-in post image ok', assertSucceeds(up(env.authenticatedContext('u8', { firebase: { sign_in_provider: 'google.com' } }).storage(), 'posts/27chat/u8/1.jpg', 100, 'image/png')));
  await t('verify gate: unverified own file delete denied', assertFails(st('u7', false).ref('stories/samochat/u7/s1.mp4').delete()));
}

if (!BASELINE) {
  // Allowlist behavior (proposed only): fail closed on a missing or disabled doc.
  await setSite('27chat', { siteId: '27chat', allowed: false, canonical: '27chat', source: 'rooms.json' });
  await t('allowlist: allowed false denies upload', assertFails(up(st('u1'), 'posts/27chat/u1/2.jpg', 100, 'image/png')));
  await setSite('27chat', { siteId: '27chat', canonical: '27chat', source: 'rooms.json' });
  await t('allowlist: missing allowed field denies upload', assertFails(up(st('u1'), 'posts/27chat/u1/3.jpg', 100, 'image/png')));
  await setSite('newroom', { siteId: 'newroom', allowed: true, canonical: 'newroom', source: 'rooms.json' });
  await t('allowlist: a newly seeded room uploads with no rules change', assertSucceeds(up(st('u1'), 'posts/newroom/u1/1.jpg', 100, 'image/png')));
  await clearAllowed(env, DOCS);
  await t('allowlist: missing config docs fail closed (27chat)', assertFails(up(st('u1'), 'posts/27chat/u1/4.jpg', 100, 'image/png')));
  await t('allowlist: missing config docs fail closed (samochat story)', assertFails(up(st('u1'), 'stories/samochat/u1/s2.mp4', 100, 'video/mp4')));
  await seedAllowed(env, DOCS);
  await t('allowlist: re-seeded room uploads again', assertSucceeds(up(st('u1'), 'posts/27chat/u1/5.jpg', 100, 'image/png')));
}
console.log(results.join('\n'));
console.log(`\n${results.length - failN}/${results.length} pass (${BASELINE ? 'BASELINE' : 'PROPOSED'})`);
await env.cleanup();
process.exit(failN ? 1 : 0);
