// TOPIC ROOMS (2026-12-10): emulator proof that a Topic-Driven Room (siteId t-<slug>) can post once its allowlist doc
// exists, and that nothing else widens. Runs against rules/firestore.rules.proposed (npm run test:topics) and the
// baseline copy of the live rules plus the topic gate (npm run test:topics:baseline). Local emulator, demo project id.
import { initializeTestEnvironment, assertSucceeds, assertFails } from '@firebase/rules-unit-testing';
import firebase from 'firebase/compat/app';
import 'firebase/compat/firestore';
import fs from 'fs';
import { allowedDocs, allowedTopicDocs, seedAllowed } from './seed_allowed.mjs';
const FV = firebase.firestore.FieldValue, TS = firebase.firestore.Timestamp;
const BASE = process.env.VARIANT === 'baseline';
const env = await initializeTestEnvironment({ projectId: 'demo-subx-topics',
  firestore: { rules: fs.readFileSync(process.env.RULES, 'utf8'), host: '127.0.0.1', port: 8080 } });
const db = (uid, verified = true) => env.authenticatedContext(uid, { email_verified: verified, email: uid + '@x.com' }).firestore();
const results = []; let failN = 0;
async function t(name, p) { try { await p; results.push('PASS ' + name); } catch (e) { failN++; results.push('FAIL ' + name + ' :: ' + String(e.message || e).slice(0, 200)); } }
const utcDay = () => { const d = new Date(); return TS.fromDate(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()))); };
const post = (uid, site, extra = {}) => Object.assign({ siteId: site, parentId: null, authorUid: uid, authorName: 'Fan ' + uid,
  authorHandle: 'fan' + uid.toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 10), text: 'Hello topic room', likes: {}, likeCount: 0, replyCount: 0,
  nestSlug: '', createdAt: FV.serverTimestamp() }, extra);
async function guardedPost(d, uid, data) {
  const b = d.batch(); const ref = d.collection('posts').doc();
  b.set(ref, data);
  b.set(d.collection('rateLimits').doc(uid), { lastPostAt: FV.serverTimestamp(), day: utcDay(), dayCount: 1,
    burstStart: FV.serverTimestamp(), burstCount: 1 }, { merge: true });
  await b.commit(); return ref;
}
const setSite = (sid, data) => env.withSecurityRulesDisabled((c) => c.firestore().doc('config/allowedSites/sites/' + sid).set(data));
const delSite = (sid) => env.withSecurityRulesDisabled((c) => c.firestore().doc('config/allowedSites/sites/' + sid).delete());
// both shapes the shell may send: a single add, or the post + rateLimits batch
const either = async (d, uid, data) => { try { await guardedPost(d, uid, data); } catch (e) { await d.collection('posts').add(data); } };

await env.clearFirestore();
const TOPICS = allowedTopicDocs();
const seeded = await seedAllowed(env, BASE ? TOPICS : allowedDocs().concat(TOPICS));
console.log('variant: ' + (BASE ? 'baseline + topic gate' : 'proposed') + ', seeded ' + seeded.length + ' siteIds, topics: ' + TOPICS.map((d) => d.siteId).join(' '));

await t('T0 seed plan: ten wave-1 topic docs derived from openSlugs', TOPICS.length >= 10 && TOPICS[0].siteId === 't-books' ? Promise.resolve() : Promise.reject(new Error(String(TOPICS.length))));
// 1. every seeded topic room accepts a member post
for (const d of TOPICS) {
  await t('T1 allowlisted ' + d.siteId + ' member post accepted', assertSucceeds(either(db('m' + d.topic), 'm' + d.topic, post('m' + d.topic, d.siteId))));
}
await t('T1b post with an image in t-books accepted', assertSucceeds(either(db('img1'), 'img1', post('img1', 't-books',
  { imageUrl: 'https://firebasestorage.googleapis.com/v0/b/subx-skins.firebasestorage.app/o/posts%2Fimg1%2Fx.jpg?alt=media' }))));
