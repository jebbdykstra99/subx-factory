// Emulator seed for the room allowlist config/allowedSites/sites/{siteId}.
// The doc list comes from tools/seed_allowed_sites.py --print-docs, the same plan the owner applies in prod,
// so the emulator suites and the live seed can never drift. Local emulator only (demo-* project ids).
import { execFileSync } from 'child_process';
import { fileURLToPath } from 'url';
import path from 'path';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SCRIPT = path.join(HERE, '..', '..', 'tools', 'seed_allowed_sites.py');

export function allowedDocs() {
  const out = execFileSync(process.env.PYTHON || 'python3', [SCRIPT, '--print-docs'], { encoding: 'utf8' });
  const docs = JSON.parse(out);
  if (!Array.isArray(docs) || docs.length === 0) throw new Error('seed_allowed_sites.py --print-docs returned no docs');
  if (docs.some((d) => d.siteId === 'subx')) throw new Error("seed plan must never contain the hub id 'subx'");
  return docs;
}

// Topic rooms (t-<slug>) from tools/seed_allowed_sites.py --topics --print-docs: derived from topics.openSlugs.
export function allowedTopicDocs() {
  const out = execFileSync(process.env.PYTHON || 'python3', [SCRIPT, '--topics', '--print-docs'], { encoding: 'utf8' });
  const docs = JSON.parse(out);
  if (!Array.isArray(docs) || docs.length === 0) throw new Error('seed_allowed_sites.py --topics --print-docs returned no docs');
  if (docs.some((d) => !/^t-[a-z0-9]+(-[a-z0-9]+)*$/.test(d.siteId) || d.allowed !== true)) throw new Error('bad topic doc in the seed plan');
  return docs;
}

// Write every planned doc (rules disabled), plus the parent meta doc. Returns the siteIds written.
export async function seedAllowed(env, docs = allowedDocs()) {
  await env.withSecurityRulesDisabled(async (c) => {
    const s = c.firestore();
    for (const d of docs) await s.doc('config/allowedSites/sites/' + d.siteId).set(d);
    await s.doc('config/allowedSites').set({ kind: 'allowedSites', version: 1, siteIdCount: docs.length });
  });
  return docs.map((d) => d.siteId);
}

// Remove the whole allowlist (fail-closed tests).
export async function clearAllowed(env, docs = allowedDocs()) {
  await env.withSecurityRulesDisabled(async (c) => {
    const s = c.firestore();
    for (const d of docs) await s.doc('config/allowedSites/sites/' + d.siteId).delete();
    await s.doc('config/allowedSites').delete();
  });
}
