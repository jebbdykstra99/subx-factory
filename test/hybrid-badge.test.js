// node test/hybrid-badge.test.js — Hybrid (WHOMARK Human + AI) pill vs AI steward pill (Jebb t2333u, 2026-12-03).
//  1. mapLive derives post.hybrid from the stored Firestore shape (steward 'hybrid' / hybrid true / whomark "Human + AI").
//  2. stewardPillHtml renders the Hybrid pill for those posts, AI steward · SubX for steward:true, nothing for a member post.
//  3. styles.css carries the Hybrid colors and they pass WCAG AA (4.5:1 text) in Light and Lights Out.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert';

const rd = (f) => fs.readFileSync(new URL('../factory/' + f, import.meta.url), 'utf8');
const core = rd('factory.js');
function fnSrc(name) {
  const i = core.indexOf('  function ' + name + '(');
  assert.ok(i >= 0, name + ' missing');
  return core.slice(i, core.indexOf('\n  }\n', i) + 4);
}
const ADMIN_UID = 'admin-uid';
const ctx = vm.createContext({
  ADMIN_UID,
  isSessionSeedPost: (p) => !!(p && p.sessionSeed),
  humanName: () => 'N', humanHandle: () => 'h', collectTopicIds: () => [],
  Date, Math, Object
});
vm.runInContext(fnSrc('stewardPillHtml') + fnSrc('mapLive') + 'this.stewardPillHtml = stewardPillHtml; this.mapLive = mapLive;', ctx);
const pill = (d) => ctx.stewardPillHtml(ctx.mapLive({ id: 'x', data: () => d }));
const AI = '>AI steward · SubX</span>';
const HY = '>Hybrid · Human + AI</span>';
const base = { authorUid: 'u1', text: 'hi' };
let n = 0;
const ok = (name, fn) => { fn(); n++; console.log('ok', name); };

ok('steward "hybrid" (buffettchat Ten Decades shape) -> Hybrid pill, not AI steward', () => {
  const h = pill({ ...base, steward: 'hybrid', whomark: 'WHOMARK Human + AI' });
  assert.ok(h.endsWith(HY), h);
  assert.ok(!h.includes('AI steward'), h);
  assert.ok(h.includes('class="post-steward-pill post-hybrid-pill"'), h);
});
ok('steward "hybrid" alone (no hybrid or whomark field)', () => {
  assert.ok(pill({ ...base, steward: 'hybrid' }).endsWith(HY));
});
ok('hybrid:true with steward:true (gaichat Tools, Not Oracles shape) -> Hybrid pill', () => {
  const h = pill({ ...base, steward: true, hybrid: true });
  assert.ok(h.endsWith(HY) && !h.includes('AI steward'), h);
  const g = pill({ ...base, steward: 'hybrid', hybrid: true, whomark: 'WHOMARK Human + AI' });
  assert.ok(g.endsWith(HY), g);
});
ok('whomark "WHOMARK Human + AI" alone -> Hybrid pill (case and spacing tolerant)', () => {
  assert.ok(pill({ ...base, whomark: 'WHOMARK Human + AI' }).endsWith(HY));
  assert.ok(pill({ ...base, whomark: 'human+ai' }).endsWith(HY));
  assert.ok(pill({ ...base, steward: true, whomark: 'WHOMARK Human  +  AI' }).endsWith(HY));
});
ok('hybrid pill is described for assistive tech and on hover', () => {
  const h = pill({ ...base, steward: 'hybrid' });
  assert.ok(h.includes('role="img"'), h);
  assert.ok(h.includes('aria-label="WHOMARK Human + AI: human-directed, AI-assisted"'), h);
  assert.ok(h.includes('title="WHOMARK Human + AI: human-directed, AI-assisted"'), h);
});
ok('steward:true (not hybrid) -> AI steward · SubX pill, unchanged', () => {
  const h = pill({ ...base, steward: true });
  assert.equal(h, '<span class="post-steward-pill" title="Operated by SubX, LLC using AI tools. Not a real person.">AI steward · SubX</span>');
  assert.ok(pill({ ...base, adminSeed: true }).endsWith(AI));
  assert.ok(pill({ ...base, authorUid: ADMIN_UID }).endsWith(AI), 'admin-authored post keeps the AI pill');
  assert.ok(pill({ ...base, steward: true, whomark: 'WHOMARK AI steward' }).endsWith(AI), 'other whomark text stays AI steward');
  assert.ok(pill({ ...base, steward: true, hybrid: false }).endsWith(AI));
});
ok('regular member post (steward and hybrid falsy) -> no pill', () => {
  assert.equal(pill({ ...base }), '');
  assert.equal(pill({ ...base, steward: false, hybrid: false }), '');
  assert.equal(pill({ ...base, whomark: 'WHOMARK Human-made' }), '');
  assert.equal(pill({ ...base, hybrid: 'yes' }), '', 'only boolean true counts');
});
ok('session seed pill and seed posts are untouched', () => {
  assert.equal(ctx.stewardPillHtml({ sessionSeed: true, hybrid: true }), '<span class="post-steward-pill">Sample</span>');
  assert.equal(ctx.stewardPillHtml(null), '');
});

// 3. colors
const css = rd('styles.css');
function lum(h) {
  const c = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
const cr = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
function rule(sel) {
  const i = css.indexOf(sel + ' {');
  assert.ok(i >= 0, sel + ' rule missing');
  const body = css.slice(i, css.indexOf('}', i));
  const g = (p) => (body.match(new RegExp('(?:^|[\\s;{])' + p + ':\\s*(?:1px solid )?(#[0-9a-f]{6})', 'i')) || [])[1];
  return { color: g('color'), bg: g('background'), border: g('border(?:-color)?') };
}
ok('Hybrid pill colors pass WCAG AA in Light (default) and Lights Out', () => {
  const L = rule('html[data-subx-shell] .post-steward-pill.post-hybrid-pill');
  const D = rule('html[data-subx-shell][data-theme="dark"] .post-steward-pill.post-hybrid-pill');
  for (const [name, t, page] of [['light', L, ['#ffffff', '#fafafa']], ['dark', D, ['#000000', '#0f0f12']]]) {
    assert.ok(t.color && t.bg && t.border, name + ' colors present');
    assert.ok(cr(t.color, t.bg) >= 4.5, name + ' text on pill fill ' + cr(t.color, t.bg).toFixed(2));
    for (const p of page) {
      assert.ok(cr(t.color, p) >= 4.5, name + ' text on page ' + p);
      assert.ok(cr(t.border, p) >= 3, name + ' border on page ' + p + ' ' + cr(t.border, p).toFixed(2));
    }
  }
});
console.log('hybrid-badge: ' + n + ' passed');
