import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FLAG_NAME_RE = /(_ENABLED|_MODE|_FLAG)$|^FEATURE_/;
const OFF_DEFAULTS = new Set([false, "false", "off"]);

function tryLoadEspree(repoRoot) {
  const candidates = [
    path.join(repoRoot, "package.json"),
    path.join(repoRoot, "functions/package.json"),
    path.resolve(__dirname, "../../../../package.json")
  ];
  for (const p of candidates) {
    if (fs.existsSync(p)) {
      try { return createRequire(p)("espree"); } catch {}
    }
  }
  return null;
}

function scanFlagReads(src, rel, espree) {
  const reads = [];
  const lines = src.split("\n");

  if (espree && /\.(js|mjs|cjs)$/.test(rel)) {
    let ast = null;
    for (const sourceType of ["module", "script"]) {
      try { ast = espree.parse(src, { ecmaVersion: "latest", sourceType, loc: true }); break; } catch {}
    }
    if (ast) {
      function walk(node, parent) {
        if (!node || typeof node !== "object") return;
        if (node.type === "MemberExpression" &&
            node.object && node.object.type === "MemberExpression" &&
            node.object.object && node.object.object.name === "process" &&
            node.object.property && node.object.property.name === "env") {
          const name = node.computed
            ? (node.property && node.property.type === "Literal" ? String(node.property.value) : null)
            : (node.property && node.property.name ? node.property.name : null);
          if (name && FLAG_NAME_RE.test(name)) {
            const line = node.loc ? node.loc.start.line : 1;
            const lineText = lines[line - 1] || "";
            const isTruthyCheck =
              (parent && (parent.type === "IfStatement" || parent.type === "ConditionalExpression") && parent.test === node) ||
              (parent && parent.type === "UnaryExpression" && parent.operator === "!");
            let badDefault = null;
            if (parent && parent.type === "LogicalExpression" && (parent.operator === "||" || parent.operator === "??") && parent.left === node) {
              if (parent.right && parent.right.type === "Literal" && !OFF_DEFAULTS.has(parent.right.value)) {
                badDefault = parent.right.value;
              }
            }
            reads.push({ name, line, lineText, isTruthyCheck, badDefault });
          }
        }
        for (const k of Object.keys(node)) {
          if (k === "loc" || k === "range" || k === "start" || k === "end") continue;
          const v = node[k];
          if (Array.isArray(v)) { for (const c of v) if (c && c.type) walk(c, node); }
          else if (v && v.type) walk(v, node);
        }
      }
      walk(ast, null);
      return reads;
    }
  }

  // Fallback for TS/Python/unparseable: structured line scan
  const envRe = /(?:process\.env|import\.meta\.env|os\.environ(?:\.get)?)\s*(?:\.|\[\s*["']|\(\s*["'])([A-Z][A-Z0-9_]+(?:_ENABLED|_MODE|_FLAG)|FEATURE_[A-Z0-9_]+)/g;
  for (let i = 0; i < lines.length; i++) {
    const lineText = lines[i];
    envRe.lastIndex = 0;
    let m;
    while ((m = envRe.exec(lineText)) !== null) {
      const name = m[1];
      const truthyRe = new RegExp("if\\s*\\(\\s*process\\.env\\." + name + "\\s*\\)");
      const isTruthyCheck = truthyRe.test(lineText);
      let badDefault = null;
      const defRe = new RegExp(name + "\\s*(?:\\|\\||\\?\\?)\\s*(true|\"true\"|'true'|\"on\"|'on')");
      const defM = lineText.match(defRe);
      if (defM) badDefault = defM[1];
      reads.push({ name, line: i + 1, lineText, isTruthyCheck, badDefault });
    }
  }
  return reads;
}

export function runG6(ctx) {
  const { repoRoot, files, config } = ctx;
  const espree = tryLoadEspree(repoRoot);
  const registry = config.flags || {};
  const allowlist = new Set((config.flagAllowlist || []).map(e => typeof e === "string" ? e : e.flag));
  const findings = [];

  for (const rel of files) {
    if (!/\.(js|mjs|cjs|ts|tsx|py)$/.test(rel)) continue;
    if (/(?:^|\/)tests?\/|\.test\.|\.spec\./.test(rel)) continue;
    const full = path.join(repoRoot, rel);
    if (!fs.existsSync(full) || !fs.statSync(full).isFile()) continue;
    const src = fs.readFileSync(full, "utf8");
    const reads = scanFlagReads(src, rel, espree);

    for (const r of reads) {
      if (allowlist.has(r.name)) continue;
      if (!(r.name in registry)) {
        findings.push({
          file: rel,
          line: r.line,
          severity: "fail",
          msg: `G6a: Unregistered feature flag ${r.name} — register flag and declare default in gate.config.json`
        });
      } else {
        const reg = registry[r.name];
        if (!OFF_DEFAULTS.has(reg.default)) {
          findings.push({
            file: "gate.config.json",
            line: 0,
            severity: "fail",
            msg: `G6b: Registered ships-off flag ${r.name} declares non-off default: ${JSON.stringify(reg.default)}`
          });
        }
        if (r.badDefault !== null) {
          findings.push({
            file: rel,
            line: r.line,
            severity: "fail",
            msg: `G6b: Flag ${r.name} defaults to ${JSON.stringify(r.badDefault)} instead of false/"false"/"off"`
          });
        }
        if (r.isTruthyCheck) {
          findings.push({
            file: rel,
            line: r.line,
            severity: "fail",
            msg: `G6b: Flag ${r.name} uses truthy check instead of exact === "true" / === "on"`
          });
        }
      }
    }
  }

  for (const [flagName, meta] of Object.entries(registry)) {
    if (meta && meta.testFile) {
      const tf = path.join(repoRoot, meta.testFile);
      if (!fs.existsSync(tf)) {
        findings.push({
          file: meta.testFile,
          line: 0,
          severity: "fail",
          msg: `G6c: Registered flag ${flagName} declares missing testFile ${meta.testFile}`
        });
      }
    } else if (meta && meta.requireTest !== false && !ctx.stagedOnly) {
      findings.push({
        file: "gate.config.json",
        line: 0,
        severity: "fail",
        msg: `G6c: Registered flag ${flagName} has no testFile proving default-off inert behavior`
      });
    }
  }

  return { id: "G6", status: findings.length > 0 ? "fail" : "pass", findings };
}
