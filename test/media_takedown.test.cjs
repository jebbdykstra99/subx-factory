// node --test test/media_takedown.test.cjs
// Video media takedown (2026-12-17): non-CSAM cancels the token AND deletes clip + poster; CSAM is never deleted.
const test = require('node:test');
const assert = require('node:assert/strict');
const { parseArgs, buildHidePlan, executeHidePlan, takeDownMedia, main } = require('../tools/takedown/hide_content.cjs');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

const NOW = new Date('2026-12-17T20:00:00.000Z');
const CLIP = 'posts/27chat/u1/v1765990000000.mp4';
const POSTER = 'posts/27chat/u1/v1765990000000.jpg';
const argv = (...a) => ['node', 'hide_content.cjs', ...a];
function fakeAdmin(existingByPath = {}) {
  const calls = [];
  const admin = { apps: [1], storage: () => ({ bucket: (b) => ({ file: (p) => ({
    getMetadata: async () => {
      const entry = existingByPath[p];
      if (entry instanceof Error) throw entry;
      return [{ metadata: entry || {} }];
    },
    setMetadata: async (m) => { calls.push(['setMetadata', b, p, m]); },
    delete: async (o) => { calls.push(['delete', b, p, o]); }
  }) }) }) };
  return { admin, calls };
}
const fakeClient = (writes) => async () => ({ post: async (url, body) => { writes.push(body); return { body: { commitTime: 'T' } }; } });

for (const reason of ['ncii', 'copyright', 'violent_offensive', 'hate', 'impersonation']) {
  test('non-CSAM (' + reason + '): cancels the token then deletes clip and poster; hide doc still written', async () => {
    const p = parseArgs(argv('--site', 'cobrachat', '--post', 'p1', '--reason', reason, '--media-takedown', '--object-path', CLIP.replace('27chat', 'cobra'), '--object-path', POSTER.replace('27chat', 'cobra'), '--commit'));
    const plan = buildHidePlan(p, NOW);
    assert.deepEqual(plan.mediaPlan.map((m) => m.action), ['delete', 'delete']);
    const { admin, calls } = fakeAdmin(); const writes = [];
    const res = await executeHidePlan(plan, { clientFactory: fakeClient(writes), adminSdk: admin });
    assert.equal(writes.length, 1);
    assert.ok(writes[0].writes.every((w) => w.update && !w.delete), 'Firestore: create/update only, never delete');
    assert.deepEqual(calls.map((c) => c[0] + ' ' + c[2]), [
      'setMetadata ' + CLIP.replace('27chat', 'cobra'), 'delete ' + CLIP.replace('27chat', 'cobra'),
      'setMetadata ' + POSTER.replace('27chat', 'cobra'), 'delete ' + POSTER.replace('27chat', 'cobra')]);
    assert.equal(calls[0][3].metadata.firebaseStorageDownloadTokens, null);
    assert.ok(res.media.every((m) => m.deleted && m.tokenRevoked));
  });
}

test('CSAM carve-out: token cancelled + preservation hold, NO delete call ever', async () => {
  const p = parseArgs(argv('--site', '27chat', '--post', 'p1', '--reason', 'csam', '--media-takedown', '--object-path', CLIP, '--object-path', POSTER, '--commit'));
  const plan = buildHidePlan(p, NOW);
  assert.deepEqual(plan.mediaPlan.map((m) => m.action), ['preserve', 'preserve']);
  const { admin, calls } = fakeAdmin();
  const res = await executeHidePlan(plan, { clientFactory: fakeClient([]), adminSdk: admin });
  assert.ok(calls.every((c) => c[0] === 'setMetadata'), 'no delete for CSAM');
  assert.equal(calls.length, 2);
  for (const c of calls) {
    assert.equal(c[3].metadata.firebaseStorageDownloadTokens, null);
    assert.equal(c[3].metadata.subxPreserve, 'csam');
  }
  assert.ok(res.media.every((m) => m.preserved && !m.deleted));
});