await t('T1c reply in t-jokes accepted', assertSucceeds(either(db('r1'), 'r1', post('r1', 't-jokes'))));
// 2. unlisted topic slugs are denied
await t('T2 unlisted t-unlisted-probe post denied', assertFails(either(db('u1'), 'u1', post('u1', 't-unlisted-probe'))));
await t('T2b t-books profile is not a back door: unknown t-nope post denied', assertFails(either(db('u1'), 'u1', post('u1', 't-nope'))));
await delSite('t-dogs');
await t('T2c removing the t-dogs doc closes posting again (fail closed)', assertFails(either(db('u2'), 'u2', post('u2', 't-dogs'))));
// 3. bad schema is denied
await setSite('t-strict', { siteId: 't-strict', allowed: 'true' });
await t('T3 allowed as the string "true" denied', assertFails(either(db('u3'), 'u3', post('u3', 't-strict'))));
await setSite('t-off', { siteId: 't-off', allowed: false });
await t('T3b allowed false denied', assertFails(either(db('u3'), 'u3', post('u3', 't-off'))));
await setSite('t-Bad_Slug', { siteId: 't-Bad_Slug', allowed: true });
await t('T3c malformed t- id (uppercase, underscore) denied even with an allowlist doc', assertFails(either(db('u3'), 'u3', post('u3', 't-Bad_Slug'))));
await setSite('t--double', { siteId: 't--double', allowed: true });
await t('T3d malformed t- id (double dash) denied even with an allowlist doc', assertFails(either(db('u3'), 'u3', post('u3', 't--double'))));
await t('T3e post without a body denied in an allowlisted topic room', assertFails(either(db('u3'), 'u3', post('u3', 't-books', { text: '' }))));
await t('T3f post over 280 characters denied in an allowlisted topic room', assertFails(either(db('u3'), 'u3', post('u3', 't-books', { text: 'x'.repeat(281) }))));
await t('T3g unverified email denied in an allowlisted topic room', assertFails(either(db('u4', false), 'u4', post('u4', 't-books'))));
await t("T3h author spoofing (authorUid of someone else) denied", assertFails(either(db('u5'), 'u5', post('victim', 't-books'))));
// 4. non-topic ids are unchanged
await t('T4 gpchat member post still accepted (control)', assertSucceeds(either(db('g1'), 'g1', post('g1', 'gpchat'))));
await t("T4b hub id 'subx' still denied", assertFails(either(db('g2'), 'g2', post('g2', 'subx'))));
await t('T4c unknown non-topic id still denied', assertFails(either(db('g3'), 'g3', post('g3', 'notaroom'))));
await setSite('evilroom', { siteId: 'evilroom', allowed: true });
if (BASE) {
  await t('T4d baseline: an allowlist doc does NOT open a non-topic id (hardcoded list unchanged)', assertFails(either(db('g4'), 'g4', post('g4', 'evilroom'))));
} else {
  await t('T4d proposed: non-topic ids keep the existing allowlist behavior (doc opens it)', assertSucceeds(either(db('g4'), 'g4', post('g4', 'evilroom'))));
}
// 5. clients can never read or write the allowlist (t- docs included)
await t('T5 member cannot read a topic allowlist doc', assertFails(db('g5').doc('config/allowedSites/sites/t-books').get()));
await t('T5b member cannot create a topic allowlist doc', assertFails(db('g5').doc('config/allowedSites/sites/t-unlisted-probe').set({ siteId: 't-unlisted-probe', allowed: true })));
await t('T5c t-unlisted-probe still denied after the write attempt', assertFails(either(db('g5'), 'g5', post('g5', 't-unlisted-probe'))));

console.log(results.join('\n')); console.log(failN ? `\n${failN} FAILED` : '\nALL PASS');
await env.cleanup(); process.exit(failN ? 1 : 0);
