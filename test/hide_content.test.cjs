const test = require('node:test');
const assert = require('node:assert/strict');
const {
  ADMIN_UID,
  STORAGE_BUCKET,
  ROOM_TO_SITE_ID,
  ALLOWED_REASONS,
  parseArgs,
  buildHidePlan,
  executeHidePlan,
  main
} = require('../tools/takedown/hide_content.cjs');

const FIXED_NOW = new Date('2026-10-22T22:45:00.000Z'); // 16:45:00 MDT

test('ALLOWED_REASONS includes all 8 values (ncii, copyright, violent_offensive, hate, impersonation, csam, admin_takedown, abuse)', () => {
  const expected = ['ncii', 'copyright', 'violent_offensive', 'hate', 'impersonation', 'csam', 'admin_takedown', 'abuse'];
  assert.deepEqual([...ALLOWED_REASONS], expected);
  for (const r of expected) {
    const p = parseArgs(['node', 'hide_content.cjs', '--site', 'gpchat', '--post', 'p1', '--reason', r]);
    assert.equal(p.reason, r);
  }
});

test('defaults to DRY_RUN and resolves all 20 room names to canonical siteId', () => {
  const p = parseArgs(['node', 'hide_content.cjs', '--site', 'boozechat', '--post', 'p123', '--reason', 'ncii']);
  assert.equal(p.dryRun, true);
  assert.equal(p.commit, false);
  assert.equal(p.siteId, 'booze');

  const plan = buildHidePlan(p, FIXED_NOW);
  assert.equal(plan.mode, 'DRY_RUN');
  assert.equal(plan.hideDocPath, 'hides/booze_p123');
  assert.equal(plan.reportDocPath, 'reports/cli_hide_booze_p123');
  assert.equal(plan.hideDoc.reporterUid, ADMIN_UID);
  assert.ok(plan.timestampMT.includes('MDT') || plan.timestampMT.includes('MST'));
  assert.equal(plan.timestampUTC, '2026-10-22T22:45:00.000Z');
  // Never contains post text or mediaUrl
  assert.equal('text' in plan.hideDoc, false);
  assert.equal('imageUrl' in plan.hideDoc, false);
  assert.equal('text' in plan.reportDoc, false);
});

test('supports --story and --author targets and maps short/long siteIds', () => {
  const ps = parseArgs(['node', 'hide_content.cjs', '--site', 'boyfriendchat', '--story', 's99', '--reason', 'impersonation']);
  const planS = buildHidePlan(ps, FIXED_NOW);
  assert.equal(planS.siteId, 'boyfriend');
  assert.equal(planS.hideDocPath, 'hides/boyfriend_story:s99');
  assert.equal(planS.hideDoc.postId, 'story:s99');
  assert.equal(planS.reportDoc.storyId, 's99');

  const pa = parseArgs(['node', 'hide_content.cjs', '--site', 'buffettchat', '--author', 'badUid', '--reason', 'csam']);
  const planA = buildHidePlan(pa, FIXED_NOW);
  assert.equal(planA.siteId, 'buffettchat');
  assert.equal(planA.hideDocPath, 'hides/buffettchat_uid:badUid');
  assert.equal(planA.reportDoc.targetUid, 'badUid');
});

test('refuses restore, unhide, delete, remove, purge, and destroy flags (strictly HIDE-ONLY)', () => {
  for (const bad of ['--restore', '--unhide', '--delete', '--remove', '--purge', '--destroy', '--delete=p1']) {
    assert.throws(
      () => parseArgs(['node', 'hide_content.cjs', '--site', 'gpchat', '--post', 'p1', bad]),
      /FORBIDDEN_FLAG/
    );
  }
});

test('refuses unknown site, missing target, multiple targets, invalid reason, or --revoke-token without --object-path', () => {
  assert.throws(() => parseArgs(['node', 'hide_content.cjs', '--post', 'p1']), /MISSING_SITE/);
  assert.throws(() => parseArgs(['node', 'hide_content.cjs', '--site', 'notaroom', '--post', 'p1']), /INVALID_SITE/);
  assert.throws(() => parseArgs(['node', 'hide_content.cjs', '--site', 'gpchat']), /TARGET_REQUIRED/);
  assert.throws(() => parseArgs(['node', 'hide_content.cjs', '--site', 'gpchat', '--post', 'p1', '--story', 's1']), /TARGET_REQUIRED/);
  assert.throws(() => parseArgs(['node', 'hide_content.cjs', '--site', 'gpchat', '--post', 'p1', '--reason', 'bogus']), /INVALID_REASON/);
  assert.throws(() => parseArgs(['node', 'hide_content.cjs', '--site', 'gpchat', '--post', 'p1', '--revoke-token']), /MISSING_OBJECT_PATH/);
});

