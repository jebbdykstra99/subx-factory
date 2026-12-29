import fs from "node:fs";
import path from "node:path";
import { matchesAnyGlob } from "../config.mjs";

// G7 uses generic pattern detection only. No personal phone number, address or
// other private value (raw, split into fragments, or hashed) is stored in this
// repository. Known private values can optionally be matched at runtime through
// the disabled keyed-HMAC hook below; its key and term list live outside the repo.

// US phone formats: (NPA) NXX-XXXX, NPA-NXX-XXXX, NPA.NXX.XXXX, NPA NXX XXXX,
// +1 NPA NXX XXXX, and bare 10/11-digit runs that start with a valid NPA.
const PHONE_RE = /(?<![\w.\-])(?:\+?1[\s.\-]?)?(?:\(\d{3}\)[\s.\-]?|\d{3}[\s.\-])\d{3}[\s.\-]\d{4}(?!\d)|(?<![\w.\-+])\+?1?[2-9]\d{2}[2-9]\d{6}(?![\w.\-])/g;

// Street-address pattern: house number, optional directional, 1-4 name words,
// street suffix. Case-insensitive.
const SUFFIX = "(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Court|Ct|Place|Pl|Way|Terrace|Ter|Parkway|Pkwy|Circle|Cir|Highway|Hwy|Trail|Trl|Square|Sq)\\.?";
const DIRECTION = "(?:(?:North|South|East|West|N|S|E|W)\\.?\\s+)?";
const ADDRESS_RE = new RegExp("\\b\\d{1,6}[A-Za-z]?\\s+" + DIRECTION + "(?:[A-Z][A-Za-z'\\-]*\\.?\\s+){1,4}" + SUFFIX + "(?![A-Za-z])", "gi");

const EMAIL_RE = /\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b/gi;
const LEGACY_RE = /\b(kaius|sakos|saikos)\b/i;
const GROK_RE = /\bGrok\b/g;
const DASH_RE = /[\u2013\u2014]|&ndash;|&mdash;|&#8211;|&#8212;/;

// Placeholder / documentation values that are clearly not personal data.
const PLACEHOLDER_EMAIL_DOMAINS = /@(?:example\.(?:com|org|net)|.*\.example|.*\.local|.*\.test|.*\.invalid|localhost)$/i;

// Fully generic masks: never echo any part of the matched value.
export function maskMatch(kind) {
  switch (kind) {
    case "cell": return "[phone]";
    case "address": return "[address]";
    case "email": return "[email]";
    case "legacy": return "[legacy-name]";
    case "grok": return "[brand-label]";
    case "dash": return "en/em-dash";
    case "private-term": return "[private-term]";
    default: return "***";
  }
}

// ---------------------------------------------------------------------------
// Disabled hook: keyed-HMAC matching of known private terms.
//
// Status: DISABLED. Nothing here runs unless BOTH of these are provided from
// outside the repository (CI secret or Secret Manager), and neither is created
// or configured by this change:
//   GATE_PII_HMAC_KEY    secret key, never committed, never printed
//   GATE_PII_HMAC_TERMS  JSON list of { kind, hmac } where
//                        hmac = HMAC-SHA256(key, normalized term)
// Unkeyed or salted hashes of private values must never be committed: a phone
// number or street address has too little entropy and can be brute-forced.
// When the hook is off, G7 records private_terms: "disabled" in its meta.
// ---------------------------------------------------------------------------
export function loadPrivateTermHook(env = process.env) {
  if (env.GATE_PII_HMAC_ENABLED !== "1") return { enabled: false, reason: "disabled" };
  if (!env.GATE_PII_HMAC_KEY || !env.GATE_PII_HMAC_TERMS) return { enabled: false, reason: "unavailable" };
  try {
    const terms = JSON.parse(env.GATE_PII_HMAC_TERMS);
    if (!Array.isArray(terms)) return { enabled: false, reason: "malformed" };
    return { enabled: true, key: env.GATE_PII_HMAC_KEY, terms };
  } catch {
    return { enabled: false, reason: "malformed" };
  }
}

function isAllowlisted(rel, kind, config) {
  for (const entry of config.piiAllowlist || []) {
    if (!entry || typeof entry !== "object") continue;
    if (entry.kind && entry.kind !== kind) continue;
    if (entry.value && kind === "email") continue; // handled by value check below
    if (entry.path && (rel === entry.path || matchesAnyGlob(rel, [entry.path]))) return true;
  }
  return false;
}

function emailValueAllowlisted(email, config) {
  const low = email.toLowerCase();
  for (const entry of config.piiAllowlist || []) {
    if (entry && typeof entry === "object" && entry.kind === "email" && typeof entry.value === "string") {
      if (entry.value.toLowerCase() === low) return true;
    }
  }
  for (const v of config.emailAllowlist || []) {
    if (typeof v === "string" && v.toLowerCase() === low) return true;
  }
  return false;
}

const BINARY_EXT = new Set([
  ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".avif", ".pdf", ".zip", ".gz", ".tgz",
  ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp3", ".mp4", ".webm", ".mov", ".wav", ".ogg",
  ".wasm", ".jar", ".bin", ".exe", ".dmg", ".7z", ".br", ".psd", ".ai", ".sketch", ".db", ".sqlite"
]);

function readText(full) {
  let buf;
  try {
    const st = fs.statSync(full);
    if (!st.isFile() || st.size > 8 * 1024 * 1024) return null;
    buf = fs.readFileSync(full);
  } catch {
    return null;
  }
  if (buf.subarray(0, 8000).includes(0)) return null;
  return buf.toString("utf8");
}

