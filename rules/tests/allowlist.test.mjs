// ALLOWED SITES (2026-12-02): emulator tests for the room allowlist config/allowedSites/sites/{siteId}.
// Runs against rules/firestore.rules.proposed (npm run test:allowlist) and the hub-signin file
// (npm run test:allowlist:hub). Local emulator only, demo-* project id, no credentials.
import { initializeTestEnvironment, assertSucceeds, assertFails } from '@firebase/rules-unit-testing';
import firebase from 'firebase/compat/app';
import 'firebase/compat/firestore';
import fs from 'fs';
import { allowedDocs, seedAllowed, clearAllowed } from './seed_allowed.mjs';
const FV = firebase.firestore.FieldValue, TS = firebase.firestore.Timestamp;
const ADMIN = 'o774wL9hUVSi19EkDCgLqQomP8i2';
const HUB = process.env.VARIANT === 'hub';
const env = await initializeTestEnvironment({ projectId: 'demo-subx-allow',
  firestore: { rules: fs.readFileSync(process.env.RULES, 'utf8'), host: '127.0.0.1', port: 8080 } });
const db = (uid, verified = true) => env.authenticatedContext(uid, { email_verified: verified, email: uid + '@x.com' }).firestore();
const anon = () => env.unauthenticatedContext().firestore();
const results = []; let failN = 0;
async function t(name, p) { try { await p; results.push('PASS ' + name); } catch (e) { failN++; results.push('FAIL ' + name + ' :: ' + String(e.message || e).slice(0, 200)); } }
const utcDay = () => { const d = new Date(); return TS.fromDate(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()))); };
const post = (uid, site, extra = {}) => Object.assign({ siteId: site, parentId: null, authorUid: uid, authorName: 'Fan ' + uid,
  authorHandle: 'fan' + uid.toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 10), text: 'Hello room', likes: {}, likeCount: 0, replyCount: 0,
  nestSlug: '', createdAt: FV.serverTimestamp() }, extra);
async function guardedPost(d, uid, data) {
  const b = d.batch(); const ref = d.collection('posts').doc();
  b.set(ref, data);
  b.set(d.collection('rateLimits').doc(uid), { lastPostAt: FV.serverTimestamp(), day: utcDay(), dayCount: 1,
    burstStart: FV.serverTimestamp(), burstCount: 1 }, { merge: true });
  await b.commit(); return ref;
}
const setSite = (sid, data) => env.withSecurityRulesDisabled((c) => c.firestore().doc('config/allowedSites/sites/' + sid).set(data));
const DOCS = allowedDocs();

await env.clearFirestore();
const seeded = await seedAllowed(env, DOCS);
console.log('variant: ' + (HUB ? 'hub-signin' : 'proposed') + ', seeded ' + seeded.length + ' siteIds');
await t('A0 seed plan has 26 siteIds and no subx', seeded.length === 26 && !seeded.includes('subx') ? Promise.resolve() : Promise.reject(new Error(String(seeded.length))));

// 1. allowed siteId passes (canonical, short room id, alias, preview room)
await t('A1 allowed gpchat member post + throttle batch ok', assertSucceeds(guardedPost(db('u1'), 'u1', post('u1', 'gpchat'))));
await t('A1b allowed 27chat legacy post ok', assertSucceeds(db('u2').collection('posts').add(post('u2', '27chat'))));
await t('A1c short room siteId cobra post ok', assertSucceeds(db('u3').collection('posts').add(post('u3', 'cobra'))));
await t('A1d alias atm post ok (live short form)', assertSucceeds(db('u4').collection('posts').add(post('u4', 'atm'))));
await t('A1e preview room faachat profile ok', assertSucceeds(db('u5').doc('users/u5').set({ siteId: 'faachat', displayName: 'Pilot' })));
await t('A1f allowed report ok', assertSucceeds(db('u6').collection('reports').add({ siteId: 'samochat', postId: 'px', reporterUid: 'u6', reason: 'spam', createdAt: FV.serverTimestamp() })));
for (const d of DOCS) {
  await t('A1g every seeded siteId accepts a profile: ' + d.siteId, assertSucceeds(db('p' + d.siteId).doc('users/p' + d.siteId).set({ siteId: d.siteId, displayName: 'Fan' })));
}

