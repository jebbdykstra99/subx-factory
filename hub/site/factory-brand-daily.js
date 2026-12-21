(function () {
  "use strict";

  var MANIFEST_URL = "/assets/brand/daily/manifest.ship.json?v=3a31e2dad7";
  var ID_RE = /^[a-z0-9-]{1,40}$/;
  var SHA_RE = /^[0-9a-f]{10,64}$/;
  var DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;
  var DEFAULT_TZ = "US/Mountain";
  var DEFAULT_FALLBACK = "e01-soft-almond";
  var MAX_NAME_LEN = 40;

  var els = document.querySelectorAll("[data-cat-logo]");
  if (!els || !els.length) return;
  if (MANIFEST_URL.indexOf("/assets/brand/daily/manifest.ship.json") !== 0) return;

  function parseUtcDay(isoDate) {
    var m = DATE_RE.exec(isoDate);
    if (!m) return null;
    var y = Number(m[1]);
    var mo = Number(m[2]);
    var d = Number(m[3]);
    if (!y || mo < 1 || mo > 12 || d < 1 || d > 31) return null;
    return Math.floor(Date.UTC(y, mo - 1, d) / 86400000);
  }

  function todayUtcDayInTz(tz, now) {
    var fmt = new Intl.DateTimeFormat("en-US", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit"
    });
    var parts = fmt.formatToParts(now);
    var y = 0;
    var mo = 0;
    var d = 0;
    for (var i = 0; i < parts.length; i++) {
      if (parts[i].type === "year") y = Number(parts[i].value);
      else if (parts[i].type === "month") mo = Number(parts[i].value);
      else if (parts[i].type === "day") d = Number(parts[i].value);
    }
    if (!y || mo < 1 || mo > 12 || d < 1 || d > 31) return null;
    return Math.floor(Date.UTC(y, mo - 1, d) / 86400000);
  }

  function pickEntry(data, now) {
    if (!data || !Array.isArray(data.rotation) || !data.rotation.length) return null;
    if (typeof data.start !== "string") return null;
    var startDay = parseUtcDay(data.start);
    if (startDay === null) return null;
    var tz = DEFAULT_TZ;
    var todayDay = todayUtcDayInTz(tz, now);
    if (todayDay === null) return null;
    var len = data.rotation.length;
    var diff = todayDay - startDay;
    var idx = ((diff % len) + len) % len;
    var entry = data.rotation[idx];
    if (!entry || typeof entry.id !== "string" || !ID_RE.test(entry.id)) return null;
    if (typeof entry.svg_sha256 !== "string" || !SHA_RE.test(entry.svg_sha256)) return null;
    var inList = false;
    for (var i = 0; i < len; i++) {
      if (data.rotation[i] && data.rotation[i].id === entry.id) {
        inList = true;
        break;
      }
    }
    if (!inList) return null;
    return entry;
  }

  function formatTitle(name) {
    if (typeof name !== "string") return "";
    var clean = name.replace(/[\r\n\t]+/g, " ").trim().slice(0, MAX_NAME_LEN);
    return clean ? "Today's cat: " + clean : "";
  }

  function applyMask(url, titleText) {
    var cssUrl = 'url("' + url + '")';
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      el.style.webkitMaskImage = cssUrl;
      el.style.maskImage = cssUrl;
      if (titleText) el.setAttribute("title", titleText);
    }
  }

  try {
    if (typeof fetch !== "function" || typeof Image !== "function") return;
    fetch(MANIFEST_URL, { credentials: "same-origin" })
      .then(function (res) {
        if (!res || !res.ok) return null;
        return res.json();
      })
      .then(function (data) {
        if (!data) return;
        var entry = pickEntry(data, new Date());
        if (!entry) return;
        var fallback = typeof data.fallback === "string" && ID_RE.test(data.fallback)
          ? data.fallback
          : DEFAULT_FALLBACK;
        if (entry.id === fallback) return;
        var url = "/assets/brand/daily/" + entry.id + "/cat.svg?v=" + entry.svg_sha256.slice(0, 10);
        var titleText = formatTitle(entry.name);
        var preloader = new Image();
        preloader.onload = function () {
          applyMask(url, titleText);
        };
        preloader.onerror = function () {};
        preloader.src = url;
      })
      .catch(function () {});
  } catch (e) {}
})();
