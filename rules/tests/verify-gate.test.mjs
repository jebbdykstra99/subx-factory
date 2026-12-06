// Check: rules_unverified_write_denied (EMAIL VERIFY GATE, 2026-12-06, draft rules, local emulator only).
// Every client write path: an unverified email/password token is DENIED; a verified token (or a Google
// sign-in) passes. Reads stay open to unverified accounts. Demo project id only: no prod, no credentials.
// Run: npm run test:verify (hub sign-in file), test:verify:dm-on, test:verify:rooms (firestore.rules.proposed).
import { initializeTestEnvironment, assertSucceeds, assertFails } from '@firebase/rules-unit-testing';
import firebase from 'firebase/compat/app';
import 'firebase/compat/firestore';
import fs from 'fs';
import { seedAllowed } from './seed_allowed.mjs';
const FV = firebase.firestore.FieldValue, TS = firebase.firestore.Timestamp;
const ADMIN = 'o774wL9hUVSi19EkDCgLqQomP8i2';
const HUB = process.env.VARIANT === 'hub';
const env = await initializeTestEnvironment({ projectId: 'demo-subx-verify',
  firestore: { rules: fs.readFileSync(process.env.RULES, 'utf8'), host: '127.0.0.1', port: 8080 } });
const tok = {
  verified: (uid) => ({ email: uid + '@x.com', email_verified: true, firebase: { sign_in_provider: 'password' } }),
  unverified: (uid) => ({ email: uid + '@x.com', email_verified: false, firebase: { sign_in_provider: 'password' } }),
  google: (uid) => ({ email: uid + '@gmail.com', firebase: { sign_in_provider: 'google.com' } }),
};
const ctx = (uid, kind) => env.authenticatedContext(uid, tok[kind](uid)).firestore();
const seed = async (fn) => env.withSecurityRulesDisabled(async (c) => fn(c.firestore()));
const results = []; let failN = 0;
async function t(name, p) { try { await p; results.push('PASS ' + name); } catch (e) { failN++; results.push('FAIL ' + name + ' :: ' + String(e.message || e).slice(0, 200)); } }
const post = (uid, extra = {}) => Object.assign({ siteId: '27chat', parentId: null, authorUid: uid, authorName: 'Fan ' + uid,
  authorHandle: 'fan' + uid.replace(/[^a-z0-9]/g, '').slice(0, 10), text: 'hello room', likes: {}, likeCount: 0, replyCount: 0,
  nestSlug: '', createdAt: FV.serverTimestamp() }, extra);
const in24h = () => TS.fromDate(new Date(Date.now() + 24 * 3600e3));

await env.clearFirestore();
await seedAllowed(env);
await seed(async (s) => { await s.doc('posts/p27').set({ siteId: '27chat', authorUid: 'zz', text: 'parent', replyCount: 0, likes: {}, createdAt: TS.now() });
  await s.doc('posts/upsetP').set({ siteId: 'upsetchat', authorUid: 'zz', text: 'vote me', likes: {}, createdAt: TS.now() }); });

