#!/usr/bin/env node
/**
 * SubX Mechanical CI Gate Pack (v1.0.0)
 * Spec: /workspace/research/poteto-setup-1229/EVAL.md section 4 (rules G1-G11)
 */
import fs from "node:fs";
import path from "node:path";
import { execSync } from "node:child_process";
import { loadConfig, isIgnored } from "./lib/config.mjs";
import {
  getHeadSha, resolveRef, getMergeBase, getTrackedFiles,
  getStagedFiles, withTempMergeWorktree
} from "./lib/git.mjs";
import { runG1 } from "./lib/rules/g1-control-bytes.mjs";
import { runG2 } from "./lib/rules/g2-regex-ast.mjs";
import { runG3 } from "./lib/rules/g3-stale-merge.mjs";
import { runG4 } from "./lib/rules/g4-hash-pins.mjs";
import { runG5 } from "./lib/rules/g5-cache-bust.mjs";
import { runG6 } from "./lib/rules/g6-feature-flags.mjs";
import { runG7 } from "./lib/rules/g7-pii-forbidden.mjs";
import { runG8 } from "./lib/rules/g8-privacy-disclosure.mjs";
import { runG9 } from "./lib/rules/g9-flaky-timing.mjs";
import { runG10 } from "./lib/rules/g10-generated-bundles.mjs";
import { runG11 } from "./lib/rules/g11-ci-hygiene.mjs";
import { runSelftest } from "./selftest.mjs";

export const GATE_VERSION = "1.0.0";

function parseArgs(argv) {
  const args = {
    mode: "pr",
    base: null,
    out: "gate-report.json",
    config: null,
    warnOnly: null,
    selftest: false,
    runTests: true,
    dynamicFlaky: 0,
    repo: process.cwd()
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--staged") args.mode = "staged";
    else if (a === "--pr") args.mode = "pr";
    else if (a === "--merge-result") args.mode = "merge-result";
    else if (a === "--selftest") args.selftest = true;
    else if (a === "--warn-only") args.warnOnly = true;
    else if (a === "--enforce") args.warnOnly = false;
    else if (a === "--no-tests") args.runTests = false;
    else if (a === "--base" && argv[i + 1]) args.base = argv[++i];
    else if (a === "--out" && argv[i + 1]) args.out = argv[++i];
    else if (a === "--config" && argv[i + 1]) args.config = argv[++i];
    else if (a === "--repo" && argv[i + 1]) args.repo = path.resolve(argv[++i]);
    else if (a === "--dynamic-flaky" && argv[i + 1]) args.dynamicFlaky = parseInt(argv[++i], 10) || 0;
  }
  return args;
}

export function runRulesOnTree(repoRoot, opts) {
  const { config, baseRef, stagedOnly, skipRepro = false, dynamicFlakyRuns = 0 } = opts;
  const rawFiles = stagedOnly ? getStagedFiles(repoRoot) : getTrackedFiles(repoRoot);
  const files = rawFiles.filter(f => !isIgnored(f, config));
  const ctx = {
    repoRoot,
    files,
    baseRef,
    stagedOnly,
    config,
    skipRepro,
    dynamicFlakyRuns
  };

  if (stagedOnly) {
    return {
      mergeTree: null,
      behindBy: 0,
      rules: [
        runG1(ctx),
        runG2(ctx),
        runG6(ctx),
        runG7(ctx),
        runG8(ctx),
        runG9(ctx),
        runG11(ctx)
      ]
    };
  }

  const g3 = runG3(ctx);
  const mergeTree = g3.meta ? g3.meta.merge_tree : "unknown";
  const behindBy = g3.meta ? g3.meta.behind_by : 0;

  // If behind_by > 0 and mergeTree is clean, run G4, G5, G10 on the merge-result tree
  let g4, g5, g10;
  if (behindBy > 0 && mergeTree && mergeTree !== "conflict" && mergeTree !== "unknown" && !opts.alreadyInMergeTree) {
    const wt = withTempMergeWorktree(repoRoot, baseRef, (tmpDir) => {
      const mFiles = getTrackedFiles(tmpDir).filter(f => !isIgnored(f, config));
      const mCtx = { ...ctx, repoRoot: tmpDir, files: mFiles };
      return { g4: runG4(mCtx), g5: runG5(mCtx), g10: runG10(mCtx) };
    });
    if (wt.ok) {
      ({ g4, g5, g10 } = wt.result);
    } else {
      g4 = runG4(ctx);
      g5 = runG5(ctx);
      g10 = runG10(ctx);
    }
  } else {
    g4 = runG4(ctx);
    g5 = runG5(ctx);
    g10 = runG10(ctx);
  }

  const rules = [
    runG1(ctx),
    runG2(ctx),
    g3,
    g4,
    g5,
    runG6(ctx),
    runG7(ctx),
    runG8(ctx),
    runG9(ctx),
    g10,
    runG11(ctx)
  ];

  return { mergeTree, behindBy, rules };
}

