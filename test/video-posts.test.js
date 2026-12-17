// node test/video-posts.test.js
// Short-form video in regular posts (Jebb t4860u, 2026-12-17): factory-video.js validation, poster sizing,
// 5/day slot math, safe playback URLs, tap-to-play markup, the lazy-load hook in factory.js, the 255000 B core
// budget, default-off room flags, stamp.py lazy wiring, and the proposed Storage/Firestore rule text.
// The emulator suites (rules/tests/video.test.mjs) prove the same rules against real rule evaluation.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const rd = (...p) => fs.readFileSync(path.join(root, ...p), 'utf8');
let pass = 0;
function ok(name, fn) { fn(); pass += 1; console.log('ok   ' + name); }

// ---- tiny DOM for the module ----
function el(tag) {
  return {
    tagName: tag.toUpperCase(), _attr: {}, childNodes: [], style: {}, parentNode: null,
    setAttribute(k, v) { this._attr[k] = String(v); }, getAttribute(k) { return k in this._attr ? this._attr[k] : null; },
    appendChild(c) { this.childNodes.push(c); c.parentNode = this; return c; },
    removeChild(c) { this.childNodes = this.childNodes.filter((x) => x !== c); c.parentNode = null; return c; },
    get firstChild() { return this.childNodes[0] || null; },
    querySelector(sel) { const tag = sel.toUpperCase(); return this.childNodes.find((c) => c.tagName === tag) || null; },
    play() { this._played = true; return Promise.resolve(); }, focus() {}
  };
}
function loadModule() {
  const head = el('head'); const body = el('body');
  let installed = null;
  const listeners = {};
  const document = {
    readyState: 'complete', head, body,
    createElement: el, getElementById: () => null, querySelectorAll: () => [],
    addEventListener(type, fn, cap) { (listeners[type] = listeners[type] || []).push({ fn, cap }); }
  };
  const window = { __subxVideoHost: { install(a) { installed = a; }, err() {}, attach() {} } };
  const ctx = { window, document, console, setTimeout, clearTimeout, URL, Promise, Math, Number, String, Date, Object, WeakMap, isFinite, requestAnimationFrame: (f) => f() };
  vm.createContext(ctx);
  vm.runInContext(rd('factory', 'factory-video.js'), ctx, { filename: 'factory-video.js' });
  return { api: installed, listeners, window };
}
const M = loadModule();
const T = M.api._t;
const MB = 1024 * 1024;