// 2. unknown siteId denied
await t('A2 unknown siteId post denied', assertFails(db('u7').collection('posts').add(post('u7', 'notaroom'))));
await t('A2b unknown siteId profile denied', assertFails(db('u7').doc('users/u7').set({ siteId: 'notaroom', displayName: 'X' })));
await t("A2c hub id 'subx' post denied (never a posting room)", assertFails(db('u7').collection('posts').add(post('u7', 'subx'))));
await t('A2d missing siteId post denied', assertFails(db('u7').collection('posts').add((({ siteId, ...rest }) => rest)(post('u7', 'gpchat')))));
await t('A2e non-string siteId denied', assertFails(db('u7').doc('users/u7').set({ siteId: 42, displayName: 'X' })));
await t('A2f uppercase variant of a room denied', assertFails(db('u7').collection('posts').add(post('u7', 'GPCHAT'))));

// 3. missing config doc fails closed
await clearAllowed(env, DOCS);
await t('A3 no allowlist: 27chat post denied', assertFails(db('u8').collection('posts').add(post('u8', '27chat'))));
await t('A3b no allowlist: gpchat profile denied', assertFails(db('u8').doc('users/u8').set({ siteId: 'gpchat', displayName: 'X' })));
await t('A3c no allowlist: report denied', assertFails(db('u8').collection('reports').add({ siteId: 'gpchat', postId: 'px', reporterUid: 'u8', reason: 'spam' })));
await seedAllowed(env, DOCS);
await t('A3d re-seeded: 27chat post ok again', assertSucceeds(db('u8').collection('posts').add(post('u8', '27chat'))));

// 4. allowed: false (and a doc without the field) denied
await setSite('27chat', { siteId: '27chat', allowed: false, canonical: '27chat', source: 'rooms.json' });
await t('A4 allowed false: 27chat post denied', assertFails(db('u9').collection('posts').add(post('u9', '27chat'))));
await setSite('27chat', { siteId: '27chat', canonical: '27chat', source: 'rooms.json' });
await t('A4b no allowed field: 27chat post denied', assertFails(db('u9').collection('posts').add(post('u9', '27chat'))));
await setSite('27chat', { siteId: '27chat', allowed: 'true', canonical: '27chat', source: 'rooms.json' });
await t("A4c allowed 'true' (string) denied", assertFails(db('u9').collection('posts').add(post('u9', '27chat'))));
await seedAllowed(env, DOCS);
await setSite('newroom', { siteId: 'newroom', allowed: true, canonical: 'newroom', source: 'rooms.json' });
await t('A4d a newly seeded room works with no rules change', assertSucceeds(db('u9').collection('posts').add(post('u9', 'newroom'))));

