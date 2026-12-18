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
async function guardedPost(d, uid, data) {
  const b = d.batch(); const ref = d.collection('posts').doc();
  b.set(ref, data);
  b.set(d.collection('rateLimits').doc(uid), { lastPostAt: FV.serverTimestamp(), day: utcDay(), dayCount: 1,
    burstStart: FV.serverTimestamp(), burstCount: 1 }, { merge: true });
  await b.commit(); return ref;
}
// the shell sends either a post + rateLimits batch or a single add; accept whichever the rules allow
const either = async (d, uid, data) => { try { await guardedPost(d, uid, data); } catch (e) { await d.collection('posts').add(data); } };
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

console.log(results.join('\n')); console.log(failN ? `\n${failN} FAILED` : '\nALL PASS');
await env.cleanup(); process.exit(failN ? 1 : 0);