ok('module installs on the host with pick/upload and a test surface', () => {
  assert.equal(typeof M.api.pick, 'function');
  assert.equal(typeof M.api.upload, 'function');
  assert.equal(M.window.__subxVideoHost._installed, true);
});
ok('limits are 15 s, 8 MB, 1280x720, 5 per day', () => {
  assert.equal(T.LIMITS.maxSeconds, 15);
  assert.equal(T.LIMITS.maxBytes, 8 * MB);
  assert.equal(T.LIMITS.maxLong, 1280);
  assert.equal(T.LIMITS.maxShort, 720);
  assert.equal(T.LIMITS.perDay, 5);
});
ok('MIME: only video/mp4 and video/webm (extension only when the browser gives no type)', () => {
  assert.equal(T.videoType({ type: 'video/mp4' }), 'video/mp4');
  assert.equal(T.videoType({ type: 'VIDEO/WEBM' }), 'video/webm');
  assert.equal(T.videoType({ type: '', name: 'clip.MP4' }), 'video/mp4');
  assert.equal(T.videoType({ type: 'video/quicktime', name: 'clip.mp4' }), '');
  assert.equal(T.videoType({ type: '', name: 'clip.mov' }), '');
  assert.equal(T.videoType({ type: 'image/gif' }), '');
});
ok('size: 8 MB passes, 8 MB + 1 byte and empty files fail', () => {
  assert.equal(T.checkFile({ type: 'video/mp4', size: 8 * MB }), '');
  assert.match(T.checkFile({ type: 'video/mp4', size: 8 * MB + 1 }), /8 MB/);
  assert.match(T.checkFile({ type: 'video/mp4', size: 0 }), /empty/);
  assert.match(T.checkFile({ type: 'video/x-matroska', size: 10 }), /MP4 or WebM/);
});
ok('duration: <= 15 s passes (0.05 s container rounding), longer or unreadable fails', () => {
  assert.equal(T.checkMeta({ duration: 15, width: 1280, height: 720 }), '');
  assert.equal(T.checkMeta({ duration: 15.04, width: 1280, height: 720 }), '');
  assert.match(T.checkMeta({ duration: 15.2, width: 1280, height: 720 }), /15 seconds/);
  assert.match(T.checkMeta({ duration: 60, width: 640, height: 360 }), /15 seconds/);
  assert.match(T.checkMeta({ duration: Infinity, width: 640, height: 360 }), /how long/);
  assert.match(T.checkMeta({ duration: NaN, width: 640, height: 360 }), /how long/);
});
ok('resolution: 1280x720 and 720x1280 pass; 1920x1080, 1281x720, 1280x721 fail', () => {
  assert.equal(T.checkMeta({ duration: 5, width: 1280, height: 720 }), '');
  assert.equal(T.checkMeta({ duration: 5, width: 720, height: 1280 }), '');
  assert.equal(T.checkMeta({ duration: 5, width: 720, height: 720 }), '');
  for (const [w, h] of [[1920, 1080], [1281, 720], [1280, 721], [1080, 1920], [0, 0]]) assert.notEqual(T.checkMeta({ duration: 5, width: w, height: h }), '');
});
ok('poster frame is capped at 640 px on the long edge, never upscaled', () => {
  assert.deepEqual({ ...T.posterSize(1280, 720) }, { w: 640, h: 360 });
  assert.deepEqual({ ...T.posterSize(720, 1280) }, { w: 360, h: 640 });
  assert.deepEqual({ ...T.posterSize(320, 240) }, { w: 320, h: 240 });
});
ok('daily slot math: 1..5 then refuse; a new UTC day starts at 1', () => {
  const now = Date.UTC(2026, 11, 17, 18, 0, 0);
  const day = T.utcDay(now);
  assert.equal(day, Date.UTC(2026, 11, 17));
  assert.equal(T.nextCount(null, now), 1);
  assert.equal(T.nextCount({ videoDay: day, videoDayCount: 4 }, now), 5);
  assert.equal(T.nextCount({ videoDay: day, videoDayCount: 5 }, now), -1);
  assert.equal(T.nextCount({ videoDay: day - 86400000, videoDayCount: 5 }, now), 1);
});
ok('playback URLs: only this bucket, posts/, v<13 digits>.mp4|webm with a token', () => {
  const good = 'https://firebasestorage.googleapis.com/v0/b/subx-skins.firebasestorage.app/o/posts%2F27chat%2FAbC123%2Fv1765990000000.mp4?alt=media&token=0a1b-2c3d';
  assert.ok(T.safeVideoUrl(good));
  assert.ok(T.safeVideoUrl(good.replace('.mp4', '.webm')));
  assert.ok(!T.safeVideoUrl(good.replace('.mp4', '.mov')));
  assert.ok(!T.safeVideoUrl(good.replace('firebasestorage.googleapis.com', 'evil.example')));
  assert.ok(!T.safeVideoUrl(good.replace('posts%2F', 'stories%2F')));
  assert.ok(!T.safeVideoUrl('javascript:alert(1)'));
  assert.ok(!T.safeVideoUrl(good + '"><img src=x onerror=alert(1)>'));
});
ok('tap-to-play builds <video preload=metadata playsinline controls> with the poster and never autoplay', () => {
  const box = el('div');
  box.setAttribute('data-v', 'https://firebasestorage.googleapis.com/v0/b/subx-skins.firebasestorage.app/o/posts%2F27chat%2FAbC123%2Fv1765990000000.mp4?alt=media&token=abc');
  const img = el('img'); img.src = 'https://poster.example/p.jpg'; box.appendChild(img);
  T.play(box);
  const v = box.querySelector('video');
  assert.ok(v, 'video element created on tap');
  assert.equal(v.preload, 'metadata');
  assert.equal(v.controls, true);
  assert.equal(v.getAttribute('playsinline'), '');
  assert.equal(v.poster, 'https://poster.example/p.jpg');
  assert.ok(!('autoplay' in v._attr) && v.autoplay !== true);
  assert.equal(v._played, true, 'play() runs only inside the tap');
  const bad = el('div'); bad.setAttribute('data-v', 'https://evil.example/x.mp4'); bad.appendChild(el('img'));
  T.play(bad);
  assert.equal(bad.querySelector('video'), null, 'unsafe URL never becomes a <video src>');
});
ok('module source: no autoplay attribute, no preload=auto, click handler is capture-phase', () => {
  const src = rd('factory', 'factory-video.js');
  assert.ok(!/autoplay/i.test(src.replace(/NO autoplay|never autoplayed|never autoplay/gi, '')), 'no autoplay anywhere');
  assert.ok(!/preload\s*=\s*'auto'/.test(src));
  assert.ok(M.listeners.click && M.listeners.click.some((l) => l.cap === true));
  assert.match(src, /aria-label', 'Play video'/);
  assert.match(src, /focus-visible/);
  assert.match(src, /min-width:44px;min-height:44px/);
});

// ---- core hook and budget ----
const core = rd('factory', 'factory.js');
ok('factory.js stays under 255000 B and is byte-identical to shell/v1.2.12', () => {
  assert.ok(Buffer.byteLength(core) < 255000, 'factory.js is ' + Buffer.byteLength(core) + ' B');
  assert.equal(core, rd('shell', 'v1.2.12', 'factory.js'));
  assert.equal(rd('factory', 'factory-video.js'), rd('shell', 'v1.2.12', 'factory-video.js'));
  execFileSync(path.join(root, 'tools', 'check_budget.sh'), { stdio: 'pipe' });
});
ok('core hook: loads factory-video.js only for features.videoPosts === true with uploads on', () => {
  const m = /function loadVideo\(\)\{([^\n]*)\}\n/.exec(core);
  assert.ok(m, 'loadVideo() present');
  assert.match(m[1], /f\.videoPosts!==true\|\|site\.imageUploads===false\)return/);
  assert.match(m[1], /'factory-video\.js\$1\$2'/);
  assert.match(core, /applyAccountsGate\(\);loadVideo\(\);/);
  assert.match(core, /if\(videoApi\)return videoApi\.pick\(file\);composeErr\('Images only\. No video yet\.'\)/);
  assert.match(core, /videoApi&&isVideoFile\(attachedFile\)\?videoApi\.upload\(attachedFile,live\.uid\)/);
  assert.match(core, /' data-v="'\+escapeHtml\(post\.videoUrl\)\+'"'/);
  assert.match(core, /videoUrl:d\.videoUrl\|\|null/);
  assert.match(core, /fbStorage\.refFromURL\(post\.videoUrl\)\.delete\(\)/);
  assert.match(rd('build', 'rebuild.sh'), /PATCH_VIDEO_HOOK/);
});
ok('core hook runs: flag off = no script, flag on = one script, uploads off = no script', () => {
  const m = /  var videoApi=null;function loadVideo\(\)\{[^\n]*\}\n/.exec(core)[0];
  function run(site) {
    const scripts = [];
    const ctx = { site, window: {}, FACTORY_SRC: 'https://room.example/factory.js?v=9', fbDb: {}, fbStorage: {}, SITE_ID: 'x', composeErr() {}, showAttachedImage() {},
      document: { createElement: () => ({}), head: { appendChild: (s) => scripts.push(s) } } };
    vm.createContext(ctx);
    vm.runInContext(m + 'loadVideo();loadVideo();', ctx);
    return scripts;
  }
  assert.equal(run({}).length, 0);
  assert.equal(run({ features: { videoPosts: false } }).length, 0);
  assert.equal(run({ features: { videoPosts: 'true' } }).length, 0);
  assert.equal(run({ features: { videoPosts: true }, imageUploads: false }).length, 0);
  const on = run({ features: { videoPosts: true } });
  assert.equal(on.length, 1, 'loaded once');
  assert.equal(on[0].src, 'https://room.example/factory-video.js?v=9');
});
ok('default off: no room, staged room, or the subx.it hub turns videoPosts on; hub stays read-only', () => {
  const hits = [];
  const walk = (o, where) => { if (o && typeof o === 'object') for (const k of Object.keys(o)) { if (k === 'videoPosts' && o[k] !== false) hits.push(where); walk(o[k], where); } };
  walk(JSON.parse(rd('rooms.json')), 'rooms.json');
  for (const f of ['hub/site/site.json', 'hub/src/config.json']) if (fs.existsSync(path.join(root, f))) walk(JSON.parse(rd(f)), f);
  assert.deepEqual(hits, []);
  assert.equal(JSON.parse(rd('hub', 'site', 'site.json')).imageUploads, false);
});
ok('stamp.py: factory-video.js is a lazy file (copied only when videoPosts is true, no script tag)', () => {
  const out = execFileSync('python3', ['-c', [
    'import sys; sys.path.insert(0, "tools"); import stamp as S, json',
    'print(json.dumps([S.needed_lazy({}), S.needed_lazy({"features": {"videoPosts": True}}), S.needed_lazy({"features": {"videoPosts": True}, "imageUploads": False}), S.needed_lazy({"features": {"videoPosts": "yes"}}), "factory-video.js" in S.KNOWN_JS, "factory-video.js" in S.OPTIN, S.needed_optins({"features": {"videoPosts": True}})]))'
  ].join('\n')], { cwd: root, encoding: 'utf8' });
  assert.deepEqual(JSON.parse(out), [[], ['factory-video.js'], [], [], true, false, []]);
});

