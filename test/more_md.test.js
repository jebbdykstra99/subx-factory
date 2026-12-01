// node test/more_md.test.js
// Regression: after factory-md.js replaces <p class="post-text"> with
// <div class="post-text" data-md="1">, factory-more.js still finds the lead,
// hides .subx-md-rest and .subx-credit-drawer, renders Show more, and toggles.
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const morePath = path.join(root, 'factory', 'factory-more.js');
const mdPath = path.join(root, 'factory', 'factory-md.js');
const moreSrc = fs.readFileSync(morePath, 'utf8');
const mdSrc = fs.readFileSync(mdPath, 'utf8');
let pass = 0;
function ok(name) { pass += 1; console.log('ok   ' + name); }

const DEFAULT = ".post-body > p.post-text, .post-body > div.post-text";
assert.ok(moreSrc.indexOf("text: attr(script, 'data-text', '" + DEFAULT + "')") !== -1,
  'default cfg.text includes both p.post-text and div.post-text');
assert.ok(fs.readFileSync(path.join(root, 'shell', 'v1.2.12', 'factory-more.js'), 'utf8') === moreSrc,
  'shell/v1.2.12/factory-more.js is byte-identical to factory/factory-more.js');
ok('default selector and shell pin');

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
  function textNode(data) {
    const n = { nodeType: 3, nodeName: '#text', _data: String(data), parentNode: null, childNodes: [], ownerDocument: null };
    Object.defineProperty(n, 'textContent', { get: function () { return n._data; }, set: function (v) { n._data = String(v); } });
    return n;
  }
  function element(tag) {
    const el = {
      nodeType: 1, nodeName: String(tag).toUpperCase(), tagName: String(tag).toUpperCase(),
      childNodes: [], parentNode: null, nextSibling: null, previousSibling: null,
      _attr: {}, _hidden: false, _listeners: {}, scrollHeight: 240, clientHeight: 60,
      ownerDocument: null, style: {}
    };
    el.classList = {
      add: function () { const set = classesOf(el); for (let i = 0; i < arguments.length; i++) set.add(arguments[i]); el._attr.class = Array.from(set).join(' '); },
      remove: function () { const set = classesOf(el); for (let i = 0; i < arguments.length; i++) set.delete(arguments[i]); el._attr.class = Array.from(set).join(' '); },
      contains: function (c) { return classesOf(el).has(c); }
    };
    Object.defineProperty(el, 'className', { get: function () { return el._attr.class || ''; }, set: function (v) { el._attr.class = String(v || ''); } });
    Object.defineProperty(el, 'id', { get: function () { return el._attr.id || ''; }, set: function (v) { el._attr.id = String(v); } });
    Object.defineProperty(el, 'hidden', {
      get: function () { return el._hidden; },
      set: function (v) { el._hidden = !!v; if (el._hidden) el._attr.hidden = ''; else delete el._attr.hidden; }
    });
    Object.defineProperty(el, 'textContent', {
      get: function () { return el.childNodes.map((c) => c.textContent).join(''); },
      set: function (v) { el.childNodes = []; if (v != null && String(v) !== '') el.appendChild(textNode(String(v))); link(el); }
    });
    Object.defineProperty(el, 'firstChild', { get: function () { return el.childNodes[0] || null; } });
    Object.defineProperty(el, 'attributes', {
      get: function () { return Object.keys(el._attr).map((name) => ({ name: name, value: el._attr[name] })); }
    });
    el.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(el._attr, k) ? el._attr[k] : null; };
    el.setAttribute = function (k, v) { el._attr[k] = String(v); };
    el.hasAttribute = function (k) { return Object.prototype.hasOwnProperty.call(el._attr, k); };
    el.appendChild = function (ch) { if (ch.parentNode) ch.parentNode.removeChild(ch); el.childNodes.push(ch); ch.parentNode = el; link(el); return ch; };
    el.removeChild = function (ch) { const i = el.childNodes.indexOf(ch); if (i >= 0) el.childNodes.splice(i, 1); ch.parentNode = null; link(el); return ch; };
    el.insertBefore = function (ch, ref) {
      if (ch.parentNode) ch.parentNode.removeChild(ch);
      const i = el.childNodes.indexOf(ref);
      if (i < 0) return el.appendChild(ch);
      el.childNodes.splice(i, 0, ch); ch.parentNode = el; link(el); return ch;
    };
    el.replaceChild = function (neu, old) {
      if (neu.parentNode) neu.parentNode.removeChild(neu);
      const i = el.childNodes.indexOf(old);
      if (i < 0) throw new Error('replaceChild: old child is not a child');
      el.childNodes[i] = neu; neu.parentNode = el; old.parentNode = null; link(el); return old;
    };
    el.addEventListener = function (type, fn) { (el._listeners[type] = el._listeners[type] || []).push(fn); };
    el.focus = function () { if (el.ownerDocument) el.ownerDocument.activeElement = el; };
    el.getBoundingClientRect = function () { return { top: 0, left: 0, width: 44, height: 44 }; };
    el.querySelector = function (s) { return queryAll(el, s)[0] || null; };
    el.querySelectorAll = function (s) { return queryAll(el, s); };
    el.click = function () { (el._listeners.click || []).forEach((fn) => fn({ target: el, preventDefault: function () {} })); };
    return el;
  }

  const document = {
    nodeType: 9, nodeName: '#document', childNodes: [], readyState: 'loading',
    currentScript: null, activeElement: null, defaultView: null, adoptedStyleSheets: undefined
  };
  document.createElement = function (tag) { const el = element(tag); el.ownerDocument = document; return el; };
  document.createTextNode = function (data) { const n = textNode(data); n.ownerDocument = document; return n; };
  document.querySelector = function (s) { return queryAll(document, s)[0] || null; };
  document.querySelectorAll = function (s) { return queryAll(document, s); };
  document.getElementById = function (id) { return queryAll(document, '#' + id)[0] || null; };
  document.addEventListener = function () {};
  const html = document.createElement('html');
  const head = document.createElement('head');
  const body = document.createElement('body');
  document.appendChild = function (ch) { document.childNodes.push(ch); ch.parentNode = document; return ch; };
  document.appendChild(html); html.appendChild(head); html.appendChild(body);
  document.documentElement = html; document.head = head; document.body = body;

  function MutationObserver(cb) { this.cb = cb; this.connected = false; this.target = null; }
  MutationObserver.prototype.observe = function (t) { this.target = t; this.connected = true; t._mo = this; };
  MutationObserver.prototype.disconnect = function () { this.connected = false; if (this.target) this.target._mo = null; };
  MutationObserver.prototype.takeRecords = function () { return []; };
  function CSSStyleSheet() { this.css = ''; }
  CSSStyleSheet.prototype.replaceSync = function (css) { this.css = css; };

  const store = {};
  const sandbox = {
    console: console, URL: URL, document: document, MutationObserver: MutationObserver,
    CSSStyleSheet: CSSStyleSheet,
    location: { search: '', pathname: '/', href: 'https://boozechat.test/' },
    scrollX: 0, scrollY: 0, pageXOffset: 0, pageYOffset: 0, _scrolled: [], fetches: 0,
    localStorage: { getItem: function (k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; }, setItem: function (k, v) { store[k] = String(v); } },
    matchMedia: function () { return { matches: false, addEventListener: function () {}, removeEventListener: function () {}, addListener: function () {} }; },
    scrollTo: function (x, y) { sandbox._scrolled.push([x, y]); sandbox.scrollX = x; sandbox.scrollY = y; },
    fetch: function () { sandbox.fetches += 1; return Promise.resolve({ ok: true }); }
  };
  sandbox.window = sandbox; sandbox.globalThis = sandbox;
  document.defaultView = sandbox;
  document.currentScript = document.createElement('script');
  return { sandbox: sandbox, document: document, body: body };
}

