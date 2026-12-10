// MEMBER-POST FIX (2026-12-10): section 6 posts with the EXACT payload the real factory.js client sends, a batch of
// posts/{id} + rateLimits/{uid} {lastPostAt, day, dayCount} with set+merge and NO burstStart/burstCount (section 6 + negative control N1).
// LIVE + TOPIC CHECK (2026-12-10): emulator proof for rules/firestore.rules.live = the rules live on subx-skins plus ONE
// change, the t-<slug> shape check (topicIdOk) inside factorySite(). Nothing the live rules allow or deny may move except
// t- ids. Run: npm run test:live. Local emulator, demo project id, no credentials. DRAFT: the file is not published.
import { initializeTestEnvironment, assertSucceeds, assertFails } from '@firebase/rules-unit-testing';
import firebase from 'firebase/compat/app';
import 'firebase/compat/firestore';
import fs from 'fs';
import { allowedDocs, allowedTopicDocs, seedAllowed } from './seed_allowed.mjs';
const FV = firebase.firestore.FieldValue, TS = firebase.firestore.Timestamp;
const [HOST, PORT] = (process.env.FIRESTORE_EMULATOR_HOST || '127.0.0.1:8080').split(':');
const RULES = fs.readFileSync(process.env.RULES, 'utf8');
const env = await initializeTestEnvironment({ projectId: 'demo-subx-live', firestore: { rules: RULES, host: HOST, port: Number(PORT) } });
const db = (uid, verified = true) => env.authenticatedContext(uid, { email_verified: verified, email: uid + '@x.com' }).firestore();
const anon = () => env.unauthenticatedContext().firestore();
const results = []; let failN = 0;
async function t(name, p) { try { await p; results.push('PASS ' + name); } catch (e) { failN++; results.push('FAIL ' + name + ' :: ' + String(e.message || e).slice(0, 200)); } }
const utcDay = () => { const d = new Date(); return TS.fromDate(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()))); };
const post = (uid, site, extra = {}) => Object.assign({ siteId: site, parentId: null, authorUid: uid, authorName: 'Fan ' + uid,
  authorHandle: 'fan' + uid.toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 10), text: 'Hello room', likes: {}, likeCount: 0, replyCount: 0,
  nestSlug: '', createdAt: FV.serverTimestamp() }, extra);
// The real client batch: post + rateLimits/{uid} with set+merge. Payload = what factory.js sends: { lastPostAt: serverTimestamp,
// day: <UTC-midnight Timestamp>, dayCount: increment(1) | 1 }. No burstStart / burstCount, ever. `rl` overrides for the burst-field tests.
const clientRl = (inc = true, rl = {}) => Object.assign({ lastPostAt: FV.serverTimestamp(), day: utcDay(), dayCount: inc ? FV.increment(1) : 1 }, rl);
async function guardedPost(d, uid, data, rl = clientRl()) {
  const b = d.batch(); const ref = d.collection('posts').doc();
  b.set(ref, data);
  b.set(d.collection('rateLimits').doc(uid), rl, { merge: true });
  await b.commit(); return ref;
}
// No fallback: the old either() retried with a bare posts add when the batch failed, which hid every rateLimits denial
// (non-gpchat rooms accept a bare add). Posts now go through the real batch only, so a batch denial is a real failure.
const either = (d, uid, data) => guardedPost(d, uid, data);
const seedRl = (uid, data) => env.withSecurityRulesDisabled((c) => c.firestore().doc('rateLimits/' + uid).set(data));
const ago = (sec) => TS.fromMillis(Date.now() - sec * 1000);
const setSite = (sid, data) => env.withSecurityRulesDisabled((c) => c.firestore().doc('config/allowedSites/sites/' + sid).set(data));
const delSite = (sid) => env.withSecurityRulesDisabled((c) => c.firestore().doc('config/allowedSites/sites/' + sid).delete());

await env.clearFirestore();
const TOPICS = allowedTopicDocs();
const seeded = await seedAllowed(env, allowedDocs().concat(TOPICS));
console.log('rules: ' + process.env.RULES + ', seeded ' + seeded.length + ' siteIds (' + TOPICS.length + ' topic docs)');

// 0. the file is the live rules plus the topic check, nothing else flipped
await t('L0 file carries topicIdOk in factorySite()', RULES.includes('allowedSiteId(data.siteId) && topicIdOk(data.siteId)') ? Promise.resolve() : Promise.reject(new Error('factorySite not gated')));
await t('L0b hub DM toggle is still OFF in the file', /function hubDmOn\(\) \{ return false; \}/.test(RULES) ? Promise.resolve() : Promise.reject(new Error('hubDmOn changed')));

