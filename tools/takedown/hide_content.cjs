#!/usr/bin/env node
'use strict';

/**
 * HIDE-ONLY Admin CLI for SubX (subx-skins) — 2026-10-22.
 *
 * SAFETY & POLICY GUARANTEES:
 *   1. HIDE-ONLY: Can ONLY create `/hides/{siteId}_{targetId}` and `/reports/{reportId}` (status: 'actioned').
 *      It NEVER restores (deletes `/hides/...`), NEVER deletes `/posts` or `/stories` docs, and NEVER prints
 *      or logs post text, story text, or media URLs so no operator/agent ever views reported content.
 *   2. DRY-RUN BY DEFAULT: Unless `--commit` is explicitly passed, this script performs ZERO network calls
 *      and prints the exact payload + timestamp in America/Denver (MT) and UTC.
 *   3. OPTIONAL TOKEN REVOCATION: When `--revoke-token` and `--object-path <path>` are passed,
 *      `--dry-run` prints the Storage object path whose `firebaseStorageDownloadTokens` would be cleared,
 *      and `--commit` clears `metadata.firebaseStorageDownloadTokens` via `admin.storage().bucket()`.
 *   4. MEDIA TAKEDOWN (2026-12-17, short-form video posts; Jebb t4860u): `--media-takedown` with one or more
 *      `--object-path` (e.g. the clip posts/<siteId>/<uid>/v<ms>.mp4 AND its poster v<ms>.jpg) cancels each
 *      object's download token and then DELETES the Storage object. Firestore /posts and /stories docs are
 *      still never deleted, and the hide marker is written exactly as before.
 *      CSAM CARVE-OUT: with `--reason csam` the media is NEVER deleted. The helper cancels the download
 *      token (public access stops) and sets a preservation hold (metadata subxPreserve=csam) so the
 *      evidence stays intact for Aegis's preserve-and-report process (report to NCMEC; nobody views it).
 *      tools/video_cleanup.mjs skips every object carrying that hold. Both the plan and the executor refuse
 *      a CSAM delete, so a code path that tried one would throw before touching Storage.
 *      --media-takedown REQUIRES an explicit --reason; without it the helper refuses (non-zero exit, no writes)
 *      instead of falling back to the default ncii, which would delete CSAM evidence.
 *
 * Usage:
 *   node hide_content.cjs --site <siteId|room> (--post <postId> | --story <storyId> | --author <uid>) [--reason ncii|copyright|violent_offensive|hate|impersonation|csam|admin_takedown|abuse] [--report-id <id>] [--revoke-token --object-path <path>] [--media-takedown --object-path <clip> --object-path <poster>] [--commit]
 */

const ADMIN_UID = 'o774wL9hUVSi19EkDCgLqQomP8i2';
const PROJECT = 'subx-skins';
const STORAGE_BUCKET = `${PROJECT}.firebasestorage.app`;

// All 20 rooms -> canonical site.json siteId
const ROOM_TO_SITE_ID = Object.freeze({
  '27chat': '27chat',
  '311chat': '311chat',
  '415chat': '415chat',
  '808chat': '808chat',
  airlines: 'airlineschat',
  airlineschat: 'airlineschat',
  ama: 'amachat',
  amachat: 'amachat',
  atm: 'atmchat',
  atmchat: 'atmchat',
  bartchat: 'bartchat',
  behindtheblackwall: 'behindtheblackwall',
  btbw: 'behindtheblackwall',
  booze: 'booze',
  boozechat: 'booze',
  boyfriend: 'boyfriend',
  boyfriendchat: 'boyfriend',
  buffet: 'buffet',
  buffetchat: 'buffet',
  buffettchat: 'buffettchat',
  cia: 'cia',
  ciachat: 'cia',
  cobra: 'cobra',
  cobrachat: 'cobra',
  gaichat: 'gaichat',
  gpchat: 'gpchat',
  popechat: 'popechat',
  recruitchat: 'recruitchat',
  samochat: 'samochat'
});

const ALLOWED_REASONS = new Set([
  'ncii',
  'copyright',
  'violent_offensive',
  'hate',
  'impersonation',
  'csam',
  'admin_takedown',
  'abuse'
]);
const FORBIDDEN_FLAGS = new Set([
  '--restore', '--unhide', '--delete', '--remove', '--purge', '--destroy'
]);

function formatTimestamps(now = new Date()) {
  const utc = now.toISOString();
  const mt = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/Denver',
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
    hour12: false,
    timeZoneName: 'short'
  }).format(now);
  return { utc, mt };
}

