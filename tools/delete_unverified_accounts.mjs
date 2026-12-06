#!/usr/bin/env node
// EMAIL VERIFY GATE (2026-12-06): remove email/password accounts that never verified, 7+ days after sign-up.
// DRY RUN by default (prints counts only). --apply deletes, and is owner only: it needs Jebb's own words
// plus Aegis K1 + Juno K2, and it is never run by CI or agents. Prints counts only, never uids or emails.
// Skips: any account with a google.com provider, verified accounts, disabled (banned) accounts, the admin uid.
// Planned home: a scheduled Cloud Function (daily, Cloud Scheduler) running the same loop with a dedicated
// service account holding roles/firebaseauth.admin only. Until that exists, the owner runs this weekly.
//   node tools/delete_unverified_accounts.mjs --project subx-skins            # dry run
//   node tools/delete_unverified_accounts.mjs --project subx-skins --apply    # owner only
const args = process.argv.slice(2);
const pi = args.indexOf('--project');
const project = pi >= 0 ? args[pi + 1] : '';
const APPLY = args.includes('--apply');
const ADMIN_UID = 'o774wL9hUVSi19EkDCgLqQomP8i2';
if (!project) { console.error('usage: node tools/delete_unverified_accounts.mjs --project <id> [--apply]'); process.exit(2); }
let admin;
try { admin = (await import('firebase-admin')).default; } catch (e) {
  console.error('firebase-admin is not installed (npm i --no-save firebase-admin).'); process.exit(2);
}
admin.initializeApp({ projectId: project });
const cutoff = Date.now() - 7 * 864e5;
const doomed = [];
let token, scanned = 0;
do {
  const page = await admin.auth().listUsers(1000, token);
  for (const u of page.users) {
    scanned++;
    const prov = (u.providerData || []).map((p) => p.providerId);
    if (u.uid === ADMIN_UID || u.disabled || u.emailVerified || prov.includes('google.com') || !prov.includes('password')) continue;
    if (Date.parse(u.metadata.creationTime) < cutoff) doomed.push(u.uid);
  }
  token = page.pageToken;
} while (token);
let deleted = 0, failed = 0;
if (APPLY) {
  for (let i = 0; i < doomed.length; i += 1000) {
    const r = await admin.auth().deleteUsers(doomed.slice(i, i + 1000));
    deleted += r.successCount; failed += r.failureCount;
  }
}
console.log(JSON.stringify({ project, mode: APPLY ? 'apply' : 'dry-run', scanned, unverifiedOlderThan7d: doomed.length, deleted, failed }, null, 2));
