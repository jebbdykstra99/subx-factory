import fs from "node:fs";
import path from "node:path";

export const DEFAULT_CONFIG = {
  mode: "warn-only", // "warn-only" | "enforce"
  baseRef: "origin/main",
  textExtensions: [
    ".js", ".mjs", ".cjs", ".ts", ".tsx", ".py", ".json",
    ".html", ".css", ".md", ".yml", ".yaml", ".sh", ".rules"
  ],
  ignorePaths: [
    "node_modules/", ".git/", ".next/", "dist/", "build/cache/",
    "gate-report.json", "tools/gate/fixtures/", "tools/gate/selftest.mjs", "package-lock.json"
  ],
  publicGlobs: [],
  internalDocGlobs: ["docs/**", "*.md"],
  assetRoots: ["."],
  pins: [],
  flags: {},
  flagAllowlist: [],
  piiAllowlist: [],
  checkGrokPublicLabels: false,
  grokAllowlist: ["grokchat.com"],
  checkDashesPublic: false,
  dashesLevel: "warn", // "fail" | "warn"
  privacyPages: [],
  legalApprovalsFile: "docs/LEGAL_APPROVALS.json",
  privacyInventoryFile: "privacy-inventory.json",
  reproChecks: [],
  testCommand: null,
  testGlobs: ["test/**", "tests/**", "**/*.test.*", "**/__tests__/**", "**/verify*.ts"]
};

export function loadConfig(repoRoot, configPath) {
  const fullPath = configPath
    ? path.resolve(repoRoot, configPath)
    : path.join(repoRoot, "gate.config.json");
  let userCfg = {};
  if (fs.existsSync(fullPath)) {
    userCfg = JSON.parse(fs.readFileSync(fullPath, "utf8"));
  }
  const merged = { ...DEFAULT_CONFIG, ...userCfg };
  // Validate allowlist entries have reason and date when present
  const allowlistErrors = [];
  for (const key of ["piiAllowlist", "flagAllowlist"]) {
    const arr = merged[key] || [];
    for (let i = 0; i < arr.length; i++) {
      const entry = arr[i];
      if (typeof entry === "object" && entry !== null) {
        if (!entry.reason || !entry.date) {
          allowlistErrors.push(`${key}[${i}] missing required reason or date`);
        }
      }
    }
  }
  merged._allowlistErrors = allowlistErrors;
  return merged;
}

export function globToRegExp(glob) {
  let re = "^";
  let i = 0;
  while (i < glob.length) {
    const c = glob[i];
    if (c === "*" && glob[i + 1] === "*") {
      if (glob[i + 2] === "/") {
        re += "(?:.*/)?";
        i += 3;
      } else {
        re += ".*";
        i += 2;
      }
    } else if (c === "*") {
      re += "[^/]*";
      i += 1;
    } else if (c === "?") {
      re += "[^/]";
      i += 1;
    } else if ("\\^$+?.()|[]{}".includes(c)) {
      re += "\\" + c;
      i += 1;
    } else {
      re += c;
      i += 1;
    }
  }
  re += "$";
  return new RegExp(re);
}

export function matchesAnyGlob(relPath, globs) {
  if (!globs || globs.length === 0) return false;
  const norm = relPath.replace(/\\/g, "/").replace(/^\.\//, "");
  for (const g of globs) {
    if (globToRegExp(g).test(norm)) return true;
  }
  return false;
}

export function isIgnored(relPath, config) {
  const norm = relPath.replace(/\\/g, "/").replace(/^\.\//, "");
  for (const ig of config.ignorePaths || []) {
    if (ig.endsWith("/")) {
      if (norm.startsWith(ig) || norm.includes("/" + ig)) return true;
    } else if (norm === ig || globToRegExp(ig).test(norm)) {
      return true;
    }
  }
  return false;
}