function parseArgs(argv) {
  const args = argv.slice(2);
  const out = {
    siteInput: '',
    siteId: '',
    postId: '',
    storyId: '',
    authorUid: '',
    reason: 'ncii',
    reasonExplicit: false,
    reportId: '',
    revokeToken: false,
    objectPath: '',
    objectPaths: [],
    mediaTakedown: false,
    commit: false,
    dryRun: true,
    json: false
  };

  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    const flag = a.split('=')[0];
    if (FORBIDDEN_FLAGS.has(flag)) {
      throw new Error(`FORBIDDEN_FLAG: ${flag} is refused. hide_content.cjs is strictly HIDE-ONLY (never restores, never deletes).`);
    }
    const nextVal = () => {
      if (a.includes('=')) return a.slice(a.indexOf('=') + 1);
      if (i + 1 >= args.length) throw new Error(`MISSING_VALUE: ${flag} requires a value`);
      return args[++i];
    };
    if (flag === '--site' || flag === '--room') out.siteInput = String(nextVal()).trim();
    else if (flag === '--post') out.postId = String(nextVal()).trim();
    else if (flag === '--story') out.storyId = String(nextVal()).trim();
    else if (flag === '--author' || flag === '--uid') out.authorUid = String(nextVal()).trim();
    else if (flag === '--reason') { out.reason = String(nextVal()).trim().toLowerCase(); out.reasonExplicit = true; }
    else if (flag === '--report-id') out.reportId = String(nextVal()).trim();
    else if (flag === '--revoke-token') out.revokeToken = true;
    else if (flag === '--object-path') {
      const op = String(nextVal()).trim().replace(/^\/+/, '');
      out.objectPaths.push(op);
      if (!out.objectPath) out.objectPath = op;
    }
    else if (flag === '--media-takedown') out.mediaTakedown = true;
    else if (flag === '--commit') { out.commit = true; out.dryRun = false; }
    else if (flag === '--dry-run') { out.dryRun = true; out.commit = false; }
    else if (flag === '--json') { out.json = true; }
    else throw new Error(`UNKNOWN_FLAG: ${a}`);
  }

  // If both --commit and --dry-run were somehow supplied, --dry-run wins:
  if (args.includes('--dry-run') && args.includes('--commit')) {
    out.commit = false;
    out.dryRun = true;
  }

  if (!out.siteInput) throw new Error('MISSING_SITE: --site <siteId|room> is required');
  const resolvedSite = ROOM_TO_SITE_ID[out.siteInput];
  if (!resolvedSite) throw new Error(`INVALID_SITE: unknown room/siteId "${out.siteInput}"`);
  out.siteId = resolvedSite;

  const targets = [out.postId ? 'post' : '', out.storyId ? 'story' : '', out.authorUid ? 'author' : ''].filter(Boolean);
  if (targets.length !== 1) {
    throw new Error('TARGET_REQUIRED: specify exactly one of --post <postId>, --story <storyId>, or --author <uid>');
  }

  if (!ALLOWED_REASONS.has(out.reason)) {
    throw new Error(`INVALID_REASON: --reason must be one of ${[...ALLOWED_REASONS].join(', ')}`);
  }

  if (out.revokeToken && !out.objectPath) {
    throw new Error('MISSING_OBJECT_PATH: --revoke-token requires --object-path <path>');
  }
  for (const op of out.objectPaths) {
    if (!op || op.includes('..') || /\s/.test(op)) {
      throw new Error(`INVALID_OBJECT_PATH: "${op}" must be a valid Storage object path`);
    }
  }
  if (out.objectPath) out.revokeToken = true;
  if (out.mediaTakedown) {
    if (!out.objectPaths.length) throw new Error('MISSING_OBJECT_PATH: --media-takedown requires --object-path <path> (the clip and its poster)');
    const mediaRe = new RegExp('^(posts|stories)/' + out.siteId.replace(/[^a-z0-9-]/g, '') + '/[A-Za-z0-9]{1,128}/[A-Za-z0-9._-]{1,128}$');
    for (const op of out.objectPaths) {
      if (!mediaRe.test(op)) {
        throw new Error(`INVALID_MEDIA_PATH: "${op}" must be posts/${out.siteId}/<uid>/<file> or stories/${out.siteId}/<uid>/<file>`);
      }
    }
    // Fail closed (Juno K2 #128): without an explicit --reason the default 'ncii' would DELETE the media,
    // which destroys evidence if the real reason is CSAM. Require the operator to type the reason.
    if (!out.reasonExplicit) {
      throw new Error('MISSING_REASON: --media-takedown requires an explicit --reason <val> (use --reason csam to preserve evidence; nothing was changed)');
    }
  }

  return out;
}

