// Video posts rules tests (local emulators only, demo-* project; never touches prod). 2026-12-17, Jebb t4860u.
// npm run test:video          proposed Firestore + Storage rules with videoRoom() switched on for 27chat only (sed),
//                             plus the shipped empty videoRoom() lists checked by text below.
// npm run test:video:shipped  the files exactly as committed: videoRoom() is empty, so every video write is denied.
// Covers: the rateLimits video slot (20 s gap, 5 per UTC day), the post videoUrl guard (own object, poster required,
// room switch), and the Storage clip rule (slot name, 8 MB, MP4/WebM, create only, verified email, uploads-off rooms).
import { initializeTestEnvironment, assertSucceeds, assertFails } from '@firebase/rules-unit-testing';
import firebase from 'firebase/compat/app';
import 'firebase/compat/firestore';
import fs from 'fs';
import { seedAllowed } from './seed_allowed.mjs';
const SHIPPED = process.env.MODE === 'shipped';
const FV = firebase.firestore.FieldValue, TS = firebase.firestore.Timestamp;
const env = await initializeTestEnvironment({ projectId: 'demo-subx-video',
  firestore: { rules: fs.readFileSync(process.env.FS_RULES, 'utf8'), host: '127.0.0.1', port: 8080 },
  storage: { rules: fs.readFileSync(process.env.ST_RULES, 'utf8'), host: '127.0.0.1', port: 9199 } });
const ctx = (uid, verified = true) => env.authenticatedContext(uid, { email_verified: verified, email: uid + '@x.com' });
const MB = 1024 * 1024;
const results = []; let failN = 0;
async function t(name, p) { try { await p; results.push('PASS ' + name); } catch (e) { failN++; results.push('FAIL ' + name + ' :: ' + String(e.message || e).slice(0, 200)); } }
const seed = (fn) => env.withSecurityRulesDisabled(async (c) => fn(c.firestore()));
const utcDay = (ms = Date.now()) => { const d = new Date(ms); return TS.fromMillis(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate())); };
const claim = (uid, count, videoType = 'mp4') => ctx(uid).firestore().doc('rateLimits/' + uid).set({ lastVideoAt: FV.serverTimestamp(), videoDay: utcDay(), videoDayCount: count, videoType }, { merge: true });
const slotMs = async (uid) => { let ms = 0; await seed(async (s) => { ms = (await s.doc('rateLimits/' + uid).get()).data().lastVideoAt.toMillis(); }); return ms; };
const up = (uid, path, n, type, verified = true) => ctx(uid, verified).storage().ref(path).put(new Uint8Array(n), { contentType: type });
const url = (sid, uid, name) => 'https://firebasestorage.googleapis.com/v0/b/subx-skins.firebasestorage.app/o/posts%2F' + sid + '%2F' + uid + '%2F' + name + '?alt=media&token=0a1b2c3d-1111-2222-3333-444455556666';
const post = (uid, sid, extra) => Object.assign({ siteId: sid, parentId: null, authorUid: uid, authorName: 'Fan ' + uid, authorHandle: 'fan' + uid,
  text: 'clip', likes: {}, likeCount: 0, replyCount: 0, nestSlug: '', createdAt: FV.serverTimestamp() }, extra);
const VID = 'v1765990000000.mp4';

await env.clearFirestore();
await env.clearStorage();
await seedAllowed(env);

