// node test/video_cleanup.test.js  — planning logic of tools/video_cleanup.mjs (no network, no deletes).
import assert from 'node:assert/strict';
import { planCleanup, objectPathFromUrl, GRACE_MS } from '../tools/video_cleanup.mjs';
const NOW = Date.UTC(2026, 11, 17, 20);
const OLD = NOW - GRACE_MS - 1000, NEW = NOW - 60000;
const U = (p) => 'https://firebasestorage.googleapis.com/v0/b/subx-skins.firebasestorage.app/o/' + encodeURIComponent(p) + '?alt=media&token=abc';
let n = 0; const ok = (name, fn) => { fn(); n++; console.log('ok   ' + name); };

ok('objectPathFromUrl decodes Storage download URLs and rejects others', () => {
  assert.equal(objectPathFromUrl(U('posts/27chat/u1/v1765990000000.mp4')), 'posts/27chat/u1/v1765990000000.mp4');
  assert.equal(objectPathFromUrl('https://evil.example/o/posts%2Fx'), '');
  assert.equal(objectPathFromUrl(null), '');
});
const objects = [
  { name: 'posts/27chat/u1/v1765990000000.mp4', created: OLD },            // referenced
  { name: 'posts/27chat/u1/v1765990000000.jpg', created: OLD },            // referenced poster
  { name: 'posts/27chat/u2/v1765990000001.mp4', created: OLD },            // deleted post -> delete
  { name: 'posts/27chat/u2/v1765990000001.jpg', created: OLD },            // its poster -> delete
  { name: 'posts/27chat/u3/v1765990000002.webm', created: NEW },           // upload in progress -> keep
  { name: 'posts/27chat/u4/v1765990000003.mp4', created: OLD, metadata: { subxPreserve: 'csam' } }, // CSAM hold
  { name: 'posts/27chat/u5/1700000000000.jpg', created: OLD },             // old image post: out of scope
  { name: 'stories/cobra/u6/s1.mp4', created: OLD },                       // expired story -> delete
  { name: 'stories/cobra/u7/s2.mp4', created: OLD },                       // live story -> keep
  { name: 'stories/cobra/u8/s3.mp4', created: OLD },                       // no story doc -> delete
  { name: 'stories/cobra/u9/s4.mp4', created: OLD, metadata: { metadata: { subxPreserve: 'csam' } } }, // hold (nested shape)
  { name: 'config/x.json', created: OLD }
];
const posts = [{ id: 'p1', videoUrl: U('posts/27chat/u1/v1765990000000.mp4'), imageUrl: U('posts/27chat/u1/v1765990000000.jpg') }];
const stories = [
  { id: 's1', mediaUrl: U('stories/cobra/u6/s1.mp4'), expiresAt: NOW - GRACE_MS - 5000 },
  { id: 's2', mediaUrl: U('stories/cobra/u7/s2.mp4'), expiresAt: NOW + 3600e3 },
  { id: 's4', mediaUrl: U('stories/cobra/u9/s4.mp4'), expiresAt: NOW - 3 * GRACE_MS }
];
const plan = planCleanup({ objects, posts, stories, now: NOW });
ok('deletes only orphaned clips/posters and expired or orphaned story media', () => {
  assert.deepEqual(plan.delete.map((d) => d.name).sort(), [
    'posts/27chat/u2/v1765990000001.jpg', 'posts/27chat/u2/v1765990000001.mp4', 'stories/cobra/u6/s1.mp4', 'stories/cobra/u8/s3.mp4']);
});
ok('never deletes CSAM-held objects, referenced media, young uploads, or out-of-scope files', () => {
  const del = new Set(plan.delete.map((d) => d.name));
  for (const k of ['posts/27chat/u4/v1765990000003.mp4', 'stories/cobra/u9/s4.mp4', 'posts/27chat/u1/v1765990000000.mp4', 'posts/27chat/u3/v1765990000002.webm', 'posts/27chat/u5/1700000000000.jpg', 'config/x.json', 'stories/cobra/u7/s2.mp4']) assert.ok(!del.has(k), k);
  assert.equal(plan.keep['preservation hold (CSAM, Aegis)'], 2);
});
ok('CLI refuses --apply without --project subx-skins and defaults to dry run', async () => {
  const src = (await import('node:fs')).readFileSync(new URL('../tools/video_cleanup.mjs', import.meta.url), 'utf8');
  assert.match(src, /DRY RUN BY DEFAULT/);
  assert.match(src, /--apply needs --project subx-skins/);
  assert.match(src, /if \(!args\.apply\) \{ console\.log\('Dry run only\. Nothing was deleted\.'\); return; \}/);
});
console.log('video_cleanup: ' + n + ' passed');
