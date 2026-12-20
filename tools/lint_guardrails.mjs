#!/usr/bin/env node
// Fast deterministic static guardrail linter for subx-factory.
//
// Why (Dec 19 2026, Jebb adopting @poteto's agent-environment practice): when an
// agent hits a failure mode, add a fast deterministic lint rule (and/or remove the
// footgun API) instead of only adding a prompt or memory rule. This linter runs in
// well under a second from "npm run check" and in CI, so a mistake fails while the
// agent is still editing.
//
// Rules (each has an inline comment saying why it exists):
//   no-x-forwarded-for   Server/JS source must not read or trust X-Forwarded-For
//                        (client-spoofable). Use the platform client IP instead.
//   no-test-auth-bypass  No hardcoded "test:<uid>" mock auth tokens in source
//                        (Aegis K1, Dec 19 2026: strip test bypasses from production bundles).
//   no-pure-black-dark-bg  No pure #000 / #000000 dark-mode background surfaces
//                        (Jebb: no room defaults to a pure-black dark mode).
//   img-alt              Every <img> in HTML (and literal <img> markup in JS) has alt=.
//   og-image-exists      Every local og:image / twitter:image asset referenced in HTML exists on disk.
//
// How to add a rule when a new failure mode is found:
//   1. Write a function ruleXxx(file, text, report) that calls report(line, ruleId, message).
//   2. Register it in RULES with the file extensions it applies to.
//   3. Run "node tools/lint_guardrails.mjs". If current main has legitimate legacy hits,
//      add ONLY those exact hits to ALLOWLIST below as "<rule> <path> <trimmed line>"
//      with a count, so every NEW violation still fails. Never widen a rule to hide a hit.
//   4. Add a synthetic-violation test if the rule is subtle.
//
// Usage: node tools/lint_guardrails.mjs [--root DIR] [--quiet]
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const args = process.argv.slice(2);
const rootArg = args.indexOf('--root');
const ROOT = path.resolve(rootArg >= 0 ? args[rootArg + 1] : path.join(path.dirname(fileURLToPath(import.meta.url)), '..'));
const QUIET = args.includes('--quiet');

const SKIP_DIRS = new Set(['node_modules', '.git', 'dist', 'hosting-live', 'fixtures', 'work', '__pycache__', 'out']);
// Source roots scanned. Test code (test/, rules/tests/) is deliberately not scanned:
// tests legitimately contain attack strings such as <img onerror> and mock tokens.
const SCAN_ROOTS = ['hub', 'factory', 'shell', 'tools', 'build', 'rules', 'spinup', 'brand'];

// Legacy hits present on main when the rule was added. Each entry allows exactly
// "count" occurrences of that trimmed line in that file; any extra occurrence fails.
const ALLOWLIST = [
  // Dark mode still uses pure black backgrounds (legacy, predates this rule). Changing the
  // palette is a design decision for Jebb/Minerva, so these exact lines are allowed for now.
  ['no-pure-black-dark-bg', 'factory/styles.css', '--bg: #000000;', 1],
  ['no-pure-black-dark-bg', 'factory/styles.css', '--nav-bg: #000000;', 1],
  ['no-pure-black-dark-bg', 'factory/styles.css', '--bg: #000000 !important;', 1],
  ['no-pure-black-dark-bg', 'factory/styles.css', '--nav-bg: #000000 !important;', 1],
  ['no-pure-black-dark-bg', 'shell/v1.2.12/styles.css', '--bg: #000000;', 1],
  ['no-pure-black-dark-bg', 'shell/v1.2.12/styles.css', '--nav-bg: #000000;', 1],
  ['no-pure-black-dark-bg', 'shell/v1.2.12/styles.css', '--bg: #000000 !important;', 1],
  ['no-pure-black-dark-bg', 'shell/v1.2.12/styles.css', '--nav-bg: #000000 !important;', 1],
  ['no-pure-black-dark-bg', 'hub/src/templates/styles.css', '--bg: #000000 !important;', 2],
  ['no-pure-black-dark-bg', 'hub/src/templates/styles.css', '--nav-bg: #000000 !important;', 2],
  ['no-pure-black-dark-bg', 'hub/site/styles.css', '--bg: #000000 !important;', 2],
  ['no-pure-black-dark-bg', 'hub/site/styles.css', '--nav-bg: #000000 !important;', 2],
  ['no-pure-black-dark-bg', 'hub/src/templates/hub.css', 'background: #000000;', 3],
  ['no-pure-black-dark-bg', 'hub/site/hub.css', 'background: #000000;', 3],
];