function h(doc, tag, attrs, text) {
  const el = doc.createElement(tag);
  Object.keys(attrs || {}).forEach((k) => { if (k === 'class') el.className = attrs[k]; else el.setAttribute(k, attrs[k]); });
  if (text != null) el.appendChild(doc.createTextNode(text));
  return el;
}

const LONG_MD = [
  '# What is the difference between tequila and mezcal?',
  '',
  'Tequila is a type of mezcal, but not every mezcal is tequila. The short version is place, plant, and process.',
  '',
  '**Place and plant**',
  '',
  'Tequila comes from a defined region in Mexico and must be made from blue Weber agave. Mezcal can come from a wider map and from many agave species.',
  '',
  '**What to taste for**',
  '',
  '- Tequila often leans citrus, pepper, and cooked agave.',
  '- Mezcal often carries smoke from roasting the hearts in earth ovens.',
  '- Both can be blanco, reposado, or anejo; the barrel is not the whole story.',
  '',
  'If a label uses the word tequila, look for the denomination and the agave. If it says mezcal, ask which species and how the hearts were cooked, then pour a smaller first glass.',
  '',
  'Image: sample tasting flight. Photo used under a public-domain release.',
  '',
  'Sources',
  'CRT and CRM public pages on denominations of origin.',
  'Operator: SubX, LLC. This room is not a substitute for official guidance.'
].join('\n');

