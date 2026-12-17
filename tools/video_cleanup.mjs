#!/usr/bin/env node
// Orphaned video cleanup for SubX (subx-skins). DRY RUN BY DEFAULT. 2026-12-17, Jebb t4860u.
//
//   node tools/video_cleanup.mjs                                   dry run: list what would be deleted, touch nothing
//   node tools/video_cleanup.mjs --json plan.json                  dry run, also write the plan (outside the repo)
//   node tools/video_cleanup.mjs --apply --project subx-skins      OWNER ONLY (Jebb's go): delete the planned objects
//
// What it removes (after a 24 h grace so an upload in progress is never touched):
//   1. Post clips and posters posts/<siteId>/<uid>/v<13 digits>.(mp4|webm|jpg) that no /posts doc references
//      (videoUrl or imageUrl), i.e. left behind by a deleted post or an upload whose post never committed.
//   2. Story media stories/<siteId>/<uid>/<file> whose story doc is gone or expired (expiresAt older than the
//      grace). Expired Stories' files otherwise sit in Storage forever.
// What it never removes:
//   - anything carrying the CSAM preservation hold (custom metadata subxPreserve, set by
//     tools/takedown/hide_content.cjs --reason csam): Aegis's preserve-and-report process owns that evidence;
//   - anything referenced by a /posts or a live /stories doc, or under any other prefix (old image posts are
//     out of scope); Firestore docs (this tool reads Firestore, it never writes it).
// Needs firebase-admin and Application Default Credentials for --apply/real listing (npm i firebase-admin in a
// scratch dir). Never run it from CI. The planning logic is pure and unit-tested (test/video_cleanup.test.js).

export const GRACE_MS = 24 * 3600 * 1000;
export const BUCKET = 'subx-skins.firebasestorage.app';
const POST_VIDEO_RE = /^posts\/[A-Za-z0-9_-]{1,64}\/[A-Za-z0-9]{1,128}\/v[0-9]{13}\.(mp4|webm|jpg)$/;
const STORY_RE = /^stories\/[A-Za-z0-9_-]{1,64}\/[A-Za-z0-9]{1,128}\/[A-Za-z0-9._-]{1,128}$/;

// Storage download URL -> object path (posts%2F27chat%2Fuid%2Fv1.mp4 -> posts/27chat/uid/v1.mp4), or ''.
export function objectPathFromUrl(u) {
  if (typeof u !== 'string') return '';
  const m = /^https:\/\/firebasestorage\.googleapis\.com\/v0\/b\/[^/]+\/o\/([^?#]+)/.exec(u);
  if (!m) return '';
  try { return decodeURIComponent(m[1]); } catch { return ''; }
}

const ms = (v) => (v == null ? null : typeof v === 'number' ? v : v.toMillis ? v.toMillis() : Date.parse(v));

// objects: [{ name, created (ms), metadata }]; posts: [{ id, videoUrl, imageUrl }];
// stories: [{ id, mediaUrl, posterUrl, expiresAt }]. Returns { delete: [...], keep: { reason: count } }.
export function planCleanup({ objects, posts, stories, now = Date.now(), graceMs = GRACE_MS }) {
  const postRefs = new Set();
  for (const p of posts || []) for (const k of ['videoUrl', 'imageUrl']) { const o = objectPathFromUrl(p[k]); if (o) postRefs.add(o); }
  const liveStory = new Set();
  const expiredStory = new Set();
  for (const s of stories || []) {
    const exp = ms(s.expiresAt);
    const expired = exp != null && exp < now - graceMs;
    for (const k of ['mediaUrl', 'posterUrl']) { const o = objectPathFromUrl(s[k]); if (o) (expired ? expiredStory : liveStory).add(o); }
  }
  const out = { delete: [], keep: {} };
  const keep = (why) => { out.keep[why] = (out.keep[why] || 0) + 1; };
  for (const o of objects || []) {
    const md = (o.metadata && (o.metadata.metadata || o.metadata)) || {};
    if (md.subxPreserve) { keep('preservation hold (CSAM, Aegis)'); continue; }
    const young = !(ms(o.created) < now - graceMs);
    if (POST_VIDEO_RE.test(o.name)) {
      if (postRefs.has(o.name)) keep('referenced by a post');
      else if (young) keep('inside the 24 h grace');
      else out.delete.push({ name: o.name, why: 'post clip/poster with no post' });
    } else if (STORY_RE.test(o.name)) {
      if (liveStory.has(o.name)) keep('live story');
      else if (young) keep('inside the 24 h grace');
      else out.delete.push({ name: o.name, why: expiredStory.has(o.name) ? 'expired story' : 'story media with no story' });
    } else keep('out of scope');
  }
  return out;
}

function parseArgs(argv) {
  const a = { apply: false, project: '', json: '' };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--apply') a.apply = true;
    else if (argv[i] === '--project') a.project = argv[++i] || '';
    else if (argv[i] === '--json') a.json = argv[++i] || '';
    else throw new Error('unknown argument: ' + argv[i]);
  }
  if (a.apply && a.project !== 'subx-skins') throw new Error('--apply needs --project subx-skins (owner-only; Jebb approves every live delete)');
  return a;
}

async function main(argv) {
  const args = parseArgs(argv);
  let admin;
  try { admin = (await import('firebase-admin')).default; } catch {
    console.error('video_cleanup: firebase-admin is not installed. Dry-run planning needs read access too; install it in a scratch dir.');
    process.exit(2);
  }
  if (!admin.apps.length) admin.initializeApp({ projectId: 'subx-skins', storageBucket: BUCKET });
  const bucket = admin.storage().bucket(BUCKET);
  const objects = [];
  for (const prefix of ['posts/', 'stories/']) {
    const [files] = await bucket.getFiles({ prefix });
    for (const f of files) objects.push({ name: f.name, created: Date.parse(f.metadata.timeCreated), metadata: f.metadata.metadata || {} });
  }
  const db = admin.firestore();
  const posts = (await db.collection('posts').select('videoUrl', 'imageUrl').get()).docs.map((d) => ({ id: d.id, ...d.data() }));
  const stories = (await db.collection('stories').select('mediaUrl', 'posterUrl', 'expiresAt').get()).docs.map((d) => ({ id: d.id, ...d.data() }));
  const plan = planCleanup({ objects, posts, stories });
  console.log((args.apply ? '[APPLY] ' : '[DRY-RUN] ') + plan.delete.length + ' objects to delete; kept: ' + JSON.stringify(plan.keep));
  for (const d of plan.delete) console.log('  ' + (args.apply ? 'delete ' : 'would delete ') + d.name + '  (' + d.why + ')');
  if (args.json) (await import('node:fs')).writeFileSync(args.json, JSON.stringify(plan, null, 2) + '\n');
  if (!args.apply) { console.log('Dry run only. Nothing was deleted.'); return; }
  for (const d of plan.delete) await bucket.file(d.name).delete({ ignoreNotFound: true });
  console.log('Deleted ' + plan.delete.length + ' objects.');
}

if (import.meta.url === 'file://' + process.argv[1]) {
  main(process.argv.slice(2)).catch((e) => { console.error('video_cleanup: ' + e.message); process.exit(1); });
}