// 1. hub sign-in still works (siteId 'subx': accounts, follows, follow alerts; never posts or DMs while the toggle is off)
await t('L1 hub profile create (siteId subx)', assertSucceeds(db('h1').doc('users/h1').set({ siteId: 'subx', displayName: 'Hub Fan' }, { merge: true })));
await t('L1b hub profile with location/website', assertSucceeds(db('h1').doc('users/h1').set({ siteId: 'subx', location: 'Denver', website: 'https://example.com' }, { merge: true })));
await t('L1c hub follow', assertSucceeds(db('h1').doc('users/h1/following/h2').set({ siteId: 'subx', targetUid: 'h2', createdAt: FV.serverTimestamp() })));
await t('L1d hub block', assertSucceeds(db('h1').doc('users/h1/blocks/h4').set({ siteId: 'subx', blockerUid: 'h1', targetUid: 'h4' })));
await t('L1e hub mute', assertSucceeds(db('h1').doc('users/h1/mutes/h5').set({ siteId: 'subx', muterUid: 'h1', targetUid: 'h5' })));
await t('L1f hub follow notification', assertSucceeds(db('h1').doc('users/h2/notifications/n1').set({ toUid: 'h2', fromUid: 'h1', type: 'follow', siteId: 'subx', read: false, createdAt: FV.serverTimestamp() })));
await t('L1g hub profile for another uid denied', assertFails(db('h1').doc('users/h2').set({ siteId: 'subx', displayName: 'X' })));
await t('L1h hub post denied', assertFails(either(db('h1'), 'h1', post('h1', 'subx'))));
await t('L1i hub DM conversation denied while the toggle is off', assertFails(db('h1').doc('conversations/subx__h1_h3').set({ siteId: 'subx', participants: ['h1', 'h3'] })));
await t('L1j signed-out hub profile write denied', assertFails(anon().doc('users/h7').set({ siteId: 'subx' })));

// 2. existing rooms keep posting, faachat and upsetchat included
for (const sid of ['faachat', 'upsetchat', 'gpchat', 'samochat', 'airlineschat', 'airlines']) {
  await t('L2 ' + sid + ' member post still accepted', assertSucceeds(either(db('p' + sid), 'p' + sid, post('p' + sid, sid))));
}
await t('L2b unverified email still denied on faachat', assertFails(either(db('pu', false), 'pu', post('pu', 'faachat'))));
await t('L2c unlisted non-topic id still denied', assertFails(either(db('pn'), 'pn', post('pn', 'notaroom'))));
await t('L2d non-topic ids keep the live allowlist behavior (a doc opens evilroom)', (async () => { await setSite('evilroom', { siteId: 'evilroom', allowed: true });
  await assertSucceeds(either(db('pe'), 'pe', post('pe', 'evilroom'))); })());

// 3. t- topic rooms: allowed only when allowedSites says so
for (const d of TOPICS) {
  await t('L3 ' + d.siteId + ' post accepted (allowlist doc present)', assertSucceeds(either(db('m' + d.topic), 'm' + d.topic, post('m' + d.topic, d.siteId))));
}
await t('L3b unlisted t-unlisted-probe denied', assertFails(either(db('u1'), 'u1', post('u1', 't-unlisted-probe'))));
await delSite('t-dogs');
await t('L3c removing the t-dogs doc closes posting (fail closed)', assertFails(either(db('u2'), 'u2', post('u2', 't-dogs'))));
await setSite('t-off', { siteId: 't-off', allowed: false });
await t('L3d allowed:false denied', assertFails(either(db('u3'), 'u3', post('u3', 't-off'))));
await setSite('t-strict', { siteId: 't-strict', allowed: 'true' });
await t('L3e allowed as the string "true" denied', assertFails(either(db('u3'), 'u3', post('u3', 't-strict'))));
await t('L3f unverified email denied in an allowlisted topic room', assertFails(either(db('u4', false), 'u4', post('u4', 't-books'))));
await t('L3g author spoofing denied in an allowlisted topic room', assertFails(either(db('u5'), 'u5', post('victim', 't-books'))));

// 4. bad topic ids are denied even when an allowlist doc exists
const BAD = ['t-Bad_Slug', 't--double', 't-trailing-', 't-', 't-UPPER', 't-' + 'a'.repeat(49)];
for (const sid of BAD) {
  await setSite(sid, { siteId: sid, allowed: true });
  await t('L4 malformed topic id ' + JSON.stringify(sid.length > 20 ? sid.slice(0, 12) + '...(' + sid.length + ')' : sid) + ' denied even with an allowlist doc', assertFails(either(db('b1'), 'b1', post('b1', sid))));
}
await setSite('t-ok-slug-2', { siteId: 't-ok-slug-2', allowed: true });
await t('L4b a well-formed new topic id is accepted once its doc exists', assertSucceeds(either(db('b2'), 'b2', post('b2', 't-ok-slug-2'))));