function buildHidePlan(parsed, now = new Date()) {
  const ts = formatTimestamps(now);
  let targetKey = parsed.postId;
  if (parsed.storyId) {
    targetKey = parsed.storyId.startsWith('story:') ? parsed.storyId : `story:${parsed.storyId}`;
  } else if (parsed.authorUid) {
    targetKey = parsed.authorUid.startsWith('uid:') ? parsed.authorUid : `uid:${parsed.authorUid}`;
  }
  if (!targetKey || targetKey.length > 200 || /[\/\s]/.test(targetKey)) {
    throw new Error(`INVALID_TARGET_ID: "${targetKey}" must be 1..200 non-whitespace chars without slashes`);
  }

  const hideDocId = `${parsed.siteId}_${targetKey}`;
  const reportDocId = parsed.reportId || `cli_hide_${hideDocId.replace(/[^a-zA-Z0-9_:-]/g, '_')}`;

  // Public hide marker: NO post text, NO mediaUrl, NO PII.
  const hideDoc = {
    siteId: parsed.siteId,
    postId: targetKey,
    reportId: reportDocId,
    reporterUid: ADMIN_UID,
    reason: parsed.reason,
    createdAt: ts.utc
  };

  // Audit report doc: records actioned hide in /reports/{reportDocId} without reading or copying post text.
  const reportDoc = {
    siteId: parsed.siteId,
    postId: targetKey,
    ...(parsed.storyId ? { storyId: parsed.storyId.replace(/^story:/, '') } : {}),
    targetUid: parsed.authorUid ? parsed.authorUid.replace(/^uid:/, '') : '',
    reporterUid: ADMIN_UID,
    reason: parsed.reason,
    status: 'actioned',
    reviewedBy: ADMIN_UID,
    createdAt: ts.utc,
    reviewedAt: ts.utc
  };

  // Firestore REST commit writes (create/upsert hides + reports only; never delete)
  const commitWrites = [
    {
      update: {
        name: `projects/${PROJECT}/databases/(default)/documents/hides/${hideDocId}`,
        fields: {
          siteId: { stringValue: hideDoc.siteId },
          postId: { stringValue: hideDoc.postId },
          reportId: { stringValue: hideDoc.reportId },
          reporterUid: { stringValue: hideDoc.reporterUid },
          reason: { stringValue: hideDoc.reason }
        }
      },
      updateTransforms: [
        { fieldPath: 'createdAt', setToServerValue: 'REQUEST_TIME' }
      ]
    },
    {
      update: {
        name: `projects/${PROJECT}/databases/(default)/documents/reports/${reportDocId}`,
        fields: {
          siteId: { stringValue: reportDoc.siteId },
          postId: { stringValue: reportDoc.postId },
          ...(reportDoc.storyId ? { storyId: { stringValue: reportDoc.storyId } } : {}),
          targetUid: { stringValue: reportDoc.targetUid },
          reporterUid: { stringValue: reportDoc.reporterUid },
          reason: { stringValue: reportDoc.reason },
          status: { stringValue: 'actioned' },
          reviewedBy: { stringValue: ADMIN_UID }
        }
      },
      updateTransforms: [
        { fieldPath: 'createdAt', setToServerValue: 'REQUEST_TIME' },
        { fieldPath: 'reviewedAt', setToServerValue: 'REQUEST_TIME' }
      ]
    }
  ];

  const tokenRevocationPlan = parsed.revokeToken && parsed.objectPath
    ? {
        bucket: STORAGE_BUCKET,
        objectPath: parsed.objectPath,
        metadataPatch: { metadata: { firebaseStorageDownloadTokens: null } }
      }
    : null;

  // Media takedown: non-CSAM = cancel token + delete object; CSAM = cancel token + preservation hold, never delete.
  const csam = String(parsed.reason || '').toLowerCase() === 'csam';
  const mediaPlan = parsed.mediaTakedown
    ? parsed.objectPaths.map((objectPath) => ({
        bucket: STORAGE_BUCKET,
        objectPath,
        revokeToken: true,
        action: csam ? 'preserve' : 'delete',
        metadataPatch: csam
          ? { metadata: { firebaseStorageDownloadTokens: null, subxPreserve: 'csam', subxPreservedAt: ts.utc } }
          : { metadata: { firebaseStorageDownloadTokens: null } }
      }))
    : [];

  return {
    mode: parsed.commit ? 'COMMIT' : 'DRY_RUN',
    project: PROJECT,
    timestampMT: ts.mt,
    timestampUTC: ts.utc,
    siteInput: parsed.siteInput,
    siteId: parsed.siteId,
    hideDocPath: `hides/${hideDocId}`,
    reportDocPath: `reports/${reportDocId}`,
    hideDoc,
    reportDoc,
    revokeToken: Boolean(parsed.revokeToken),
    objectPath: parsed.objectPath || null,
    tokenRevocationPlan,
    mediaTakedown: Boolean(parsed.mediaTakedown),
    mediaPlan,
    commitWrites
  };
}