// Each path: [label, seed(uid) | null, op(db, uid)]. Every path runs once unverified (must fail) and once verified (must pass).
const PATHS = [
  ['post create', null, (d, u) => d.collection('posts').add(post(u))],
  ['reply create', null, (d, u) => d.collection('posts').add(post(u, { parentId: 'p27' }))],
  ['post like (update)', null, (d, u) => d.doc('posts/p27').update({ ['likes.' + u]: true })],
  ['own post delete', (s, u) => s.doc('posts/own_' + u).set({ siteId: '27chat', authorUid: u, text: 'x', likes: {}, createdAt: TS.now() }),
    (d, u) => d.doc('posts/own_' + u).delete()],
  ['profile create (display name)', null, (d, u) => d.doc('users/' + u).set({ siteId: 'gpchat', displayName: 'Real Name', createdAt: FV.serverTimestamp() }, { merge: true })],
  ['display-name edit', (s, u) => s.doc('users/' + u).set({ siteId: 'gpchat', displayName: 'Old Name' }),
    (d, u) => d.doc('users/' + u).update({ displayName: 'New Name' })],
  ['handle claim', (s, u) => s.doc('users/' + u).set({ siteId: 'gpchat', displayName: 'Old Name' }),
    (d, u) => d.doc('users/' + u).update({ handle: 'claimed' + u.replace(/[^a-z0-9]/g, '').slice(0, 8) })],
  ['follow', null, (d, u) => d.doc('users/' + u + '/following/zz').set({ siteId: 'gpchat', targetUid: 'zz' })],
  ['unfollow (delete)', (s, u) => s.doc('users/' + u + '/following/zz').set({ siteId: 'gpchat', targetUid: 'zz' }),
    (d, u) => d.doc('users/' + u + '/following/zz').delete()],
  ['block', null, (d, u) => d.doc('users/' + u + '/blocks/zz').set({ siteId: 'gpchat', blockerUid: u, targetUid: 'zz' })],
  ['mute', null, (d, u) => d.doc('users/' + u + '/mutes/zz').set({ siteId: 'gpchat', muterUid: u, targetUid: 'zz' })],
  ['bookmark', null, (d, u) => d.doc('users/' + u + '/bookmarks/p27').set({ siteId: '27chat', uid: u, postId: 'p27' })],
  ['hide post for me', null, (d, u) => d.doc('users/' + u + '/hidden/p27').set({ siteId: '27chat', uid: u, postId: 'p27' })],
  ['notification send (reply)', null, (d, u) => d.collection('users/zz/notifications').add({ toUid: 'zz', fromUid: u, type: 'reply', siteId: '27chat', postId: 'p27', read: false, createdAt: FV.serverTimestamp() })],
  ['notification mark read', (s, u) => s.doc('users/' + u + '/notifications/n1').set({ toUid: u, fromUid: 'zz', type: 'like', siteId: '27chat', read: false }),
    (d, u) => d.doc('users/' + u + '/notifications/n1').update({ read: true })],
  ['report', null, (d, u) => d.collection('reports').add({ siteId: '27chat', postId: 'p27', targetUid: 'zz', reporterUid: u, reason: 'abuse', createdAt: FV.serverTimestamp() })],
  ['member nest create', null, (d, u) => d.doc('sites/gpchat/memberNests/' + u + '/rooms/my-nest').set({ siteId: 'gpchat', ownerUid: u, slug: 'my-nest', label: 'My nest', nav: true, parent: null, kind: 'user' })],
  ['impact vote', null, (d, u) => d.doc('sites/upsetchat/impactVotes/' + u + '__upsetP').set({ siteId: 'upsetchat', postId: 'upsetP', uid: u, createdAt: FV.serverTimestamp() })],
  ['DM conversation + first message', null, async (d, u) => { const c = 'samochat__' + u + '_zz'; const b = d.batch();
    b.set(d.doc('conversations/' + c), { siteId: 'samochat', participants: [u, 'zz'] });
    b.set(d.doc('conversations/' + c + '/messages/m1'), { siteId: 'samochat', fromUid: u, text: 'hi', createdAt: FV.serverTimestamp() });
    await b.commit(); }],
  ['DM message in existing conversation', (s, u) => s.doc('conversations/samochat__' + u + '_yy').set({ siteId: 'samochat', participants: [u, 'yy'] }),
    (d, u) => d.doc('conversations/samochat__' + u + '_yy/messages/m2').set({ siteId: 'samochat', fromUid: u, text: 'again', createdAt: FV.serverTimestamp() })],
  ['DM unread update', (s, u) => s.doc('conversations/samochat__' + u + '_xx').set({ siteId: 'samochat', participants: [u, 'xx'] }),
    (d, u) => d.doc('conversations/samochat__' + u + '_xx').update({ ['unreadCounts.' + u]: 0 })],
  ['rateLimits create', null, (d, u) => d.doc('rateLimits/' + u).set({ lastMsgAt: FV.serverTimestamp() }, { merge: true })],
  ['story create', null, (d, u) => { const now = TS.now(); return d.collection('stories').add({ siteId: 'samochat', authorUid: u, authorName: 'Fan ' + u,
    authorHandle: 'fan' + u.replace(/[^a-z0-9]/g, '').slice(0, 10), type: 'text', text: 'hi', createdAt: now, expiresAt: TS.fromMillis(now.toMillis() + 24 * 3600e3) }); }],
  ['own story delete', (s, u) => s.doc('stories/own_' + u).set({ siteId: 'samochat', authorUid: u, type: 'text', createdAt: TS.now(), expiresAt: in24h() }),
    (d, u) => d.doc('stories/own_' + u).delete()],
  ['hide marker (report + hide + rateLimits batch)', (s, u) => s.doc('posts/hp_' + u).set({ siteId: '27chat', authorUid: 'zz', text: 'x', likes: {}, createdAt: TS.now() }),
    async (d, u) => { const b = d.batch(); const rid = 'r_' + u;
      b.set(d.doc('reports/' + rid), { siteId: '27chat', postId: 'hp_' + u, targetUid: 'zz', reporterUid: u, reason: 'impersonation', createdAt: FV.serverTimestamp() });
      b.set(d.doc('hides/27chat_hp_' + u), { siteId: '27chat', postId: 'hp_' + u, reportId: rid, reporterUid: u, createdAt: FV.serverTimestamp() });
      b.set(d.doc('rateLimits/' + u), { lastHideAt: FV.serverTimestamp(), hideDay: TS.fromDate(new Date(Date.UTC(new Date().getUTCFullYear(), new Date().getUTCMonth(), new Date().getUTCDate()))), hideDayCount: 1 }, { merge: true });
      await b.commit(); }],
];
if (HUB) {
  PATHS.push(['hub profile (siteId subx)', null, (d, u) => d.doc('users/' + u).set({ siteId: 'subx', displayName: 'Hub Name' }, { merge: true })]);
  PATHS.push(['hub follow (siteId subx)', null, (d, u) => d.doc('users/' + u + '/following/zz').set({ siteId: 'subx', targetUid: 'zz' })]);
}

