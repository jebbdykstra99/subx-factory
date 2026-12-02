/* SubX factory-dwell.js. First-party page measurement, one beacon per page view.
 * Same file in every room. OFF unless site.json sets dwell to true, and always
 * off when the browser sends Global Privacy Control. Measures in volatile memory
 * only: nothing is read from or written to the browser's stored data, there are no
 * identifiers, and no device or locale details are read.
 * Sends coarse buckets (time on page, scroll depth), five interaction counts and
 * the most-viewed post id, once, when the page is hidden or closed. The server
 * keeps aggregated daily counts only (subx-og exports.dwell). */
(function () {
  'use strict';
  if (window.SubxDwell) return;
  window.SubxDwell = { v: 1 };
  var URL_ = 'https://us-central1-subx-skins.cloudfunctions.net/dwell';
  var ID = /^[A-Za-z0-9][A-Za-z0-9_-]{5,39}$/;
  var KEYS = ['showMore', 'postOpen', 'railClick', 'exploreClick', 'storiesClick'];

  function gpc() { try { return navigator.globalPrivacyControl === true; } catch (e) { return true; } }
  if (gpc()) return;

  function siteUrl() {
    var s = document.querySelector('script[data-site]');
    return (s && s.getAttribute('data-site')) || 'site.json';
  }

  function start(site) {
    var shown = 0, since = 0, scroll = 0, sent = false, tick = 0;
    var ix = {}, ms = {}, live = {}, io = null;
    KEYS.forEach(function (k) { ix[k] = 0; });
    function now() { return Date.now(); }
    function vis() { return document.visibilityState !== 'hidden'; }
    since = vis() ? now() : 0;

    function depth() {
      var el = document.documentElement;
      var p = ((window.pageYOffset || 0) + window.innerHeight) / Math.max(1, el.scrollHeight) * 100;
      var b = p >= 99 ? 100 : p >= 75 ? 75 : p >= 50 ? 50 : p >= 25 ? 25 : 0;
      if (b > scroll) scroll = b;
    }
    function onScroll() { if (!tick) tick = setTimeout(function () { tick = 0; depth(); }, 250); }

    function seen(id, on) {
      var t = now();
      if (on && !live[id]) live[id] = t;
      else if (!on && live[id]) { ms[id] = (ms[id] || 0) + t - live[id]; delete live[id]; }
    }
    function watch(root) {
      if (!io) return;
      var list = root.querySelectorAll ? root.querySelectorAll('article.post[data-post-id]') : [];
      for (var i = 0; i < list.length; i++) {
        if (!list[i].__subxDwell) { list[i].__subxDwell = 1; io.observe(list[i]); }
      }
    }
    if (window.IntersectionObserver) {
      io = new IntersectionObserver(function (es) {
        es.forEach(function (e) {
          var id = e.target.getAttribute('data-post-id');
          if (id && ID.test(id)) seen(id, e.isIntersecting && vis());
        });
      }, { threshold: 0.5 });
      var feed = document.getElementById('thoughts-feed');
      if (feed) {
        watch(feed);
        if (window.MutationObserver) new MutationObserver(function () { watch(feed); }).observe(feed, { childList: true, subtree: true });
      }
    }

    function count(k) { if (ix[k] < 50) ix[k]++; }
    document.addEventListener('click', function (e) {
      var t = e.target;
      if (!t || !t.closest) return;
      if (t.closest('.subx-more-btn, .post-more')) count('showMore');
      var a = t.closest('a[href]');
      if (t.closest('.subx-more-openlink') || (a && /[?&]p=|\/p\/|\/status\//.test(a.getAttribute('href')))) count('postOpen');
      if (t.closest('.right-panel a, .right-panel button')) count('railClick');
      if (t.closest('#nav-explore, .explore-card')) count('exploreClick');
      if (t.closest('#stories-tray, #stories-viewer, .stories-item')) count('storiesClick');
    }, true);

    function bucket(sec) { return sec < 10 ? '<10s' : sec < 30 ? '10-30s' : sec < 120 ? '30-120s' : '120s+'; }
    function top() {
      var best = null, max = 0;
      for (var id in live) if (live.hasOwnProperty(id)) seen(id, false);
      for (var k in ms) if (ms.hasOwnProperty(k) && ms[k] > max) { max = ms[k]; best = k; }
      return max >= 2000 ? best : null;
    }
    function send() {
      if (sent) return;
      sent = true;
      if (since) { shown += now() - since; since = 0; }
      depth();
      var body = { siteId: site.siteId, path: location.pathname, dwellBucket: bucket(shown / 1000), maxScrollPct: scroll, interactions: ix, topPostId: top() };
      try { navigator.sendBeacon(URL_, JSON.stringify(body)); } catch (e) { /* best effort */ }
    }
    window.addEventListener('scroll', onScroll, { passive: true });
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'hidden') send();
      else if (!sent) since = now();
    });
    window.addEventListener('pagehide', send);
    depth();
  }

  function init() {
    try {
      fetch(siteUrl(), { credentials: 'omit' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (site) {
        if (!site || site.dwell !== true || typeof site.siteId !== 'string' || gpc()) return;
        start(site);
      }).catch(function () { /* stay off */ });
    } catch (e) { /* stay off */ }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
