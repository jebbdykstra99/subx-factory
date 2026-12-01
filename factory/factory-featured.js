/* SubX factory-featured.js (subx-factory v1.2.12, opt-in). DO NOT EDIT IN A ROOM REPO.
 * Load before factory.js when site.json has a "featured" block:
 *   <script src="factory-featured.js?v=N"></script>
 * 1. Pins new articles by the room's own stewards to the top of For You for a short window, with a Featured label.
 * 2. Adds an Our articles card next to the Porch, newest first.
 * 3. Post images: alt text from the post, fixed aspect, lazy, https only.
 * The feed collapse control lives in factory-more.js (always on). This file does not add that control.
 * All user text goes in with textContent or setAttribute, never as markup. */
(function(root) {
  'use strict';
  var DAY_MS = 86400000;
  var PARA_RE = /\n[ \t]*\n+/;

  function cfgOf(site) {
    var f = (site && site.featured) || {};
    var days = Number(f.featuredDays);
    var minChars = Number(f.articleMinChars);
    var max = Number(f.maxPinned);
    return {
      days: isFinite(days) && days >= 0 ? days : 3,
      handles: (Array.isArray(f.handles) ? f.handles : []).map(function(h) { return String(h).replace(/^@/, '').toLowerCase(); }),
      minChars: isFinite(minChars) && minChars > 0 ? minChars : 600,
      maxPinned: isFinite(max) && max >= 0 ? max : 3,
      listMax: 5,
      label: f.label || 'Our articles'
    };
  }
  function paragraphs(text) {
    return String(text || '').replace(/\r\n?/g, '\n').trim().split(PARA_RE).filter(function(p) { return p.trim(); });
  }
  function firstParagraph(text) {
    var ps = paragraphs(text);
    return ps.length ? ps[0].trim() : '';
  }
  function isLong(text) {
    return paragraphs(text).length > 1;
  }
  function isOurs(post, cfg) {
    if (!post || post.parentId || !(post.steward || post.isAdminAuthor)) return false;
    if (!cfg.handles.length) return true;
    return cfg.handles.indexOf(String(post.handle || '').toLowerCase()) !== -1;
  }
  function isArticle(post, cfg) {
    var t = String((post && post.text) || '');
    return isOurs(post, cfg) && (t.length >= cfg.minChars || isLong(t));
  }
  function ourArticles(posts, cfg) {
    return (posts || []).filter(function(p) { return isArticle(p, cfg); })
      .sort(function(a, b) { return (b.ms || 0) - (a.ms || 0); });
  }
  function featuredIds(posts, cfg, now) {
    var cutoff = (now || Date.now()) - cfg.days * DAY_MS;
    return ourArticles(posts, cfg).filter(function(p) { return (p.ms || 0) >= cutoff; })
      .slice(0, cfg.maxPinned).map(function(p) { return String(p.id); });
  }
  function safeImageUrl(u) {
    return typeof u === 'string' && /^https:\/\/[^\s"'<>]+$/i.test(u) ? u : '';
  }
  function titleOf(text, max) {
    var t = firstParagraph(text).split('\n')[0].replace(/\s+/g, ' ').trim();
    max = max || 90;
    return t.length > max ? t.slice(0, max - 3).replace(/\s+\S*$/, '') + '...' : t;
  }
  function permalink(id) {
    return '/?p=' + encodeURIComponent(String(id));
  }

  function install(CORE) {
    function cfg() { return cfgOf(CORE.site); }
    function homeForYou() {
      if (CORE.currentNest || CORE.focusedTopicId) return false;
      var tab = document.querySelector('[data-thoughts-tab].active');
      return !tab || tab.dataset.thoughtsTab === 'foryou';
    }
    function postNode(el, id) {
      var nodes = el.querySelectorAll('article.post[data-post-id]');
      for (var i = 0; i < nodes.length; i++) if (nodes[i].getAttribute('data-post-id') === id) return nodes[i];
      return null;
    }
    function pin(el, c, posts) {
      var ids = featuredIds(posts, c, Date.now());
      for (var i = ids.length - 1; i >= 0; i--) {
        var node = postNode(el, ids[i]);
        if (!node) continue;
        var group = [node];
        var sib = node.nextElementSibling;
        while (sib && sib.getAttribute('data-parent-id') === ids[i]) { group.push(sib); sib = sib.nextElementSibling; }
        var top = el.firstChild;
        group.forEach(function(n) { el.insertBefore(n, top); });
        node.classList.add('post-featured');
        var meta = node.querySelector('.post-meta');
        if (meta && !meta.querySelector('.post-featured-pill')) {
          var pill = document.createElement('span');
          pill.className = 'post-featured-pill';
          pill.textContent = 'Featured';
          meta.appendChild(pill);
        }
      }
    }
    function images(el, posts) {
      var byId = {};
      (posts || []).forEach(function(p) { byId[String(p.id)] = p; });
      var imgs = el.querySelectorAll('.post-image img');
      for (var i = 0; i < imgs.length; i++) {
        var img = imgs[i];
        var wrap = img.parentNode;
        if (!safeImageUrl(img.getAttribute('src'))) { if (wrap && wrap.parentNode) wrap.parentNode.removeChild(wrap); continue; }
        var art = img.closest('article.post');
        var post = art && byId[art.getAttribute('data-post-id')];
        img.setAttribute('loading', 'lazy');
        img.setAttribute('decoding', 'async');
        if (!img.getAttribute('alt')) img.setAttribute('alt', post ? (post.imageAlt || titleOf(post.text, 120) || 'Post image') : 'Post image');
        if (wrap) wrap.classList.add('post-image-fixed');
      }
    }
    function ourCard(c, list) {
      var card = document.createElement('div');
      card.className = 'news-item news-item-ours';
      var tag = document.createElement('div');
      tag.className = 'news-item-tag';
      tag.textContent = 'Porch';
      var h = document.createElement('h3');
      h.className = 'news-item-headline';
      h.id = 'our-articles-h';
      h.textContent = c.label;
      var ul = document.createElement('ul');
      ul.className = 'our-articles';
      ul.setAttribute('aria-labelledby', 'our-articles-h');
      list.slice(0, c.listMax).forEach(function(p) {
        var li = document.createElement('li');
        var a = document.createElement('a');
        a.href = permalink(p.id);
        a.textContent = titleOf(p.text, 80) || 'Article';
        var meta = document.createElement('span');
        meta.className = 'our-articles-meta';
        var d = new Date(p.ms || Date.now());
        meta.textContent = '@' + (p.handle || '') + ' · ' + d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
        li.appendChild(a);
        li.appendChild(meta);
        ul.appendChild(li);
      });
      card.appendChild(tag);
      card.appendChild(h);
      card.appendChild(ul);
      return card;
    }
    function porch(c, posts) {
      var list = ourArticles(posts, c);
      ['news-feed', 'news-page-list'].forEach(function(cid, k) {
        var box = document.getElementById(cid);
        if (!box) return;
        var old = box.querySelector('.news-item-ours');
        if (old) old.parentNode.removeChild(old);
        if (!list.length) return;
        var card = ourCard(c, list);
        if (k) { card.querySelector('h3').id = 'our-articles-h2'; card.querySelector('ul').setAttribute('aria-labelledby', 'our-articles-h2'); }
        var anchor = box.querySelector('.news-item-porch');
        if (anchor) box.insertBefore(card, anchor.nextSibling);
        else box.insertBefore(card, box.firstChild);
      });
    }
    function feat(el) {
      if (!(CORE.site && CORE.site.featured)) return;
      var c = cfg();
      var posts = CORE.topLevelPosts ? CORE.topLevelPosts() : [];
      if (el) {
        if (homeForYou()) pin(el, c, posts);
        images(el, posts);
      }
      porch(c, posts);
    }
    return { feat: feat };
  }

  function attach(CORE, hooks) {
    var mo = null;
    var busy = false;
    function feedEl() { return document.getElementById('thoughts-feed'); }
    function tick() {
      if (busy) return;
      busy = true;
      if (mo) mo.disconnect();
      try { hooks.feat(feedEl()); }
      finally {
        busy = false;
        observe();
      }
    }
    function observe() {
      if (typeof MutationObserver !== 'function') return;
      var targets = [feedEl(), document.getElementById('news-feed'), document.getElementById('news-page-list')];
      mo = new MutationObserver(function() { tick(); });
      for (var i = 0; i < targets.length; i++) {
        if (targets[i]) mo.observe(targets[i], { childList: true });
      }
    }
    function start() { observe(); tick(); }
    if (typeof document === 'undefined') return;
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
    else start();
  }

  var api = {
    cfgOf: cfgOf, paragraphs: paragraphs, firstParagraph: firstParagraph, isLong: isLong,
    isOurs: isOurs, isArticle: isArticle, ourArticles: ourArticles, featuredIds: featuredIds,
    safeImageUrl: safeImageUrl, titleOf: titleOf, permalink: permalink, install: install
  };
  /* global module */
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (root) root.__subxFeat = install;
  if (root) {
    (root.__subxPlugins = root.__subxPlugins || []).push(function(core) {
      var hooks = install(core);
      attach(core, hooks);
      return hooks;
    });
  }
})(typeof window !== 'undefined' ? window : null);