const JS_EXT = new Set(['.js', '.mjs', '.cjs', '.ts']);
const STYLE_EXT = new Set(['.css', '.html']);
const HTML_EXT = new Set(['.html']);

function walk(dir, out) {
  let ents;
  try { ents = fs.readdirSync(dir, { withFileTypes: true }); } catch { return out; }
  for (const e of ents) {
    if (e.isDirectory()) { if (!SKIP_DIRS.has(e.name)) walk(path.join(dir, e.name), out); }
    else if (e.isFile()) out.push(path.join(dir, e.name));
  }
  return out;
}

function lineOf(text, idx) {
  let n = 1;
  for (let i = 0; i < idx; i++) if (text.charCodeAt(i) === 10) n++;
  return n;
}

// Replace comments with spaces (keeps offsets and line numbers) so documented
// mentions of a banned pattern in comments do not fail.
function stripJsComments(src) {
  let out = '';
  let i = 0;
  const n = src.length;
  let q = null; // current string quote
  while (i < n) {
    const c = src[i], d = src[i + 1];
    if (q) {
      out += c;
      if (c === '\\') { out += d ?? ''; i += 2; continue; }
      if (c === q || (q !== BT && c === '\n')) q = null;
      i++; continue;
    }
    if (c === '"' || c === "'" || c === BT) { q = c; out += c; i++; continue; }
    if (c === '/' && d === '/') { while (i < n && src[i] !== '\n') { out += ' '; i++; } continue; }
    if (c === '/' && d === '*') {
      while (i < n && !(src[i] === '*' && src[i + 1] === '/')) { out += src[i] === '\n' ? '\n' : ' '; i++; }
      out += '  '; i += 2; continue;
    }
    out += c; i++;
  }
  return out;
}
const BT = String.fromCharCode(96);

function stripCssHtmlComments(src) {
  return src.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, ' '))
            .replace(/<!--[\s\S]*?-->/g, (m) => m.replace(/[^\n]/g, ' '));
}

// no-x-forwarded-for: trusting the client-controlled X-Forwarded-For header lets a caller
// spoof its IP and dodge per-IP rate limits (Aegis K1 note B1-3, Dec 19 2026).
function ruleNoXForwardedFor(file, text, report) {
  const src = stripJsComments(text);
  const re = /x-forwarded-for/gi;
  let m;
  while ((m = re.exec(src))) report(lineOf(src, m.index), 'no-x-forwarded-for', 'reads or names X-Forwarded-For; use the trusted platform client IP (req.ip / fastly-client-ip behind Hosting) instead');
}

// no-test-auth-bypass: a hardcoded "test:<uid>" token accepted as a signed-in user is an
// auth bypass if it ever ships in a production bundle (Aegis K1, Dec 19 2026). Inject mocks
// in tests through dependency injection instead.
function ruleNoTestAuthBypass(file, text, report) {
  const src = stripJsComments(text);
  const Q = '[\'"' + BT + ']';
  const re = new RegExp('(?:\\bBearer\\s+test:|startsWith\\(\\s*' + Q + 'test:|' + Q + 'test:' + Q + '|\\/\\^test:)', 'g');
  let m;
  while ((m = re.exec(src))) report(lineOf(src, m.index), 'no-test-auth-bypass', 'looks like a hardcoded "test:" auth bypass token; production code must verify real tokens only');
}