// 5. clients can never touch the allowlist
await t('L5 member cannot read a topic allowlist doc', assertFails(db('g5').doc('config/allowedSites/sites/t-books').get()));
await t('L5b member cannot create a topic allowlist doc', assertFails(db('g5').doc('config/allowedSites/sites/t-probe').set({ siteId: 't-probe', allowed: true })));

// 6. MEMBER-POST FIX: the exact real-client batch (no burst fields) must work; gap, daily cap and burst cap must still bite
const BS = ago(120); // one fixed burstStart so a bump writes back the identical Timestamp
const ADMIN = 'o774wL9hUVSi19EkDCgLqQomP8i2';
await t('M1 first post, no rateLimits doc, t-books', assertSucceeds(guardedPost(db('mu1'), 'mu1', post('mu1', 't-books'), clientRl(false))));
await t('M1b first post, no rateLimits doc, allowlisted room (faachat)', assertSucceeds(guardedPost(db('mu2'), 'mu2', post('mu2', 'faachat'), clientRl(false))));
await t('M1c first post with increment(1) on a missing doc (as sent when the day is unknown)', assertSucceeds(guardedPost(db('mu3'), 'mu3', post('mu3', 't-pets'), clientRl(true))));
await t('M1d first post on gpchat (the one guarded room: rateLimits bump is mandatory)', assertSucceeds(guardedPost(db('mu4'), 'mu4', post('mu4', 'gpchat'), clientRl(false))));
await seedRl('mu5', { lastPostAt: ago(60), day: utcDay(), dayCount: 3 });
await t('M2 second post 60s later passes (dayCount 3 -> 4, increment)', assertSucceeds(guardedPost(db('mu5'), 'mu5', post('mu5', 't-books'))));
await t('M2b after M2 the stored dayCount is 4', (async () => { await env.withSecurityRulesDisabled(async (c) => { const x = (await c.firestore().doc('rateLimits/mu5').get()).data(); if (x.dayCount !== 4) throw new Error('dayCount ' + x.dayCount); }); })());
await seedRl('mu6', { lastPostAt: ago(5), day: utcDay(), dayCount: 3 });
await t('M3 post 5s after the last one denied (20s gap)', assertFails(guardedPost(db('mu6'), 'mu6', post('mu6', 't-books'))));
await t('M3b the denied batch wrote no post (atomic)', (async () => { await env.withSecurityRulesDisabled(async (c) => { const q = await c.firestore().collection('posts').where('authorUid', '==', 'mu6').get(); if (q.size) throw new Error('post leaked'); }); })());
await seedRl('mu7', { lastPostAt: ago(60), day: utcDay(), dayCount: 49 });
await t('M4 50th post of the day passes', assertSucceeds(guardedPost(db('mu7'), 'mu7', post('mu7', 't-books'))));
await seedRl('mu8', { lastPostAt: ago(60), day: utcDay(), dayCount: 50 });
await t('M4b 51st post of the day denied', assertFails(guardedPost(db('mu8'), 'mu8', post('mu8', 't-books'))));
await seedRl('mu8b', { lastPostAt: ago(60), day: TS.fromMillis(utcDay().toMillis() - 86400000), dayCount: 50 });
await t('M4c a new UTC day restarts the count (yesterday 50, today 1)', assertSucceeds(guardedPost(db('mu8b'), 'mu8b', post('mu8b', 't-books'), clientRl(false))));
await t('M4d dayCount cannot be reset on the same day (client sends 1 after 3)', (async () => { await seedRl('mu8c', { lastPostAt: ago(60), day: utcDay(), dayCount: 3 }); await assertFails(guardedPost(db('mu8c'), 'mu8c', post('mu8c', 't-books'), clientRl(false))); })());
await t('M5 unverified user denied (real batch)', assertFails(guardedPost(db('mu9', false), 'mu9', post('mu9', 't-books'))));
await t('M6 non-allowlisted site denied (real batch)', assertFails(guardedPost(db('mu10'), 'mu10', post('mu10', 'notaroom'))));
await t('M6b t-unlisted-probe denied (real batch)', assertFails(guardedPost(db('mu11'), 'mu11', post('mu11', 't-unlisted-probe'))));
await t('M7 admin post + rateLimits batch passes', assertSucceeds(guardedPost(db(ADMIN), ADMIN, post(ADMIN, 't-books'), clientRl(false))));
await t('M7b admin plain post (no rateLimits write) passes', assertSucceeds(db(ADMIN).collection('posts').add(post(ADMIN, 'faachat'))));
// burst fields: still honoured when a (future) client sends them
await t('M8 first post sending valid burst fields passes (forward compatible)', assertSucceeds(guardedPost(db('mb1'), 'mb1', post('mb1', 't-books'), clientRl(false, { burstStart: FV.serverTimestamp(), burstCount: 1 }))));
await seedRl('mb2', { lastPostAt: ago(60), day: utcDay(), dayCount: 2, burstStart: BS, burstCount: 2 });
await t('M8b in-window post bumping burstCount 2 -> 3 (same burstStart) passes', assertSucceeds(guardedPost(db('mb2'), 'mb2', post('mb2', 't-books'), clientRl(true, { burstStart: BS, burstCount: 3 }))));
await seedRl('mb3', { lastPostAt: ago(60), day: utcDay(), dayCount: 5, burstStart: BS, burstCount: 5 });
await t('M8c burstCount 6 inside the window denied', assertFails(guardedPost(db('mb3'), 'mb3', post('mb3', 't-books'), clientRl(true, { burstStart: BS, burstCount: 6 }))));
await seedRl('mb4', { lastPostAt: ago(60), day: utcDay(), dayCount: 5, burstStart: BS, burstCount: 5 });
await t('M8d resetting burstCount to 1 inside the window denied (no bypass)', assertFails(guardedPost(db('mb4'), 'mb4', post('mb4', 't-books'), clientRl(true, { burstCount: 1 }))));
await seedRl('mb5', { lastPostAt: ago(60), day: utcDay(), dayCount: 5, burstStart: BS, burstCount: 5 });
await t('M8e deleting the burst fields inside the window denied (no bypass)', assertFails(guardedPost(db('mb5'), 'mb5', post('mb5', 't-books'), clientRl(true, { burstStart: FV.delete(), burstCount: FV.delete() }))));
await seedRl('mb6', { lastPostAt: ago(60), day: utcDay(), dayCount: 5, burstStart: BS, burstCount: 5 });
await t('M8f merge case: old doc already has burst fields, client leaves them untouched, passes', assertSucceeds(guardedPost(db('mb6'), 'mb6', post('mb6', 't-books'))));
await seedRl('mb7', { lastPostAt: ago(60), day: utcDay(), dayCount: 5, burstStart: BS, burstCount: 5 });
await t('M8g changing burstStart inside the window denied', assertFails(guardedPost(db('mb7'), 'mb7', post('mb7', 't-books'), clientRl(true, { burstStart: FV.serverTimestamp(), burstCount: 1 }))));
await t('M9 unknown key on rateLimits still denied (rlKeysOk)', assertFails(guardedPost(db('mu12'), 'mu12', post('mu12', 't-books'), clientRl(false, { evil: 1 }))));
await t('M9b lastPostAt not request.time denied', assertFails(guardedPost(db('mu13'), 'mu13', post('mu13', 't-books'), clientRl(false, { lastPostAt: ago(1) }))));