let i = 0;
for (const [label, seedFn, op] of PATHS) {
  i++;
  const bad = 'unv' + i, good = 'ver' + i;
  if (seedFn) { await seed((s) => seedFn(s, bad)); await seed((s) => seedFn(s, good)); }
  await t(`V${i} ${label}: unverified email DENIED`, assertFails(Promise.resolve().then(() => op(ctx(bad, 'unverified'), bad))));
  await t(`V${i} ${label}: verified email ok`, assertSucceeds(Promise.resolve().then(() => op(ctx(good, 'verified'), good))));
}
// Google sign-in passes without an email_verified claim (Google verified the address).
await t('G1 Google sign-in post ok', assertSucceeds(ctx('goo1', 'google').collection('posts').add(post('goo1'))));
await t('G2 Google sign-in profile ok', assertSucceeds(ctx('goo2', 'google').doc('users/goo2').set({ siteId: 'gpchat', displayName: 'Goo Fan' }, { merge: true })));
// Admin uid with an unverified password token is denied a write; a verified admin token still writes.
await t('A1 admin uid, unverified token: write DENIED', assertFails(ctx(ADMIN, 'unverified').doc('stats/27chat').set({ n: 1 })));
await t('A2 admin uid, verified token: write ok', assertSucceeds(ctx(ADMIN, 'verified').doc('stats/27chat').set({ n: 1 })));
// Reads stay open before verification.
await seed((s) => s.doc('users/unvR').set({ siteId: 'gpchat', displayName: 'Reader' }));
await t('R1 unverified: public posts list ok', assertSucceeds(ctx('unvR', 'unverified').collection('posts').where('siteId', '==', '27chat').get()));
await t('R2 unverified: own users doc read ok', assertSucceeds(ctx('unvR', 'unverified').doc('users/unvR').get()));
await t('R3 unverified: another member users doc read DENIED (profile not public)', assertFails(ctx('unvR', 'unverified').doc('users/ver5').get()));

console.log(results.join('\n'));
console.log(`\nrules_unverified_write_denied: ${PATHS.length} write paths, ${failN ? failN + ' FAILED' : 'ALL PASS'}`);
await env.cleanup(); process.exit(failN ? 1 : 0);