test('CSAM carve-out holds even if a plan is tampered to "delete"', async () => {
  const { admin, calls } = fakeAdmin();
  await assert.rejects(takeDownMedia({ objectPath: CLIP, action: 'delete', metadataPatch: { metadata: {} } }, 'csam', { adminSdk: admin }), /CSAM_PRESERVE/);
  assert.equal(calls.length, 0, 'nothing touched Storage');
});

test('dry run (default) makes zero Storage or Firestore calls', async () => {
  const p = parseArgs(argv('--site', '27chat', '--post', 'p1', '--reason', 'ncii', '--media-takedown', '--object-path', CLIP));
  const plan = buildHidePlan(p, NOW);
  const { admin, calls } = fakeAdmin();
  const res = await executeHidePlan(plan, { clientFactory: () => { throw new Error('no network in dry run'); }, adminSdk: admin });
  assert.equal(res.committed, false);
  assert.equal(calls.length, 0);
});

test('media paths must belong to the named room; --media-takedown needs a path; --delete stays forbidden', () => {
  assert.throws(() => parseArgs(argv('--site', '27chat', '--post', 'p1', '--media-takedown')), /MISSING_OBJECT_PATH/);
  assert.throws(() => parseArgs(argv('--site', '27chat', '--post', 'p1', '--media-takedown', '--object-path', 'posts/samochat/u1/v1.mp4')), /INVALID_MEDIA_PATH/);
  assert.throws(() => parseArgs(argv('--site', '27chat', '--post', 'p1', '--media-takedown', '--object-path', 'config/allowedSites')), /INVALID_MEDIA_PATH/);
  assert.throws(() => parseArgs(argv('--site', '27chat', '--post', 'p1', '--media-takedown', '--object-path', 'posts/27chat/../x')), /INVALID_OBJECT_PATH/);
  assert.throws(() => parseArgs(argv('--site', '27chat', '--post', 'p1', '--delete')), /FORBIDDEN_FLAG/);
  const p = parseArgs(argv('--site', '27chat', '--story', 's1', '--reason', 'ncii', '--media-takedown', '--object-path', 'stories/27chat/u1/s1.mp4'));
  assert.equal(p.objectPaths.length, 1);
});

test('legacy --revoke-token path is unchanged (token only, no delete)', async () => {
  const p = parseArgs(argv('--site', '27chat', '--post', 'p1', '--reason', 'ncii', '--revoke-token', '--object-path', CLIP, '--commit'));
  const plan = buildHidePlan(p, NOW);
  assert.equal(plan.mediaTakedown, false);
  const { admin, calls } = fakeAdmin();
  await executeHidePlan(plan, { clientFactory: fakeClient([]), adminSdk: admin });
  assert.deepEqual(calls.map((c) => c[0]), ['setMetadata']);
});

test('--media-takedown without an explicit --reason fails closed (Juno K2 #1)', async () => {
  assert.throws(() => parseArgs(argv('--site', '27chat', '--post', 'p1', '--media-takedown', '--object-path', CLIP, '--object-path', POSTER, '--commit')), /MISSING_REASON/);
  assert.throws(() => parseArgs(argv('--site', '27chat', '--post', 'p1', '--media-takedown', '--object-path', CLIP)), /MISSING_REASON/);
  assert.throws(() => parseArgs(argv('--site', '27chat', '--story', 's1', '--media-takedown', '--object-path', 'stories/27chat/u1/s1.mp4', '--commit')), /MISSING_REASON/);
  // main() refuses before building a plan or touching Firestore/Storage, even with injected fakes.
  const { admin, calls } = fakeAdmin(); const writes = [];
  await assert.rejects(main(argv('--site', '27chat', '--post', 'p1', '--media-takedown', '--object-path', CLIP, '--object-path', POSTER, '--commit'),
    { clientFactory: fakeClient(writes), adminSdk: admin }), /MISSING_REASON/);
  assert.equal(writes.length, 0, 'no Firestore writes');
  assert.equal(calls.length, 0, 'no Storage calls');
  // CLI process exits non-zero with the clear error.
  const cli = spawnSync(process.execPath, [path.join(__dirname, '..', 'tools', 'takedown', 'hide_content.cjs'),
    '--site', '27chat', '--post', 'p1', '--media-takedown', '--object-path', CLIP, '--commit'], { encoding: 'utf8' });
  assert.notEqual(cli.status, 0);
  assert.match(cli.stderr, /MISSING_REASON/);
  // An explicit --reason is accepted, including the old default spelled out.
  assert.equal(parseArgs(argv('--site', '27chat', '--post', 'p1', '--reason', 'ncii', '--media-takedown', '--object-path', CLIP)).reasonExplicit, true);
  assert.equal(parseArgs(argv('--site', '27chat', '--post', 'p1', '--reason=csam', '--media-takedown', '--object-path', CLIP)).reason, 'csam');
});