function formatRuleOutput(rule, warnOnly) {
  const cleanFindings = (rule.findings || []).map(f => ({
    file: f.file || "",
    line: f.line || 0,
    msg: f.msg || ""
  }));
  let status = rule.status;
  const wouldFail = status === "fail";
  if (warnOnly && status === "fail") {
    status = "warn";
  }
  const out = { id: rule.id, status, findings: cleanFindings };
  if (warnOnly && wouldFail) out.would_fail = true;
  if (rule.meta) out.meta = rule.meta;
  return out;
}

function printSummary(report) {
  console.log(`SubX Gate v${report.gate_version} | mode=${report.mode} | warn_only=${report.warn_only}`);
  console.log(`  head:       ${report.head}`);
  console.log(`  base_main:  ${report.base_main}`);
  console.log(`  merge_base: ${report.merge_base}`);
  console.log(`  merge_tree: ${report.merge_tree}`);
  if (report.merge_tests) {
    console.log(`  merge_tests: ${report.merge_tests.ok ? "PASS" : "FAIL"} (${report.merge_tests.command})`);
  }
  for (const r of report.rules) {
    const tag = r.status.toUpperCase().padEnd(4);
    const suffix = r.would_fail ? " (warn-only; would fail in enforce)" : "";
    console.log(`  [${tag}] ${r.id}: ${r.findings.length} finding(s)${suffix}`);
    for (const f of r.findings.slice(0, 5)) {
      console.log(`         ${f.file}:${f.line} — ${f.msg}`);
    }
    if (r.findings.length > 5) {
      console.log(`         ... and ${r.findings.length - 5} more`);
    }
  }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));

  if (args.selftest) {
    const ok = await runSelftest();
    process.exit(ok ? 0 : 1);
  }

  const repoRoot = args.repo;
  const config = loadConfig(repoRoot, args.config);
  const baseRef = args.base || config.baseRef || "origin/main";
  const warnOnly = args.warnOnly !== null ? args.warnOnly : config.mode !== "enforce";

  const head = getHeadSha(repoRoot);
  const baseMain = resolveRef(repoRoot, baseRef) || head;
  const mergeBase = getMergeBase(repoRoot, baseRef) || baseMain;

  let runRes;
  let mergeTests = null;

  if (args.mode === "merge-result") {
    const wt = withTempMergeWorktree(repoRoot, baseRef, (tmpDir) => {
      const r = runRulesOnTree(tmpDir, {
        config,
        baseRef,
        stagedOnly: false,
        alreadyInMergeTree: true,
        dynamicFlakyRuns: args.dynamicFlaky
      });
      let testRes = null;
      if (args.runTests && config.testCommand) {
        try {
          const out = execSync(config.testCommand, {
            cwd: tmpDir,
            encoding: "utf8",
            stdio: ["ignore", "pipe", "pipe"],
            timeout: 300000
          });
          testRes = {
            command: config.testCommand,
            ok: true,
            exitCode: 0,
            summary: out.trim().split("\n").slice(-3).join(" | ").slice(0, 300)
          };
        } catch (err) {
          const out = ((err.stdout || "") + "\n" + (err.stderr || "")).trim();
          testRes = {
            command: config.testCommand,
            ok: false,
            exitCode: typeof err.status === "number" ? err.status : 1,
            summary: out.split("\n").slice(-5).join(" | ").slice(0, 300)
          };
        }
      }
      return { r, testRes };
    });

    if (!wt.ok) {
      runRes = {
        mergeTree: "conflict",
        behindBy: 0,
        rules: [{
          id: "G3",
          status: "fail",
          findings: (wt.conflicts && wt.conflicts.length > 0 ? wt.conflicts : ["."]).map(c => ({
            file: c, line: 0, severity: "fail",
            msg: `Merge-result conflict with ${baseRef}: ${(wt.error || "").slice(0, 160)}`
          }))
        }]
      };
    } else {
      runRes = wt.result.r;
      mergeTests = wt.result.testRes;
    }
  } else {
    runRes = runRulesOnTree(repoRoot, {
      config,
      baseRef,
      stagedOnly: args.mode === "staged",
      dynamicFlakyRuns: args.dynamicFlaky
    });
  }

  const formattedRules = runRes.rules.map(r => formatRuleOutput(r, warnOnly));
  const report = {
    gate_version: GATE_VERSION,
    head,
    base_main: baseMain,
    merge_base: mergeBase,
    merge_tree: runRes.mergeTree || "n/a",
    mode: args.mode,
    warn_only: warnOnly,
    ...(mergeTests ? { merge_tests: mergeTests } : {}),
    rules: formattedRules
  };

  if (args.out && args.out !== "-") {
    const outPath = path.isAbsolute(args.out) ? args.out : path.join(repoRoot, args.out);
    fs.writeFileSync(outPath, JSON.stringify(report, null, 2) + "\n", "utf8");
  }

  printSummary(report);

  const anyFail = formattedRules.some(r => r.status === "fail") || (mergeTests && !mergeTests.ok && !warnOnly);
  process.exit(anyFail ? 1 : 0);
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);
if (isMain) {
  main().catch(err => {
    console.error("Gate crashed:", err);
    process.exit(2);
  });
}
