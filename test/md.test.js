// node test/md.test.js
// XSS-safe Markdown (factory/factory-md.js).
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const srcPath = path.join(root, 'factory', 'factory-md.js');
const src = fs.readFileSync(srcPath, 'utf8');
let pass = 0;
function ok(name) { pass += 1; console.log('ok   ' + name); }

assert.ok(!/innerHTML|outerHTML|insertAdjacentHTML|new Function|eval\(/.test(src), 'no HTML or code sinks');
assert.ok(src.split('\n').length <= 2000, 'factory-md.js stays under 2000 lines (' + src.split('\n').length + ')');
assert.ok(src.indexOf('el.nodeType !== 1') !== -1 && src.indexOf('chromeObserved') !== -1, 'syncTopChrome does not observe a bar twice or a non-element');
assert.ok(src.indexOf('INLINE_LINE_CAP = 2000') !== -1 && src.indexOf('line.length > INLINE_LINE_CAP') !== -1, 'a line over 2000 characters skips inline emphasis');
assert.ok(src.indexOf('moAdd.observe(document.body, { childList: true })') !== -1, 'chrome observer uses childList on the container only');
assert.ok(src.indexOf('subtree: true, attributes: true, attributeFilter') === -1, 'chrome observer does not watch body class and style');
assert.ok(src.indexOf('if (bottom > cap) bottom = cap;') !== -1, 'measured top chrome is clamped');
assert.ok(!/[\u2013\u2014]/.test(src), 'no em or en dash in the add-on');
assert.ok(!/\bGrok\b/.test(src), 'no Grok in the add-on');
ok('source stays on text nodes');

function makeDoc() {
  function classesOf(el) {
    return new Set(String(el._attr.class || '').split(/\s+/).filter(Boolean));
  }
  function descendants(node) {
    const out = [];
    (node.childNodes || []).forEach((ch) => {
      if (ch.nodeType === 1) { out.push(ch); descendants(ch).forEach((d) => out.push(d)); }
    });
    return out;
  }
  function matchSimple(el, sel) {
    if (!el || el.nodeType !== 1) return false;
    let rest = sel;
    const tm = /^[A-Za-z][\w-]*/.exec(sel);
    if (tm && sel[0] !== '.' && sel[0] !== '#' && sel[0] !== '[') {
      if (String(el.nodeName).toUpperCase() !== tm[0].toUpperCase()) return false;
      rest = sel.slice(tm[0].length);
    }
    if (!rest) return true;
    const parts = rest.match(/(\.[^.#\[]+|#[^.#\[]+|\[[^\]]+\])/g);
    if (!parts) return false;
    for (const p of parts) {
      if (p[0] === '.') { if (!classesOf(el).has(p.slice(1))) return false; }
      else if (p[0] === '#') { if (el.getAttribute('id') !== p.slice(1)) return false; }
      else {
        const m = /^\[([^\]=~|^$*]+)(?:([~|^$*]?=)"([^"]*)")?\]$/.exec(p);
        if (!m) return false;
        if (!m[2]) { if (!el.hasAttribute(m[1])) return false; }
        else if (m[2] === '=' && el.getAttribute(m[1]) !== m[3]) return false;
      }
    }
    return true;
  }
  function queryAll(rootNode, selector) {
    const sel = String(selector || '').trim();
    if (!sel) return [];
    if (sel.indexOf(',') !== -1) {
      const out = [];
      sel.split(',').forEach((part) => {
        queryAll(rootNode, part.trim()).forEach((el) => { if (out.indexOf(el) === -1) out.push(el); });
      });
      return out;
    }
    const steps = [];
    let comb = 'desc';
    const re = /\s*>\s*|\s+|[^\s>]+/g;
    let m;
    while ((m = re.exec(sel))) {
      const t = m[0];
      if (t.trim() === '>') { comb = 'child'; continue; }
      if (/^\s+$/.test(t)) { if (comb !== 'child') comb = 'desc'; continue; }
      steps.push({ comb: comb, sel: t });
      comb = 'desc';
    }
    let current = [rootNode];
    steps.forEach((step, i) => {
      const next = [];
      current.forEach((node) => {
        const pool = (i === 0 || step.comb !== 'child')
          ? descendants(node)
          : (node.childNodes || []).filter((ch) => ch.nodeType === 1);
        pool.forEach((el) => { if (matchSimple(el, step.sel) && next.indexOf(el) === -1) next.push(el); });
      });
      current = next;
    });
    return current;
  }
  function link(parent) {
    const ch = parent.childNodes;
    for (let i = 0; i < ch.length; i++) {
      ch[i].parentNode = parent;
      ch[i].previousSibling = i ? ch[i - 1] : null;
      ch[i].nextSibling = i + 1 < ch.length ? ch[i + 1] : null;
    }
  }
  function element(tag) {
    const el = {
      nodeType: 1, nodeName: String(tag).toUpperCase(), childNodes: [],
      parentNode: null, _attr: {}, _hidden: false, ownerDocument: null
    };
    const css = {};
    el.style = {
      setProperty: function (k, v) { css[String(k)] = String(v); },
      getPropertyValue: function (k) { return Object.prototype.hasOwnProperty.call(css, String(k)) ? css[String(k)] : ''; }
    };
    el.classList = {
      add: function () { const set = classesOf(el); for (let i = 0; i < arguments.length; i++) set.add(arguments[i]); el._attr.class = Array.from(set).join(' '); },
      remove: function () { const set = classesOf(el); for (let i = 0; i < arguments.length; i++) set.delete(arguments[i]); el._attr.class = Array.from(set).join(' '); },
      contains: function (c) { return classesOf(el).has(c); }
    };
    Object.defineProperty(el, 'className', {
      get: function () { return el._attr.class || ''; },
      set: function (v) { el._attr.class = String(v || ''); }
    });
    Object.defineProperty(el, 'id', {
      get: function () { return el._attr.id || ''; },
      set: function (v) { el._attr.id = String(v); }
    });
    Object.defineProperty(el, 'hidden', {
      get: function () { return el._hidden; },
      set: function (v) { el._hidden = !!v; }
    });
    Object.defineProperty(el, 'textContent', {
      get: function () { return el.childNodes.map((c) => c.textContent).join(''); },
      set: function (v) {
        el.childNodes = [];
        if (v != null && String(v) !== '') el.appendChild(textNode(String(v)));
      }
    });
    Object.defineProperty(el, 'firstChild', { get: function () { return el.childNodes[0] || null; } });
    el.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(el._attr, k) ? el._attr[k] : null; };
    el.setAttribute = function (k, v) { el._attr[k] = String(v); };
    el.hasAttribute = function (k) { return Object.prototype.hasOwnProperty.call(el._attr, k); };
    el.removeAttribute = function (k) { delete el._attr[k]; };
    el.appendChild = function (ch) {
      if (ch.parentNode) ch.parentNode.removeChild(ch);
      el.childNodes.push(ch);
      link(el);
      return ch;
    };
    el.removeChild = function (ch) {
      const i = el.childNodes.indexOf(ch);
      if (i >= 0) el.childNodes.splice(i, 1);
      ch.parentNode = null;
      link(el);
      return ch;
    };
    el.querySelector = function (s) { return queryAll(el, s)[0] || null; };
    el.querySelectorAll = function (s) { return queryAll(el, s); };
    return el;
  }
  function textNode(data) {
    const n = { nodeType: 3, nodeName: '#text', _data: String(data), parentNode: null, childNodes: [], ownerDocument: null };
    Object.defineProperty(n, 'textContent', { get: function () { return n._data; }, set: function (v) { n._data = String(v); } });
    return n;
  }
  const document = { nodeType: 9, childNodes: [], readyState: 'loading' };
  document.createElement = function (tag) { const el = element(tag); el.ownerDocument = document; return el; };
  document.createTextNode = function (data) { const n = textNode(data); n.ownerDocument = document; return n; };
  document.querySelector = function (s) { return queryAll(document, s)[0] || null; };
  document.querySelectorAll = function (s) { return queryAll(document, s); };
  document.getElementById = function (id) { return queryAll(document, '#' + id)[0] || null; };
  const html = document.createElement('html');
  const head = document.createElement('head');
  const body = document.createElement('body');
  document.appendChild = function (ch) { document.childNodes.push(ch); ch.parentNode = document; return ch; };
  document.documentElement = html;
  document.head = head;
  document.body = body;
  document.appendChild(html);
  html.appendChild(head);
  html.appendChild(body);
  const store = {};
  const localStorage = {
    getItem: function (k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
    setItem: function (k, v) { store[k] = String(v); },
    removeItem: function (k) { delete store[k]; }
  };
  const sandbox = { console, URL, document, window: null, location: { hostname: 'boozechat.com', search: '', pathname: '/' }, localStorage };
  sandbox.window = sandbox;
  document.defaultView = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox, { filename: 'factory-md.js' });
  return { sandbox, document, body, md: sandbox.SubxMd };
}

{
  const { md } = makeDoc();
  assert.equal(md.strip('# Title\n\n**Hello** and [TTB](https://www.ttb.gov/x)'), 'Title\n\nHello and TTB');
  assert.equal(md.strip('- one\n- two'), 'one\ntwo');
  ok('strip drops heading, bold, links, and bullets');
}

{
  const { md } = makeDoc();
  assert.equal(md.safeUrl('https://www.ttb.gov/cola'), 'https://www.ttb.gov/cola');
  assert.equal(md.safeUrl('http://example.com/a'), 'http://example.com/a');
  assert.equal(md.safeUrl('javascript:alert(1)'), '');
  assert.equal(md.safeUrl('data:text/html,hi'), '');
  assert.equal(md.safeUrl('vbscript:msg'), '');
  const sneaky = md.safeUrl('https://example.com/x"><script>');
  if (sneaky) {
    assert.ok(sneaky.indexOf('https://') === 0);
    assert.ok(sneaky.indexOf('<') === -1 && sneaky.indexOf('>') === -1);
  }
  ok('safeUrl allows only http and https');
}

{
  const { md, document } = makeDoc();
  const host = document.createElement('p');
  host.className = 'post-text';
  const raw = [
    '# What is the difference between tequila and mezcal?',
    '',
    'By the boozechat desk.',
    '',
    'On a U.S. label, tequila and mezcal are both types inside one federal class.',
    '',
    '**The class: agave spirits**',
    '',
    'The TTB explains the class.',
    '',
    '- At least 51 percent is Agave.',
    '- They may be stored in wood barrels.',
    '',
    'See the [Official TTB Public COLA Registry](https://www.ttb.gov/online-services/public-cola-registry) for labels.',
    '',
    '**Sources**',
    '',
    '- eCFR, 27 CFR 5.148: https://www.ecfr.gov/current/title-27/chapter-I/subchapter-A/part-5/subpart-I/section-5.148',
    '',
    '**Image**',
    '',
    'File: Mezcal flight from Suerte.jpg',
    '',
    'Operator: SubX, LLC. Takedown requests: takedown@subx.it'
  ].join('\n');
  md.renderInto(host, raw);
  const title = host.querySelector('.subx-md-title');
  assert.ok(title, 'heading becomes a title');
  assert.equal(title.textContent, 'What is the difference between tequila and mezcal?');
  assert.ok(host.textContent.indexOf('# ') === -1, 'no raw heading token');
  assert.ok(host.querySelector('.subx-md-sub').textContent.indexOf('The class: agave spirits') !== -1);
  assert.ok(host.querySelector('.subx-md-ul'), 'bullet list');
  assert.ok(host.querySelector('.subx-md-ul li'), 'has list items');
  assert.ok(host.querySelectorAll('.subx-credit-body li').length >= 1, 'credit drawer keeps source bullets');
  const link = host.querySelector('a');
  assert.ok(link, 'markdown link is an anchor');
  assert.equal(link.getAttribute('href'), 'https://www.ttb.gov/online-services/public-cola-registry');
  assert.equal(link.getAttribute('target'), '_blank');
  assert.equal(link.getAttribute('rel'), 'noopener noreferrer');
  assert.equal(link.textContent, 'Official TTB Public COLA Registry');
  const drawer = host.querySelector('.subx-credit-drawer');
  assert.ok(drawer, 'Sources and credit drawer');
  assert.equal(host.querySelector('.subx-credit-summary').textContent, 'Sources & credit');
  assert.ok(drawer.textContent.indexOf('27 CFR 5.148') !== -1);
  assert.ok(drawer.textContent.indexOf('Operator: SubX, LLC') !== -1);
  assert.ok(host.querySelector('.subx-md-kicker').textContent.indexOf('By the boozechat desk.') !== -1);
  assert.ok(host.querySelector('.subx-md-lead').textContent.indexOf('On a U.S. label') !== -1);
  assert.ok(host.querySelector('.subx-md-rest'), 'later paragraphs go in rest');
  ok('renders title, subheads, lists, links, and credit drawer');
}

{
  const { md, document } = makeDoc();
  const host = document.createElement('p');
  const evil = 'Hello [click](javascript:alert(1)) and [ok](https://example.com/x) and [data](data:text/html,hi) and [vb](vbscript:x)\n\n<img src=x onerror=alert(1)>\n<script>alert(1)</script>';
  md.renderInto(host, evil);
  const hrefs = host.querySelectorAll('a').map((a) => a.getAttribute('href'));
  assert.deepEqual(hrefs, ['https://example.com/x']);
  assert.equal(host.querySelector('script'), null);
  assert.equal(host.querySelector('img'), null);
  assert.ok(host.textContent.indexOf('<img src=x onerror=alert(1)>') !== -1);
  assert.ok(host.textContent.indexOf('<script>alert(1)</script>') !== -1);
  assert.ok(host.textContent.indexOf('click') !== -1, 'rejected href falls back to label text');
  const nodes = [];
  function walk(n) { nodes.push(n); (n.childNodes || []).forEach(walk); }
  walk(host);
  assert.ok(nodes.every((n) => n.nodeType === 1 || n.nodeType === 3));
  ok('XSS stays inert; bad schemes never become hrefs');
}

{
  const { md, document } = makeDoc();
  const a = document.createElement('a');
  a.className = 'x';
  a.textContent = '# Photo of the Day: Pope Pius VII';
  const ul = document.createElement('ul');
  ul.className = 'our-articles';
  const li = document.createElement('li');
  li.appendChild(a);
  ul.appendChild(li);
  const root = document.createElement('div');
  root.appendChild(ul);
  document.body.appendChild(root);
  md.enhance(root);
  assert.equal(a.textContent, 'Photo of the Day: Pope Pius VII');
  assert.ok(a.textContent.indexOf('#') === -1);
  ok('Our articles titles strip markdown');
}

{
  const { md, document } = makeDoc();
  const h = document.createElement('div');
  h.className = 'news-item-headline';
  h.textContent = 'Browse the [Official TTB Public COLA Registry](https://www.ttb.gov/online-services/public-cola-registry) today.';
  const box = document.createElement('div');
  box.className = 'news-item news-item-porch';
  box.appendChild(h);
  document.body.appendChild(box);
  md.enhance(box);
  const link = h.querySelector('a');
  assert.ok(link);
  assert.equal(link.getAttribute('href'), 'https://www.ttb.gov/online-services/public-cola-registry');
  assert.equal(link.textContent, 'Official TTB Public COLA Registry');
  assert.ok(h.textContent.indexOf('](') === -1);
  ok('Room Brief markdown links render');
}

{
  const { md } = makeDoc();
  assert.equal(md.toneOf({ siteId: 'booze' }), 'light');
  assert.equal(md.toneOf({ siteId: 'faachat' }), 'light');
  ok('tone helper defaults to light');
}

{
  const { md } = makeDoc();
  const white = { r: 255, g: 255, b: 255 };
  const faa = md.parseColor('#FFB000');
  assert.ok(md.contrastRatio(faa, white) < 4.5);
  const light = md.lightAccent('#FFB000');
  const lightC = md.parseColor(light);
  assert.ok(md.contrastRatio(lightC, white) >= 4.5, 'lightAccent #FFB000 is ' + light + ' ratio ' + md.contrastRatio(lightC, white));
  assert.notEqual(light.toLowerCase(), '#ffb000');
  ok('high-luminance #FFB000 darkens to AA on white');
}

{
  const { md, document } = makeDoc();
  const html = document.documentElement;
  html.setAttribute('data-theme', 'dark');
  const out = md.applyAccent({ theme: { accent: '#FFB000' } });
  assert.equal(String(out.dark).toLowerCase(), '#ffb000');
  assert.equal(String(html.style.getPropertyValue('--accent-dark')).toLowerCase(), '#ffb000');
  const ink = html.style.getPropertyValue('--accent-ink');
  assert.equal(String(ink).toLowerCase(), '#ffb000');
  ok('dark mode keeps vibrant #FFB000 as accent ink');
}

{
  const { md, document } = makeDoc();
  const html = document.documentElement;
  html.setAttribute('data-theme', 'light');
  const out = md.applyAccent({ theme: { accent: '#FFB000' } });
  const white = { r: 255, g: 255, b: 255 };
  assert.ok(md.contrastRatio(md.parseColor(out.light), white) >= 4.5);
  assert.equal(html.style.getPropertyValue('--accent-ink'), out.light);
  assert.equal(md.inkOnAccent('#FFB000'), '#111111');
  ok('light mode uses darkened #FFB000 ink and dark text on the pill');
}

{
  const { md } = makeDoc();
  const white = { r: 255, g: 255, b: 255 };
  const booze = md.lightAccent('#c45c26');
  assert.ok(md.contrastRatio(md.parseColor('#c45c26'), white) < 4.5);
  assert.ok(md.contrastRatio(md.parseColor(booze), white) >= 4.5);
  const already = md.lightAccent('#3146c8');
  assert.ok(md.contrastRatio(md.parseColor(already), white) >= 4.5);
  const pref = md.lightAccent('#FFB000', 4.5, '#9A6500');
  assert.ok(md.contrastRatio(md.parseColor(pref), white) >= 4.5);
  ok('booze, already-passing, and explicit accentLight tokens clear AA');
}

{
  const { md, document, sandbox } = makeDoc();
  const store = {};
  sandbox.window = sandbox;
  sandbox.localStorage = {
    getItem(k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
    setItem(k, v) { store[k] = String(v); },
    removeItem(k) { delete store[k]; }
  };
  // Re-load would be heavy; exercise the public API.
  assert.equal(md.readTheme(), 'light');
  md.setTheme('dark');
  assert.equal(store.subx_theme, 'dark');
  assert.equal(document.documentElement.getAttribute('data-theme'), 'dark');
  md.setTheme('light');
  assert.equal(store.subx_theme, 'light');
  assert.equal(document.documentElement.getAttribute('data-theme'), 'light');
  ok('theme persists on subx_theme and paints data-theme');
}

{
  const { md, document } = makeDoc();
  const host = document.createElement('div');
  md.renderInto(host, 'The spitting cobra *Naja sumatrana* is not a pet.\n\n_Naja sumatrana_ again.\n\nA **bold** name and a [link](https://example.com/naja).');
  const ems = host.querySelectorAll('em');
  assert.equal(ems.length, 2);
  assert.equal(ems[0].textContent, 'Naja sumatrana');
  assert.equal(ems[0].className, 'subx-md-i');
  assert.equal(ems[1].textContent, 'Naja sumatrana');
  assert.ok(host.textContent.indexOf('*') === -1, 'no literal asterisks');
  assert.ok(host.textContent.indexOf('_') === -1, 'no literal underscores');
  assert.equal(host.querySelector('strong').textContent, 'bold');
  assert.equal(host.querySelector('a').getAttribute('href'), 'https://example.com/naja');
  ok('single-asterisk and underscore italics render as em');
}

{
  const { md, document } = makeDoc();
  const host = document.createElement('div');
  md.renderInto(host, 'Area is 2 * 3 and 5*6 and 2*3*4.\n\n- first bullet\n- *Naja* in a list\n\nUse snake_case and file_name_here as words.');
  assert.equal(host.querySelectorAll('em').length, 1);
  assert.equal(host.querySelector('em').textContent, 'Naja');
  assert.ok(host.textContent.indexOf('2 * 3') !== -1);
  assert.ok(host.textContent.indexOf('5*6') !== -1);
  assert.ok(host.textContent.indexOf('2*3*4') !== -1);
  assert.ok(host.textContent.indexOf('snake_case') !== -1);
  assert.ok(host.textContent.indexOf('file_name_here') !== -1);
  assert.ok(host.querySelector('.subx-md-ul'));
  assert.equal(host.querySelectorAll('.subx-md-ul li').length, 2);
  const evil = document.createElement('div');
  md.renderInto(evil, '*<script>alert(1)</script>* and *<img src=x onerror=alert(1)>*');
  assert.equal(evil.querySelector('script'), null);
  assert.equal(evil.querySelector('img'), null);
  assert.equal(evil.querySelectorAll('em').length, 2);
  assert.ok(evil.textContent.indexOf('<script>alert(1)</script>') !== -1);
  ok('italics skip bullets, multiplication, and snake_case; markup stays text');
}

{
  const { md } = makeDoc();
  assert.equal(md.strip('*Naja sumatrana* and _also_ **bold**'), 'Naja sumatrana and also bold');
  assert.equal(md.strip('2 * 3 = 6'), '2 * 3 = 6');
  ok('strip drops emphasis markers and keeps multiplication');
}

{
  const { md, document } = makeDoc();
  const line = '*a '.repeat(20000);
  assert.equal(line.length, 60000);
  const host = document.createElement('div');
  const t0 = performance.now();
  md.renderInto(host, line);
  const ms = performance.now() - t0;
  assert.ok(ms < 100, 'pathological line took ' + ms + 'ms');
  assert.equal(host.querySelector('em'), null);
  assert.equal(host.querySelector('script'), null);
  assert.equal(host.querySelector('img'), null);
  assert.equal(host.textContent, line.replace(/\s+$/, ''));
  assert.equal(host.textContent.length, 59999);
  const nodes = [];
  (function walk(n) { nodes.push(n); (n.childNodes || []).forEach(walk); })(host);
  assert.ok(nodes.every((n) => n.nodeType === 1 || n.nodeType === 3));
  const evil = document.createElement('div');
  const planted = line + '<script>alert(1)</script><img src=x onerror=alert(1)>';
  md.renderInto(evil, planted);
  assert.equal(evil.querySelector('script'), null);
  assert.equal(evil.querySelector('img'), null);
  assert.equal(evil.querySelector('em'), null);
  assert.ok(evil.textContent.indexOf('<script>alert(1)</script>') !== -1);
  assert.ok(evil.textContent.indexOf('<img src=x onerror=alert(1)>') !== -1);
  ok('60k marker line stays plain text under 100ms');
}

{
  const { md, document, sandbox } = makeDoc();
  sandbox.innerWidth = 1440;
  sandbox.innerHeight = 900;
  const t0 = 1000000;
  const setNow = (n) => vm.runInContext('Date.now = function () { return ' + n + '; }', sandbox);
  setNow(t0);
  function box(top, width, height) {
    return { left: 40, top, right: 40 + width, bottom: top + height, width, height };
  }
  function paint(el, rect, cs) {
    el.getBoundingClientRect = () => rect;
    el._cs = Object.assign({ display: 'flex', visibility: 'visible', opacity: '1' }, cs || {});
  }
  sandbox.getComputedStyle = (el) => el._cs || { display: 'flex', visibility: 'visible', opacity: '1' };
  const seen = [];
  function IO(cb) { this.cb = cb; seen.push(cb); }
  IO.prototype.observe = function (el) { this.cb([{ target: el, isIntersecting: true }]); };
  IO.prototype.disconnect = function () {};
  sandbox.IntersectionObserver = IO;

  const feed = document.createElement('div');
  feed.id = 'thoughts-feed';
  const spoof = document.createElement('footer');
  spoof.className = 'subx-disc-legal';
  spoof.setAttribute('data-subx-discover', 'legal');
  const spoofTerms = document.createElement('a');
  spoofTerms.setAttribute('href', '/terms.html');
  spoofTerms.textContent = 'Terms';
  const spoofPrivacy = document.createElement('a');
  spoofPrivacy.setAttribute('href', '/privacy.html');
  spoofPrivacy.textContent = 'Privacy';
  paint(spoofTerms, box(100, 40, 24));
  paint(spoofPrivacy, box(100, 48, 24));
  spoof.appendChild(spoofTerms);
  spoof.appendChild(spoofPrivacy);
  feed.appendChild(spoof);
  document.body.appendChild(feed);
  md.syncLegalFooter();
  assert.equal(document.documentElement.getAttribute('data-subx-rail-legal'), null, 'a feed post cannot hide the fixed footer');
  assert.equal(seen.length, 0, 'the feed post is not observed');

  const panel = document.createElement('aside');
  panel.className = 'right-panel';
  const rootNode = document.createElement('div');
  rootNode.setAttribute('data-subx-discover', 'root');
  const legal = document.createElement('footer');
  legal.className = 'subx-disc-legal';
  legal.setAttribute('data-subx-discover', 'legal');
  const terms = document.createElement('a');
  terms.setAttribute('href', '/terms.html');
  terms.textContent = 'Terms';
  const privacy = document.createElement('a');
  privacy.setAttribute('href', '/privacy.html');
  privacy.textContent = 'Privacy';
  paint(terms, box(120, 40, 24));
  paint(privacy, box(120, 48, 24));
  legal.appendChild(terms);
  legal.appendChild(privacy);
  rootNode.appendChild(legal);
  panel.appendChild(rootNode);
  document.body.appendChild(panel);
  md.syncLegalFooter();
  assert.equal(document.documentElement.getAttribute('data-subx-rail-legal'), null, 'the bar stays visible until the rail settle wait has passed');
  assert.equal(legal.getAttribute('aria-hidden'), 'true', 'off-screen rail legal is hidden from assistive tech while the bar shows');
  assert.equal(legal.hasAttribute('inert'), true, 'inert keeps the hidden rail links out of the tab order');

  setNow(t0 + 2000);
  function decoy(href, label, rect, cs) {
    const a = document.createElement('a');
    a.setAttribute('href', href);
    a.textContent = label;
    paint(a, rect, cs);
    const rest = legal.childNodes.slice();
    legal.childNodes = [];
    legal.appendChild(a);
    rest.forEach((n) => legal.appendChild(n));
    return a;
  }
  function dropDecoys() {
    while (legal.firstChild !== terms) legal.removeChild(legal.firstChild);
  }
  decoy('/terms.html', 'Terms', box(80, 40, 24), { opacity: '0' });
  decoy('/privacy.html', 'Privacy', box(80, 48, 24), { opacity: '0' });
  md.syncLegalFooter();
  assert.equal(document.documentElement.getAttribute('data-subx-rail-legal'), null, 'opacity 0 links do not hide the fixed footer');
  dropDecoys();
  decoy('/terms.html', 'Terms', box(80, 40, 24), { visibility: 'hidden' });
  decoy('/privacy.html', 'Privacy', box(80, 48, 24), { visibility: 'hidden' });
  md.syncLegalFooter();
  assert.equal(document.documentElement.getAttribute('data-subx-rail-legal'), null, 'visibility hidden links do not hide the fixed footer');
  dropDecoys();
  decoy('/terms.html', 'Terms', box(80, 2, 2));
  decoy('/privacy.html', 'Privacy', box(80, 2, 2));
  md.syncLegalFooter();
  assert.equal(document.documentElement.getAttribute('data-subx-rail-legal'), null, 'a tiny prepended node does not hide the fixed footer');
  dropDecoys();
  md.syncLegalFooter();
  assert.equal(document.documentElement.getAttribute('data-subx-rail-legal'), '1', 'visible 8px Terms and Privacy hide the fixed footer after settle');
  assert.equal(legal.getAttribute('aria-hidden'), null, 'aria-hidden comes off when the fixed bar hides');
  assert.equal(legal.hasAttribute('inert'), false, 'inert comes off when the fixed bar hides');
  paint(terms, box(2000, 40, 24));
  paint(privacy, box(2000, 48, 24));
  md.syncLegalFooter();
  assert.equal(document.documentElement.getAttribute('data-subx-rail-legal'), null, 'the fixed footer returns when the rail links leave the viewport');
  assert.equal(legal.getAttribute('aria-hidden'), 'true');
  ok('a spoofed post cannot hide the fixed legal footer');
}

{
  const rel = JSON.parse(fs.readFileSync(path.join(root, 'FACTORY_RELEASE.json'), 'utf8'));
  const raw = fs.readFileSync(srcPath);
  const hash = crypto.createHash('sha256').update(raw).digest('hex');
  const entry = rel.optIn && rel.optIn['factory-md.js'];
  assert.ok(entry, 'FACTORY_RELEASE.json lists factory-md.js');
  assert.equal(entry.sha256, hash);
  assert.equal(entry.bytes, raw.length);
  ok('release sha256 matches the file');
}

console.log('\n' + pass + ' passed');
