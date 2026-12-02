// factory-dwell.js behavior in a fake browser (node vm). Run: node test/dwell.test.js
// Proves: off unless site.dwell === true, GPC no-op, volatile memory only (no cookie, storage, UA,
// screen, locale reads), exactly one beacon per page view, coarse buckets, interaction counts, top post.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url));
const SRC = fs.readFileSync(path.join(here, '..', 'factory', 'factory-dwell.js'), 'utf8');

let fails = 0;
function ok(cond, msg) { if (cond) console.log('ok   ' + msg); else { fails++; console.log('FAIL ' + msg); } }
function flush() { return new Promise((r) => setImmediate(r)); }

function makeEnv(opts) {
  const o = Object.assign({ site: { siteId: 'buffet', dwell: true }, gpc: false, visible: true, path: '/', height: 1000, innerHeight: 500, ioMissing: false, fetchOk: true }, opts || {});
  const touched = [];
  const beacons = [];
  const fetched = [];
  let t = 1000000;
  const docL = {}, winL = {};
  const trap = (name) => { touched.push(name); return undefined; };
  const posts = {};
  const feedL = [];
  const feed = {
    querySelectorAll() { return Object.values(posts); },
    getAttribute() { return null; },
  };
  const document = {
    readyState: 'complete', visibilityState: o.visible ? 'visible' : 'hidden',
    documentElement: { get scrollHeight() { return o.height; } },
    addEventListener(n, f) { (docL[n] = docL[n] || []).push(f); },
    querySelector(sel) { return sel === 'script[data-site]' ? { getAttribute: () => 'site.json?v=3' } : null; },
    getElementById(id) { return id === 'thoughts-feed' ? feed : null; },
    get cookie() { return trap('document.cookie'); }, set cookie(v) { trap('document.cookie=');},
  };
  const IOs = [];
  class FakeIO { constructor(cb) { this.cb = cb; this.targets = []; IOs.push(this); } observe(el) { this.targets.push(el); } disconnect() {} }
  const MOs = [];
  class FakeMO { constructor(cb) { this.cb = cb; MOs.push(this); } observe() {} disconnect() {} }
  class FakeDate extends Date { static now() { return t; } }
  const sandbox = {
    document, Date: FakeDate, JSON, Math, Object, Array, Number, String, parseInt, RegExp, Promise, setTimeout: (f) => { f(); return 1; }, clearTimeout() {},
    navigator: {
      get globalPrivacyControl() { return o.gpc ? true : undefined; },
      sendBeacon(url, body) { beacons.push({ url, body }); return true; },
      get userAgent() { return trap('navigator.userAgent'); }, get language() { return trap('navigator.language'); }, get languages() { return trap('navigator.languages'); },
      get platform() { return trap('navigator.platform'); }, get doNotTrack() { return trap('navigator.doNotTrack'); }, get hardwareConcurrency() { return trap('navigator.hardwareConcurrency'); },
    },
    location: { pathname: o.path, get search() { return trap('location.search'); }, get hash() { return trap('location.hash'); }, get href() { return trap('location.href'); } },
    fetch(url, init) { fetched.push({ url, init }); return Promise.resolve({ ok: o.fetchOk, json: () => Promise.resolve(o.site) }); },
    get screen() { return trap('screen'); }, get localStorage() { return trap('localStorage'); }, get sessionStorage() { return trap('sessionStorage'); },
    get indexedDB() { return trap('indexedDB'); }, get Intl() { return trap('Intl'); }, get XMLHttpRequest() { return trap('XMLHttpRequest'); },
    get devicePixelRatio() { return trap('devicePixelRatio'); }, get history() { return trap('history'); },
    get matchMedia() { return trap('matchMedia'); },
    innerHeight: o.innerHeight, pageYOffset: 0,
    addEventListener(n, f) { (winL[n] = winL[n] || []).push(f); },
  };
  if (!o.ioMissing) { sandbox.IntersectionObserver = FakeIO; sandbox.MutationObserver = FakeMO; }
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  const env = {
    o, sandbox, touched, beacons, fetched, IOs, MOs, posts,
    advance(ms) { t += ms; },
    fire(target, name, ev) { (target === 'doc' ? docL : winL)[name] && (target === 'doc' ? docL : winL)[name].slice().forEach((f) => f(ev || {})); },
    listeners() { return { doc: Object.keys(docL), win: Object.keys(winL) }; },
    hide() { document.visibilityState = 'hidden'; env.fire('doc', 'visibilitychange'); },
    show() { document.visibilityState = 'visible'; env.fire('doc', 'visibilitychange'); },
    scrollTo(y) { sandbox.pageYOffset = y; env.fire('win', 'scroll'); },
    click(kind) {
      const rules = { showMore: ['.subx-more-btn'], postOpen: ['a[href]'], railClick: ['.right-panel'], exploreClick: ['#nav-explore'], storiesClick: ['#stories-tray'] }[kind];
      env.fire('doc', 'click', { target: { closest(q) { return rules.some((tok) => q.indexOf(tok) >= 0) ? { getAttribute: () => '/?p=AbCdEf123456' } : null; } } });
    },
    addPost(id) { const el = { _id: id, getAttribute: (k) => (k === 'data-post-id' ? id : null) }; posts[id] = el; return el; },
    load() { vm.runInContext(SRC, sandbox); return flush().then(flush).then(flush); },
  };
  return env;
}