if (SHIPPED) {
  await t('shipped: slot claim itself is allowed (harmless without a video room)', assertSucceeds(claim('s1', 1)));
  const ms = await slotMs('s1');
  for (const sid of ['27chat', 'samochat', 'cobrachat', 'cobra']) {
    await t('shipped: clip upload denied in ' + sid, assertFails(up('s1', 'posts/' + sid + '/s1/v' + ms + '.mp4', 1000, 'video/mp4')));
    await t('shipped: post with videoUrl denied in ' + sid, assertFails(ctx('s1').firestore().collection('posts').add(post('s1', sid, { imageUrl: url(sid, 's1', 'v' + ms + '.jpg'), videoUrl: url(sid, 's1', 'v' + ms + '.mp4') }))));
  }
  await t('shipped: poster-only image post still ok in 27chat', assertSucceeds(ctx('s2').firestore().collection('posts').add(post('s2', '27chat', { imageUrl: url('27chat', 's2', '1.jpg') }))));
} else {
  // rateLimits video slot
  await t('slot: first claim of the day (count 1) ok', assertSucceeds(claim('u1', 1)));
  await t('slot: second claim within 20 s fails', assertFails(claim('u1', 2)));
  await t('slot: fresh claim with count 2 fails (must start at 1)', assertFails(claim('u2', 2)));
  await seed((s) => s.doc('rateLimits/u3').set({ lastVideoAt: TS.fromMillis(Date.now() - 3600e3), videoDay: utcDay(), videoDayCount: 4 }));
  await t('slot: 5th video of the day ok', assertSucceeds(claim('u3', 5)));
  await seed((s) => s.doc('rateLimits/u4').set({ lastVideoAt: TS.fromMillis(Date.now() - 3600e3), videoDay: utcDay(), videoDayCount: 5 }));
  await t('slot: 6th video of the day fails (5/day cap)', assertFails(claim('u4', 6)));
  await t('slot: resetting the count to 1 on the same day fails', assertFails(claim('u4', 1)));
  await seed((s) => s.doc('rateLimits/u5').set({ lastVideoAt: TS.fromMillis(Date.now() - 2 * 86400e3), videoDay: utcDay(Date.now() - 2 * 86400e3), videoDayCount: 5 }));
  await t('slot: a new UTC day starts again at 1', assertSucceeds(claim('u5', 1)));
  await t('slot: claim without a videoType fails', assertFails(ctx('u11').firestore().doc('rateLimits/u11').set({ lastVideoAt: FV.serverTimestamp(), videoDay: utcDay(), videoDayCount: 1 })));
  await t('slot: claim with videoType mov fails', assertFails(claim('u12', 1, 'mov')));
  await t('slot: client-chosen lastVideoAt fails', assertFails(ctx('u6').firestore().doc('rateLimits/u6').set({ lastVideoAt: TS.fromMillis(Date.now()), videoDay: utcDay(), videoDayCount: 1 })));
  await t('slot: video keys cannot ride a post bump', assertFails(ctx('u1').firestore().doc('rateLimits/u1').set({ videoDayCount: 0 }, { merge: true })));

  // Storage clip rule
  const ms = await slotMs('u5');
  const P = (sid, name, uid = 'u5') => 'posts/' + sid + '/' + uid + '/' + name;
  await t('storage: clip named for the claimed slot ok (27chat, mp4, 8 MB)', assertSucceeds(up('u5', P('27chat', 'v' + ms + '.mp4'), 8 * MB, 'video/mp4')));
  await t('storage: overwrite of the same clip fails (create only)', assertFails(up('u5', P('27chat', 'v' + ms + '.mp4'), 1000, 'video/mp4')));
  await t('storage: second clip on the same slot fails (webm twin)', assertFails(up('u5', P('27chat', 'v' + ms + '.webm'), 1000, 'video/webm')));
  await t('storage: poster frame v<ms>.jpg ok via the image rule', assertSucceeds(up('u5', P('27chat', 'v' + ms + '.jpg'), 30000, 'image/jpeg')));
  await t('storage: unclaimed name fails', assertFails(up('u5', P('27chat', 'v' + (ms + 1) + '.mp4'), 1000, 'video/mp4')));
  await t('storage: user with no slot fails', assertFails(up('u9', P('27chat', 'v' + ms + '.mp4', 'u9'), 1000, 'video/mp4')));
  await seed((s) => s.doc('rateLimits/u7').set({ lastVideoAt: TS.fromMillis(Date.now() - 3600e3 + 123), videoDay: utcDay(), videoDayCount: 1, videoType: 'mp4' }));
  const m7 = await slotMs('u7');
  await t('storage: slot older than 10 minutes fails', assertFails(up('u7', P('27chat', 'v' + m7 + '.mp4', 'u7'), 1000, 'video/mp4')));
  await seed((s) => s.doc('rateLimits/u8').set({ lastVideoAt: TS.fromMillis(Date.now() - 1000), videoDay: utcDay(), videoDayCount: 1, videoType: 'mp4' }));
  const m8 = await slotMs('u8');
  const P8 = (sid, ext) => P(sid, 'v' + m8 + '.' + ext, 'u8');
  await t('storage: 8 MB + 1 byte fails', assertFails(up('u8', P8('27chat', 'mp4'), 8 * MB + 1, 'video/mp4')));
  await t('storage: quicktime content type fails', assertFails(up('u8', P8('27chat', 'mp4'), 1000, 'video/quicktime')));
  await t('storage: webm bytes named .mp4 fail', assertFails(up('u8', P8('27chat', 'mp4'), 1000, 'video/webm')));
  await t('storage: .mov name fails', assertFails(up('u8', P8('27chat', 'mov'), 1000, 'video/quicktime')));
  await t('storage: unverified email fails', assertFails(up('u8', P8('27chat', 'mp4'), 1000, 'video/mp4', false)));
  await t('storage: other user path fails', assertFails(up('u5', P8('27chat', 'mp4'), 1000, 'video/mp4')));
  await t('storage: room without the video switch fails (samochat)', assertFails(up('u8', P8('samochat', 'mp4'), 1000, 'video/mp4')));
  await t('storage: uploads-off room fails (popechat)', assertFails(up('u8', P8('popechat', 'mp4'), 1000, 'video/mp4')));
  await t('storage: hub id subx fails', assertFails(up('u8', P8('subx', 'mp4'), 1000, 'video/mp4')));
  await t('storage: webm name on an mp4 claim fails', assertFails(up('u8', P8('27chat', 'webm'), 2000, 'video/webm')));
  await t('storage: mp4 clip on the claimed slot ok', assertSucceeds(up('u8', P8('27chat', 'mp4'), 2000, 'video/mp4')));
  await seed((s) => s.doc('rateLimits/u10').set({ lastVideoAt: TS.fromMillis(Date.now() - 1000), videoDay: utcDay(), videoDayCount: 1, videoType: 'webm' }));
  const m10 = await slotMs('u10');
  await t('storage: webm clip on a webm claim ok', assertSucceeds(up('u10', P('27chat', 'v' + m10 + '.webm', 'u10'), 2000, 'video/webm')));
  await t('storage: stories clip rule is unchanged', assertSucceeds(up('u8', 'stories/27chat/u8/s1.mp4', 1000, 'video/mp4')));

  // Firestore post guard
  const V = (sid, uid, n) => ({ imageUrl: url(sid, uid, 'v' + n + '.jpg'), videoUrl: url(sid, uid, 'v' + n + '.mp4') });
  await t('post: video post in the switched-on room ok', assertSucceeds(ctx('u5').firestore().collection('posts').add(post('u5', '27chat', V('27chat', 'u5', ms)))));
  await t('post: videoUrl without a poster imageUrl fails', assertFails(ctx('u5').firestore().collection('posts').add(post('u5', '27chat', { videoUrl: url('27chat', 'u5', 'v' + ms + '.mp4') }))));
  await t('post: someone else\'s clip fails', assertFails(ctx('u8').firestore().collection('posts').add(post('u8', '27chat', V('27chat', 'u5', ms)))));
  await t('post: clip from another room path fails', assertFails(ctx('u5').firestore().collection('posts').add(post('u5', '27chat', V('samochat', 'u5', ms)))));
  await t('post: room without the switch fails (samochat)', assertFails(ctx('u5').firestore().collection('posts').add(post('u5', 'samochat', V('samochat', 'u5', ms)))));
  await t('post: non-storage videoUrl fails', assertFails(ctx('u5').firestore().collection('posts').add(post('u5', '27chat', { imageUrl: url('27chat', 'u5', '1.jpg'), videoUrl: 'https://evil.example/v1765990000000.mp4' }))));
  await t('post: .mov videoUrl fails', assertFails(ctx('u5').firestore().collection('posts').add(post('u5', '27chat', { imageUrl: url('27chat', 'u5', '1.jpg'), videoUrl: url('27chat', 'u5', 'v' + ms + '.mov') }))));
}
// M1 (Aegis K1): rateLimits/{uid} create must not allow seeding negative videoDayCount or stray video fields,
// and videoBump must enforce after.videoDayCount >= 1. Runs in both modes.
{
  await t('rateLimits_create_rejects_seeded_negative_videoDayCount', assertFails(
    ctx('m1_neg').firestore().doc('rateLimits/m1_neg').set({ lastMsgAt: FV.serverTimestamp(), videoDay: utcDay(), videoDayCount: -100 })
  ));
  await t('m1: create with stray videoType without lastVideoAt fails', assertFails(
    ctx('m1_type').firestore().doc('rateLimits/m1_type').set({ lastMsgAt: FV.serverTimestamp(), videoType: 'mp4' })
  ));
  await seed((s) => s.doc('rateLimits/m1_seed').set({ lastMsgAt: TS.fromMillis(Date.now() - 3600e3), videoDay: utcDay(), videoDayCount: -100 }));
  await t('m1: update from pre-seeded negative videoDayCount to -99 fails', assertFails(claim('m1_seed', -99)));
  await t('m1: normal message-only rateLimits create without video fields succeeds', assertSucceeds(
    ctx('m1_msg').firestore().doc('rateLimits/m1_msg').set({ lastMsgAt: FV.serverTimestamp() })
  ));
  await t('m1: valid first-video rateLimits create with videoDayCount 1 succeeds', assertSucceeds(claim('m1_vid', 1)));
}
// CSAM preservation hold (Quinn P1 / Juno #2): an object carrying custom metadata subxPreserve=csam cannot be
// read, overwritten or deleted by anyone through client rules, even its owner. The hold is set the way the Admin
// SDK does it (rules disabled). Normal unheld objects keep working. Runs in both modes (hold is room-independent).
{
  const H = 'h1';
  const held = 'posts/27chat/' + H + '/v1765990000001.mp4';
  const heldPoster = 'posts/27chat/' + H + '/v1765990000001.jpg';
  const heldStory = 'stories/27chat/' + H + '/s1.mp4';
  const free = 'posts/27chat/' + H + '/v1765990000002.mp4';
  const anon = () => env.unauthenticatedContext().storage();
  const putAdmin = (path, type, meta) => env.withSecurityRulesDisabled((c) => c.storage().ref(path).put(new Uint8Array(1000), Object.assign({ contentType: type }, meta ? { customMetadata: meta } : {})));
  const hold = (path) => env.withSecurityRulesDisabled((c) => c.storage().ref(path).updateMetadata({ customMetadata: { subxPreserve: 'csam', subxPreservedAt: '2026-12-17T20:00:00Z' } }));
  const exists = async (path) => { let e = true; await env.withSecurityRulesDisabled(async (c) => { try { await c.storage().ref(path).getMetadata(); } catch (x) { e = false; } }); return e; };
  const metaOf = async (path) => { let m; await env.withSecurityRulesDisabled(async (c) => { m = await c.storage().ref(path).getMetadata(); }); return m; };
  await putAdmin(held, 'video/mp4');
  await putAdmin(heldPoster, 'image/jpeg');
  await putAdmin(heldStory, 'video/mp4');
  await putAdmin(free, 'video/mp4', { firebaseStorageDownloadTokens: 'tok-free' });
  await t('hold: before the hold, signed-out read of the clip ok', assertSucceeds(anon().ref(held).getMetadata()));
  await hold(held); await hold(heldPoster); await hold(heldStory);
  await t('hold: admin set subxPreserve=csam on the clip', metaOf(held).then((m) => { if (!m.customMetadata || m.customMetadata.subxPreserve !== 'csam') throw new Error('hold not set'); }));

  await t('hold: signed-out read of held clip denied', assertFails(anon().ref(held).getMetadata()));
  await t('hold: signed-out download URL of held clip denied', assertFails(anon().ref(held).getDownloadURL()));
  await t('hold: signed-in other user read of held clip denied', assertFails(ctx('h2').storage().ref(held).getMetadata()));
  await t('hold: owner read of held clip denied', assertFails(ctx(H).storage().ref(held).getMetadata()));
  await t('hold: owner download URL of held clip denied', assertFails(ctx(H).storage().ref(held).getDownloadURL()));
  await t('hold: owner overwrite of held clip with a valid image (image rule) denied', assertFails(up(H, held, 500, 'image/jpeg')));
  await t('hold: owner overwrite of held clip with video/mp4 denied', assertFails(up(H, held, 500, 'video/mp4')));
  await t('hold: owner metadata update clearing the hold denied', assertFails(ctx(H).storage().ref(held).updateMetadata({ customMetadata: { subxPreserve: '' } })));
  await t('hold: owner delete of held clip denied', assertFails(ctx(H).storage().ref(held).delete()));
  await t('hold: held clip still exists with its hold after denied attempts', metaOf(held).then((m) => { if (m.customMetadata.subxPreserve !== 'csam' || m.contentType !== 'video/mp4') throw new Error('held clip changed'); }));
  await t('hold: owner overwrite of held poster jpg with an image denied', assertFails(up(H, heldPoster, 500, 'image/png')));
  await t('hold: owner delete of held poster jpg denied', assertFails(ctx(H).storage().ref(heldPoster).delete()));
  await t('hold: signed-out read of held poster jpg denied', assertFails(anon().ref(heldPoster).getMetadata()));
  await t('hold: owner overwrite of held story clip denied', assertFails(up(H, heldStory, 500, 'video/webm')));
  await t('hold: owner delete of held story clip denied', assertFails(ctx(H).storage().ref(heldStory).delete()));
  await t('hold: signed-out read of held story clip denied', assertFails(anon().ref(heldStory).getMetadata()));
  await t('hold: signed-in read of held story clip denied', assertFails(ctx('h2').storage().ref(heldStory).getMetadata()));

  await t('hold: normal unheld clip signed-out read ok', assertSucceeds(anon().ref(free).getMetadata()));
  await t('hold: normal unheld clip signed-in read ok', assertSucceeds(ctx('h2').storage().ref(free).getMetadata()));
  await t('hold: normal image upload (no metadata) still ok', assertSucceeds(up(H, 'posts/27chat/' + H + '/plain.jpg', 500, 'image/jpeg')));
  await t('hold: normal image overwrite (no metadata) still ok', assertSucceeds(up(H, 'posts/27chat/' + H + '/plain.jpg', 600, 'image/png')));
  await t('hold: other user delete of normal unheld clip denied', assertFails(ctx('h2').storage().ref(free).delete()));
  await t('hold: owner delete of normal unheld clip ok', assertSucceeds(ctx(H).storage().ref(free).delete()));
  await t('hold: normal unheld clip is gone after owner delete', exists(free).then((e) => { if (e) throw new Error('still exists'); }));
  await t('hold: owner delete of normal image ok', assertSucceeds(ctx(H).storage().ref('posts/27chat/' + H + '/plain.jpg').delete()));
}
console.log(results.join('\n'));
console.log('\n' + (results.length - failN) + '/' + results.length + ' pass (' + (SHIPPED ? 'SHIPPED' : 'VIDEO ON for 27chat') + ')');
await env.cleanup();
process.exit(failN ? 1 : 0);