test('non-media-takedown runs keep the default reason ncii', () => {
  const p = parseArgs(argv('--site', '27chat', '--post', 'p1'));
  assert.equal(p.reason, 'ncii');
  assert.equal(p.reasonExplicit, false);
  assert.equal(parseArgs(argv('--site', '27chat', '--post', 'p1', '--revoke-token', '--object-path', CLIP)).reason, 'ncii');
});

test('media_takedown_refuses_delete_on_already_held_object', async () => {
  // Direct takeDownMedia call with non-CSAM reason must refuse if object already has subxPreserve=csam.
  const { admin, calls } = fakeAdmin({ [CLIP]: { subxPreserve: 'csam', subxPreservedAt: '2026-12-17T20:00:00Z' } });
  await assert.rejects(
    takeDownMedia({ objectPath: CLIP, action: 'delete', metadataPatch: { metadata: { firebaseStorageDownloadTokens: null } } }, 'ncii', { adminSdk: admin }),
    /CSAM_PRESERVE/
  );
  assert.equal(calls.filter((c) => c[0] === 'delete').length, 0, 'zero delete() calls on held object');
  assert.equal(calls.length, 0, 'no mutating Storage calls on held object');

  // Full executeHidePlan with --reason ncii --media-takedown --commit also refuses on an already-held clip.
  const p = parseArgs(argv('--site', '27chat', '--post', 'p1', '--reason', 'ncii', '--media-takedown', '--object-path', CLIP, '--commit'));
  const plan = buildHidePlan(p, NOW);
  const { admin: admin2, calls: calls2 } = fakeAdmin({ [CLIP]: { subxPreserve: 'csam' } });
  await assert.rejects(executeHidePlan(plan, { clientFactory: fakeClient([]), adminSdk: admin2 }), /CSAM_PRESERVE/);
  assert.equal(calls2.filter((c) => c[0] === 'delete').length, 0, 'zero delete() calls via executeHidePlan');

  // Case-insensitive reason 'CSAM' also triggers the carve-out before any Storage call.
  const { admin: admin3, calls: calls3 } = fakeAdmin();
  await assert.rejects(
    takeDownMedia({ objectPath: CLIP, action: 'delete', metadataPatch: { metadata: {} } }, 'CSAM', { adminSdk: admin3 }),
    /CSAM_PRESERVE/
  );
  assert.equal(calls3.length, 0, 'zero Storage calls for uppercase CSAM');

  // Non-CSAM delete still proceeds if getMetadata returns 404 (object already absent).
  const err404 = Object.assign(new Error('Not Found'), { code: 404 });
  const { admin: admin4, calls: calls4 } = fakeAdmin({ [CLIP]: err404 });
  const res4 = await takeDownMedia({ objectPath: CLIP, action: 'delete', metadataPatch: { metadata: { firebaseStorageDownloadTokens: null } } }, 'ncii', { adminSdk: admin4 });
  assert.equal(res4.deleted, true);
  assert.equal(calls4.filter((c) => c[0] === 'delete').length, 1);
});
