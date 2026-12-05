/* SubX factory-md.js. XSS-safe Markdown for Shared Shell posts and rails.
 * Escape untrusted text first. Build the DOM with createElement, createTextNode,
 * textContent, and setAttribute only. Links must be http or https.
 * Same file in every room. */
(function (root) {
  'use strict';
  if (root.SubxMd) return;
  try {
    var _t = 'light';
    try {
      _t = (root.localStorage && root.localStorage.getItem('subx_theme')) || (root.localStorage && root.localStorage.getItem('subx-hub-theme')) || 'light';
    } catch (eEarly) {}
    if (_t !== 'dark') _t = 'light';
    if (document && document.documentElement) {
      document.documentElement.setAttribute('data-subx-shell', '1');
      document.documentElement.setAttribute('data-theme', _t);
    }
  } catch (ePaint) {}

  /* Measure fixed top chrome (beta bar, kill banner, and a full-width bar under
     them, including a listen bar) and set --subx-top-chrome-h so the
     sticky left nav, right rail, and center headers sit below the real height
     at every width and zoom. CSS keeps a rem fallback until this runs. */
  var chromeQueued = false;
  var chromeRO = null;
  var chromeObserved = [];
  var chromeAttrMO = null;
  var chromeAttrObserved = [];
  function watchChromeAttrs() {
    try {
      if (typeof root.MutationObserver !== 'function' || !document.querySelectorAll) return;
      if (!chromeAttrMO) {
        chromeAttrMO = new root.MutationObserver(function () { scheduleTopChrome(); });
      }
      var sels = ['.preview-banner', '#kill-banner', '.onetap-listen'];
      var i, list, j, el, seen, k;
      for (i = 0; i < sels.length; i++) {
        list = document.querySelectorAll(sels[i]);
        for (j = 0; j < list.length; j++) {
          el = list[j];
          if (!el || el.nodeType !== 1) continue;
          if (el === document.documentElement || el === document.body) continue;
          if (el.isConnected === false) continue;
          seen = false;
          for (k = 0; k < chromeAttrObserved.length; k++) {
            if (chromeAttrObserved[k] === el) { seen = true; break; }
          }
          if (seen) continue;
          try {
            chromeAttrMO.observe(el, { attributes: true, attributeFilter: ['hidden', 'class', 'style'] });
            chromeAttrObserved.push(el);
          } catch (eAttr) {}
        }
      }
    } catch (eAttrWatch) {}
  }
  function syncTopChrome() {
    try {
      var html = document.documentElement;
      var gcs = root.getComputedStyle;
      if (!html || !document.body || !html.style || typeof gcs !== 'function') return;
      var sels = ['.preview-banner', '#kill-banner', '.onetap-listen'];
      var bars = [];
      var i, j, list, el, st, r;
      for (i = 0; i < sels.length; i++) {
        list = document.querySelectorAll(sels[i]);
        for (j = 0; j < list.length; j++) {
          el = list[j];
          if (!el || el.hidden) continue;
          st = gcs(el);
          if (!st || st.display === 'none' || st.visibility === 'hidden') continue;
          if (st.position !== 'fixed' && st.position !== 'sticky') continue;
          r = el.getBoundingClientRect();
          if (!r || r.height < 1 || r.width < 1) continue;
          bars.push({ top: r.top, bottom: r.bottom });
        }
      }
      if (!bars.length) {
        if (html.style.getPropertyValue('--subx-top-chrome-h')) {
          html.style.removeProperty('--subx-top-chrome-h');
          html.style.removeProperty('--subx-rail-base');
        }
        return;
      }
      bars.sort(function (a, b) { return a.top - b.top; });
      var fs = 16;
      try { fs = parseFloat(gcs(html).fontSize) || 16; } catch (eFs) {}
      if (!(fs > 0)) fs = 16;
      var seed = 5 * fs;
      var slack = fs;
      var bottom = 0;
      var started = false;
      for (i = 0; i < bars.length; i++) {
        r = bars[i];
        if (!started) {
          if (r.top > seed) continue;
          started = true;
        } else if (r.top > bottom + slack) {
          continue;
        }
        if (r.bottom > bottom) bottom = r.bottom;
      }
      if (!started) return;
      /* CSS fallback ceiling is 6.4rem (wrapped honesty line) plus 3.4rem
         (listen bar). A taller measurement is a bad read, not real chrome. */
      var cap = 10 * fs;
      if (bottom > cap) bottom = cap;
      var px = Math.ceil(bottom) + 'px';
      if (html.style.getPropertyValue('--subx-top-chrome-h') !== px) {
        html.style.setProperty('--subx-top-chrome-h', px);
        html.style.setProperty('--subx-rail-base', px);
      }
    } catch (eChrome) {}
  }
  function watchTopChrome() {
    try {
      if (typeof root.ResizeObserver !== 'function' || !document.querySelectorAll) return;
      if (!chromeRO) {
        chromeRO = new root.ResizeObserver(function () { scheduleTopChrome(); });
      }
      var sels = ['.preview-banner', '#kill-banner', '.onetap-listen'];
      var i, list, j, el, n;
      for (i = 0; i < sels.length; i++) {
        list = document.querySelectorAll(sels[i]);
        for (j = 0; j < list.length; j++) {
          el = list[j];
          if (!el || el.nodeType !== 1) continue;
          if (el === document.documentElement || el === document.body) continue;
          if (el.isConnected === false) continue;
          n = false;
          for (var k = 0; k < chromeObserved.length; k++) {
            if (chromeObserved[k] === el) { n = true; break; }
          }
          if (n) continue;
          try {
            chromeRO.observe(el);
            chromeObserved.push(el);
          } catch (eObs) {}
        }
      }
    } catch (eWatch) {}
  }
  var chromeAgain = false;
  function scheduleTopChrome() {
    if (chromeQueued) { chromeAgain = true; return; }
    chromeQueued = true;
    var raf = root.requestAnimationFrame;
    function run() {
      try {
        watchTopChrome();
        watchChromeAttrs();
        syncTopChrome();
        watchRailMount();
        syncLegalFooter();
      } finally {
        chromeQueued = false;
        if (chromeAgain) {
          chromeAgain = false;
          scheduleTopChrome();
        }
      }
    }
    if (typeof raf !== 'function') { run(); return; }
    /* One read per frame. A request that arrives during the read waits for the next frame. */
    raf.call(root, function () { run(); });
  }
  function bindTopChrome() {
    try {
      watchTopChrome();
      syncTopChrome();
      if (root.__subxTopChromeBound) return;
      root.__subxTopChromeBound = true;
      if (root.addEventListener) {
        root.addEventListener('resize', scheduleTopChrome);
        root.addEventListener('scroll', scheduleTopChrome, true);
      }
      if (root.visualViewport && root.visualViewport.addEventListener) {
        root.visualViewport.addEventListener('resize', scheduleTopChrome);
      }
      if (document.addEventListener) {
        document.addEventListener('DOMContentLoaded', scheduleTopChrome);
        root.addEventListener && root.addEventListener('load', scheduleTopChrome);
      }
      if (typeof root.MutationObserver === 'function' && document.body) {
        var moAdd = new root.MutationObserver(function () { scheduleTopChrome(); });
        /* Direct children only. No subtree, and no class or style on body. */
        moAdd.observe(document.body, { childList: true });
      }
      watchChromeAttrs();
      if (document.fonts && document.fonts.ready && document.fonts.ready.then) {
        document.fonts.ready.then(function () { scheduleTopChrome(); }, function () {});
      }
    } catch (eBind) {}
  }
  try { bindTopChrome(); } catch (eBindEarly) {}

  var TITLE_RE = /^(#{1,6})\s+(.+)$/;
  var UL_RE = /^([-*])\s+(.+)$/;
  var BOLD_LINE_RE = /^\*\*([^*]+)\*\*$/;
  var CREDIT_HEAD_RE = /^(sources|source|image|images|photo|credit|credits|operator)$/i;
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
    t = inlinePlain(t);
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

  function isWsChar(c) {
    return c === ' ' || c === '\t' || c === '\n' || c === '\r' || c === '\f';
  }
  function isWordChar(c) {
    return !!c && ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9'));
  }
  function isDigitChar(c) {
    return c >= '0' && c <= '9';
  }
  /* Strong (** / __) and emphasis (* / _) plus http(s) links.
     Emphasis must contain a letter, must not start or end with whitespace,
     and must not sit between digits (2*3*4, 5*6) or inside snake_case.
     List markers are removed before this runs.
     A line longer than 2000 characters skips emphasis parsing and stays
     plain text, so a pathological run of markers cannot stall the page. */
  var INLINE_LINE_CAP = 2000;
  function scanInlineLine(s, emit) {
    var i = 0;
    var n = s.length;
    while (i < n) {
      if (s.charAt(i) === '[') {
        var lm = /^\[([^\]]+)\]\(([^)]*)\)/.exec(s.slice(i));
        if (lm) {
          emit({ type: 'link', label: lm[1], url: lm[2] });
          i += lm[0].length;
          continue;
        }
      }
      var ch = s.charAt(i);
      if ((ch === '*' || ch === '_') && s.charAt(i + 1) === ch) {
        var close = s.indexOf(ch + ch, i + 2);
        if (close > i + 2) {
          var inner = s.slice(i + 2, close);
          if (inner.indexOf(ch) === -1 && inner.indexOf('\n') === -1) {
            emit({ type: 'strong', text: inner });
            i = close + 2;
            continue;
          }
        }
      }
      if (ch === '*' || ch === '_') {
        var prev = i > 0 ? s.charAt(i - 1) : '';
        var next = i + 1 < n ? s.charAt(i + 1) : '';
        var canOpen = !!next && !isWsChar(next) && next !== ch;
        if (ch === '_' && isWordChar(prev)) canOpen = false;
        if (canOpen) {
          var k = i + 1;
          var found = -1;
          while (k < n && s.charAt(k) !== '\n') {
            if (s.charAt(k) === ch && (k + 1 >= n || s.charAt(k + 1) !== ch) && !isWsChar(s.charAt(k - 1))) {
              var after = k + 1 < n ? s.charAt(k + 1) : '';
              var content = s.slice(i + 1, k);
              var wordAfter = ch === '_' && isWordChar(after);
              var digitSpan = ch === '*' && isDigitChar(prev) && isDigitChar(after);
              if (!wordAfter && !digitSpan && content && !isWsChar(content.charAt(0)) && !isWsChar(content.charAt(content.length - 1)) && /[A-Za-z]/.test(content) && content.indexOf('*') === -1 && content.indexOf('_') === -1) {
                found = k;
                break;
              }
            }
            k++;
          }
          if (found !== -1) {
            emit({ type: 'em', text: s.slice(i + 1, found) });
            i = found + 1;
            continue;
          }
        }
      }
      var j = i + 1;
      while (j < n) {
        var c = s.charAt(j);
        if (c === '[' || c === '*' || c === '_') break;
        j++;
      }
      emit({ type: 'text', text: s.slice(i, j) });
      i = j;
    }
  }
  function scanInline(src, emit) {
    var s = String(src == null ? '' : src);
    var start = 0;
    var nl, end, line;
    while (start < s.length) {
      nl = s.indexOf('\n', start);
      end = nl === -1 ? s.length : nl;
      line = s.slice(start, end);
      if (line.length > INLINE_LINE_CAP) emit({ type: 'text', text: line });
      else if (line) scanInlineLine(line, emit);
      if (nl === -1) break;
      emit({ type: 'text', text: '\n' });
      start = nl + 1;
    }
  }
  function inlinePlain(src) {
    var out = [];
    scanInline(src, function (tok) {
      if (tok.type === 'link') out.push(inlinePlain(tok.label));
      else out.push(tok.text);
    });
    return out.join('');
  }
  function appendInline(el, text) {
    scanInline(text, function (tok) {
      var node, url;
      if (tok.type === 'strong') {
        node = document.createElement('strong');
        node.className = 'subx-md-em';
        node.appendChild(document.createTextNode(tok.text));
        el.appendChild(node);
      } else if (tok.type === 'em') {
        node = document.createElement('em');
        node.className = 'subx-md-i';
        node.appendChild(document.createTextNode(tok.text));
        el.appendChild(node);
      } else if (tok.type === 'link') {
        url = safeUrl(tok.url);
        if (url) {
          node = document.createElement('a');
          node.setAttribute('href', url);
          node.setAttribute('target', '_blank');
          node.setAttribute('rel', 'noopener noreferrer');
          appendInline(node, tok.label);
          el.appendChild(node);
        } else {
          appendInline(el, tok.label);
        }
      } else if (tok.text) {
        el.appendChild(document.createTextNode(tok.text));
      }
    });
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
      if (src.indexOf('](') === -1 && src.indexOf('*') === -1 && src.indexOf('_') === -1 && !/^#/m.test(src)) continue;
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

  var THEME_KEY = 'subx_theme';
  var THEME_KEY_LEGACY = 'subx-hub-theme';
  var WHITE = { r: 255, g: 255, b: 255 };
  var BLACK = { r: 0, g: 0, b: 0 };

  function channelLum(v) {
    var s = v / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  }

  function relLum(c) {
    if (!c) return 1;
    return 0.2126 * channelLum(c.r) + 0.7152 * channelLum(c.g) + 0.0722 * channelLum(c.b);
  }

  function contrastRatio(a, b) {
    var L1 = relLum(a);
    var L2 = relLum(b);
    var hi = L1 > L2 ? L1 : L2;
    var lo = L1 > L2 ? L2 : L1;
    return (hi + 0.05) / (lo + 0.05);
  }

  function toHex(c) {
    function h(n) {
      var s = Math.max(0, Math.min(255, Math.round(n))).toString(16);
      return s.length === 1 ? '0' + s : s;
    }
    return '#' + h(c.r) + h(c.g) + h(c.b);
  }

  function mixToward(c, target, t) {
    return {
      r: c.r + (target.r - c.r) * t,
      g: c.g + (target.g - c.g) * t,
      b: c.b + (target.b - c.b) * t
    };
  }

  function darkenForWhite(color, minRatio) {
    minRatio = minRatio || 4.5;
    if (contrastRatio(color, WHITE) >= minRatio) return { r: color.r, g: color.g, b: color.b };
    var lo = 0;
    var hi = 1;
    var best = { r: 0, g: 0, b: 0 };
    var i, mid, cand;
    for (i = 0; i < 24; i++) {
      mid = (lo + hi) / 2;
      cand = mixToward(color, BLACK, mid);
      if (contrastRatio(cand, WHITE) >= minRatio) {
        best = cand;
        hi = mid;
      } else {
        lo = mid;
      }
    }
    return best;
  }

  function lightAccent(hex, minRatio, preferred) {
    minRatio = minRatio || 4.5;
    if (preferred) {
      var pref = parseColor(preferred);
      if (pref && contrastRatio(pref, WHITE) >= minRatio) return toHex(pref);
    }
    var c = parseColor(hex);
    if (!c) return '';
    if (contrastRatio(c, WHITE) >= minRatio) return toHex(c);
    return toHex(darkenForWhite(c, minRatio));
  }

  function inkOnAccent(hex) {
    var c = parseColor(hex);
    if (!c) return '#111111';
    return contrastRatio(BLACK, c) >= contrastRatio(WHITE, c) ? '#111111' : '#ffffff';
  }

  function readTheme() {
    try {
      var v = root.localStorage && root.localStorage.getItem(THEME_KEY);
      if (v === 'dark' || v === 'light') return v;
      v = root.localStorage && root.localStorage.getItem(THEME_KEY_LEGACY);
      if (v === 'dark' || v === 'light') return v;
    } catch (e0) {}
    return 'light';
  }

  function paintTheme(theme) {
    if (theme !== 'dark' && theme !== 'light') theme = 'light';
    var html = document.documentElement;
    if (html && html.setAttribute) {
      html.setAttribute('data-subx-shell', '1');
      html.setAttribute('data-theme', theme);
    }
    try {
      if (root.localStorage) {
        root.localStorage.setItem(THEME_KEY, theme);
        root.localStorage.setItem(THEME_KEY_LEGACY, theme);
      }
    } catch (e1) {}
    syncToggle(theme);
    return theme;
  }

  function setTheme(theme) {
    theme = paintTheme(theme);
    applyAccent(readSite());
    return theme;
  }

  function syncToggle(theme) {
    var rootEl = document.querySelector('.subx-theme-toggle');
    if (!rootEl) return;
    var buttons = rootEl.querySelectorAll('[data-theme-set]');
    var i, btn, val;
    for (i = 0; i < buttons.length; i++) {
      btn = buttons[i];
      val = btn.getAttribute('data-theme-set');
      btn.setAttribute('aria-pressed', val === theme ? 'true' : 'false');
    }
  }

  function applyAccent(site) {
    var html = document.documentElement;
    if (!html || !html.style || !html.style.setProperty) return null;
    var theme = (site && site.theme) || {};
    var raw = theme.accent || theme.color || '';
    var explicit = theme.accentLight || theme['accent-light'] || '';
    var darkTok = theme.accentDark || theme['accent-dark'] || raw;
    var lightTok = raw ? lightAccent(raw, 4.5, explicit) : '';
    if (lightTok) html.style.setProperty('--accent-light', lightTok);
    if (darkTok) html.style.setProperty('--accent-dark', parseColor(darkTok) ? toHex(parseColor(darkTok)) : darkTok);
    var mode = (html.getAttribute('data-theme') === 'dark') ? 'dark' : 'light';
    var ink = mode === 'dark' ? (darkTok || raw) : (lightTok || raw);
    if (ink) html.style.setProperty('--accent-ink', ink);
    if (raw) html.style.setProperty('--accent-on', inkOnAccent(raw));
    return { original: raw, light: lightTok, dark: darkTok || raw, ink: ink };
  }

  /* WCAG 2.2 AA landmarks, names and states (Wave 3). Progressive: the room HTML stays
     as stamped and factory.js is untouched; this only adds attributes and a skip link. */
  function roomName() {
    var site = readSite();
    var t = document.querySelector('.sidebar-brand .brand-title');
    return (site && site.name) || (t && (t.textContent || '').replace(/^\s+|\s+$/g, '')) || 'this room';
  }

  function setIf(el, name, val) {
    if (el && el.getAttribute(name) !== val) el.setAttribute(name, val);
  }

  function labelIf(id, text) {
    var el = document.getElementById(id);
    if (!el || el.getAttribute('aria-label') || el.getAttribute('aria-labelledby')) return;
    if (el.id && document.querySelector('label[for="' + el.id + '"]')) return;
    el.setAttribute('aria-label', text);
  }

  function syncTabs() {
    var tabs = document.querySelectorAll('.thoughts-tab');
    var i, t, soon;
    for (i = 0; i < tabs.length; i++) {
      t = tabs[i];
      if (t.getAttribute('role') !== 'tab') t.setAttribute('role', 'tab');
      setIf(t, 'aria-selected', t.classList.contains('active') ? 'true' : 'false');
      soon = t.querySelector('.tab-soon') || t.hasAttribute('data-soon');
      if (soon) setIf(t, 'aria-disabled', 'true');
    }
    var lists = document.querySelectorAll('.thoughts-tabs');
    for (i = 0; i < lists.length; i++) {
      if (lists[i].getAttribute('role') !== 'tablist') lists[i].setAttribute('role', 'tablist');
      if (!lists[i].getAttribute('aria-label')) lists[i].setAttribute('aria-label', 'Feed');
    }
  }

  function hideDecorativeSvgs(scope) {
    var svgs = (scope || document).querySelectorAll('svg:not([aria-hidden]):not([role="img"])');
    var i, s;
    for (i = 0; i < svgs.length; i++) {
      s = svgs[i];
      if (s.getAttribute('aria-label') || s.getAttribute('aria-labelledby') || s.querySelector('title')) continue;
      s.setAttribute('aria-hidden', 'true');
      s.setAttribute('focusable', 'false');
    }
  }

  function nameLinks(scope) {
    var names = (scope || document).querySelectorAll('.post-name-link:not([tabindex])');
    var i;
    for (i = 0; i < names.length; i++) {
      names[i].setAttribute('tabindex', '0');
      names[i].setAttribute('role', 'link');
    }
  }

  /* SC 1.1.1: post photos stamped with alt="" get a description from the photo pack
     metadata (the Wikimedia Commons file title), else from the post title. */
  function altFromSrc(src) {
    var m = /\/commons\/(?:thumb\/)?[0-9a-f]\/[0-9a-f]{2}\/([^\/?#]+)/i.exec(String(src || ''));
    if (!m) return '';
    var t = m[1];
    try { t = decodeURIComponent(t); } catch (e0) {}
    t = t.replace(/\.(jpe?g|png|gif|webp|tiff?|svg)$/i, '').replace(/_/g, ' ');
    t = t.replace(/\s*\(\d{6,}\)\s*$/, '').replace(/^\(\d+\)\s*/, '').replace(/\s+/g, ' ');
    return t.replace(/^\s+|\s+$/g, '').slice(0, 160);
  }

  function fillAlt(scope) {
    var imgs = (scope || document).querySelectorAll('.post-image img[alt=""], .post-image img:not([alt])');
    var i, img, post, alt, head;
    for (i = 0; i < imgs.length; i++) {
      img = imgs[i];
      alt = altFromSrc(img.getAttribute('src') || img.currentSrc);
      if (!alt) {
        post = img.closest ? img.closest('.post') : null;
        head = post && (post.querySelector('.subx-md-title') || post.querySelector('.post-text'));
        alt = head ? 'Photo: ' + (head.textContent || '').replace(/\s+/g, ' ').replace(/^\s+|\s+$/g, '').slice(0, 120) : '';
      }
      if (alt) img.setAttribute('alt', alt);
    }
  }

  var a11yBound = false;
  function a11y() {
    var body = document.body;
    if (!body) return;
    var main = document.querySelector('main') || document.querySelector('.main');
    if (main) {
      if (!main.id) main.id = 'main';
      if (!main.hasAttribute('tabindex')) main.setAttribute('tabindex', '-1');
    }
    if (main && !document.querySelector('.skip-link')) {
      var skip = document.createElement('a');
      skip.className = 'skip-link';
      skip.setAttribute('href', '#' + main.id);
      skip.appendChild(document.createTextNode('Skip to main content'));
      body.insertBefore(skip, body.firstChild);
    }
    var brand = document.querySelector('.sidebar .sidebar-brand');
    if (brand && brand.parentNode && brand.parentNode.nodeName !== 'HEADER' && !brand.closest('header')) {
      var head = document.createElement('header');
      head.className = 'subx-brand-header';
      brand.parentNode.insertBefore(head, brand);
      head.appendChild(brand);
    }
    var title = document.querySelector('.sidebar-brand .brand-title');
    if (title && title.nodeName !== 'H1') {
      setIf(title, 'role', 'heading');
      setIf(title, 'aria-level', '1');
    }
    if (title) {
      var h1s = document.querySelectorAll('h1');
      var i;
      for (i = 0; i < h1s.length; i++) {
        if (h1s[i] !== title && !h1s[i].getAttribute('aria-level')) h1s[i].setAttribute('aria-level', '2');
      }
    }
    var name = roomName();
    labelIf('thoughts-compose-input', 'Write a post in ' + name);
    labelIf('chat-search-input', 'Search chats in ' + name);
    labelIf('explore-search-input', 'Search ' + name);
    labelIf('chat-compose-input', 'Write a message');
    var polls = document.querySelectorAll('.compose-poll-input');
    var j;
    for (j = 0; j < polls.length; j++) {
      if (!polls[j].getAttribute('aria-label')) polls[j].setAttribute('aria-label', 'Poll choice ' + (j + 1));
    }
    syncTabs();
    hideDecorativeSvgs(document);
    nameLinks(document);
    fillAlt(document);
    if (a11yBound) return;
    a11yBound = true;
    document.addEventListener('click', function (ev) {
      var t = ev.target && ev.target.closest ? ev.target.closest('.thoughts-tab') : null;
      if (t) setTimeout(syncTabs, 0);
    }, true);
    document.addEventListener('keydown', function (ev) {
      var t = ev.target;
      if (!t || !t.classList || !t.classList.contains('post-name-link')) return;
      if (ev.key === 'Enter' || ev.key === ' ') {
        ev.preventDefault();
        t.click();
      }
    });
    if (root.MutationObserver) {
      var tabsEl = document.querySelector('.thoughts-tabs');
      if (tabsEl) new root.MutationObserver(syncTabs).observe(tabsEl, { attributes: true, subtree: true, attributeFilter: ['class'] });
    }
  }

  function placeThemeToggle() {
    if (document.querySelector('.subx-theme-toggle')) {
      bindToggle();
      syncToggle(readTheme());
      return;
    }
    var legal = document.querySelector('.sidebar .nav-legal') || document.querySelector('.nav-legal');
    var host = document.createElement('div');
    host.className = 'subx-theme-toggle';
    host.setAttribute('role', 'group');
    host.setAttribute('aria-label', 'Color theme');
    function mk(val, label) {
      var b = document.createElement('button');
      b.type = 'button';
      b.setAttribute('data-theme-set', val);
      b.appendChild(document.createTextNode(label));
      host.appendChild(b);
    }
    mk('light', 'Light');
    mk('dark', 'Dark');
    if (legal && legal.parentNode) legal.parentNode.insertBefore(host, legal);
    else {
      var nav = document.querySelector('.sidebar nav') || document.querySelector('.sidebar');
      if (nav) nav.appendChild(host);
    }
    bindToggle();
    syncToggle(readTheme());
  }

  function bindToggle() {
    var rootEl = document.querySelector('.subx-theme-toggle');
    if (!rootEl || rootEl.getAttribute('data-bound') === '1') return;
    rootEl.setAttribute('data-bound', '1');
    rootEl.addEventListener('click', function (ev) {
      var btn = ev.target;
      while (btn && btn !== rootEl && !(btn.getAttribute && btn.getAttribute('data-theme-set'))) btn = btn.parentNode;
      var val = btn && btn.getAttribute && btn.getAttribute('data-theme-set');
      if (val === 'light' || val === 'dark') setTheme(val);
    });
  }

  function toneOf(site) {
    return 'light';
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
    paintTheme(readTheme());
    applyAccent(site || readSite() || {});
  }

  /* The discover rail legal node only. A feed post that copies the class or
     the data attribute is not this node: it has to sit inside the right rail's
     discover root. IntersectionObserver reports whether Terms and Privacy are
     in the viewport. The fixed bar stays up until both links are. */
  var legalWatchNode = null;
  var legalIO = null;
  var legalRecords = [];
  var legalOn = false;
  var legalQueued = false;
  var legalAgain = false;
  var legalHRetry = false;
  var legalMount = null;
  var legalSize = null;
  var legalSeenAt = 0;
  var legalTimer = null;
  var LEGAL_SETTLE_MS = 1500;

  function linkKind(el) {
    var label = String(el.textContent || '').replace(/^\s+|\s+$/g, '').toLowerCase();
    var href = String(el.getAttribute && el.getAttribute('href') || '').toLowerCase();
    if (label === 'terms' || href.indexOf('/terms') !== -1 || href.indexOf('terms.html') !== -1) return 'terms';
    if (label === 'privacy' || href.indexOf('/privacy') !== -1 || href.indexOf('privacy.html') !== -1) return 'privacy';
    return '';
  }

  function discoverLegalNode() {
    if (!document.querySelectorAll) return null;
    var panels = document.querySelectorAll('.right-panel, #right-panel');
    var i, panel, rootNode, node;
    for (i = 0; i < panels.length; i++) {
      panel = panels[i];
      if (!panel || !panel.querySelector) continue;
      rootNode = panel.querySelector('[data-subx-discover="root"]');
      if (!rootNode || !rootNode.querySelector) continue;
      node = rootNode.querySelector('[data-subx-discover="legal"]');
      if (node) return node;
    }
    return null;
  }

  function legalBothInView() {
    var terms = false;
    var privacy = false;
    var i, rec;
    for (i = 0; i < legalRecords.length; i++) {
      rec = legalRecords[i];
      if (!rec.on) continue;
      if (rec.kind === 'terms') terms = true;
      if (rec.kind === 'privacy') privacy = true;
    }
    return terms && privacy;
  }

  function onLegalEntries(entries) {
    var i, en, j, rec, changed = false;
    for (i = 0; i < entries.length; i++) {
      en = entries[i];
      if (!en || !en.target) continue;
      for (j = 0; j < legalRecords.length; j++) {
        rec = legalRecords[j];
        if (rec.el !== en.target) continue;
        if (rec.on !== !!en.isIntersecting) { rec.on = !!en.isIntersecting; changed = true; }
      }
    }
    if (!changed) return;
    var on = legalBothInView();
    if (on === legalOn) return;
    legalOn = on;
    scheduleLegalApply();
  }

  function watchRailLegal() {
    var node = discoverLegalNode();
    if (node && node.isConnected === false) node = null;
    if (node === legalWatchNode) return;
    if (legalIO && legalIO.disconnect) {
      try { legalIO.disconnect(); } catch (eDisc) {}
    }
    legalIO = null;
    legalWatchNode = node;
    legalRecords = [];
    legalOn = false;
    if (!node || typeof root.IntersectionObserver !== 'function' || !node.querySelectorAll) return;
    var links = node.querySelectorAll('a');
    var i, kind;
    for (i = 0; i < links.length; i++) {
      kind = linkKind(links[i]);
      if (!kind) continue;
      legalRecords.push({ el: links[i], kind: kind, on: false });
    }
    if (!legalRecords.length) return;
    try {
      legalIO = new root.IntersectionObserver(onLegalEntries);
      for (i = 0; i < legalRecords.length; i++) legalIO.observe(legalRecords[i].el);
    } catch (eIO) { legalIO = null; }
  }

  function watchRailMount() {
    try {
      if (legalMount || typeof root.MutationObserver !== 'function' || !document.querySelector) return;
      var panel = document.querySelector('.right-panel') || document.getElementById('right-panel');
      if (!panel) return;
      legalMount = new root.MutationObserver(function () { scheduleLegalApply(); });
      /* Subtree, childList only: room cards are inserted under the discover
         root, not as direct children of the panel. No class or style. */
      legalMount.observe(panel, { childList: true, subtree: true });
      if (!legalSize && typeof root.ResizeObserver === 'function') {
        legalSize = new root.ResizeObserver(function () { scheduleLegalApply(); });
        legalSize.observe(panel);
      }
    } catch (eMount) {}
  }

  function fixedLegalStyle(el) {
    var t = el.textContent || '';
    return t.indexOf('legal-footer') !== -1 && (t.indexOf('2147483000') !== -1 || /position\s*:\s*fixed/.test(t));
  }

  /* Hide the room's fixed footer only while the discover rail's own Terms and
     Privacy links intersect the viewport. The style text stays, so the bar
     comes back when those links leave the screen. Body padding stays 0. */
  /* The observer only schedules this. The decision uses the links' boxes so a
     late rail growth cannot leave the fixed bar hidden after the links have
     left the viewport. One read per frame, not inside the observer callback. */
  function nowMs() {
    try { return Date.now(); } catch (eNow) { return 0; }
  }

  /* The bar stays visible until the rail has had time to finish loading.
     A first-paint intersection must not hide it and then bring it back. */
  function legalSettled() {
    var now = nowMs();
    if (!legalSeenAt) legalSeenAt = now;
    return now - legalSeenAt >= LEGAL_SETTLE_MS;
  }

  function armLegalSettle() {
    if (legalTimer || legalSettled() || typeof root.setTimeout !== 'function') return;
    var left = LEGAL_SETTLE_MS - (nowMs() - legalSeenAt);
    if (left < 0) left = 0;
    legalTimer = root.setTimeout(function () {
      legalTimer = null;
      scheduleLegalApply();
    }, left);
    if (legalTimer && legalTimer.unref) {
      try { legalTimer.unref(); } catch (eUn) {}
    }
  }

  /* Every Terms link and every Privacy link in the discover root must be
     actually visible. A hidden, transparent, or tiny stand-in does not count
     and must not hide the fixed bar. */
  function linkShown(el) {
    if (!el || el.hidden) return false;
    if (typeof root.getComputedStyle !== 'function' || typeof el.getBoundingClientRect !== 'function') return false;
    var st = root.getComputedStyle(el);
    if (!st || st.display === 'none' || st.visibility === 'hidden') return false;
    var op = parseFloat(st.opacity);
    if (!(op > 0)) return false;
    var r = el.getBoundingClientRect();
    if (!r || r.width < 8 || r.height < 8) return false;
    var vh = root.innerHeight || 0;
    var vw = root.innerWidth || 0;
    var iw = Math.min(r.right, vw) - Math.max(r.left, 0);
    var ih = Math.min(r.bottom, vh) - Math.max(r.top, 0);
    return iw >= 8 && ih >= 8;
  }

  function linksStillInView() {
    var node = legalWatchNode;
    if (!node || !node.querySelectorAll) return false;
    var links = node.querySelectorAll('a');
    var terms = 0;
    var termsOk = 0;
    var privacy = 0;
    var privacyOk = 0;
    var i, kind;
    for (i = 0; i < links.length; i++) {
      kind = linkKind(links[i]);
      if (kind === 'terms') { terms++; if (linkShown(links[i])) termsOk++; }
      else if (kind === 'privacy') { privacy++; if (linkShown(links[i])) privacyOk++; }
    }
    return terms > 0 && privacy > 0 && termsOk === terms && privacyOk === privacy;
  }

  function applyLegalFooter() {
    var html = document.documentElement;
    if (!html) return;
    watchRailLegal();
    if (!legalSettled()) {
      legalOn = false;
      armLegalSettle();
    } else if (legalWatchNode) legalOn = linksStillInView();
    var on = !!(legalOn && legalWatchNode);
    if (legalWatchNode && legalWatchNode.setAttribute) {
      /* aria-hidden alone leaves the links focusable, which is a serious
         axe failure. inert removes them from the tab order while the fixed
         bar is the legal footer assistive tech should see. */
      if (on) {
        legalWatchNode.removeAttribute('aria-hidden');
        legalWatchNode.removeAttribute('inert');
      } else {
        legalWatchNode.setAttribute('aria-hidden', 'true');
        legalWatchNode.setAttribute('inert', '');
      }
    }
    if (on) html.setAttribute('data-subx-rail-legal', '1');
    else html.removeAttribute('data-subx-rail-legal');
    var styles = document.querySelectorAll ? document.querySelectorAll('style') : [];
    var i;
    for (i = 0; i < styles.length; i++) {
      if (!fixedLegalStyle(styles[i])) continue;
      styles[i].disabled = !!on;
    }
    var foot = document.querySelector ? document.querySelector('footer.legal-footer, .legal-footer') : null;
    if (document.body && document.body.style) document.body.style.paddingBottom = '';
    if (foot) {
      if (on) {
        foot.classList.add('subx-legal-static');
        foot.style.position = 'static';
        foot.style.zIndex = 'auto';
      } else {
        foot.classList.remove('subx-legal-static');
        if (foot.style.position === 'static') foot.style.position = '';
        if (foot.style.zIndex === 'auto') foot.style.zIndex = '';
      }
    }
    var next = '0px';
    if (on) legalHRetry = false;
    if (!on && foot && typeof root.getComputedStyle === 'function' && typeof foot.getBoundingClientRect === 'function') {
      var fst = root.getComputedStyle(foot);
      /* Only a real fixed bar. A static footer stretched by the flex row is
         hundreds of pixels tall and must not become feed padding. */
      if (fst && fst.position === 'fixed' && fst.display !== 'none') {
        var fr = foot.getBoundingClientRect();
        if (fr && fr.height > 1 && fr.height < 160) next = Math.ceil(fr.height) + 'px';
      }
      if (next === '0px') {
        var prevH = html.style ? html.style.getPropertyValue('--subx-legal-footer-h') : '';
        if (prevH && prevH !== '0px') next = prevH;
        else if (!legalHRetry) { legalHRetry = true; legalAgain = true; }
      } else legalHRetry = false;
    }
    if (html.style && html.style.getPropertyValue('--subx-legal-footer-h') !== next) {
      html.style.setProperty('--subx-legal-footer-h', next);
    }
  }

  function scheduleLegalApply() {
    if (legalQueued) { legalAgain = true; return; }
    legalQueued = true;
    var raf = root.requestAnimationFrame;
    function run() {
      try { applyLegalFooter(); } catch (eApply) {}
      legalQueued = false;
      if (legalAgain) { legalAgain = false; scheduleLegalApply(); }
    }
    if (typeof raf !== 'function') { run(); return; }
    raf.call(root, function () { run(); });
  }

  function syncLegalFooter() {
    try { watchRailMount(); scheduleLegalApply(); } catch (eLeg) {}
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
    try { bindTopChrome(); } catch (eChromeBoot) {}
    applyTone(readSite());
    syncLegalFooter();
    placeThemeToggle();
    linkShellCss();
    enhance(document);
    try { a11y(); } catch (eA11y) {}
    if (mo || !root.MutationObserver) return;
    mo = new MutationObserver(function () {
      enhance(document);
      try { hideDecorativeSvgs(document); nameLinks(document); fillAlt(document); } catch (eA) {}
    });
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
    contrastRatio: contrastRatio,
    lightAccent: lightAccent,
    inkOnAccent: inkOnAccent,
    parseColor: parseColor,
    toHex: toHex,
    readTheme: readTheme,
    setTheme: setTheme,
    applyAccent: applyAccent,
    a11y: a11y,
    altFromSrc: altFromSrc,
    boot: boot,
    syncTopChrome: syncTopChrome,
    syncLegalFooter: syncLegalFooter
  };
  root.SubxMd = api;

  if (document && (document.readyState === 'complete' || document.readyState === 'interactive')) {
    try { boot(); } catch (eBoot) {}
  } else if (document && document.addEventListener) {
    document.addEventListener('DOMContentLoaded', function () { try { boot(); } catch (e2) {} });
  }
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this));
