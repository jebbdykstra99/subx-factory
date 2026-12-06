/* SubX factory-discover.js (Shared Shell Wave 4, always on, loads after factory.js and factory-md.js).
 * Fills the right rail so it never goes empty: More SubX rooms, Active in this room, and a compact legal footer.
 * Same file in every room. First party only: one same-origin fetch of rooms-directory.json, no third-party script,
 * no cookies and no browser storage of any kind. Every node is built with createElement and createTextNode, so no
 * string is ever parsed as markup. Styles live in styles.css (factory-shell.css in a room), so no style element
 * is injected and CSP is never loosened.
 * The rail is bottom-anchored sticky: this file publishes --subx-rail-fit (viewport height minus rail height) and
 * sets data-subx-rail-sticky on <html>; styles.css turns that into top: min(base, fit), the x.com behavior.
 * The module wrapper is a plain container, so a first-party Sponsored Room card can take a slot later without
 * touching factory.js. */
(function () {
  'use strict';
  if (window.SubxDiscover) return;

  var SHOW_ROOMS = 5;
  var MAX_ACTIVE = 3;
  var HOST_RE = /^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$/;
  var PATH_RE = /^\/[a-z0-9/_-]*$/;
  var TOPIC_RE = /^[a-z0-9-]{1,32}$/;
  var HUB_FALLBACK = 'https://subx.it/rooms.html';

  var script = document.currentScript;
  var panel = null;
  var root = null;
  var roomsCard = null;
  var activeCard = null;
  var activeKey = '';
  var feedObserver = null;
  var feedTimer = null;

  function text(v, max) {
    var s = typeof v === 'string' ? v.replace(/\s+/g, ' ').trim() : '';
    return s.length > max ? s.slice(0, max - 3).replace(/\s+$/, '') + '...' : s;
  }

  function el(tag, cls, txt) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (txt) n.appendChild(document.createTextNode(txt));
    return n;
  }

  function tag(node, name) {
    node.setAttribute('data-subx-discover', name);
    return node;
  }

  function link(cls, href, rel) {
    var a = el('a', cls);
    a.setAttribute('href', href);
    if (rel) a.setAttribute('rel', rel);
    return a;
  }

  /* ---- sticky fit ------------------------------------------------------ */
  function fit() {
    if (!panel) return;
    var doc = document.documentElement;
    doc.setAttribute('data-subx-rail-sticky', '1');
    doc.style.setProperty('--subx-rail-fit', (window.innerHeight - panel.offsetHeight) + 'px');
  }

  function watchFit() {
    fit();
    window.addEventListener('resize', fit);
    window.addEventListener('load', fit);
    if (typeof ResizeObserver === 'function') {
      new ResizeObserver(fit).observe(panel);
    }
  }

  /* ---- directory ------------------------------------------------------- */
  function validRoom(r) {
    if (!r || typeof r !== 'object') return null;
    var id = text(r.id, 40);
    var name = text(r.name, 60);
    var domain = typeof r.domain === 'string' ? r.domain.toLowerCase() : '';
    var path = typeof r.path === 'string' ? r.path : '/';
    if (!id || !name || !HOST_RE.test(domain) || !PATH_RE.test(path)) return null;
    var topics = [];
    var raw = Array.isArray(r.topics) ? r.topics : [];
    for (var i = 0; i < raw.length && topics.length < 12; i++) {
      if (typeof raw[i] === 'string' && TOPIC_RE.test(raw[i])) topics.push(raw[i]);
    }
    return {
      id: id,
      name: name,
      domain: domain,
      path: path,
      tagline: text(r.tagline, 90),
      topics: topics,
      featured: r.featured === true
    };
  }

  function hash(s) {
    var h = 2166136261;
    for (var i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619) >>> 0;
    }
    return h;
  }

  function hostNow() {
    return String((window.location && window.location.hostname) || '').toLowerCase().replace(/^www\./, '');
  }

  /* Rank: topic overlap with the room being viewed, then featured, then a rotation that is stable for a UTC day
   * (no storage). With 100+ rows the same call still returns SHOW_ROOMS rows. */
  function pickRooms(rooms, selfHost, n) {
    var me = null;
    var i;
    for (i = 0; i < rooms.length; i++) {
      if (rooms[i].domain === selfHost && rooms[i].path === '/') { me = rooms[i]; break; }
    }
    var mine = me ? me.topics : [];
    var day = new Date().toISOString().slice(0, 10);
    var salt = (me ? me.id : selfHost) + ':' + day + ':';
    var scored = [];
    for (i = 0; i < rooms.length; i++) {
      var r = rooms[i];
      if (me ? r.id === me.id : (r.domain === selfHost && r.path === '/')) continue;
      var overlap = 0;
      for (var t = 0; t < r.topics.length; t++) {
        if (mine.indexOf(r.topics[t]) !== -1) overlap++;
      }
      scored.push({ room: r, overlap: overlap, feat: r.featured ? 1 : 0, spin: hash(salt + r.id) });
    }
    scored.sort(function (a, b) {
      return (b.overlap - a.overlap) || (b.feat - a.feat) || (a.spin - b.spin);
    });
    var out = [];
    for (i = 0; i < scored.length && out.length < n; i++) out.push(scored[i].room);
    return out;
  }

  function renderRooms(list, hubHref) {
    if (!roomsCard) return;
    while (roomsCard.firstChild) roomsCard.removeChild(roomsCard.firstChild);
    if (!list.length) { roomsCard.hidden = true; return; }
    var h = el('h2', 'subx-disc-title', 'More SubX rooms');
    h.id = 'subx-disc-rooms-title';
    roomsCard.appendChild(h);
    var ul = el('ul', 'subx-disc-list');
    for (var i = 0; i < list.length; i++) {
      var r = list[i];
      var li = document.createElement('li');
      var a = link('subx-disc-link', 'https://' + r.domain + (r.path === '/' ? '/' : r.path), 'noopener');
      a.appendChild(el('span', 'subx-disc-name', r.name));
      if (r.tagline) a.appendChild(el('span', 'subx-disc-meta', r.tagline));
      li.appendChild(a);
      ul.appendChild(li);
    }
    roomsCard.appendChild(ul);
    roomsCard.appendChild(link('subx-disc-all', hubHref, 'noopener')).appendChild(document.createTextNode('See all rooms'));
    roomsCard.hidden = false;
    fit();
  }

  function loadDirectory() {
    var base = (script && script.src) ? script.src : window.location.href;
    var v = '';
    var m = /[?&]v=([0-9A-Za-z._-]{1,16})/.exec(base);
    if (m) v = '?v=' + m[1];
    var url;
    try { url = new URL('rooms-directory.json' + v, base).href; } catch (e) { return; }
    fetch(url, { credentials: 'omit', headers: { 'Accept': 'application/json' } }).then(function (res) {
      if (!res.ok) throw new Error('rooms-directory ' + res.status);
      return res.json();
    }).then(function (doc) {
      var rows = doc && Array.isArray(doc.rooms) ? doc.rooms : [];
      var clean = [];
      for (var i = 0; i < rows.length && clean.length < 500; i++) {
        var r = validRoom(rows[i]);
        if (r) clean.push(r);
      }
      var hub = doc && typeof doc.hub === 'string' && /^https:\/\/subx\.it\/[a-z0-9./_-]*$/.test(doc.hub) ? doc.hub : HUB_FALLBACK;
      renderRooms(pickRooms(clean, hostNow(), SHOW_ROOMS), hub);
    }).catch(function () { /* quiet: the rail still has Room Brief and the footer */ });
  }

  /* ---- active in this room -------------------------------------------- */
  function currentPostId() {
    var m = /[?&]p=([^&#]+)/.exec(String((window.location && window.location.search) || ''));
    if (!m) return '';
    try { return decodeURIComponent(m[1]); } catch (e) { return m[1]; }
  }

  function postTitle(post) {
    var t = post.querySelector('.subx-md-title');
    var s = t ? t.textContent : '';
    if (!text(s, 200)) {
      var p = post.querySelector('.post-text');
      s = p ? p.textContent : '';
    }
    return text(s, 90);
  }

  function readActive() {
    var feed = document.getElementById('thoughts-feed');
    var out = [];
    if (!feed) return out;
    var skip = currentPostId();
    var posts = feed.querySelectorAll('article.post');
    for (var i = 0; i < posts.length && out.length < MAX_ACTIVE; i++) {
      var id = posts[i].getAttribute('data-post-id');
      if (!id || id === skip || !/^[A-Za-z0-9_-]{1,64}$/.test(id)) continue;
      var title = postTitle(posts[i]);
      if (!title) continue;
      var nameEl = posts[i].querySelector('.post-name');
      var who = nameEl ? text(nameEl.textContent, 40) : '';
      out.push({ id: id, title: title, who: who });
    }
    return out;
  }

  function renderActive() {
    if (!activeCard) return;
    var items = readActive();
    var key = items.map(function (x) { return x.id + '|' + x.title; }).join('\n');
    if (key === activeKey) return;
    activeKey = key;
    while (activeCard.firstChild) activeCard.removeChild(activeCard.firstChild);
    if (!items.length) { activeCard.hidden = true; fit(); return; }
    var h = el('h2', 'subx-disc-title', 'Active in this room');
    h.id = 'subx-disc-active-title';
    activeCard.appendChild(h);
    var ul = el('ul', 'subx-disc-list');
    var path = (window.location && window.location.pathname) || '/';
    for (var i = 0; i < items.length; i++) {
      var li = document.createElement('li');
      var a = link('subx-disc-link', path + '?p=' + encodeURIComponent(items[i].id));
      a.appendChild(el('span', 'subx-disc-name', items[i].title));
      if (items[i].who) a.appendChild(el('span', 'subx-disc-meta', items[i].who));
      li.appendChild(a);
      ul.appendChild(li);
    }
    activeCard.appendChild(ul);
    activeCard.hidden = false;
    fit();
  }

  function watchFeed() {
    var feed = document.getElementById('thoughts-feed');
    if (!feed || typeof MutationObserver !== 'function') { renderActive(); return; }
    renderActive();
    feedObserver = new MutationObserver(function () {
      if (feedTimer) clearTimeout(feedTimer);
      feedTimer = setTimeout(renderActive, 400);
    });
    feedObserver.observe(feed, { childList: true });
  }

  /* ---- legal footer ---------------------------------------------------- */
  function buildLegal() {
    var f = tag(el('div', 'subx-disc-legal'), 'legal');
    f.setAttribute('role', 'group');
    f.setAttribute('aria-label', 'More legal links');
    f.appendChild(el('span', 'subx-disc-legal-line', '\u00a9 ' + new Date().getFullYear() + ' SubX, LLC'));
    var links = [['Terms', '/terms.html'], ['Privacy', '/privacy.html'], ['Report', '/report.html']];
    for (var i = 0; i < links.length; i++) {
      f.appendChild(el('span', 'subx-disc-sep', '\u00b7'));
      var a = link('subx-disc-legal-link', links[i][1]);
      a.appendChild(document.createTextNode(links[i][0]));
      f.appendChild(a);
    }
    return f;
  }

  /* ---- boot ------------------------------------------------------------ */
  function start() {
    panel = document.getElementById('right-panel') || document.querySelector('.right-panel');
    if (!panel || panel.querySelector('[data-subx-discover="root"]')) return;
    root = tag(el('div', 'subx-disc'), 'root');
    roomsCard = tag(el('section', 'subx-disc-card'), 'rooms');
    roomsCard.setAttribute('aria-labelledby', 'subx-disc-rooms-title');
    roomsCard.hidden = true;
    activeCard = tag(el('section', 'subx-disc-card'), 'active');
    activeCard.setAttribute('aria-labelledby', 'subx-disc-active-title');
    activeCard.hidden = true;
    root.appendChild(roomsCard);
    root.appendChild(activeCard);
    root.appendChild(buildLegal());
    panel.appendChild(root);
    watchFit();
    loadDirectory();
    watchFeed();
  }

  window.SubxDiscover = { pickRooms: pickRooms, validRoom: validRoom, buildLegal: buildLegal };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