test('DRY_RUN performs zero network calls; COMMIT sends only create/update writes (no delete)', async () => {
  let called = 0;
  const pDry = parseArgs(['node', 'hide_content.cjs', '--site', 'gpchat', '--post', 'p1']);
  const resDry = await executeHidePlan(buildHidePlan(pDry, FIXED_NOW), {
    clientFactory: async () => { called++; return {}; }
  });
  assert.equal(resDry.committed, false);
  assert.equal(resDry.tokenRevoked, false);
  assert.equal(called, 0);

  let postedUrl = '';
  let postedBody = null;
  const pCommit = parseArgs(['node', 'hide_content.cjs', '--site', 'gpchat', '--post', 'p1', '--reason', 'ncii', '--commit']);
  const resCommit = await executeHidePlan(buildHidePlan(pCommit, FIXED_NOW), {
    clientFactory: async () => ({
      post: async (url, body) => {
        postedUrl = url;
        postedBody = body;
        return { body: { commitTime: '2026-10-22T22:45:01Z' } };
      }
    })
  });
  assert.equal(resCommit.committed, true);
  assert.equal(resCommit.tokenRevoked, false);
  assert.ok(postedUrl.endsWith('/documents:commit'));
  assert.equal(postedBody.writes.length, 2);
  // Verify NO delete operation exists in commitWrites
  for (const w of postedBody.writes) {
    assert.equal('delete' in w, false);
    assert.ok(w.update && w.update.name);
  }
});

test('--revoke-token --object-path prints dry-run plan and clears metadata.firebaseStorageDownloadTokens via admin.storage().bucket() on --commit', async () => {
  const objPath = 'posts/samochat/uBad/1761170000_img.jpg';
  const pDry = parseArgs([
    'node', 'hide_content.cjs',
    '--site', 'samochat',
    '--post', 'pMedia1',
    '--reason', 'copyright',
    '--revoke-token',
    '--object-path', objPath
  ]);
  assert.equal(pDry.revokeToken, true);
  assert.equal(pDry.objectPath, objPath);
  const planDry = buildHidePlan(pDry, FIXED_NOW);
  assert.deepEqual(planDry.tokenRevocationPlan, {
    bucket: STORAGE_BUCKET,
    objectPath: objPath,
    metadataPatch: { metadata: { firebaseStorageDownloadTokens: null } }
  });

  // Verify console output in dry-run mentions objectPath and firebaseStorageDownloadTokens
  const logs = [];
  const origLog = console.log;
  console.log = (...args) => logs.push(args.join(' '));
  try {
    await main([
      'node', 'hide_content.cjs',
      '--site', 'samochat',
      '--post', 'pMedia1',
      '--reason', 'copyright',
      '--revoke-token',
      '--object-path', objPath
    ], { now: FIXED_NOW });
  } finally {
    console.log = origLog;
  }
  assert.ok(logs.some((l) => l.includes('firebaseStorageDownloadTokens') && l.includes(objPath)));

  // Verify --commit clears metadata.firebaseStorageDownloadTokens via admin.storage().bucket()
  let bucketArg = '';
  let fileArg = '';
  let metadataArg = null;
  const fakeAdmin = {
    apps: [{}],
    storage: () => ({
      bucket: (b) => {
        bucketArg = b;
        return {
          file: (f) => {
            fileArg = f;
            return {
              setMetadata: async (m) => { metadataArg = m; }
            };
          }
        };
      }
    })
  };
  const pCommit = parseArgs([
    'node', 'hide_content.cjs',
    '--site', 'samochat',
    '--post', 'pMedia1',
    '--reason', 'violent_offensive',
    '--revoke-token',
    '--object-path', objPath,
    '--commit'
  ]);
  const resCommit = await executeHidePlan(buildHidePlan(pCommit, FIXED_NOW), {
    clientFactory: async () => ({
      post: async () => ({ body: { commitTime: '2026-10-22T22:45:01Z' } })
    }),
    adminSdk: fakeAdmin
  });
  assert.equal(resCommit.committed, true);
  assert.equal(resCommit.tokenRevoked, true);
  assert.equal(bucketArg, STORAGE_BUCKET);
  assert.equal(fileArg, objPath);
  assert.deepEqual(metadataArg, { metadata: { firebaseStorageDownloadTokens: null } });
});

test('covers all 20 SubX rooms in ROOM_TO_SITE_ID', () => {
  const all20 = [
    'gpchat', 'samochat', '415chat', 'bartchat', '27chat', '808chat',
    'buffettchat', 'buffetchat', 'boozechat', 'boyfriendchat', 'ciachat',
    'cobrachat', 'gaichat', 'popechat', 'recruitchat', '311chat',
    'airlineschat', 'amachat', 'atmchat', 'behindtheblackwall'
  ];
  for (const room of all20) {
    assert.ok(ROOM_TO_SITE_ID[room], `missing mapping for ${room}`);
  }
});