// Executes one media plan entry. The CSAM carve-out is enforced here too: a 'delete' for reason csam throws
// before any Storage call, so evidence can never be removed by this helper.
async function takeDownMedia(entry, reason, { adminSdk } = {}) {
  if (String(reason || '').toLowerCase() === 'csam' && entry.action !== 'preserve') {
    throw new Error('CSAM_PRESERVE: CSAM media is never deleted; it is preserved for Aegis preserve-and-report');
  }
  const admin = adminSdk || require('firebase-admin');
  if (typeof admin.apps !== 'undefined' && Array.isArray(admin.apps) && admin.apps.length === 0 && typeof admin.initializeApp === 'function') {
    admin.initializeApp({ projectId: PROJECT, storageBucket: STORAGE_BUCKET });
  }
  const file = admin.storage().bucket(STORAGE_BUCKET).file(entry.objectPath);
  if (entry.action === 'delete') {
    // Defense-in-depth (Aegis L1): Admin SDK bypasses Storage rules, so inspect existing metadata
    // before mutating or deleting an object that already carries a preservation hold.
    let existingMeta = null;
    try {
      const res = await file.getMetadata();
      existingMeta = Array.isArray(res) ? res[0] : res;
    } catch (err) {
      const code = err && (err.code || err.statusCode);
      if (code !== 404 && code !== '404') throw err;
    }
    const existingPreserve =
      (existingMeta && existingMeta.metadata && existingMeta.metadata.subxPreserve) ||
      (existingMeta && existingMeta.subxPreserve) ||
      '';
    if (String(existingPreserve).trim()) {
      throw new Error(
        `CSAM_PRESERVE: refusing to delete ${entry.objectPath}; existing preservation hold subxPreserve=${String(existingPreserve).trim()}`
      );
    }
  }
  await file.setMetadata(entry.metadataPatch);
  if (entry.action === 'delete') {
    await file.delete({ ignoreNotFound: true });
    return { objectPath: entry.objectPath, tokenRevoked: true, deleted: true, preserved: false };
  }
  return { objectPath: entry.objectPath, tokenRevoked: true, deleted: false, preserved: true };
}

async function revokeStorageDownloadToken(objectPath, { adminSdk } = {}) {
  const admin = adminSdk || require('firebase-admin');
  if (typeof admin.apps !== 'undefined' && Array.isArray(admin.apps) && admin.apps.length === 0 && typeof admin.initializeApp === 'function') {
    admin.initializeApp({ projectId: PROJECT, storageBucket: STORAGE_BUCKET });
  }
  const bucket = admin.storage().bucket(STORAGE_BUCKET);
  await bucket.file(objectPath).setMetadata({
    metadata: { firebaseStorageDownloadTokens: null }
  });
  return { bucket: STORAGE_BUCKET, objectPath, cleared: true };
}

async function executeHidePlan(plan, { clientFactory, adminSdk } = {}) {
  if (plan.mode !== 'COMMIT') {
    return { committed: false, tokenRevoked: false, plan };
  }
  let client;
  if (clientFactory) {
    client = await clientFactory(PROJECT);
  } else {
    const lib = '/home/box/.local/lib/node_modules/firebase-tools/lib/';
    const { requireAuth } = require(lib + 'requireAuth');
    const { Client } = require(lib + 'apiv2');
    const auth = require(lib + 'auth').getGlobalDefaultAccount();
    if (!auth) throw new Error('NO_FIREBASE_AUTH: no default account in firebase-tools');
    await requireAuth({ user: auth.user, tokens: auth.tokens, project: PROJECT });
    client = new Client({ urlPrefix: 'https://firestore.googleapis.com', apiVersion: 'v1' });
  }
  const res = await client.post(
    `/projects/${PROJECT}/databases/(default)/documents:commit`,
    { writes: plan.commitWrites }
  );
  let tokenRevoked = false;
  const media = [];
  if (plan.mediaTakedown) {
    for (const entry of plan.mediaPlan) media.push(await takeDownMedia(entry, plan.hideDoc.reason, { adminSdk }));
    tokenRevoked = media.length > 0;
  } else if (plan.revokeToken && plan.objectPath) {
    await revokeStorageDownloadToken(plan.objectPath, { adminSdk });
    tokenRevoked = true;
  }
  return { committed: true, tokenRevoked, media, plan, commitTime: res && res.body && res.body.commitTime };
}

