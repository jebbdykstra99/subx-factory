/* SubX factory-video.js (subx-factory master). DO NOT EDIT IN A ROOM REPO.
 * Source: github.com/jebbdykstra99/subx-factory  (version + sha256 in the room's FACTORY.lock)
 * Short-form video in regular posts (Jebb, 2026-12-17). Lazy-loaded by factory.js loadVideo() only when
 * site.json features.videoPosts is true and imageUploads is not false. Default OFF in every room.
 * Limits: 15 s, 8 MB, <= 1280x720 (either orientation), video/mp4 or video/webm. No server transcoding:
 * the browser checks the file, grabs a small JPEG poster frame, and uploads both. The post stores the poster
 * as imageUrl (so every older renderer shows a still) and the clip as videoUrl.
 * Feeds render only the poster image. A <video preload="metadata" playsinline controls> is created on tap,
 * never autoplayed, so scrolling a feed downloads zero video bytes.
 * Daily cap: 5 videos per account per UTC day, claimed on rateLimits/{uid} (lastVideoAt, videoDay,
 * videoDayCount) before upload; the proposed Storage rules only accept posts/<siteId>/<uid>/v<lastVideoAt ms>.<ext>. */
(function () {
  'use strict';
  var host = window.__subxVideoHost;
  if (!host || typeof host.install !== 'function' || host._installed) return;
  host._installed = true;

  var LIMITS = Object.freeze({ maxSeconds: 15, maxBytes: 8 * 1024 * 1024, maxLong: 1280, maxShort: 720, perDay: 5, posterEdge: 640, posterQuality: 0.72 });
  var TYPES = { 'video/mp4': 'mp4', 'video/webm': 'webm' };
  var URL_RE = /^https:\/\/firebasestorage\.googleapis\.com\/v0\/b\/subx-skins\.firebasestorage\.app\/o\/posts%2F[A-Za-z0-9_-]{1,64}%2F[A-Za-z0-9]{1,128}%2Fv[0-9]{13}\.(mp4|webm)\?alt=media&token=[A-Za-z0-9-]+$/;
  var posters = new WeakMap();

  function videoType(file) {
    var t = String((file && file.type) || '').toLowerCase();
    if (TYPES[t]) return t;
    if (!t) {
      var m = /\.(mp4|webm)$/i.exec((file && file.name) || '');
      if (m) return 'video/' + m[1].toLowerCase();
    }
    return '';
  }
  // Pure checks (unit-tested in test/video-posts.test.js). Returns an error message or ''.
  function checkFile(file) {
    if (!videoType(file)) return 'Use an MP4 or WebM clip.';
    if (!(file.size > 0)) return 'That clip is empty.';
    if (file.size > LIMITS.maxBytes) return 'Keep clips under 8 MB.';
    return '';
  }
  function checkMeta(m) {
    var d = Number(m && m.duration), w = Number(m && m.width), h = Number(m && m.height);
    if (!isFinite(d) || d <= 0) return 'Could not read how long that clip is.';
    if (d > LIMITS.maxSeconds + 0.05) return 'Keep clips to 15 seconds or less.';
    if (!(w > 0 && h > 0)) return 'Could not read that clip.';
    if (Math.max(w, h) > LIMITS.maxLong || Math.min(w, h) > LIMITS.maxShort) return 'Keep clips at 720p (1280x720) or smaller.';
    return '';
  }
  function posterSize(w, h) {
    var s = Math.min(1, LIMITS.posterEdge / Math.max(w, h));
    return { w: Math.max(1, Math.round(w * s)), h: Math.max(1, Math.round(h * s)) };
  }
  function utcDay(ms) {
    var d = new Date(ms);
    return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate());
  }
  // rateLimits/{uid} video slot: next count, or -1 when the 5/day cap is used up.
  function nextCount(rl, nowMs) {
    var day = utcDay(nowMs);
    var same = rl && rl.videoDay != null && Number(rl.videoDay) === day;
    var n = same ? (Number(rl.videoDayCount) || 0) : 0;
    return n >= LIMITS.perDay ? -1 : n + 1;
  }
  function safeVideoUrl(u) { return typeof u === 'string' && u.length <= 600 && URL_RE.test(u); }

  function probe(file) {
    return new Promise(function (resolve, reject) {
      var url = URL.createObjectURL(file);
      var v = document.createElement('video');
      var done = false;
      function fail(msg) { if (done) return; done = true; URL.revokeObjectURL(url); reject(new Error(msg)); }
      var timer = setTimeout(function () { fail('Could not read that clip.'); }, 15000);
      v.preload = 'metadata';
      v.muted = true;
      v.playsInline = true;
      v.onerror = function () { clearTimeout(timer); fail('Could not read that clip. Use MP4 (H.264/AAC) or WebM.'); };
      v.onloadedmetadata = function () {
        var err = checkMeta({ duration: v.duration, width: v.videoWidth, height: v.videoHeight });
        if (err) { clearTimeout(timer); fail(err); return; }
        v.onseeked = function () {
          clearTimeout(timer);
          if (done) return;
          var sz = posterSize(v.videoWidth, v.videoHeight);
          var c = document.createElement('canvas');
          c.width = sz.w; c.height = sz.h;
          var ctx = c.getContext('2d');
          ctx.fillStyle = '#000'; ctx.fillRect(0, 0, sz.w, sz.h);
          ctx.drawImage(v, 0, 0, sz.w, sz.h);
          c.toBlob(function (b) {
            if (done) return;
            done = true;
            URL.revokeObjectURL(url);
            if (!b) { reject(new Error('Could not make a preview frame.')); return; }
            resolve(b);
          }, 'image/jpeg', LIMITS.posterQuality);
        };
        try { v.currentTime = Math.min(1, v.duration / 2); } catch (e) { clearTimeout(timer); fail('Could not read that clip.'); }
      };
      v.src = url;
    });
  }

  function pick(file) {
    var err = checkFile(file);
    if (err) { host.err(err); return; }
    host.err('Checking clip…');
    probe(file).then(function (poster) {
      posters.set(file, poster);
      host.err('');
      host.attach(file);
      var img = document.getElementById('compose-preview-img');
      if (img) {
        try { if (img.src && img.src.indexOf('blob:') === 0) URL.revokeObjectURL(img.src); } catch (e) {}
        img.src = URL.createObjectURL(poster);
        img.alt = 'Video preview (first frame)';
      }
    }).catch(function (e) { host.err((e && e.message) || 'Could not use that clip.'); });
  }

  function claimSlot(uid, type) {
    var db = host.fbDb;
    var ref = db.collection('rateLimits').doc(uid);
    return db.runTransaction(function (tx) {
      return tx.get(ref).then(function (snap) {
        var d = snap.exists ? snap.data() : {};
        var rl = { videoDay: d.videoDay && d.videoDay.toMillis ? d.videoDay.toMillis() : null, videoDayCount: d.videoDayCount };
        var n = nextCount(rl, Date.now());
        if (n < 0) throw new Error('You can post up to 5 videos a day. Try again tomorrow.');
        tx.set(ref, {
          lastVideoAt: firebase.firestore.FieldValue.serverTimestamp(),
          videoDay: firebase.firestore.Timestamp.fromMillis(utcDay(Date.now())),
          videoDayCount: n,
          videoType: TYPES[type]
        }, { merge: true });
      });
    }).then(function () { return ref.get({ source: 'server' }); }).then(function (snap) {
      var at = snap.exists && snap.data().lastVideoAt;
      if (!at || !at.toMillis) throw new Error('Could not reserve a video slot.');
      return at.toMillis();
    });
  }
  function put(ref, blob, type, onPct) {
    return new Promise(function (resolve, reject) {
      var task = ref.put(blob, { contentType: type });
      task.on('state_changed', function (s) { if (onPct) onPct(s.bytesTransferred / s.totalBytes); }, reject,
        function () { task.snapshot.ref.getDownloadURL().then(resolve, reject); });
    });
  }
  // Called by factory.js maybePost(); resolves { imageUrl: poster, videoUrl } for the post doc.
  function upload(file, uid) {
    var st = host.fbStorage;
    var type = videoType(file);
    var poster = posters.get(file);
    if (!st || !host.fbDb || !type || !poster || checkFile(file)) return Promise.reject(new Error('Attach the clip again.'));
    var bar = document.getElementById('compose-upload-bar');
    var fill = document.getElementById('compose-upload-fill');
    function pct(p) { if (fill) fill.style.width = Math.round(p * 100) + '%'; }
    return claimSlot(uid, type).then(function (ms) {
      var base = 'posts/' + host.siteId + '/' + uid + '/v' + ms;
      if (bar) bar.hidden = false;
      pct(0);
      return put(st.ref(base + '.' + TYPES[type]), file, type, function (p) { pct(p * 0.95); }).then(function (videoUrl) {
        return put(st.ref(base + '.jpg'), poster, 'image/jpeg').then(function (imageUrl) {
          if (bar) bar.hidden = true;
          return { imageUrl: imageUrl, videoUrl: videoUrl };
        });
      });
    }).catch(function (e) { if (bar) bar.hidden = true; throw e; });
  }

  // Feed: poster only; tap (or Enter/Space on the play button) swaps in the player.
  function play(box) {
    var u = box.getAttribute('data-v');
    if (!safeVideoUrl(u) || box.querySelector('video')) return;
    var img = box.querySelector('img');
    var v = document.createElement('video');
    v.preload = 'metadata';
    v.controls = true;
    v.playsInline = true;
    v.setAttribute('playsinline', '');
    v.setAttribute('aria-label', 'Video');
    if (img && img.src) v.poster = img.src;
    v.src = u;
    while (box.firstChild) box.removeChild(box.firstChild);
    box.appendChild(v);
    var p = v.play();
    if (p && p.catch) p.catch(function () {});
    try { v.focus(); } catch (e) {}
  }
  function enhance() {
    var list = document.querySelectorAll('.post-image[data-v]:not([data-vp])');
    for (var i = 0; i < list.length; i++) {
      var box = list[i];
      box.setAttribute('data-vp', '1');
      if (!safeVideoUrl(box.getAttribute('data-v'))) continue;
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'subx-vplay';
      b.setAttribute('aria-label', 'Play video');
      b.innerHTML = '<svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" focusable="false"><path d="M8 5v14l11-7z" fill="currentColor"/></svg>';
      box.appendChild(b);
    }
  }
  function wire() {
    if (!document.getElementById('subx-video-css')) {
      var s = document.createElement('style');
      s.id = 'subx-video-css';
      s.textContent = '.post-image[data-v]{position:relative;cursor:pointer}.post-image[data-v] video{display:block;width:100%;max-height:510px;border-radius:16px;background:#000}' +
        '.subx-vplay{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:56px;height:56px;min-width:44px;min-height:44px;border-radius:50%;border:2px solid #fff;background:rgba(15,20,25,.75);color:#fff;display:flex;align-items:center;justify-content:center;cursor:pointer}' +
        '.subx-vplay:hover{background:rgba(15,20,25,.9)}.subx-vplay:focus-visible{outline:3px solid var(--focus-ring,#1d9bf0);outline-offset:3px}';
      document.head.appendChild(s);
    }
    var inp = document.getElementById('compose-image-input');
    if (inp && !/video\/mp4/.test(inp.getAttribute('accept') || '')) inp.setAttribute('accept', (inp.getAttribute('accept') || 'image/*') + ',video/mp4,video/webm,.mp4,.webm');
    document.addEventListener('click', function (e) {
      var box = e.target && e.target.closest && e.target.closest('.post-image[data-v]');
      if (!box || box.querySelector('video')) return;
      e.preventDefault();
      e.stopPropagation();
      play(box);
    }, true);
    enhance();
    if (window.MutationObserver) {
      var queued = false;
      new MutationObserver(function () {
        if (queued) return;
        queued = true;
        requestAnimationFrame(function () { queued = false; enhance(); });
      }).observe(document.body, { childList: true, subtree: true });
    }
  }

  var api = {
    pick: pick,
    upload: upload,
    _t: { LIMITS: LIMITS, videoType: videoType, checkFile: checkFile, checkMeta: checkMeta, posterSize: posterSize, utcDay: utcDay, nextCount: nextCount, safeVideoUrl: safeVideoUrl, play: play, enhance: enhance }
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', wire); else wire();
  host.install(api);
})();
