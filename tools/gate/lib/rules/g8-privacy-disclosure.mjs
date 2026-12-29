import fs from "node:fs";
import path from "node:path";
import { getAddedLinesByFile } from "../git.mjs";

const TRIGGER_PATTERNS = [
  { name: "storage/cookie write", re: /localStorage\.setItem|sessionStorage\.setItem|document\.cookie\s*=/ },
  { name: "analytics SDK", re: /gtag\(|googletagmanager|google-analytics|posthog|mixpanel|segment|plausible|amplitude/i },
  { name: "analytics/counter beacon", re: /(?:fetch|sendBeacon)\s*\([^)]*(?:analytics|counter|telemetry|beacon|pixel|hit)/i },
  { name: "tracking storage key", re: /["'`](?:[^"'`]*(?:vid|visitor|hit\.|analytics)[^"'`]*)["'`]/i }
];

const STORAGE_KEY_RE = /(?:localStorage|sessionStorage)\.setItem\(\s*["'`]([^"'`]+)["'`]/g;

export function runG8(ctx) {
  const { repoRoot, files, baseRef, stagedOnly, config } = ctx;
  const findings = [];

  // 1. Diff-based tracking trigger check
  const addedByFile = ctx.addedLinesByFile || getAddedLinesByFile(repoRoot, baseRef, stagedOnly);
  const changedFiles = new Set(addedByFile.keys());
  const privacyPages = config.privacyPages || [];
  const legalFile = config.legalApprovalsFile || "docs/LEGAL_APPROVALS.json";
  const disclosureChanged =
    privacyPages.some(p => changedFiles.has(p)) ||
    changedFiles.has(legalFile);

  const triggers = [];
  for (const [rel, lines] of addedByFile.entries()) {
    if (!/\.(js|mjs|cjs|ts|tsx|html|py)$/.test(rel)) continue;
    if (/(?:^|\/)tests?\/|\.test\.|\.spec\.|tools\/gate\//.test(rel)) continue;
    for (const item of lines) {
      for (const tp of TRIGGER_PATTERNS) {
        if (tp.re.test(item.text)) {
          triggers.push({ file: rel, line: item.line, kind: tp.name });
          break;
        }
      }
    }
  }

  if (triggers.length > 0 && !disclosureChanged) {
    for (const t of triggers.slice(0, 15)) {
      findings.push({
        file: t.file,
        line: t.line,
        severity: "fail",
        msg: `Tracking/storage added (${t.kind}) without updating privacy page or ${legalFile}`
      });
    }
  }

  // 2. Storage-key inventory check (if privacy-inventory.json exists)
  const invPath = path.join(repoRoot, config.privacyInventoryFile || "privacy-inventory.json");
  if (fs.existsSync(invPath)) {
    try {
      const inv = JSON.parse(fs.readFileSync(invPath, "utf8"));
      const knownKeys = new Set(
        Array.isArray(inv.keys)
          ? inv.keys.map(k => (typeof k === "string" ? k : k.key))
          : Object.keys(inv.storageKeys || inv.keys || {})
      );
      for (const rel of files) {
        if (!/\.(js|mjs|cjs|ts|tsx|html)$/.test(rel)) continue;
        if (/(?:^|\/)tests?\/|\.test\.|\.spec\.|tools\/gate\//.test(rel)) continue;
        const full = path.join(repoRoot, rel);
        if (!fs.existsSync(full) || !fs.statSync(full).isFile()) continue;
        const lines = fs.readFileSync(full, "utf8").split("\n");
        for (let i = 0; i < lines.length; i++) {
          STORAGE_KEY_RE.lastIndex = 0;
          let m;
          while ((m = STORAGE_KEY_RE.exec(lines[i])) !== null) {
            const key = m[1];
            if (!knownKeys.has(key)) {
              findings.push({
                file: rel,
                line: i + 1,
                severity: "fail",
                msg: `Storage key "${key}" not listed in ${config.privacyInventoryFile || "privacy-inventory.json"}`
              });
            }
          }
        }
      }
    } catch (err) {
      findings.push({
        file: config.privacyInventoryFile || "privacy-inventory.json",
        line: 0,
        severity: "fail",
        msg: `Invalid privacy inventory JSON: ${err.message}`
      });
    }
  }

  return { id: "G8", status: findings.length > 0 ? "fail" : "pass", findings };
}