// 5. non-admin client writes denied; 6. admin client writes denied (Admin SDK only)
for (const [who, d] of [['member', db('m1')], ['admin', db(ADMIN)], ['unverified', db('m2', false)]]) {
  await t(`A5 ${who} create sites doc denied`, assertFails(d.doc('config/allowedSites/sites/evilroom').set({ siteId: 'evilroom', allowed: true })));
  await t(`A5b ${who} update sites doc denied`, assertFails(d.doc('config/allowedSites/sites/gpchat').update({ allowed: false })));
  await t(`A5c ${who} delete sites doc denied`, assertFails(d.doc('config/allowedSites/sites/gpchat').delete()));
  await t(`A5d ${who} write parent doc denied`, assertFails(d.doc('config/allowedSites').set({ kind: 'x' })));
  await t(`A5e ${who} delete parent doc denied`, assertFails(d.doc('config/allowedSites').delete()));
  await t(`A5f ${who} batch write into allowlist denied`, assertFails((async () => { const b = d.batch();
    b.set(d.doc('config/allowedSites/sites/evil2'), { allowed: true }); await b.commit(); })()));
}
await t('A6 admin client read sites doc denied', assertFails(db(ADMIN).doc('config/allowedSites/sites/gpchat').get()));
await t('A6b member read sites doc denied', assertFails(db('m1').doc('config/allowedSites/sites/gpchat').get()));
await t('A6c member list allowlist denied', assertFails(db('m1').collection('config/allowedSites/sites').get()));
// 7. unauthenticated read denied
await t('A7 unauthenticated get sites doc denied', assertFails(anon().doc('config/allowedSites/sites/gpchat').get()));
await t('A7b unauthenticated list allowlist denied', assertFails(anon().collection('config/allowedSites/sites').get()));
await t('A7c unauthenticated get parent doc denied', assertFails(anon().doc('config/allowedSites').get()));
await t('A7d unauthenticated write denied', assertFails(anon().doc('config/allowedSites/sites/evil3').set({ allowed: true })));
await t('A7e evil room still denied after write attempts', assertFails(db('u10').collection('posts').add(post('u10', 'evilroom'))));

// 8. list queries the shell runs (resource.data.siteId pinned by an equality filter) still work
await env.withSecurityRulesDisabled(async (c) => { const s = c.firestore();
  await s.doc('stories/s1').set({ siteId: 'cobra', authorUid: 'u9', type: 'image', createdAt: TS.now(), expiresAt: TS.fromDate(new Date(Date.now() + 864e5)) });
  await s.doc('conversations/samochat__q1_q2').set({ siteId: 'samochat', participants: ['q1', 'q2'], unreadCounts: { q1: 0, q2: 0 } });
  await s.doc('conversations/samochat__q1_q2/messages/m0').set({ siteId: 'samochat', fromUid: 'q2', text: 'hi', createdAt: TS.now() }); });
await t('A8 stories list where siteId == cobra ok', assertSucceeds(anon().collection('stories').where('siteId', '==', 'cobra').get()));
await t('A8b stories list where siteId == notaroom denied', assertFails(anon().collection('stories').where('siteId', '==', 'notaroom').get()));
await t('A8c DM inbox query (siteId + participants) ok', assertSucceeds(db('q1').collection('conversations').where('siteId', '==', 'samochat').where('participants', 'array-contains', 'q1').get()));
await t('A8d DM thread messages read ok', assertSucceeds(db('q1').collection('conversations/samochat__q1_q2/messages').get()));
await t('A8e DM message create in an allowed room ok', assertSucceeds(db('q1').doc('conversations/samochat__q1_q2/messages/m1').set({ siteId: 'samochat', fromUid: 'q1', text: 'hey', createdAt: FV.serverTimestamp() })));
await t('A8f memberNests in an allowed room ok', assertSucceeds(db('q1').doc('sites/cobra/memberNests/q1/rooms/my-nest').set({ siteId: 'cobra', ownerUid: 'q1', slug: 'my-nest', label: 'Mine', nav: true, parent: null, kind: 'user' })));
await t('A8g memberNests in an unknown room denied', assertFails(db('q1').doc('sites/notaroom/memberNests/q1/rooms/my-nest').set({ siteId: 'notaroom', ownerUid: 'q1', slug: 'my-nest', label: 'Mine', nav: true, parent: null, kind: 'user' })));
if (HUB) {
  await t("A9 hub: 'subx' profile ok through hubSite(), not the allowlist", assertSucceeds(db('h1').doc('users/h1').set({ siteId: 'subx', displayName: 'Hub Fan' })));
}

console.log(results.join('\n')); console.log(failN ? `\n${failN} FAILED` : '\nALL PASS');
await env.cleanup(); process.exit(failN ? 1 : 0);
