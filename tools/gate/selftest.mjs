import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { DEFAULT_CONFIG } from "./lib/config.mjs";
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

function mkTmp(prefix) {
  return fs.mkdtempSync(path.join(os.tmpdir(), "gate-selftest-" + prefix + "-"));
}

function write(dir, rel, content) {
  const full = path.join(dir, rel);
  fs.mkdirSync(path.dirname(full), { recursive: true });
  fs.writeFileSync(full, content);
}

function gitRun(cwd, args) {
  return execFileSync("git", args, {
    cwd,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
    env: {
      ...process.env,
      GIT_AUTHOR_NAME: "Gate Selftest",
      GIT_AUTHOR_EMAIL: "selftest@subx.local",
      GIT_COMMITTER_NAME: "Gate Selftest",
      GIT_COMMITTER_EMAIL: "selftest@subx.local"
    }
  });
}

function initGitRepo(dir) {
  gitRun(dir, ["init", "-b", "main"]);
  gitRun(dir, ["config", "user.name", "Gate Selftest"]);
  gitRun(dir, ["config", "user.email", "selftest@subx.local"]);
}

export async function runSelftest() {
  const cases = [];

  // Helper to run one test case with automatic cleanup
  function testCase(id, name, fn) {
    const dir = mkTmp(id.toLowerCase());
    try {
      const ok = fn(dir);
      cases.push({ id, name, ok });
    } catch (err) {
      cases.push({ id, name, ok: false, error: err.message });
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  }

  // G1: Control byte (0x08 backspace instead of \b)
  testCase("G1", "planted 0x08 control byte in regex", (dir) => {
    write(dir, "edge-fp.js", Buffer.from("const re = /\x08HTTP\\/2\x08/;\n", "latin1"));
    const res = runG1({ repoRoot: dir, files: ["edge-fp.js"], config: DEFAULT_CONFIG });
    // Clean control
    write(dir, "clean.js", "const re = /\\bHTTP\\/2\\b/;\n");
    const clean = runG1({ repoRoot: dir, files: ["clean.js"], config: DEFAULT_CONFIG });
    return res.status === "fail" && res.findings.some(f => f.msg.includes("0x08")) && clean.status === "pass";
  });

  // G2a: Invalid regex pattern
  testCase("G2a", "planted invalid regex in RegExp()", (dir) => {
    write(dir, "bad.js", 'const r = new RegExp("[unterminated");\n');
    const res = runG2({ repoRoot: dir, files: ["bad.js"], config: DEFAULT_CONFIG });
    return res.status === "fail" && res.findings.some(f => f.msg.includes("G2a"));
  });

  // G2b: Broken string-built RegExp("[d]+") and single backslash
  testCase("G2b", "planted RegExp('[d]+') lost backslash", (dir) => {
    write(dir, "bad.js", 'const r = new RegExp("[d]+");\n');
    const res = runG2({ repoRoot: dir, files: ["bad.js"], config: DEFAULT_CONFIG });
    write(dir, "ok.js", 'const r = new RegExp("\\\\d+");\n');
    const clean = runG2({ repoRoot: dir, files: ["ok.js"], config: DEFAULT_CONFIG });
    return res.status === "fail" && res.findings.some(f => f.msg.includes("G2b")) && clean.status === "pass";
  });

  // G2c: Literal-letter class /^d+$/ inside intEnv (fail in numeric context)
  testCase("G2c", "planted /^d+$/ inside intEnv", (dir) => {
    write(dir, "cfg.js", "function intEnv(val, def) {\n  if (!/^d+$/.test(val)) return def;\n  return parseInt(val, 10);\n}\n");
    const res = runG2({ repoRoot: dir, files: ["cfg.js"], config: DEFAULT_CONFIG });
    write(dir, "ok.js", "function intEnv(val, def) {\n  if (!/^\\d+$/.test(val)) return def;\n  return parseInt(val, 10);\n}\n");
    const clean = runG2({ repoRoot: dir, files: ["ok.js"], config: DEFAULT_CONFIG });
    return res.status === "fail" && res.findings.some(f => f.msg.includes("G2c")) && clean.status === "pass";
  });

  // G2-py: Python AST regex check
  testCase("G2-py", "planted Python invalid regex + non-raw \d", (dir) => {
    write(dir, "bad.py", "import re\nx = re.compile('[unclosed')\ny = re.compile('\\d+')\n");
    const res = runG2({ repoRoot: dir, files: ["bad.py"], config: DEFAULT_CONFIG });
    return res.status === "fail" && res.findings.some(f => f.msg.includes("G2a"));
  });

  // G3: Stale branch + merge conflict
  testCase("G3", "planted merge conflict against main", (dir) => {
    initGitRepo(dir);
    write(dir, "package.json", '{"version":"1.0.0"}\n');
    gitRun(dir, ["add", "."]);
    gitRun(dir, ["commit", "-m", "init"]);
    gitRun(dir, ["checkout", "-b", "feature"]);
    write(dir, "package.json", '{"version":"1.1.0-feat"}\n');
    gitRun(dir, ["commit", "-am", "feat"]);
    gitRun(dir, ["checkout", "main"]);
    write(dir, "package.json", '{"version":"1.2.0-main"}\n');
    gitRun(dir, ["commit", "-am", "main move"]);
    gitRun(dir, ["checkout", "feature"]);
    const res = runG3({ repoRoot: dir, baseRef: "main", config: DEFAULT_CONFIG });
    return res.status === "fail" && res.meta.merge_tree === "conflict" && res.findings.some(f => f.file === "package.json");
  });

  // G4: Broken hash pin (SHELL.json + LEGAL_APPROVALS.json append-only)
  testCase("G4", "planted hash pin mismatch + edited legal approval", (dir) => {
    initGitRepo(dir);
    const legalHtml = '<html><link href="/hub.css?v=113c11aeb2">Privacy</html>';
    const normHash = crypto.createHash("sha256").update('<html><link href="/hub.css?v=<asset>">Privacy</html>').digest("hex");
    write(dir, "privacy.html", legalHtml);
    write(dir, "docs/LEGAL_APPROVALS.json", JSON.stringify({
      approvals: [{ id: "1", target: "privacy.html", normalized_sha256: normHash }]
    }));
    write(dir, "shell/a.js", "console.log(1);\n");
    const goodSha = crypto.createHash("sha256").update("console.log(1);\n").digest("hex");
    write(dir, "shell/SHELL.json", JSON.stringify({ files: { "a.js": { sha256: goodSha, bytes: 16 } } }));
    gitRun(dir, ["add", "."]);
    gitRun(dir, ["commit", "-m", "base"]);

    // Verify clean passes even when cache-bust changes
    write(dir, "privacy.html", '<html><link href="/hub.css?v=deadbeef01">Privacy</html>');
    const cfg = {
      ...DEFAULT_CONFIG,
      pins: [
        { type: "shell-json", file: "shell/SHELL.json" },
        { type: "legal-approvals", file: "docs/LEGAL_APPROVALS.json" }
      ]
    };
    const clean = runG4({ repoRoot: dir, baseRef: "main", config: cfg });
    if (clean.status !== "pass") return false;

    // Now break shell pin AND edit prior approval
    write(dir, "shell/a.js", "console.log(2);\n");
    write(dir, "docs/LEGAL_APPROVALS.json", JSON.stringify({
      approvals: [{ id: "1-edited", target: "privacy.html", normalized_sha256: normHash }]
    }));
    const bad = runG4({ repoRoot: dir, baseRef: "main", config: cfg });
    return bad.status === "fail" && bad.findings.length >= 2;
  });

  // G5: Cache-bust version not bumped (10-hex mismatch + missing file)
  testCase("G5", "planted stale 10-hex ?v= cache-bust", (dir) => {
    write(dir, "hub.css", "body { color: #000; }\n");
    write(dir, "index.html", '<link rel="stylesheet" href="/hub.css?v=0000000000">\n');
    const bad = runG5({ repoRoot: dir, files: ["index.html"], baseRef: null, config: { ...DEFAULT_CONFIG, assetRoots: ["."] } });
    const actual10 = crypto.createHash("sha256").update("body { color: #000; }\n").digest("hex").slice(0, 10);
    write(dir, "index.html", `<link rel="stylesheet" href="/hub.css?v=${actual10}">\n`);
    const clean = runG5({ repoRoot: dir, files: ["index.html"], baseRef: null, config: { ...DEFAULT_CONFIG, assetRoots: ["."] } });
    return bad.status === "fail" && clean.status === "pass";
  });

  // G6a/b/c: Unregistered flag, truthy check / bad default, missing test
  testCase("G6", "planted unregistered flag + truthy check + bad default", (dir) => {
    write(dir, "flag.js", 'const a = process.env.UNREG_ENABLED === "true";\nconst b = process.env.MY_MODE || "on";\nif (process.env.MY_MODE) { console.log(1); }\n');
    const cfg = {
      ...DEFAULT_CONFIG,
      flags: { MY_MODE: { default: "off", testFile: "missing.test.js" } }
    };
    const res = runG6({ repoRoot: dir, files: ["flag.js"], config: cfg });
    const has6a = res.findings.some(f => f.msg.includes("G6a"));
    const has6b = res.findings.some(f => f.msg.includes("G6b"));
    const has6c = res.findings.some(f => f.msg.includes("G6c"));
    return res.status === "fail" && has6a && has6b && has6c;
  });

  // G7: PII / forbidden string rows. Fixtures are synthetic and clearly fake
  // (555-01xx numbers, "123 Example St", example-style emails).
  testCase("G7-cell", "planted synthetic phone number (generic mask in report)", (dir) => {
    write(dir, "notes.md", "Call +1-303-555-0142 today\n");
    const res = runG7({ repoRoot: dir, files: ["notes.md"], config: DEFAULT_CONFIG });
    // A value split into fragments must also be caught
    write(dir, "frag.js", 'const n = ["303", "555", "0143"].join("-");\n');
    const frag = runG7({ repoRoot: dir, files: ["frag.js"], config: DEFAULT_CONFIG });
    // Clean control: no phone-like value
    write(dir, "clean.md", "Call the support desk today\n");
    const clean = runG7({ repoRoot: dir, files: ["clean.md"], config: DEFAULT_CONFIG });
    const masked = res.findings.length > 0 && res.findings[0].msg.includes("[phone]") && !/\d/.test(res.findings[0].msg);
    return res.status === "fail" && masked && frag.status === "fail" && clean.status === "pass";
  });

  testCase("G7-addr", "planted synthetic street address (generic mask in report)", (dir) => {
    write(dir, "doc.md", "Send checks to 123 Example Street\n");
    const res = runG7({ repoRoot: dir, files: ["doc.md"], config: DEFAULT_CONFIG });
    // Address split across two lines must also be caught
    write(dir, "split.md", "Mail to 456 Example\nAvenue, Suite 2\n");
    const split = runG7({ repoRoot: dir, files: ["split.md"], config: DEFAULT_CONFIG });
    const masked = res.findings.length > 0 && res.findings[0].msg.includes("[address]") && !/\d/.test(res.findings[0].msg);
    return res.status === "fail" && masked && split.status === "fail";
  });

  testCase("G7-email", "planted synthetic email in public output (generic mask in report)", (dir) => {
    write(dir, "public/index.html", '<a href="mailto:person@sample-domain.com">Contact</a>\n');
    const res = runG7({ repoRoot: dir, files: ["public/index.html"], config: { ...DEFAULT_CONFIG, publicGlobs: ["public/**"] } });
    const masked = res.findings.length > 0 && res.findings[0].msg.includes("[email]") && !res.findings[0].msg.includes("@");
    return res.status === "fail" && masked;
  });

  testCase("G7-legacy", "planted legacy name in public output", (dir) => {
    write(dir, "public/about.html", "<p>Powered by Sakos defense</p>\n");
    const res = runG7({ repoRoot: dir, files: ["public/about.html"], config: { ...DEFAULT_CONFIG, publicGlobs: ["public/**"] } });
    return res.status === "fail";
  });

  testCase("G7-grok", "planted Grok public label (grokchat.com allowed)", (dir) => {
    write(dir, "public/ui.html", "<button>Ask Grok now</button>\n");
    const cfg = { ...DEFAULT_CONFIG, publicGlobs: ["public/**"], checkGrokPublicLabels: true };
    const bad = runG7({ repoRoot: dir, files: ["public/ui.html"], config: cfg });
    write(dir, "public/ok.html", '<a href="https://grokchat.com">grokchat.com</a>\n');
    const clean = runG7({ repoRoot: dir, files: ["public/ok.html"], config: cfg });
    return bad.status === "fail" && clean.status === "pass";
  });

  testCase("G7-dash", "planted em-dash in public output", (dir) => {
    write(dir, "public/ui.html", "<p>Fast &mdash; reliable</p>\n");
    const cfg = { ...DEFAULT_CONFIG, publicGlobs: ["public/**"], checkDashesPublic: true, dashesLevel: "fail" };
    const res = runG7({ repoRoot: dir, files: ["public/ui.html"], config: cfg });
    return res.status === "fail";
  });

  // G8: Tracking added without privacy disclosure + missing inventory key
  testCase("G8", "planted localStorage tracking without privacy update", (dir) => {
    write(dir, "privacy-inventory.json", JSON.stringify({ keys: ["theme"] }));
    write(dir, "app.js", 'localStorage.setItem("visitor_id", "abc");\n');
    const added = new Map([["app.js", [{ line: 1, text: 'localStorage.setItem("visitor_id", "abc");' }]]]);
    const res = runG8({
      repoRoot: dir,
      files: ["app.js"],
      addedLinesByFile: added,
      config: { ...DEFAULT_CONFIG, privacyPages: ["privacy.html"] }
    });
    return res.status === "fail" && res.findings.length >= 2;
  });

  // G9: Flaky timing test (real-time wait without gate-allow-timing)
  testCase("G9", "planted setTimeout/waitForTimeout in test", (dir) => {
    write(dir, "test/flaky.test.js", "await new Promise(r => setTimeout(r, 500));\nawait page.waitForTimeout(200);\n");
    const bad = runG9({ repoRoot: dir, files: ["test/flaky.test.js"], config: DEFAULT_CONFIG, strictG9: true });
    write(dir, "test/ok.test.js", "// gate-allow-timing: animation settle\nawait page.waitForTimeout(50);\n");
    const clean = runG9({ repoRoot: dir, files: ["test/ok.test.js"], config: DEFAULT_CONFIG, strictG9: true });
    return bad.status === "fail" && bad.findings.length === 2 && clean.status === "pass";
  });

  // G10: Stale generated bundle
  testCase("G10", "planted failing repro check", (dir) => {
    const res = runG10({
      repoRoot: dir,
      config: { ...DEFAULT_CONFIG, reproChecks: [{ name: "bundle-check", cmd: "node -e 'process.exit(1)'" }] }
    });
    const clean = runG10({
      repoRoot: dir,
      config: { ...DEFAULT_CONFIG, reproChecks: [{ name: "bundle-check", cmd: "node -e 'process.exit(0)'" }] }
    });
    return res.status === "fail" && clean.status === "pass";
  });

  // G11: Unpinned action + missing persist-credentials + bare npm install + old node
  testCase("G11", "planted unpinned workflow + npm install + Node 20", (dir) => {
    write(dir, ".github/workflows/bad.yml", [
      "name: bad",
      "on: [push]",
      "jobs:",
      "  j:",
      "    runs-on: ubuntu-latest",
      "    steps:",
      "      - uses: actions/checkout@v4",
      "      - uses: actions/setup-node@v4",
      "        with:",
      "          node-version: 20",
      "      - run: npm install"
    ].join("\n") + "\n");
    const res = runG11({ repoRoot: dir, files: [".github/workflows/bad.yml"], config: DEFAULT_CONFIG });
    return res.status === "fail" && res.findings.length >= 4;
  });

  const passed = cases.filter(c => c.ok).length;
  console.log(`=== SubX Gate Selftest: ${passed}/${cases.length} planted-bug fixtures caught ===`);
  for (const c of cases) {
    console.log(`  [${c.ok ? "PASS" : "FAIL"}] ${c.id.padEnd(10)} ${c.name}${c.error ? " (" + c.error + ")" : ""}`);
  }
  return passed === cases.length;
}
