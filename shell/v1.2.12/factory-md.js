/* SubX factory-md.js. XSS-safe Markdown for Shared Shell posts and rails.
 * Escape untrusted text first. Build the DOM with createElement, createTextNode,
 * textContent, and setAttribute only. Links must be http or https.
 * Same file in every room. */
(function (root) {
  'use strict';
  if (root.SubxMd) return;

  var TITLE_RE = /^(#{1,6})\s+(.+)$/;
  var UL_RE = /^([-*])\s+(.+)$/;
  var BOLD_LINE_RE = /^\*\*([^*]+)\*\*$/;
  var CREDIT_HEAD_RE = /^(sources|source|image|images|photo|credit|credits|operator)$/i;
  var DARK_ROOMS = {
    boozechat: 1, booze: 1, cobrachat: 1, cobra: 1, gpchat: 1,
    ciachat: 1, cia: 1, boyfriendchat: 1, boyfriend: 1, buffetchat: 1,
    buffet: 1, behindtheblackwall: 1
  };
  var EDITORIAL_ROOMS = {
    popechat: 1, buffettchat: 1, buffett: 1, samochat: 1, samo: 1,
    '808chat': 1, '415chat': 1, '311chat': 1, recruitchat: 1,
    bartchat: 1, '27chat': 1, gaichat: 1, airlineschat: 1, amachat: 1, atmchat: 1
  };

  function escapeHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function safeUrl(href) {
    if (href == null) return '';
    var raw = String(href).replace(/^\s+|\s+$/g, '');
    if (!raw) return '';
    var decoded = raw;
    try { decoded = raw.replace(/&amp;/g, '&'); } catch (e1) {}
    var parsed;
    try { parsed = new URL(decoded); } catch (e2) { return ''; }
    var proto = String(parsed.protocol || '').toLowerCase();
    if (proto !== 'http:' && proto !== 'https:') return '';
    return parsed.href;
  }

  function strip(s) {
    var t = String(s == null ? '' : s);
    t = t.replace(/^\s+|\s+$/g, '');
    t = t.replace(/^#{1,6}\s+/gm, '');
    t = t.replace(/\*\*([^*]+)\*\*/g, '$1');
    t = t.replace(/__([^_]+)__/g, '$1');
    t = t.replace(/\[([^\]]+)\]\(([^)]*)\)/g, '$1');
    t = t.replace(/^\s*[-*]\s+/gm, '');
    t = t.replace(/[ \t]+\n/g, '\n');
    t = t.replace(/\n{3,}/g, '\n\n');
    return t.replace(/^\s+|\s+$/g, '');
  }

  function trimLine(s) {
    return String(s || '').replace(/^\s+|\s+$/g, '');
  }

  function bareHeading(s) {
    var t = trimLine(s).replace(/^\*+|\*+$/g, '').replace(/^#+\s*/, '');
    return trimLine(t);
  }

  function isCreditHeading(s) {
    return CREDIT_HEAD_RE.test(bareHeading(s));
  }

  function isOperatorLine(s) {
    var t = trimLine(s);
    return /^(Operator:|Takedown requests:)/i.test(t) || /Operated by SubX/i.test(t);
  }

  function isWhomarkLine(s) {
    return /WHOMARK|AI steward|AI disclosure|Human \+ AI|Human-made|Not a real person/i.test(trimLine(s));
  }

  function splitCredit(raw) {
    var text = String(raw || '').replace(/\r\n?/g, '\n');
    var lines = text.split('\n');
    var body = [];
    var credit = [];
    var whomark = [];
    var inCredit = false;
    var i, line, t;
    for (i = 0; i < lines.length; i++) {
      line = lines[i];
      t = trimLine(line);
      if (isWhomarkLine(t)) {
        whomark.push(t);
        continue;
      }
      if (!inCredit && (isCreditHeading(t) || isOperatorLine(t))) inCredit = true;
      if (inCredit) credit.push(line);
      else body.push(line);
    }
    return {
      body: body.join('\n').replace(/^\s+|\s+$/g, ''),
      credit: credit.join('\n').replace(/^\s+|\s+$/g, ''),
      whomark: whomark
    };
  }

  function appendInline(el, text) {
    var src = String(text == null ? '' : text);
    var re = /\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)]*)\)/g;
    var last = 0;
    var m, safe, a, label, url;
    while ((m = re.exec(src))) {
      if (m.index > last) el.appendChild(document.createTextNode(src.slice(last, m.index)));
      if (m[1] != null) {
        var strong = document.createElement('strong');
        strong.className = 'subx-md-em';
        strong.appendChild(document.createTextNode(m[1]));
        el.appendChild(strong);
      } else {
        label = m[2];
        url = safeUrl(m[3]);
        if (url) {
          a = document.createElement('a');
          a.setAttribute('href', url);
          a.setAttribute('target', '_blank');
          a.setAttribute('rel', 'noopener noreferrer');
          a.appendChild(document.createTextNode(label));
          el.appendChild(a);
        } else {
          el.appendChild(document.createTextNode(label));
        }
      }
      last = m.index + m[0].length;
    }
    if (last < src.length) el.appendChild(document.createTextNode(src.slice(last)));
    return el;
  }

  function blocksOf(text) {
    var lines = String(text || '').replace(/\r\n?/g, '\n').split('\n');
    var out = [];
    var buf = [];
    var list = null;
    function flushPara() {
      var t = buf.join('\n').replace(/^\s+|\s+$/g, '');
      buf = [];
      if (t) out.push({ type: 'p', text: t });
    }
    function flushList() {
      if (list && list.length) out.push({ type: 'ul', items: list });
      list = null;
    }
    var i, line, t, hm, um, bm;
    for (i = 0; i < lines.length; i++) {
      line = lines[i];
      t = trimLine(line);
      if (!t) {
        flushPara();
        flushList();
        continue;
      }
      hm = TITLE_RE.exec(t);
      if (hm && buf.length === 0 && !list) {
        flushList();
        out.push({ type: 'h', level: hm[1].length, text: hm[2] });
        continue;
      }
      bm = BOLD_LINE_RE.exec(t);
      if (bm && buf.length === 0 && !list) {
        out.push({ type: 'sub', text: bm[1] });
        continue;
      }
      um = UL_RE.exec(t);
      if (um) {
        flushPara();
        if (!list) list = [];
        list.push(um[2]);
        continue;
      }
      flushList();
      buf.push(line);
    }
    flushPara();
    flushList();
    return out;
  }

  function renderInto(host, raw) {
    if (!host) return;
    var src = String(raw == null ? '' : raw);
    host.setAttribute('data-md-src', src);
    while (host.firstChild) host.removeChild(host.firstChild);
    var parts = splitCredit(src);
    var blocks = blocksOf(parts.body);
    var i, b, el, li, j;
    var titleDone = false;
    var bodyStarted = false;
    var rest = null;
    function ensureRest() {
      if (rest) return rest;
      rest = document.createElement('div');
      rest.className = 'subx-md-rest';
      host.appendChild(rest);
      return rest;
    }
    function target() {
      if (!titleDone) return host;
      if (!bodyStarted) return host;
      return ensureRest();
    }
    for (i = 0; i < blocks.length; i++) {
      b = blocks[i];
      if (b.type === 'h' && !titleDone && !bodyStarted) {
        el = document.createElement('h2');
        el.className = 'subx-md-title';
        appendInline(el, b.text);
        host.appendChild(el);
        titleDone = true;
        continue;
      }
      if (b.type === 'sub') {
        el = document.createElement('h3');
        el.className = 'subx-md-sub';
        appendInline(el, b.text);
        if (!bodyStarted && titleDone) {
          host.appendChild(el);
          bodyStarted = true;
        } else if (!bodyStarted) {
          host.appendChild(el);
          bodyStarted = true;
        } else {
          ensureRest().appendChild(el);
        }
        continue;
      }
      if (b.type === 'ul') {
        el = document.createElement('ul');
        el.className = 'subx-md-ul';
        for (j = 0; j < b.items.length; j++) {
          li = document.createElement('li');
          appendInline(li, b.items[j]);
          el.appendChild(li);
        }
        if (!bodyStarted) {
          host.appendChild(el);
          bodyStarted = true;
        } else {
          ensureRest().appendChild(el);
        }
        continue;
      }
      el = document.createElement('p');
      appendInline(el, b.text);
      if (!bodyStarted) {
        var n = Array.from(String(b.text || '')).length;
        var shortByline = n <= 40 || (n <= 80 && /^(By|From)\b/i.test(String(b.text || '').replace(/^\s+/, '')));
        el.className = shortByline ? 'subx-md-kicker' : 'subx-md-lead';
        host.appendChild(el);
        if (!shortByline) bodyStarted = true;
      } else {
        el.className = 'subx-md-p';
        ensureRest().appendChild(el);
      }
    }
    if (parts.whomark.length) {
      for (i = 0; i < parts.whomark.length; i++) {
        el = document.createElement('p');
        el.className = 'subx-md-whomark';
        el.appendChild(document.createTextNode(parts.whomark[i]));
        host.appendChild(el);
      }
    }
    if (parts.credit) {
      var details = document.createElement('details');
      details.className = 'subx-credit-drawer';
      var sum = document.createElement('summary');
      sum.className = 'subx-credit-summary';
      sum.appendChild(document.createTextNode('Sources & credit'));
      details.appendChild(sum);
      var box = document.createElement('div');
      box.className = 'subx-credit-body';
      var creditBlocks = blocksOf(parts.credit);
      if (!creditBlocks.length) {
        el = document.createElement('p');
        el.className = 'subx-md-p';
        appendInline(el, parts.credit);
        box.appendChild(el);
      } else {
        for (i = 0; i < creditBlocks.length; i++) {
          b = creditBlocks[i];
          if (b.type === 'h' || b.type === 'sub') {
            el = document.createElement('h3');
            el.className = 'subx-md-sub';
            appendInline(el, b.type === 'h' ? b.text : b.text);
            box.appendChild(el);
          } else if (b.type === 'ul') {
            el = document.createElement('ul');
            el.className = 'subx-md-ul';
            for (j = 0; j < b.items.length; j++) {
              li = document.createElement('li');
              appendInline(li, b.items[j]);
              el.appendChild(li);
            }
            box.appendChild(el);
          } else {
            el = document.createElement('p');
            el.className = 'subx-md-p';
            appendInline(el, b.text);
            box.appendChild(el);
          }
        }
      }
      details.appendChild(box);
      host.appendChild(details);
    }
    host.setAttribute('data-md', '1');
    return host;
  }

  function renderInlineInto(host, raw) {
    if (!host) return;
    var src = String(raw == null ? host.textContent : raw);
    if (host.getAttribute('data-md-inline') === '1') return;
    while (host.firstChild) host.removeChild(host.firstChild);
    appendInline(host, src);
    host.setAttribute('data-md-inline', '1');
  }

  function enhancePost(post) {
    if (!post || post.getAttribute('data-md-done') === '1') return;
    var text = post.querySelector('.post-body > p.post-text, .post-body > div.post-text, p.post-text, div.post-text');
    if (!text) return;
    var raw = text.getAttribute('data-md-src') || text.textContent || '';
    if (!raw) return;
    if (text.tagName === 'P' && text.parentNode) {
      var div = document.createElement('div');
      div.className = text.className || 'post-text';
      var attrs = text.attributes;
      var ai;
      for (ai = 0; ai < attrs.length; ai++) {
        if (attrs[ai].name !== 'class') div.setAttribute(attrs[ai].name, attrs[ai].value);
      }
      text.parentNode.replaceChild(div, text);
      text = div;
    }
    renderInto(text, raw);
    post.setAttribute('data-md-done', '1');
  }

  function enhanceArticles(root) {
    var nodes = (root && root.querySelectorAll) ? root.querySelectorAll('.our-articles a') : [];
    var i, a, src;
    for (i = 0; i < nodes.length; i++) {
      a = nodes[i];
      if (a.getAttribute('data-md-strip') === '1') continue;
      src = a.getAttribute('data-md-src') || a.textContent || '';
      a.setAttribute('data-md-src', src);
      a.textContent = strip(src);
      a.setAttribute('data-md-strip', '1');
    }
  }

  function enhanceRail(root) {
    var sel = '.news-item-headline, .news-item-snippet, .rail-overlay-headline, .news-item-porch .news-item-headline';
    var nodes = (root && root.querySelectorAll) ? root.querySelectorAll(sel) : [];
    var i, el, src;
    for (i = 0; i < nodes.length; i++) {
      el = nodes[i];
      if (el.getAttribute('data-md-inline') === '1') continue;
      src = el.textContent || '';
      if (src.indexOf('](') === -1 && src.indexOf('**') === -1 && !/^#/m.test(src)) continue;
      renderInlineInto(el, src);
    }
  }

  function enhance(root) {
    var scope = root || document;
    var posts = scope.querySelectorAll ? scope.querySelectorAll('article.post') : [];
    var i;
    for (i = 0; i < posts.length; i++) enhancePost(posts[i]);
    enhanceArticles(scope);
    enhanceRail(scope);
    if (scope !== document && scope.classList && scope.classList.contains('post') && scope.nodeName === 'ARTICLE') {
      enhancePost(scope);
    }
  }

  function parseColor(v) {
    var s = String(v || '').replace(/^\s+|\s+$/g, '').toLowerCase();
    var m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/.exec(s);
    if (!m) return null;
    var h = m[1];
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    return {
      r: parseInt(h.slice(0, 2), 16),
      g: parseInt(h.slice(2, 4), 16),
      b: parseInt(h.slice(4, 6), 16)
    };
  }

  function luminance(c) {
    if (!c) return 1;
    return (0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b) / 255;
  }

  function toneOf(site) {
    var id = String((site && (site.siteId || site.name)) || '').toLowerCase().replace(/\.com$/, '');
    var host = '';
    try { host = String((root.location && root.location.hostname) || '').toLowerCase().replace(/\.com$/, ''); } catch (e0) {}
    if (EDITORIAL_ROOMS[id] || EDITORIAL_ROOMS[host]) return 'editorial';
    if (DARK_ROOMS[id] || DARK_ROOMS[host]) return 'dark';
    var theme = (site && site.theme) || {};
    var nav = parseColor(theme['nav-bg'] || theme.navBg);
    var bg = parseColor(theme.bg);
    var navL = luminance(nav);
    var bgL = luminance(bg);
    if (bg && bgL < 0.35) return 'dark';
    if (nav && navL < 0.35 && bg && bgL > 0.9) return 'dark';
    return 'editorial';
  }

  function readSite() {
    if (root.SUBX_SITE) return root.SUBX_SITE;
    var el = document.getElementById('subx-site-json');
    if (el) {
      try { return JSON.parse(el.textContent || ''); } catch (e1) {}
    }
    return null;
  }

  function applyTone(site) {
    var html = document.documentElement;
    if (!html || !html.setAttribute) return;
    html.setAttribute('data-subx-shell', '1');
    html.setAttribute('data-subx-tone', toneOf(site || readSite() || {}));
  }

  function neutralizeLegalStyles() {
    var styles = document.querySelectorAll('style');
    var i, t;
    for (i = 0; i < styles.length; i++) {
      t = styles[i].textContent || '';
      if (t.indexOf('legal-footer') !== -1 && (t.indexOf('2147483000') !== -1 || /position\s*:\s*fixed/.test(t))) {
        styles[i].disabled = true;
        styles[i].textContent = '';
        styles[i].setAttribute('data-subx-disabled-legal', '1');
      }
    }
  }

  function placeLegalFooter() {
    neutralizeLegalStyles();
    var foot = document.querySelector('.legal-footer');
    if (!foot) return;
    foot.classList.add('subx-legal-static');
    foot.style.position = 'static';
    foot.style.zIndex = 'auto';
    var rail = document.querySelector('.sidebar .nav-legal') || document.querySelector('.nav-legal');
    if (rail && !rail.getAttribute('data-subx-legal')) {
      rail.setAttribute('data-subx-legal', '1');
    }
  }

  function linkShellCss() {
    if (document.getElementById('subx-factory-shell-css')) return;
    var src = '';
    try {
      var scripts = document.querySelectorAll('script[src]');
      var i, s;
      for (i = 0; i < scripts.length; i++) {
        s = scripts[i].getAttribute('src') || '';
        if (/factory-md\.js/.test(s)) { src = s; break; }
      }
    } catch (e1) {}
    var href = 'factory-shell.css';
    if (src) href = src.replace(/factory-md\.js(\?[^#]*)?(#.*)?$/i, 'factory-shell.css$1$2');
    var link = document.createElement('link');
    link.id = 'subx-factory-shell-css';
    link.setAttribute('rel', 'stylesheet');
    link.setAttribute('href', href);
    (document.head || document.documentElement).appendChild(link);
  }

  var mo = null;
  function boot() {
    applyTone(readSite());
    placeLegalFooter();
    linkShellCss();
    enhance(document);
    if (mo || !root.MutationObserver) return;
    mo = new MutationObserver(function () { enhance(document); });
    var feed = document.getElementById('thoughts-feed') || document.body;
    if (feed) mo.observe(feed, { childList: true, subtree: true });
    var news = document.getElementById('news-feed');
    if (news && mo.observe) mo.observe(news, { childList: true, subtree: true });
  }

  var api = {
    escapeHtml: escapeHtml,
    strip: strip,
    safeUrl: safeUrl,
    splitCredit: splitCredit,
    blocksOf: blocksOf,
    renderInto: renderInto,
    renderInlineInto: renderInlineInto,
    enhance: enhance,
    enhancePost: enhancePost,
    toneOf: toneOf,
    applyTone: applyTone,
    boot: boot
  };
  root.SubxMd = api;

  if (document && (document.readyState === 'complete' || document.readyState === 'interactive')) {
    try { boot(); } catch (eBoot) {}
  } else if (document && document.addEventListener) {
    document.addEventListener('DOMContentLoaded', function () { try { boot(); } catch (e2) {} });
  }
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this));