// N. negative control: the same real-client first post against the rules with the fix switched off must FAIL (proves the
// section-6 tests catch the bug). The fix is one line, `!burstTouched(before, after) ||`; here it is replaced by `false ||`.
const FIX_LINE = '!burstTouched(before, after) ||';
const OLD_RULES = RULES.replace(FIX_LINE, 'false ||');
await t('N0 negative control built (fix line found and switched off)', OLD_RULES !== RULES && RULES.split(FIX_LINE).length === 2 ? Promise.resolve() : Promise.reject(new Error('fix line not found exactly once')));
const envOld = await initializeTestEnvironment({ projectId: 'demo-subx-live-neg', firestore: { rules: OLD_RULES, host: HOST, port: Number(PORT) } });
await envOld.withSecurityRulesDisabled((c) => c.firestore().doc('config/allowedSites/sites/t-books').set({ siteId: 't-books', allowed: true }));
const dbOld = (uid) => envOld.authenticatedContext(uid, { email_verified: true, email: uid + '@x.com' }).firestore();
await t('N1 NEGATIVE CONTROL: real-client first post FAILS on the rules without the fix (the live bug)', assertFails(guardedPost(dbOld('nc1'), 'nc1', post('nc1', 't-books'), clientRl(false))));
await t('N1b negative control sanity: the same rules still accept a post that sends burst fields', assertSucceeds(guardedPost(dbOld('nc2'), 'nc2', post('nc2', 't-books'), clientRl(false, { burstStart: FV.serverTimestamp(), burstCount: 1 }))));
await envOld.cleanup();

console.log(results.join('\n')); console.log(failN ? `\n${failN} FAILED` : '\nALL PASS');
await env.cleanup(); process.exit(failN ? 1 : 0);
