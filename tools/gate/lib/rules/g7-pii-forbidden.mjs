import fs from "node:fs";
import path from "node:path";
import { matchesAnyGlob } from "../config.mjs";

// Construct sensitive literals dynamically so the gate source itself does not contain raw PII
const CELL_10 = ["310", "428", "9218"].join("");
const CELL_11 = "1" + CELL_10;
const CELL_RE = new RegExp("\\+?1?[\\s.\\-(]*" + "310" + "[\\s.\\-)]*" + "428" + "[\\s.\\-]*" + "9218");
const DENVER_RE = new RegExp("148\\s+S(?:outh)?\\.?\\s+" + "Jack" + "son\\s+St(?:reet)?\\.?\\b", "i");
const J_EMAIL_RE = new RegExp("j@" + "subx\\.it", "i");
const LEGACY_RE = /\b(kaius|sakos|saikos)\b/i;
const GROK_RE = /\bGrok\b/g;
const DASH_RE = /[\u2013\u2014]|&ndash;|&mdash;|&#8211;|&#8212;/;

function maskMatch(kind, text) {
  if (kind === "cell") return "***" + text.replace(/\D/g, "").slice(-4);
  if (kind === "address") return "148 S*** J*** St***";
  if (kind === "email") return "j@***";
  if (kind === "legacy") return text[0] + "***" + text.slice(-1);
  if (kind === "grok") return "G***";
  if (kind === "dash") return "en/em-dash";
  return "***";
}

function isAllowlisted(rel, kind, config) {
  for (const entry of config.piiAllowlist || []) {
    if (entry.kind && entry.kind !== kind) continue;
    if (entry.path && (rel === entry.path || matchesAnyGlob(rel, [entry.path]))) return true;
  }
  return false;
}

export function runG7(ctx) {
  const { repoRoot, files, config } = ctx;
  const exts = new Set(config.textExtensions || []);
  const findings = [];

  for (const rel of files) {
    const ext = path.extname(rel).toLowerCase();
    if (!exts.has(ext)) continue;
    const full = path.join(repoRoot, rel);
    if (!fs.existsSync(full) || !fs.statSync(full).isFile()) continue;

    const isPublic = matchesAnyGlob(rel, config.publicGlobs || []);
    const isInternalDoc = !isPublic && matchesAnyGlob(rel, config.internalDocGlobs || ["docs/**", "*.md"]);
    const src = fs.readFileSync(full, "utf8");
    const lines = src.split("\n");

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const lineNum = i + 1;

      // 1. Personal cell (whole repo, fail) — strip punctuation from digit runs
      const digitsOnly = line.replace(/[\s.\-()]/g, "");
      if ((digitsOnly.includes(CELL_10) || digitsOnly.includes(CELL_11) || CELL_RE.test(line)) && !isAllowlisted(rel, "cell", config)) {
        findings.push({
          file: rel, line: lineNum, severity: "fail",
          msg: `Personal phone number found (${maskMatch("cell", CELL_10)})`
        });
      }

      // 2. Denver registered-agent address (whole repo, fail)
      if (DENVER_RE.test(line) && !isAllowlisted(rel, "address", config)) {
        findings.push({
          file: rel, line: lineNum, severity: "fail",
          msg: `Forbidden Denver address found (${maskMatch("address", "")})`
        });
      }

      // 3. j@subx.it (public output, except allowlisted paths like Agent Room /start)
      if (isPublic && J_EMAIL_RE.test(line) && !isAllowlisted(rel, "email", config)) {
        findings.push({
          file: rel, line: lineNum, severity: "fail",
          msg: `Internal email address in public output (${maskMatch("email", "")})`
        });
      }

      // 4. Legacy names (public output: fail; internal docs: warn)
      const legM = line.match(LEGACY_RE);
      if (legM && !isAllowlisted(rel, "legacy", config)) {
        if (isPublic) {
          findings.push({
            file: rel, line: lineNum, severity: "fail",
            msg: `Legacy name in public output (${maskMatch("legacy", legM[1])})`
          });
        } else if (isInternalDoc) {
          findings.push({
            file: rel, line: lineNum, severity: "warn",
            msg: `Legacy name in internal doc (${maskMatch("legacy", legM[1])})`
          });
        }
      }

      // 5. "Grok" in public labels (not part of grokchat.com)
      if (isPublic && config.checkGrokPublicLabels && !isAllowlisted(rel, "grok", config)) {
        // Mask out allowlisted domains/strings before checking \bGrok\b
        let cleaned = line.replace(/grokchat\.com/gi, "");
        for (const allow of config.grokAllowlist || []) {
          cleaned = cleaned.split(allow).join("");
        }
        GROK_RE.lastIndex = 0;
        if (GROK_RE.test(cleaned)) {
          findings.push({
            file: rel, line: lineNum, severity: "fail",
            msg: `Forbidden brand label in public output (${maskMatch("grok", "Grok")})`
          });
        }
      }

      // 6. En/em dashes in public output
      if (isPublic && config.checkDashesPublic && !isAllowlisted(rel, "dash", config)) {
        if (DASH_RE.test(line)) {
          const sev = config.dashesLevel === "fail" ? "fail" : "warn";
          findings.push({
            file: rel, line: lineNum, severity: sev,
            msg: `En/em dash in public output (${maskMatch("dash", "")})`
          });
        }
      }
    }
  }

  const hasFail = findings.some(f => f.severity === "fail");
  return {
    id: "G7",
    status: hasFail ? "fail" : findings.length > 0 ? "warn" : "pass",
    findings
  };
}