async function main(argv = process.argv, opts = {}) {
  const parsed = parseArgs(argv);
  const plan = buildHidePlan(parsed, opts.now);
  const res = await executeHidePlan(plan, opts);
  if (parsed.json) {
    process.stdout.write(JSON.stringify({
      mode: plan.mode,
      project: plan.project,
      timestampMT: plan.timestampMT,
      timestampUTC: plan.timestampUTC,
      siteId: plan.siteId,
      hideDocPath: plan.hideDocPath,
      reportDocPath: plan.reportDocPath,
      hideDoc: plan.hideDoc,
      reportDoc: plan.reportDoc,
      revokeToken: plan.revokeToken,
      objectPath: plan.objectPath,
      tokenRevocationPlan: plan.tokenRevocationPlan,
      mediaTakedown: plan.mediaTakedown,
      mediaPlan: plan.mediaPlan.map((m) => ({ objectPath: m.objectPath, action: m.action })),
      committed: res.committed,
      tokenRevoked: res.tokenRevoked
    }, null, 2) + '\n');
  } else {
    console.log(`[${plan.mode}] SubX HIDE-ONLY Takedown (${plan.project})`);
    console.log(`  Time (MT) : ${plan.timestampMT}`);
    console.log(`  Time (UTC): ${plan.timestampUTC}`);
    console.log(`  Room/Site : ${plan.siteInput} -> siteId="${plan.siteId}"`);
    console.log(`  Hide doc  : ${plan.hideDocPath}`);
    console.log(`  Audit doc : ${plan.reportDocPath} (reason=${plan.hideDoc.reason}, status=actioned)`);
    for (const m of plan.mediaPlan) {
      const verb = m.action === 'delete' ? 'cancel token + DELETE object' : 'cancel token + PRESERVE (CSAM hold, never deleted; Aegis preserve-and-report)';
      console.log(`  Media     : ${res.committed ? 'DONE' : '[DRY-RUN] would'} ${verb} gs://${STORAGE_BUCKET}/${m.objectPath}`);
    }
    if (!plan.mediaTakedown && plan.revokeToken && plan.objectPath) {
      if (!res.committed) {
        console.log(`  Token rev : [DRY-RUN] would clear metadata.firebaseStorageDownloadTokens on gs://${STORAGE_BUCKET}/${plan.objectPath}`);
      } else {
        console.log(`  Token rev : CLEARED metadata.firebaseStorageDownloadTokens on gs://${STORAGE_BUCKET}/${plan.objectPath}`);
      }
    }
    console.log(plan.mediaTakedown
      ? `  Safety    : hide + media takedown (no post text read, no Firestore delete, no restore${plan.hideDoc.reason === 'csam' ? ', CSAM media preserved' : ''})`
      : `  Safety    : HIDE-ONLY (no post text read, no delete, no restore)`);
    if (!res.committed) {
      console.log(`  Status    : DRY-RUN ONLY (zero network writes; pass --commit to execute)`);
    } else {
      console.log(`  Status    : COMMITTED at ${res.commitTime || plan.timestampUTC}`);
    }
  }
  return res;
}

if (require.main === module) {
  main().catch((err) => {
    const ts = formatTimestamps();
    console.error(`[ERROR ${ts.mt} / ${ts.utc}] ${err.message}`);
    process.exit(1);
  });
}

module.exports = {
  ADMIN_UID,
  PROJECT,
  STORAGE_BUCKET,
  ROOM_TO_SITE_ID,
  ALLOWED_REASONS,
  FORBIDDEN_FLAGS,
  formatTimestamps,
  parseArgs,
  buildHidePlan,
  revokeStorageDownloadToken,
  takeDownMedia,
  executeHidePlan,
  main
};