// Undo common source-level fragmentation so split literals are still detected:
// string concatenation ("a" + "b"), array joins (["a","b"].join("-")), and
// template pieces. Applied to a sliding window of the file.
export function defragment(text) {
  return text
    .replace(/["'\x60]\s*(?:\+\s*)?\.?(?:concat|join)\?\.\(/g, " ")
    .replace(/["'\x60]\s*\+\s*["'\x60]/g, "")
    .replace(/["'\x60]\s*,\s*["'\x60]/g, " ")
    .replace(/\.join\(\s*["'\x60]([^"'\x60]*)["'\x60]\s*\)/g, "$1");
}

function scanWindow(text) {
  return defragment(text);
}

export function runG7(ctx) {
  const { repoRoot, files, config } = ctx;
  const findings = [];
  const hook = loadPrivateTermHook();
  let scanned = 0;
  let skippedBinary = 0;

  // Public repositories: treat the whole tree as public output.
  const repoPublic = config.repoVisibility === "public";

  for (const rel of files) {
    const ext = path.extname(rel).toLowerCase();
    if (BINARY_EXT.has(ext)) { skippedBinary++; continue; }
    const full = path.join(repoRoot, rel);
    if (!fs.existsSync(full)) continue;
    const src = readText(full);
    if (src === null) { skippedBinary++; continue; }
    scanned++;

    const isPublic = repoPublic || matchesAnyGlob(rel, config.publicGlobs || []);
    const isInternalDoc = !isPublic && matchesAnyGlob(rel, config.internalDocGlobs || ["docs/**", "*.md"]);
    const lines = src.split("\n");

    for (let i = 0; i < lines.length; i++) {
      const lineNum = i + 1;
      // Window of this line plus the next two, so values split across lines
      // or across concatenated fragments are still seen.
      const windowRaw = lines.slice(i, i + 3).join("\n");
      const window = scanWindow(windowRaw);
      const line = lines[i];
      const startsHere = (idx) => window.slice(0, idx).split("\n").length === 1;

      // 1. Phone numbers (generic US formats), whole repo.
      if (!isAllowlisted(rel, "cell", config)) {
        PHONE_RE.lastIndex = 0;
        let m;
        let hit = false;
        while ((m = PHONE_RE.exec(window)) !== null) {
          if (startsHere(m.index)) { hit = true; break; }
        }
        if (hit) {
          findings.push({
            file: rel, line: lineNum, severity: "fail",
            msg: "Phone number found (" + maskMatch("cell") + ")"
          });
        }
      }

      // 2. Street addresses (generic pattern), whole repo.
      if (!isAllowlisted(rel, "address", config)) {
        ADDRESS_RE.lastIndex = 0;
        let m;
        let hit = false;
        while ((m = ADDRESS_RE.exec(window)) !== null) {
          if (startsHere(m.index)) { hit = true; break; }
        }
        if (hit) {
          findings.push({
            file: rel, line: lineNum, severity: "fail",
            msg: "Street address found (" + maskMatch("address") + ")"
          });
        }
      }

      // 3. Email addresses (generic) in public output.
      if (isPublic && !isAllowlisted(rel, "email", config)) {
        EMAIL_RE.lastIndex = 0;
        let m;
        let hit = false;
        while ((m = EMAIL_RE.exec(line)) !== null) {
          const e = m[0];
          if (PLACEHOLDER_EMAIL_DOMAINS.test(e)) continue;
          if (emailValueAllowlisted(e, config)) continue;
          hit = true;
          break;
        }
        if (hit) {
          findings.push({
            file: rel, line: lineNum, severity: "fail",
            msg: "Email address in public output (" + maskMatch("email") + ")"
          });
        }
      }

      // 4. Legacy names (public output: fail; internal docs: warn)
      const legM = line.match(LEGACY_RE);
      if (legM && !isAllowlisted(rel, "legacy", config)) {
        if (isPublic) {
          findings.push({
            file: rel, line: lineNum, severity: "fail",
            msg: "Legacy name in public output (" + maskMatch("legacy") + ")"
          });
        } else if (isInternalDoc) {
          findings.push({
            file: rel, line: lineNum, severity: "warn",
            msg: "Legacy name in internal doc (" + maskMatch("legacy") + ")"
          });
        }
      }

      // 5. "Grok" in public labels (not part of grokchat.com)
      if (isPublic && config.checkGrokPublicLabels && !isAllowlisted(rel, "grok", config)) {
        let cleaned = line.replace(/grokchat\.com/gi, "");
        for (const allow of config.grokAllowlist || []) {
          cleaned = cleaned.split(allow).join("");
        }
        GROK_RE.lastIndex = 0;
        if (GROK_RE.test(cleaned)) {
          findings.push({
            file: rel, line: lineNum, severity: "fail",
            msg: "Forbidden brand label in public output (" + maskMatch("grok") + ")"
          });
        }
      }

      // 6. En/em dashes in public output
      if (isPublic && config.checkDashesPublic && !isAllowlisted(rel, "dash", config)) {
        if (DASH_RE.test(line)) {
          const sev = config.dashesLevel === "fail" ? "fail" : "warn";
          findings.push({
            file: rel, line: lineNum, severity: sev,
            msg: "En/em dash in public output (" + maskMatch("dash") + ")"
          });
        }
      }
    }
  }

  const hasFail = findings.some(f => f.severity === "fail");
  return {
    id: "G7",
    status: hasFail ? "fail" : findings.length > 0 ? "warn" : "pass",
    findings,
    meta: {
      private_terms: hook.enabled ? "enabled" : hook.reason,
      files_scanned: scanned,
      binary_skipped: skippedBinary
    }
  };
}
