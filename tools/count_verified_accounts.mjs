#!/usr/bin/env node
// EMAIL VERIFY GATE (2026-12-06): COUNT Firebase Auth accounts by verification state. Read only.
// Prints totals only: no uid, email, name, phone or any other personal data, ever.
// Owner only. Not run by CI or by agents against prod. Needs firebase-admin and Application Default
// Credentials with Firebase Auth read access (roles/firebaseauth.viewer), e.g. after `gcloud auth application-default login`.
//   node tools/count_verified_accounts.mjs --project subx-skins
// Output buckets (counts only):
//   total, google (any google.com provider), password_verified, password_unverified,
//   password_unverified_older_than_7d (what the 7-day cleanup would remove), other, disabled.
const args = process.argv.slice(2);
const pi = args.indexOf('--project');
const project = pi >= 0 ? args[pi + 1] : '';
if (!project) { console.error('usage: node tools/count_verified_accounts.mjs --project <id>'); process.exit(2); }
let admin;
try { admin = (await import('firebase-admin')).default; } catch (e) {
  console.error('firebase-admin is not installed (npm i --no-save firebase-admin).'); process.exit(2);
}
admin.initializeApp({ projectId: project });
const DAY = 864e5, now = Date.now();
const c = { total: 0, google: 0, password_verified: 0, password_unverified: 0, password_unverified_older_than_7d: 0, other: 0, disabled: 0 };
let token;
do {
  const page = await admin.auth().listUsers(1000, token);
  for (const u of page.users) {
    c.total++;
    if (u.disabled) c.disabled++;
    const prov = (u.providerData || []).map((p) => p.providerId);
    if (prov.includes('google.com')) c.google++;
    else if (prov.includes('password')) {
      if (u.emailVerified) c.password_verified++;
      else {
        c.password_unverified++;
        if (now - Date.parse(u.metadata.creationTime) > 7 * DAY) c.password_unverified_older_than_7d++;
      }
    } else c.other++;
  }
  token = page.pageToken;
} while (token);
console.log(JSON.stringify({ project, countedAt: new Date().toISOString(), ...c }, null, 2));
