/* Light is the default. Dark is optional. No stored value means light.
   Does not read prefers-color-scheme. The choice stays in this browser under
   subx_theme (and the older subx-hub-theme key). Nothing is sent. */
(function () {
  var KEY = 'subx_theme';
  var LEGACY = 'subx-hub-theme';
  var WHITE = { r: 255, g: 255, b: 255 };
  var BLACK = { r: 0, g: 0, b: 0 };

  function parseColor(v) {
    if (!v) return null;
    var s = String(v).replace(/^\s+|\s+$/g, '');
    var m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(s);
    if (!m) return null;
    var h = m[1];
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    return { r: parseInt(h.slice(0, 2), 16), g: parseInt(h.slice(2, 4), 16), b: parseInt(h.slice(4, 6), 16) };
  }
  function channelLum(v) {
    var s = v / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  }
  function relLum(c) {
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
  function darkenForWhite(color, minRatio) {
    if (contrastRatio(color, WHITE) >= minRatio) return color;
    var lo = 0, hi = 1, best = BLACK, i, mid, cand;
    for (i = 0; i < 24; i++) {
      mid = (lo + hi) / 2;
      cand = {
        r: color.r + (BLACK.r - color.r) * mid,
        g: color.g + (BLACK.g - color.g) * mid,
        b: color.b + (BLACK.b - color.b) * mid
      };
      if (contrastRatio(cand, WHITE) >= minRatio) { best = cand; hi = mid; }
      else lo = mid;
    }
    return best;
  }
  function lightAccent(hex) {
    var c = parseColor(hex);
    if (!c) return '';
    if (contrastRatio(c, WHITE) >= 4.5) return toHex(c);
    return toHex(darkenForWhite(c, 4.5));
  }

  function read() {
    try {
      var v = window.localStorage.getItem(KEY);
      if (v === 'dark' || v === 'light') return v;
      v = window.localStorage.getItem(LEGACY);
      if (v === 'dark' || v === 'light') return v;
    } catch (e) {}
    return 'light';
  }
  function write(theme) {
    try {
      window.localStorage.setItem(KEY, theme);
      window.localStorage.setItem(LEGACY, theme);
    } catch (e) {}
  }
  function group() {
    return document.querySelector('.hub-theme-toggle-group') || document.getElementById('hub-theme-toggle');
  }
  function sync(theme) {
    var root = group();
    if (!root) return;
    var buttons = root.querySelectorAll('[data-theme-set]');
    var i, btn;
    if (buttons.length) {
      for (i = 0; i < buttons.length; i++) {
        btn = buttons[i];
        btn.setAttribute('aria-pressed', btn.getAttribute('data-theme-set') === theme ? 'true' : 'false');
      }
    } else if (root.getAttribute) {
      root.setAttribute('aria-pressed', theme === 'dark' ? 'true' : 'false');
    }
  }
  function applyAccent(theme) {
    var html = document.documentElement;
    if (!html || !html.style || !html.style.setProperty) return;
    var raw = '';
    try {
      raw = (window.getComputedStyle && getComputedStyle(html).getPropertyValue('--accent')) || '';
    } catch (e0) {}
    raw = String(raw || '').replace(/^\s+|\s+$/g, '') || '#1d9bf0';
    var light = lightAccent(raw);
    if (light) html.style.setProperty('--accent-light', light);
    var ink = theme === 'dark' ? raw : light;
    if (ink) html.style.setProperty('--accent-ink', ink);
  }
  function paint(theme) {
    if (theme !== 'dark' && theme !== 'light') theme = 'light';
    document.documentElement.setAttribute('data-hub-theme', theme);
    document.documentElement.setAttribute('data-theme', theme);
    applyAccent(theme);
    sync(theme);
  }
  function setTheme(theme) {
    if (theme !== 'dark' && theme !== 'light') theme = 'light';
    write(theme);
    paint(theme);
  }
  function placeToggle() {
    if (group()) return;
    var host = document.createElement('div');
    host.className = 'hub-theme-toggle-group';
    host.setAttribute('role', 'group');
    host.setAttribute('aria-label', 'Color theme');
    host.id = 'hub-theme-toggle';
    function mk(val, label) {
      var b = document.createElement('button');
      b.type = 'button';
      b.setAttribute('data-theme-set', val);
      b.appendChild(document.createTextNode(label));
      host.appendChild(b);
    }
    mk('light', 'Light');
    mk('dark', 'Dark');
    var legal = document.querySelector('.sidebar .nav-legal') || document.querySelector('.nav-legal');
    if (legal && legal.parentNode) legal.parentNode.insertBefore(host, legal);
    else {
      var foot = document.querySelector('footer.legal-footer');
      if (foot && foot.parentNode) foot.parentNode.insertBefore(host, foot);
      else if (document.body) document.body.appendChild(host);
    }
  }
  function bind() {
    placeToggle();
    var root = group();
    if (!root || root.getAttribute('data-bound') === '1') {
      paint(read());
      return;
    }
    root.setAttribute('data-bound', '1');
    paint(read());
    root.addEventListener('click', function (ev) {
      var btn = ev.target;
      while (btn && btn !== root && !(btn.getAttribute && btn.getAttribute('data-theme-set'))) btn = btn.parentNode;
      var val = btn && btn.getAttribute && btn.getAttribute('data-theme-set');
      if (val === 'light' || val === 'dark') {
        setTheme(val);
        return;
      }
      if (!root.querySelector('[data-theme-set]')) {
        setTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
      }
    });
  }
  paint(read());
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bind);
  else bind();
  window.subxSetHubTheme = setTheme;
})();
