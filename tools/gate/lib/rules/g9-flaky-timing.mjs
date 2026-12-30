import fs from "node:fs";
import path from "node:path";
import { execSync } from "node:child_process";
import { matchesAnyGlob } from "../config.mjs";

const TIMING_PATTERNS = [
  { name: "setTimeout(>0)", re: /setTimeout\s*\([^,]+,\s*([1-9]\d*)\s*\)/ },
  { name: "sleep()", re: /\b(?:sleep|time\.sleep)\s*\(/ },
  { name: "waitForTimeout()", re: /\bwaitForTimeout\s*\(/ },
  { name: "Atomics.wait()", re: /\bAtomics\.wait\s*\(/ },
  { name: "Date.now() delta assertion", re: /(?:assert|expect)[^\n]*Date\.now\s*\(\)/ }
];

const ALLOW_COMMENT_RE = /gate-allow-timing:\s*\S+/;

export function runG9(ctx) {
  const { repoRoot, files, config, dynamicFlakyRuns = 0 } = ctx;
  const findings = [];
  const testGlobs = config.testGlobs || ["test/**", "tests/**", "**/*.test.*", "**/__tests__/**"];

  // 1. Static timing scan on test files
  for (const rel of files) {
    if (!matchesAnyGlob(rel, testGlobs)) continue;
    if (!/\.(js|mjs|cjs|ts|tsx|py)$/.test(rel)) continue;
    const full = path.join(repoRoot, rel);
    if (!fs.existsSync(full) || !fs.statSync(full).isFile()) continue;
    const lines = fs.readFileSync(full, "utf8").split("\n");

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const prev = i > 0 ? lines[i - 1] : "";
      if (ALLOW_COMMENT_RE.test(line) || ALLOW_COMMENT_RE.test(prev)) continue;
      for (const tp of TIMING_PATTERNS) {
        if (tp.re.test(line)) {
          findings.push({
            file: rel,
            line: i + 1,
            severity: ctx.strictG9 ? "fail" : "warn",
            msg: `Potential flaky real-time wait (${tp.name}); use fake timers/injected clock or add // gate-allow-timing: <reason>`
          });
          break;
        }
      }
    }
  }

  // 2. Dynamic multi-run flake detection when requested
  const meta = {};
  if (dynamicFlakyRuns > 1 && config.testCommand) {
    const seed = String(Math.floor(Math.random() * 1e9));
    meta.seed = seed;
    meta.runs = dynamicFlakyRuns;
    const results = [];
    for (let r = 0; r < dynamicFlakyRuns; r++) {
      try {
        execSync(config.testCommand, {
          cwd: repoRoot,
          env: { ...process.env, GATE_TEST_SEED: seed, GATE_RUN_INDEX: String(r) },
          stdio: "pipe",
          timeout: 300000
        });
        results.push(true);
      } catch {
        results.push(false);
      }
    }
    const passed = results.filter(Boolean).length;
    const failed = results.length - passed;
    meta.passed = passed;
    meta.failed = failed;
    if (passed > 0 && failed > 0) {
      findings.push({
        file: ".",
        line: 0,
        severity: "fail",
        msg: `Flaky test suite detected: ${passed} passed, ${failed} failed across ${dynamicFlakyRuns} runs (seed=${seed})`
      });
    }
  }

  const hasFail = findings.some(f => f.severity === "fail");
  return {
    id: "G9",
    status: hasFail ? "fail" : findings.length > 0 ? "warn" : "pass",
    ...(Object.keys(meta).length ? { meta } : {}),
    findings
  };
}
