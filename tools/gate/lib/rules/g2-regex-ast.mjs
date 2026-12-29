import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PY_HELPER = path.resolve(__dirname, "../py_regex_ast.py");

const NUMERIC_CTX_RE = /\b(intEnv|parseInt|Number\s*\(|_MAX|_MIN|PORT|TIMEOUT|COUNT|LIMIT|digits)\b|Number\(/;

// Pattern whose body is only literal d, w, or s with quantifiers/anchors/optional decimal
function isLiteralLetterClass(pattern) {
  if (!pattern || /\\[dwsDWS]/.test(pattern)) return false;
  // Strip outer anchors
  let body = pattern.replace(/^\^/, "").replace(/\$$/, "");
  if (!body) return false;
  // Must contain at least one d, w, or s
  if (!/[dws]/.test(body)) return false;
  // Must ONLY consist of d, w, s, quantifiers, brackets, optional sign/decimal group
  // Examples: d+, w+, s+, [d]+, -?d+(.d+)?, -?d+(\.d+)?, d{1,4}
  const normalized = body.replace(/\\\./g, ".");
  return /^-?(?:\[?[dws]\]?(?:[*+?]|\{\d+(?:,\d*)?\})?|\(\.?[dws]+(?:[*+?]|\{\d+(?:,\d*)?\})?\)\??|\.)+$/.test(normalized)
    && /(?:^|[^a-zA-Z])(?:\[?[dws]\]?[*+?]|\[?[dws]\]?\{\d)/.test(normalized);
}

function hasLostBackslashInRaw(raw) {
  // In a JS string literal passed to new RegExp("..."), a single \d, \w, \s, \b, \D, \W, \S, \B
  // is silently dropped by JS string parsing (becomes literal 'd', 'w', 's', 'b'!).
  // Strip outer quotes:
  if (!raw || raw.length < 2) return false;
  const inner = raw.slice(1, -1);
  // Walk character by character tracking escapes
  for (let i = 0; i < inner.length; i++) {
    if (inner[i] === "\\") {
      const next = inner[i + 1];
      if (!next) break;
      if (next === "\\") {
        i++; // escaped backslash (\\d is valid!)
        continue;
      }
      if ("dwsbDWSB".includes(next)) {
        return `\\${next}`;
      }
      i++;
    }
  }
  return false;
}

function tryLoadModule(repoRoot, modName) {
  const candidates = [
    path.join(repoRoot, "package.json"),
    path.join(repoRoot, "app/package.json"),
    path.join(repoRoot, "functions/package.json"),
    path.resolve(__dirname, "../../../../package.json")
  ];
  for (const c of candidates) {
    if (fs.existsSync(c)) {
      try {
        const req = createRequire(c);
        return req(modName);
      } catch {}
    }
  }
  try {
    const req = createRequire(import.meta.url);
    return req(modName);
  } catch {
    return null;
  }
}

function walkEstree(node, fnStack, visitor) {
  if (!node || typeof node !== "object") return;
  const isFn = node.type === "FunctionDeclaration" || node.type === "FunctionExpression" || node.type === "ArrowFunctionExpression";
  if (isFn) fnStack.push(node);
  visitor(node, fnStack);
  for (const key of Object.keys(node)) {
    if (key === "loc" || key === "range" || key === "start" || key === "end") continue;
    const val = node[key];
    if (Array.isArray(val)) {
      for (const item of val) {
        if (item && typeof item.type === "string") walkEstree(item, fnStack, visitor);
      }
    } else if (val && typeof val.type === "string") {
      walkEstree(val, fnStack, visitor);
    }
  }
  if (isFn) fnStack.pop();
}

function getFnContextFromEstree(fnStack, lines, lineNum) {
  const parts = [];
  if (lineNum > 0 && lineNum <= lines.length) parts.push(lines[lineNum - 1]);
  for (const fn of fnStack) {
    if (fn.id && fn.id.name) parts.push(fn.id.name);
    if (fn.loc) {
      const start = Math.max(0, fn.loc.start.line - 1);
      const end = Math.min(lines.length, fn.loc.end.line);
      // Include up to 25 lines of the enclosing function for numeric context detection
      parts.push(lines.slice(start, Math.min(end, start + 25)).join(" "));
    }
  }
  return parts.join(" ");
}

function inspectJsWithEspree(espree, src, rel, findings) {
  let ast = null;
  for (const sourceType of ["module", "script"]) {
    try {
      ast = espree.parse(src, { ecmaVersion: "latest", sourceType, loc: true, range: true });
      break;
    } catch {}
  }
  if (!ast) return false;
  const lines = src.split("\n");

  walkEstree(ast, [], (node, fnStack) => {
    // Regex literal: /.../flags
    if (node.type === "Literal" && node.regex) {
      const { pattern, flags } = node.regex;
      const line = node.loc ? node.loc.start.line : 1;
      try {
        new RegExp(pattern, flags);
      } catch (err) {
        findings.push({ file: rel, line, severity: "fail", msg: `G2a: Invalid regex literal: ${err.message}` });
      }
      if (isLiteralLetterClass(pattern)) {
        const ctx = getFnContextFromEstree(fnStack, lines, line);
        const numeric = NUMERIC_CTX_RE.test(ctx);
        findings.push({
          file: rel,
          line,
          severity: numeric ? "fail" : "warn",
          msg: `G2c: Suspicious literal-letter regex /${pattern}/${flags} (missing backslash before d/w/s?)`
        });
      }
    }

    // new RegExp("...") or RegExp("...")
    if ((node.type === "NewExpression" || node.type === "CallExpression") &&
        node.callee && node.callee.type === "Identifier" && node.callee.name === "RegExp" &&
        node.arguments && node.arguments.length >= 1) {
      const arg0 = node.arguments[0];
      const arg1 = node.arguments[1];
      if (arg0.type === "Literal" && typeof arg0.value === "string") {
        const pattern = arg0.value;
        const flags = (arg1 && arg1.type === "Literal" && typeof arg1.value === "string") ? arg1.value : "";
        const line = arg0.loc ? arg0.loc.start.line : 1;
        const raw = arg0.raw || src.slice(arg0.range[0], arg0.range[1]);

        try {
          new RegExp(pattern, flags);
        } catch (err) {
          findings.push({ file: rel, line, severity: "fail", msg: `G2a: Invalid RegExp() pattern: ${err.message}` });
        }

        const lost = hasLostBackslashInRaw(raw);
        if (lost) {
          findings.push({
            file: rel,
            line,
            severity: "fail",
            msg: `G2b: Single backslash escape ${lost} in RegExp() string literal is silently dropped by JS (use \\${lost.slice(1)})`
          });
        } else if (isLiteralLetterClass(pattern)) {
          findings.push({
            file: rel,
            line,
            severity: "fail",
            msg: `G2b: String-built RegExp("${pattern}") uses literal d/w/s class (lost backslash?)`
          });
        }
      }
    }
  });
  return true;
}

function inspectTsWithCompiler(ts, src, rel, findings) {
  const kind = rel.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const sf = ts.createSourceFile(rel, src, ts.ScriptTarget.Latest, true, kind);
  const lines = src.split("\n");

  function visit(node, fnStack) {
    const isFn = ts.isFunctionDeclaration(node) || ts.isFunctionExpression(node) || ts.isArrowFunction(node) || ts.isMethodDeclaration(node);
    if (isFn) fnStack.push(node);

    if (ts.isRegularExpressionLiteral(node)) {
      const text = node.getText(sf);
      const lastSlash = text.lastIndexOf("/");
      const pattern = text.slice(1, lastSlash);
      const flags = text.slice(lastSlash + 1);
      const line = sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
      try {
        new RegExp(pattern, flags);
      } catch (err) {
        findings.push({ file: rel, line, severity: "fail", msg: `G2a: Invalid regex literal: ${err.message}` });
      }
      if (isLiteralLetterClass(pattern)) {
        const ctxParts = [lines[line - 1] || ""];
        for (const fn of fnStack) {
          if (fn.name && fn.name.getText) ctxParts.push(fn.name.getText(sf));
          ctxParts.push(fn.getText(sf).slice(0, 600));
        }
        const numeric = NUMERIC_CTX_RE.test(ctxParts.join(" "));
        findings.push({
          file: rel,
          line,
          severity: numeric ? "fail" : "warn",
          msg: `G2c: Suspicious literal-letter regex /${pattern}/${flags} (missing backslash before d/w/s?)`
        });
      }
    }

    if ((ts.isNewExpression(node) || ts.isCallExpression(node)) &&
        ts.isIdentifier(node.expression) && node.expression.text === "RegExp" &&
        node.arguments && node.arguments.length >= 1) {
      const arg0 = node.arguments[0];
      const arg1 = node.arguments[1];
      if (ts.isStringLiteral(arg0)) {
        const pattern = arg0.text;
        const flags = (arg1 && ts.isStringLiteral(arg1)) ? arg1.text : "";
        const line = sf.getLineAndCharacterOfPosition(arg0.getStart(sf)).line + 1;
        const raw = arg0.getText(sf);
        try {
          new RegExp(pattern, flags);
        } catch (err) {
          findings.push({ file: rel, line, severity: "fail", msg: `G2a: Invalid RegExp() pattern: ${err.message}` });
        }
        const lost = hasLostBackslashInRaw(raw);
        if (lost) {
          findings.push({
            file: rel,
            line,
            severity: "fail",
            msg: `G2b: Single backslash escape ${lost} in RegExp() string literal is silently dropped (use \\${lost.slice(1)})`
          });
        } else if (isLiteralLetterClass(pattern)) {
          findings.push({
            file: rel,
            line,
            severity: "fail",
            msg: `G2b: String-built RegExp("${pattern}") uses literal d/w/s class (lost backslash?)`
          });
        }
      }
    }

    ts.forEachChild(node, child => visit(child, fnStack));
    if (isFn) fnStack.pop();
  }

  visit(sf, []);
}


// Zero-dependency state-machine JS lexer fallback when neither espree nor typescript is installed
function inspectJsWithLexerFallback(src, rel, findings) {
  const lines = src.split("\n");
  // 1. Scan for new RegExp("...") / RegExp("...") with constant string literal
  const reCall = /\b(?:new\s+)?RegExp\s*\(\s*(["'])((?:\\.|(?!\1)[^\\\n])*)\1(?:\s*,\s*(["'])([a-z]*)\3)?/g;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.trimStart().startsWith("//")) continue;
    reCall.lastIndex = 0;
    let m;
    while ((m = reCall.exec(line)) !== null) {
      const quote = m[1];
      const rawInner = m[2];
      const flags = m[4] || "";
      const raw = quote + rawInner + quote;
      let pattern = rawInner;
      try { pattern = JSON.parse('"' + rawInner.replace(/"/g, '\\"') + '"'); } catch {}
      try {
        new RegExp(pattern, flags);
      } catch (err) {
        findings.push({ file: rel, line: i + 1, severity: "fail", msg: `G2a: Invalid RegExp() pattern: ${err.message}` });
      }
      const lost = hasLostBackslashInRaw(raw);
      if (lost) {
        findings.push({ file: rel, line: i + 1, severity: "fail", msg: `G2b: Single backslash escape ${lost} in RegExp() string literal is silently dropped` });
      } else if (isLiteralLetterClass(pattern)) {
        findings.push({ file: rel, line: i + 1, severity: "fail", msg: `G2b: String-built RegExp("${pattern}") uses literal d/w/s class (lost backslash?)` });
      }
    }
    // 2. Scan for regex literals like /^d+$/ in expressions (preceded by operator/delimiter)
    const litRe = /(?:[=(!,?:&|[;\s]|return)\s*\/((?:\\.|[^\/\\\n])+)\/([dgimsuvy]*)/g;
    let lm;
    while ((lm = litRe.exec(line)) !== null) {
      const pattern = lm[1];
      const flags = lm[2] || "";
      if (pattern.startsWith("*") || pattern.startsWith("/")) continue;
      if (isLiteralLetterClass(pattern)) {
        const ctxWindow = lines.slice(Math.max(0, i - 5), Math.min(lines.length, i + 6)).join(" ");
        const numeric = NUMERIC_CTX_RE.test(ctxWindow);
        findings.push({
          file: rel,
          line: i + 1,
          severity: numeric ? "fail" : "warn",
          msg: `G2c: Suspicious literal-letter regex /${pattern}/${flags} (missing backslash before d/w/s?)`
        });
      }
    }
  }
}

export function runG2(ctx) {
  const { repoRoot, files } = ctx;
  const espree = tryLoadModule(repoRoot, "espree");
  const ts = tryLoadModule(repoRoot, "typescript");
  const findings = [];
  const pyFiles = [];

  for (const rel of files) {
    const ext = path.extname(rel).toLowerCase();
    const full = path.join(repoRoot, rel);
    if (!fs.existsSync(full) || !fs.statSync(full).isFile()) continue;

    if (ext === ".js" || ext === ".mjs" || ext === ".cjs") {
      const src = fs.readFileSync(full, "utf8");
      if (espree) {
        inspectJsWithEspree(espree, src, rel, findings);
      } else if (ts) {
        inspectTsWithCompiler(ts, src, rel, findings);
      } else {
        inspectJsWithLexerFallback(src, rel, findings);
      }
    } else if (ext === ".ts" || ext === ".tsx") {
      const src = fs.readFileSync(full, "utf8");
      if (ts) {
        inspectTsWithCompiler(ts, src, rel, findings);
      } else {
        inspectJsWithLexerFallback(src, rel, findings);
      }
    } else if (ext === ".py") {
      pyFiles.push(rel);
    }
  }

  if (pyFiles.length > 0 && fs.existsSync(PY_HELPER)) {
    try {
      const fullPaths = pyFiles.map(r => path.join(repoRoot, r));
      const out = execFileSync("python3", [PY_HELPER, ...fullPaths], {
        encoding: "utf8",
        maxBuffer: 16 * 1024 * 1024
      });
      const parsed = JSON.parse(out || "{}");
      for (const [fullP, items] of Object.entries(parsed)) {
        const rel = path.relative(repoRoot, fullP).replace(/\\/g, "/");
        for (const it of items) {
          findings.push({
            file: rel,
            line: it.line,
            severity: it.severity,
            msg: `${it.sub}: ${it.msg}`
          });
        }
      }
    } catch {}
  }

  const hasFail = findings.some(f => f.severity === "fail");
  const status = hasFail ? "fail" : findings.length > 0 ? "warn" : "pass";
  return { id: "G2", status, findings };
}