function article(doc, text) {
  const post = h(doc, 'article', { class: 'post', 'data-post-id': 'tequila-1' });
  const body = h(doc, 'div', { class: 'post-body' });
  body.appendChild(h(doc, 'div', { class: 'post-meta' }, 'AI steward'));
  body.appendChild(h(doc, 'p', { class: 'post-text' }, text));
  const imgWrap = h(doc, 'div', { class: 'post-image' });
  imgWrap.appendChild(h(doc, 'img', { src: '/tasting.jpg', alt: 'A tasting flight' }));
  body.appendChild(imgWrap);
  const actions = h(doc, 'div', { class: 'post-actions' });
  actions.appendChild(h(doc, 'button', { type: 'button' }, 'Report'));
  body.appendChild(actions);
  post.appendChild(body);
  return post;
}

function start() {
  const r = makeDoc();
  const post = article(r.document, LONG_MD);
  const feed = h(r.document, 'div', { id: 'thoughts-feed' });
  feed.appendChild(post);
  r.body.appendChild(feed);
  vm.createContext(r.sandbox);
  vm.runInContext(mdSrc, r.sandbox, { filename: 'factory-md.js' });
  r.sandbox.SubxMd.boot();
  vm.runInContext(moreSrc, r.sandbox, { filename: 'factory-more.js' });
  return { r: r, post: post, doc: r.document };
}

{
  const { post } = start();
  assert.equal(post.querySelector('p.post-text'), null, 'the original p.post-text is gone');
  const host = post.querySelector('.post-body > div.post-text');
  assert.ok(host, 'factory-md.js left a div.post-text');
  assert.equal(host.getAttribute('data-md'), '1');
  assert.ok(post.querySelector('.subx-md-title'), 'title rendered');
  assert.ok(post.querySelector('.subx-md-lead'), 'lead paragraph rendered');
  assert.ok(post.querySelector('.subx-md-sub'), 'bold subheading rendered');
  assert.ok(post.querySelector('.subx-md-ul'), 'bullet list rendered');
  const rest = post.querySelector('.subx-md-rest');
  const credit = post.querySelector('.subx-credit-drawer');
  assert.ok(rest, '.subx-md-rest exists');
  assert.ok(credit, '.subx-credit-drawer exists');
  const lead = post.querySelector('.subx-md-lead');
  assert.ok(lead, 'decorate found the Markdown lead');
  assert.ok(rest.hidden, '.subx-md-rest is hidden by default');
  assert.ok(credit.hidden, '.subx-credit-drawer is hidden by default');
  const btn = post.querySelector('.subx-more-btn');
  assert.ok(btn, 'Show more button is rendered');
  assert.equal(btn.textContent, 'Show more');
  assert.equal(btn.getAttribute('aria-expanded'), 'false');
  assert.ok(post.classList.contains('subx-more-collapsed'), 'post starts collapsed');
  assert.ok(post.getAttribute('data-subx-more') === '1', 'decorate marked the post');
  ok('decorate finds the Markdown host and collapses rest + credit');

  btn.click();
  assert.equal(btn.textContent, 'Show less');
  assert.equal(btn.getAttribute('aria-expanded'), 'true');
  assert.equal(rest.hidden, false, 'Show more reveals .subx-md-rest');
  assert.equal(credit.hidden, false, 'Show more reveals Sources & credit');
  assert.ok(!post.classList.contains('subx-more-collapsed'), 'collapsed class lifts');
  ok('Show more expands the rest');

  btn.click();
  assert.equal(btn.textContent, 'Show more');
  assert.equal(btn.getAttribute('aria-expanded'), 'false');
  assert.equal(rest.hidden, true, 'Show less hides .subx-md-rest again');
  assert.equal(credit.hidden, true, 'Show less hides Sources & credit again');
  assert.ok(post.classList.contains('subx-more-collapsed'), 'collapsed class returns');
  ok('Show less collapses the rest');
}

const rel = JSON.parse(fs.readFileSync(path.join(root, 'FACTORY_RELEASE.json'), 'utf8'));
const raw = fs.readFileSync(morePath);
const hash = crypto.createHash('sha256').update(raw).digest('hex');
const entry = rel.optIn && rel.optIn['factory-more.js'];
assert.ok(entry, 'FACTORY_RELEASE.json lists factory-more.js');
assert.equal(entry.sha256, hash);
assert.equal(entry.bytes, raw.length);
ok('release sha256 matches the file');

console.log('\n' + pass + ' passed');