const BLACK = '#(?:000|000000)(?![0-9a-f])';
const BG_DECL = new RegExp('(^|[;{\\s"\'])(background|background-color|--bg|--nav-bg|--background|--bg-glow|backgroundColor)\\s*(?:=|:)\\s*[\'"]?\\s*' + BLACK, 'i');

// Is the CSS rule containing offset idx inside a dark-mode context? Collect the selector
// of the innermost block and of every enclosing block (e.g. @media ... dark ...).
function darkContext(css, idx) {
  let depth = 0;
  const selectors = [];
  for (let i = idx; i >= 0; i--) {
    const c = css[i];
    if (c === '}') depth++;
    else if (c === '{') {
      if (depth === 0) {
        let j = i - 1;
        while (j >= 0 && css[j] !== '{' && css[j] !== '}' && css[j] !== ';') j--;
        selectors.push(css.slice(j + 1, i));
        i = j + 1;
      } else depth--;
    }
  }
  return selectors.some((s) => /dark/i.test(s));
}

// no-pure-black-dark-bg: Jebb's standing rules require a Light default and readable dark mode;
// pure #000000 dark surfaces are the legacy palette we are moving away from. Only background
// declarations (#000 text, mask stops and shadows are fine) on the dark theme tokens --bg /
// --nav-bg, or inside a dark-mode selector, are flagged.
function ruleNoPureBlackDarkBg(file, text, report) {
  const css = stripCssHtmlComments(text);
  const lines = css.split('\n');
  let offset = 0;
  for (let li = 0; li < lines.length; li++) {
    const line = lines[li];
    if (BG_DECL.test(line)) {
      const isToken = /(^|[;{\s"'])(--bg|--nav-bg)\s*:/i.test(line);
      const at = offset + Math.max(0, line.search(/(?:background|background-color|--bg|--nav-bg|--background|--bg-glow|backgroundColor)\s*(?:=|:)/i));
      if (isToken || darkContext(css, at)) {
        report(li + 1, 'no-pure-black-dark-bg', 'pure #000/#000000 dark-mode background; use the dark surface palette (e.g. #0f0f12 / #16181c)');
      }
    }
    offset += line.length + 1;
  }
}

// img-alt: WCAG 2.2 AA 1.1.1 (standing mandate). Every <img> needs an alt attribute
// (alt="" for decorative images).
function checkImgTags(text, report) {
  const re = /<img\b/gi;
  let m;
  while ((m = re.exec(text))) {
    let i = m.index + 4, quote = null, end = -1;
    const limit = Math.min(text.length, m.index + 600);
    for (; i < limit; i++) {
      const c = text[i];
      if (quote) { if (c === quote) quote = null; continue; }
      if (c === '"' || c === "'") { quote = c; continue; }
      if (c === '>') { end = i; break; }
    }
    const tag = text.slice(m.index, end === -1 ? limit : end);
    if (/\salt\s*=/i.test(tag) || /\salt\s*\\?["']?\s*=/i.test(tag)) continue;
    report(lineOf(text, m.index), 'img-alt', '<img> without an alt attribute (use alt="" for decorative images)');
  }
}
function ruleImgAltHtml(file, text, report) { checkImgTags(text, report); }
function ruleImgAltJs(file, text, report) { if (text.includes('<img')) checkImgTags(text, report); }

// og-image-exists: a share card that points at a missing image shows a blank preview on
// X/iMessage. Local og:image / twitter:image URLs must resolve to a file in the site.
const HUB_HOSTS = new Set(['subx.it', 'www.subx.it']);
function ruleOgImageExists(file, text, report) {
  const re = /<meta\b[^>]*>/gi;
  let m;
  while ((m = re.exec(text))) {
    const tag = m[0];
    const key = /\b(?:property|name)\s*=\s*["']?(og:image|twitter:image)(?::url)?["'\s>]/i.exec(tag);
    if (!key) continue;
    const c = /\bcontent\s*=\s*["']([^"']*)["']/i.exec(tag);
    if (!c) continue;
    const url = c[1].trim();
    if (!url || /\{\{|\$\{/.test(url)) continue; // template placeholder
    let target = null;
    if (/^https?:\/\//i.test(url)) {
      let u; try { u = new URL(url); } catch { continue; }
      if (!HUB_HOSTS.has(u.hostname.toLowerCase())) continue; // external image, cannot check on disk
      target = path.join(ROOT, 'hub', 'site', decodeURIComponent(u.pathname));
    } else if (url.startsWith('//') || /^[a-z]+:/i.test(url)) {
      continue;
    } else if (url.startsWith('/')) {
      if (!file.startsWith('hub/site/')) continue;
      target = path.join(ROOT, 'hub', 'site', decodeURIComponent(url));
    } else {
      target = path.join(ROOT, path.dirname(file), url);
    }
    target = target.replace(/[?#].*$/, '');
    if (target.endsWith(path.sep)) target = path.join(target, 'index.html');
    let ok = false;
    try { ok = fs.statSync(target).isFile(); } catch { ok = false; }
    if (!ok) report(lineOf(text, m.index), 'og-image-exists', key[1] + ' points at ' + url + ' but ' + path.relative(ROOT, target) + ' does not exist');
  }
}

const RULES = [
  { id: 'no-x-forwarded-for', ext: JS_EXT, fn: ruleNoXForwardedFor },
  { id: 'no-test-auth-bypass', ext: JS_EXT, fn: ruleNoTestAuthBypass },
  { id: 'no-pure-black-dark-bg', ext: STYLE_EXT, fn: ruleNoPureBlackDarkBg },
  { id: 'img-alt', ext: HTML_EXT, fn: ruleImgAltHtml },
  { id: 'img-alt', ext: JS_EXT, fn: ruleImgAltJs },
  { id: 'og-image-exists', ext: HTML_EXT, fn: ruleOgImageExists },
];

const t0 = performance.now();
const files = [];
for (const r of SCAN_ROOTS) walk(path.join(ROOT, r), files);
const allowed = new Map();
for (const [rule, f, line, count] of ALLOWLIST) allowed.set(rule + '\0' + f + '\0' + line, count);
const used = new Map();
const findings = [];
let scanned = 0;
for (const abs of files.sort()) {
  const ext = path.extname(abs);
  const applicable = RULES.filter((r) => r.ext.has(ext));
  if (!applicable.length) continue;
  const rel = path.relative(ROOT, abs).split(path.sep).join('/');
  if (rel === 'tools/lint_guardrails.mjs') continue; // the linter names the patterns it bans
  const text = fs.readFileSync(abs, 'utf8');
  scanned++;
  const rawLines = text.split('\n');
  for (const r of applicable) {
    r.fn(rel, text, (line, rule, message) => {
      const key = rule + '\0' + rel + '\0' + (rawLines[line - 1] ?? '').trim();
      if (allowed.has(key)) {
        const u = (used.get(key) ?? 0) + 1;
        used.set(key, u);
        if (u <= allowed.get(key)) return;
      }
      findings.push({ rel, line, rule, message });
    });
  }
}
const ms = performance.now() - t0;
for (const f of findings) console.error(f.rel + ':' + f.line + ': [' + f.rule + '] ' + f.message);
if (findings.length) {
  console.error('lint_guardrails: ' + findings.length + ' violation(s) in ' + scanned + ' files (' + ms.toFixed(0) + ' ms)');
  process.exit(1);
}
if (!QUIET) console.log('lint_guardrails: OK, ' + scanned + ' files, 0 violations (' + ms.toFixed(0) + ' ms)');