// ---- proposed rules text (emulator suites run the real checks) ----
const st = rd('rules', 'storage.rules.proposed');
ok('storage rules: post video is MP4/WebM, <= 8 MB, create only, verified, uploads-on, slot-named; switch ships empty', () => {
  const m = /match \/posts\/\{siteId\}\/\{uid\}\/\{fileName\} \{([\s\S]*?)\n    \}/.exec(st);
  assert.ok(m);
  for (const s of ['resource == null', 'email_verified == true', 'request.auth.uid == uid', 'uploadSiteId(siteId)', 'videoRoom(siteId)', "fileName.matches('v[0-9]{13}[.](mp4|webm)')", 'videoTypeOk(fileName)', 'request.resource.size <= 8 * 1024 * 1024', 'videoSlotOk(uid, fileName)']) assert.ok(m[1].includes(s), s);
  assert.ok(!/allow (update|delete|write)/.test(m[1]), 'video match grants create only');
  assert.match(st, /function videoRoom\(siteId\) \{\n      return siteId in \[\];/);
  assert.match(st, /request\.resource\.contentType == 'video\/mp4'/);
  assert.match(st, /request\.resource\.contentType == 'video\/webm'/);
});
ok('firestore rules (proposed + hub sign-in pair): video slot <= 5/day, 20 s gap, videoUrl guard; switch ships empty', () => {
  for (const f of ['firestore.rules.proposed', 'firestore.rules.hub-signin.proposed', 'firestore.rules.hub-signin.proposed.dm-on']) {
    const r = rd('rules', f);
    assert.match(r, /function videoRoom\(sid\) \{\n      return sid in \[\];/, f);
    assert.match(r, /after\.videoDayCount == before\.videoDayCount \+ 1 && after\.videoDayCount >= 1 && after\.videoDayCount <= 5/, f);
    assert.match(r, /!request\.resource\.data\.keys\(\)\.hasAny\(\['lastVideoAt', 'videoDay', 'videoDayCount', 'videoType'\]\) \|\| videoBump\(\{\}, request\.resource\.data\)/, f);
    assert.match(r, /before\.lastVideoAt \+ duration\.value\(20, 's'\)/, f);
    assert.match(r, /&& videoOk\(d\)/, f);
    assert.match(r, /'createdAt', 'imageUrl', 'videoUrl', 'poll'/, f);
    assert.match(r, /hasAny\(\['imageUrl', 'videoUrl', 'images', 'storyUrl'\]\)/, f);
  }
});
ok('report reasons are reused unchanged (NCII, copyright, violent, hate, impersonation, CSAM auto-hide)', () => {
  const r = rd('rules', 'firestore.rules.proposed');
  for (const reason of ['ncii', 'copyright', 'violent_offensive', 'hate', 'impersonation', 'csam']) assert.ok(r.includes("'" + reason + "'"), reason);
});
console.log('video-posts: ' + pass + ' passed');