(async () => {
  // 1. default off: dwell missing, false, "true" string, or 1
  for (const [label, site] of [['missing', { siteId: 'buffet' }], ['false', { siteId: 'buffet', dwell: false }], ['the string "true"', { siteId: 'buffet', dwell: 'true' }], ['1', { siteId: 'buffet', dwell: 1 }], ['no siteId', { dwell: true }]]) {
    const e = makeEnv({ site });
    await e.load();
    const l = e.listeners();
    ok(l.doc.length === 0 && l.win.length === 0 && e.IOs.length === 0, 'no-op (no listeners, no observers) when site.dwell is ' + label);
    e.hide(); e.fire('win', 'pagehide');
    ok(e.beacons.length === 0 && e.touched.length === 0, 'no beacon and no browser reads when site.dwell is ' + label);
  }
  { const e = makeEnv({ fetchOk: false }); await e.load(); e.hide(); ok(e.beacons.length === 0, 'no-op when site.json cannot be read'); }

  // 2. GPC: nothing at all, not even the config fetch
  { const e = makeEnv({ gpc: true }); await e.load(); e.hide(); e.fire('win', 'pagehide');
    ok(e.fetched.length === 0 && e.beacons.length === 0 && e.listeners().doc.length === 0 && e.IOs.length === 0, 'Global Privacy Control: no fetch, no listeners, no beacon');
    ok(e.touched.length === 0, 'Global Privacy Control: no other browser reads'); }

  // 3. full page view: buckets, scroll, interactions, top post, exactly one beacon
  {
    const e = makeEnv();
    await e.load();
    ok(e.fetched.length === 1 && e.fetched[0].url === 'site.json?v=3' && e.fetched[0].init.credentials === 'omit', 'config comes from the page\'s own site.json, credentials omitted');
    const io = e.IOs[0];
    const a = e.addPost('AbCdEf123456'), b = e.addPost('ZyXwVu987654'), junk = e.addPost('!!');
    // feed observers see new posts through the MutationObserver in real browsers; here the feed is read at start, so re-run the watcher through the observed list
    ok(io && typeof io.cb === 'function', 'IntersectionObserver is used for post visibility');
    e.MOs[0].cb();
    ok(io.targets.length === 3 && io.targets.indexOf(a) >= 0, 'posts added to the feed later are picked up by the MutationObserver, once each');
    e.MOs[0].cb();
    ok(io.targets.length === 3, 'a post is never observed twice');
    io.cb([{ target: a, isIntersecting: true }, { target: junk, isIntersecting: true }]);
    e.advance(5000);
    io.cb([{ target: a, isIntersecting: false }, { target: b, isIntersecting: true }]);
    e.advance(1500);
    io.cb([{ target: b, isIntersecting: false }]);
    e.advance(38500); // 45s visible total
    e.scrollTo(300); e.advance(1000); e.scrollTo(700);
    e.click('showMore'); e.click('showMore');
    e.click('postOpen'); e.click('railClick'); e.click('exploreClick'); e.click('storiesClick');
    e.advance(1000);
    e.hide();
    ok(e.beacons.length === 1, 'one beacon when the page is hidden');
    const bc = e.beacons[0];
    ok(bc.url === 'https://us-central1-subx-skins.cloudfunctions.net/dwell', 'beacon goes to the first-party dwell endpoint only');
    const body = JSON.parse(bc.body);
    ok(typeof bc.body === 'string' && Object.keys(body).sort().join() === 'dwellBucket,interactions,maxScrollPct,path,siteId,topPostId', 'body has exactly the six agreed keys, sent as a plain string (no preflight)');
    ok(body.siteId === 'buffet' && body.path === '/', 'siteId and bare pathname only');
    ok(body.dwellBucket === '30-120s', 'active time 47s maps to 30-120s (got ' + body.dwellBucket + ')');
    ok(body.maxScrollPct === 100, 'max scroll depth is a coarse bucket (700+500 of 1000 is 100)');
    ok(JSON.stringify(Object.keys(body.interactions)) === JSON.stringify(['showMore', 'postOpen', 'railClick', 'exploreClick', 'storiesClick']), 'all five interaction counters are present');
    ok(body.interactions.showMore === 2 && body.interactions.postOpen === 1 && body.interactions.railClick === 1 && body.interactions.exploreClick === 1 && body.interactions.storiesClick === 1, 'interaction counts match the clicks');
    ok(body.topPostId === 'AbCdEf123456', 'top post is the longest-visible valid post id (junk ids are ignored)');
    e.fire('win', 'pagehide'); e.hide(); e.show(); e.hide(); e.fire('win', 'pagehide');
    ok(e.beacons.length === 1, 'at most one beacon per page view (pagehide and later hides add none)');
    ok(e.touched.length === 0, 'zero reads of cookie, storage, IndexedDB, user agent, screen, Intl, locale, query or hash (' + e.touched.join(',') + ')');
  }

  // 4. pagehide alone sends once; start hidden: only visible time counts
  { const e = makeEnv({ visible: false }); await e.load();
    e.advance(20000); e.show(); e.advance(5000); e.fire('win', 'pagehide');
    ok(e.beacons.length === 1 && JSON.parse(e.beacons[0].body).dwellBucket === '<10s', 'time spent hidden is not counted (20s hidden, 5s visible is <10s)');
    e.hide(); ok(e.beacons.length === 1, 'hide after pagehide sends nothing more'); }

  // 5. buckets and scroll edges
  for (const [ms, want] of [[9000, '<10s'], [10000, '10-30s'], [29000, '10-30s'], [30000, '30-120s'], [119000, '30-120s'], [120000, '120s+'], [900000, '120s+']]) {
    const e = makeEnv(); await e.load(); e.advance(ms); e.hide();
    ok(JSON.parse(e.beacons[0].body).dwellBucket === want, ms / 1000 + 's -> ' + want);
  }
  for (const [y, want] of [[-500, 50], [0, 50]]) { /* innerHeight 500 of 1000 is 50 at rest */
    const e = makeEnv(); await e.load(); e.hide();
    ok(JSON.parse(e.beacons[0].body).maxScrollPct === want, 'at rest 500 of 1000 px is bucket ' + want);
  }
  { const e = makeEnv({ height: 5000 }); await e.load(); e.hide(); ok(JSON.parse(e.beacons[0].body).maxScrollPct === 0, 'top of a tall page is bucket 0'); }
  { const e = makeEnv({ height: 5000 }); await e.load(); e.scrollTo(1300); e.hide(); ok(JSON.parse(e.beacons[0].body).maxScrollPct === 25, 'scroll buckets are 0/25/50/75/100 (1800 of 5000 is 25)'); }
  { const e = makeEnv({ height: 5000 }); await e.load(); e.scrollTo(2600); e.scrollTo(100); e.hide(); ok(JSON.parse(e.beacons[0].body).maxScrollPct === 50, 'max depth is kept when the reader scrolls back up'); }

  // 6. caps, no top post under 2s, no IntersectionObserver
  { const e = makeEnv(); await e.load(); for (let i = 0; i < 80; i++) e.click('showMore'); e.hide(); ok(JSON.parse(e.beacons[0].body).interactions.showMore === 50, 'interaction counts stop at 50'); }
  { const e = makeEnv(); await e.load(); const a = e.addPost('AbCdEf123456'); e.IOs[0].cb([{ target: a, isIntersecting: true }]); e.advance(1500); e.hide(); ok(JSON.parse(e.beacons[0].body).topPostId === null, 'a post seen for under 2s is not reported as top'); }
  { const e = makeEnv({ ioMissing: true }); await e.load(); e.hide(); ok(e.beacons.length === 1 && JSON.parse(e.beacons[0].body).topPostId === null, 'works without IntersectionObserver (no top post)'); }
  { const e = makeEnv(); e.sandbox.navigator.sendBeacon = undefined; await e.load(); let threw = false; try { e.hide(); } catch (x) { threw = true; } ok(!threw, 'missing sendBeacon never throws'); }

  // 7. double load guard
  { const e = makeEnv(); await e.load(); vm.runInContext(SRC, e.sandbox); await flush(); await flush(); e.hide(); ok(e.beacons.length === 1, 'loading the script twice still sends one beacon'); }

  if (fails) { console.log(fails + ' failure(s)'); process.exit(1); }
  console.log('0 failure(s)');
})();
