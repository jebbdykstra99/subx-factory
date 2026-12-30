#!/usr/bin/env python3
"""Tests for the subx.it hub daily cat logo rotation (31-cat pool: 28-cat FILE_LIST_v2 wave + Week 6 c25-top-hat, c26-waving-paw, c27-cool-shades)."""
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EXPECTED_MANIFEST_MD5 = "fe59703e0cfff51544d02706d9994342"
EXPECTED_MANIFEST_SHA256 = "a578853495cb88bba628174f2b44d0487946589d40a7ecdd977afbc13c8d603e"
EXPECTED_IDS = [
    "e01-soft-almond",
    "e05-big-round-highlight",
    "e06-round-dot",
    "e07-tall-oval",
    "e08-happy-arcs",
    "e10-happy-dome",
    "e13-tall-oval-catchlight",
    "e14-soft-square",
    "c01-whiskers",
    "c03-flop-ear-right",
    "c04-soft-ears",
    "c05-wink",
    "c06-sleepy",
    "c07-heart-sparkle",
    "c08-star-sparkle",
    "c09-monocle",
    "c10-bow-tie",
    "c11-knit-hat",
    "c12-speed-streaks",
    "c13-head-tilt",
    "c16-inner-ears",
    "c17-reading-glasses",
    "c18-cheek-ruff",
    "c20-halo",
    "c21-star-eyes",
    "c22-crown",
    "c23-earmuffs",
    "c24-heart-eyes",
    "c25-top-hat",
    "c26-waving-paw",
    "c27-cool-shades",
]

ID_RE = re.compile(r"^[a-z0-9-]{1,40}$")
FORBIDDEN_SVG_RE = re.compile(r"<script|on\w+\s*=|foreignObject|href|url\(|<style", re.I)

UNCHANGED_SHA256 = {
    "hub/site/assets/brand/cat-favicon.svg": "028f61276b582623f0101c27174883fdc792b9860149e2337164cf49a38ac3b4",
    "hub/site/assets/brand/cat-16.png": "1e5653b0e62515a4f1dd3fbafc4dc0e89c338c6cac6b35895a74b9f0c34af811",
    "hub/site/assets/brand/cat-16-dark.png": "47d4f1ea332c440d90a2e6bde59420986a0d81b205a6b5f87be7d83109f2f151",
    "hub/site/assets/brand/cat-mask.png": "53f864bd7ae717ce35e901f3ed4cd98a5f8e04df8a15ff9a5c5cb02e1c7abd32",
    "hub/site/og.png": "83a9d9e7a98105b89e012cae0fae22f23cbe834e0969d652c12a308583e21303",
    "brand/brand.json": "ee71ae516c104b4bc5eefbd04a5128721cb7f32c3a931a6fd2464af72fdec96e",
    "hub/firebase.json": "a9b5395e8becde3cadd0583ae4da5e3fda2a73110985bc5230cf34f966c6bb4c",  # same-origin auth + /t/** no-cache + privacy predeploy check
}


def p(*parts):
    return os.path.join(ROOT, *parts)


def read_bytes(*parts):
    with open(p(*parts), "rb") as f:
        return f.read()


def read_text(*parts):
    with open(p(*parts), "r", encoding="utf-8") as f:
        return f.read()


def test_manifest_and_assets():
    src_raw = read_bytes("hub", "src", "assets", "brand", "daily", "manifest.ship.json")
    site_raw = read_bytes("hub", "site", "assets", "brand", "daily", "manifest.ship.json")
    assert src_raw == site_raw, "src and site manifest.ship.json differ"
    assert hashlib.md5(src_raw).hexdigest() == EXPECTED_MANIFEST_MD5, "manifest.ship.json md5 mismatch"
    assert hashlib.sha256(src_raw).hexdigest() == EXPECTED_MANIFEST_SHA256, "manifest.ship.json sha256 mismatch"

    m = json.loads(src_raw.decode("utf-8"))
    assert m.get("start") == "2026-11-20", f"unexpected start: {m.get('start')}"
    assert m.get("timezone") == "America/Denver", f"unexpected timezone: {m.get('timezone')}"
    assert m.get("fallback") == "e01-soft-almond", f"unexpected fallback: {m.get('fallback')}"

    rot = m.get("rotation")
    assert isinstance(rot, list) and len(rot) == 31, f"expected 31 rotation entries, got {len(rot)}"
    ids = [r["id"] for r in rot]
    assert ids == EXPECTED_IDS, f"rotation id list mismatch: {ids}"

    for r in rot:
        vid = r["id"]
        assert ID_RE.match(vid), f"invalid id: {vid}"
        src_svg = read_bytes("hub", "src", "assets", "brand", "daily", vid, "cat.svg")
        site_svg = read_bytes("hub", "site", "assets", "brand", "daily", vid, "cat.svg")
        assert src_svg == site_svg, f"src/site SVG mismatch for {vid}"
        assert hashlib.sha256(src_svg).hexdigest() == r["svg_sha256"], f"SVG sha256 mismatch for {vid}"
        assert len(src_svg) < 6144, f"SVG too large for {vid}: {len(src_svg)} B"
        text = src_svg.decode("utf-8")
        assert not FORBIDDEN_SVG_RE.search(text), f"forbidden SVG content in {vid}"

    # No daily PNGs and no src/ directories
    for base in (p("hub", "src", "assets", "brand", "daily"), p("hub", "site", "assets", "brand", "daily")):
        for dirpath, dirnames, filenames in os.walk(base):
            assert "src" not in dirnames, f"unexpected src/ directory under {dirpath}"
            for fn in filenames:
                assert not fn.lower().endswith(".png"), f"unexpected daily PNG: {os.path.join(dirpath, fn)}"

    # PROVENANCE.json exists in src, NOT in site
    prov_path = p("hub", "src", "assets", "brand", "daily", "PROVENANCE.json")
    assert os.path.isfile(prov_path), "missing hub/src/assets/brand/daily/PROVENANCE.json"
    assert not os.path.exists(p("hub", "site", "assets", "brand", "daily", "PROVENANCE.json")), (
        "PROVENANCE.json should not be deployed to hub/site"
    )
    prov = json.loads(read_text("hub", "src", "assets", "brand", "daily", "PROVENANCE.json"))
    assert len(prov["records"]) == 31, "PROVENANCE.json must have 31 records"
    by_id = {rec["id"]: rec for rec in prov["records"]}
    for r in rot:
        rec = by_id[r["id"]]
        assert rec["sha256"] == r["svg_sha256"], f"PROVENANCE sha256 mismatch for {r['id']}"
        assert rec["license"] == "original SubX work", f"unexpected license for {r['id']}"
        assert "No trademark clearance is implied" in rec["trademark_notice"]


def test_unchanged_invariants():
    for rel, expected in UNCHANGED_SHA256.items():
        actual = hashlib.sha256(read_bytes(*rel.split("/"))).hexdigest()
        assert actual == expected, f"unchanged file drifted: {rel} ({actual} != {expected})"

    # factory.js strictly under 255000 B
    fjs_size = os.path.getsize(p("factory", "factory.js"))
    assert fjs_size <= 255000, f"factory/factory.js exceeds 255000 B: {fjs_size}"

    # CSS box sizes remain 52px and 28px; E01 mask rule intact
    styles = read_text("hub", "src", "templates", "styles.css")
    assert re.search(r"\.brand-icon\s*\{[^}]*width:\s*52px;\s*height:\s*52px;", styles, re.S), (
        ".brand-icon must remain 52px x 52px"
    )
    assert 'mask-image: url("{{asset:brand.logo.publicMask}}");' in styles, (
        "E01 mask-image rule must remain in styles.css"
    )
    idx_tpl = read_text("hub", "src", "templates", "index.html")
    assert re.search(r"body\.hub-home\s+\.hub-page-cat\.brand-icon\s*\{[^}]*width:\s*28px;\s*height:\s*28px;", idx_tpl, re.S), (
        "header cat must remain 28px x 28px"
    )


def test_dom_hooks_and_scripts():
    site_index = read_text("hub", "site", "index.html")
    matches = re.findall(r"data-cat-logo", site_index)
    assert len(matches) == 2, f"expected exactly 2 data-cat-logo in hub/site/index.html, found {len(matches)}"
    assert '<img class="brand-icon" data-cat-logo alt="SubX" width="36" height="36"' in site_index
    assert '<span class="brand-icon hub-page-cat" data-cat-logo aria-hidden="true"></span>' in site_index

    # No other HTML file in hub/site may contain data-cat-logo (including partners & topic rooms)
    for dirpath, _, filenames in os.walk(p("hub", "site")):
        for fn in filenames:
            if not fn.endswith(".html"):
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, p("hub", "site"))
            if rel == "index.html":
                continue
            txt = open(full, "r", encoding="utf-8").read()
            assert "data-cat-logo" not in txt, f"unexpected data-cat-logo in hub/site/{rel}"

    # Partner room (usserviceanimals) page must not have data-cat-logo
    ussa = read_text("hub", "src", "partners", "usserviceanimals", "index.html")
    assert "data-cat-logo" not in ussa, "partner room (usserviceanimals) page must not carry data-cat-logo"

    # scripts.html has asset-tagged defer add-on and no inline script
    scripts_src = read_text("hub", "src", "partials", "scripts.html")
    assert "factory-brand-daily.js" not in scripts_src, "add-on must not live in the shared scripts partial (topic rooms)"
    idx_src = read_text("hub", "src", "templates", "index.html")
    assert '<!--if:hub-->\n<script src="{{asset:/factory-brand-daily.js}}" defer></script>\n<!--/if:hub-->' in idx_src
    for m in re.finditer(r"<script([^>]*)>(.*?)</script>", scripts_src, re.S | re.I):
        assert "src=" in m.group(1), f"inline script found in scripts.html: {m.group(0)}"
        assert m.group(2).strip() == "", f"non-empty script body in scripts.html: {m.group(0)}"

    # Rendered index.html has versioned add-on script tag
    assert re.search(r'<script src="/factory-brand-daily\.js\?v=[0-9a-f]{10}" defer></script>', site_index), (
        "hub/site/index.html missing stamped factory-brand-daily.js script tag"
    )
    # Rendered add-on has stamped manifest URL
    addon = read_text("hub", "site", "factory-brand-daily.js")
    assert f'/assets/brand/daily/manifest.ship.json?v={EXPECTED_MANIFEST_SHA256[:10]}' in addon
    assert "innerHTML" not in addon, "add-on must not use innerHTML"


def test_runtime_behavior_in_node():
    addon_path = p("hub", "site", "factory-brand-daily.js")
    manifest_path = p("hub", "site", "assets", "brand", "daily", "manifest.ship.json")
    js_test = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const addonCode = fs.readFileSync(process.argv[1], "utf8");
const manifest = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));

function makeEl() {
  const attrs = {};
  return {
    style: {},
    attrs,
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k]; }
  };
}

async function runCase({ nowIso, manifestOverride, fetchFail, httpStatus = 200, jsonFail, imgError, skipOnload }) {
  const els = [makeEl(), makeEl()];
  let fetchedUrl = null;
  let preloadedSrc = null;
  let imgInstance = null;
  const RealDate = Date;

  class FakeDate extends RealDate {
    constructor(...args) {
      if (args.length === 0) super(nowIso);
      else super(...args);
    }
    static now() { return new RealDate(nowIso).getTime(); }
  }

  class FakeImage {
    constructor() {
      this._src = "";
      this.onload = null;
      this.onerror = null;
      imgInstance = this;
    }
    set src(v) {
      this._src = v;
      preloadedSrc = v;
    }
    get src() { return this._src; }
  }

  const sandbox = {
    Date: FakeDate,
    Intl,
    Math,
    Number,
    Array,
    RegExp,
    Image: FakeImage,
    document: {
      querySelectorAll(sel) {
        assert.strictEqual(sel, "[data-cat-logo]");
        return els;
      }
    },
    fetch(url, opts) {
      fetchedUrl = url;
      assert.strictEqual(opts && opts.credentials, "same-origin");
      if (fetchFail) return Promise.reject(new Error("network fail"));
      return Promise.resolve({
        ok: httpStatus >= 200 && httpStatus < 300,
        status: httpStatus,
        json() {
          if (jsonFail) return Promise.reject(new SyntaxError("bad json"));
          return Promise.resolve(manifestOverride !== undefined ? manifestOverride : manifest);
        }
      });
    }
  };

  vm.runInNewContext(addonCode, sandbox);
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));

  const beforeLoadMasks = els.map(e => ({ m: e.style.maskImage, w: e.style.webkitMaskImage }));

  if (imgInstance && !skipOnload) {
    if (imgError && typeof imgInstance.onerror === "function") imgInstance.onerror();
    else if (!imgError && typeof imgInstance.onload === "function") imgInstance.onload();
  }

  return { els, fetchedUrl, preloadedSrc, beforeLoadMasks };
}

(async () => {
  // 1. Nov 20, 2026 (America/Denver) -> index 0 = e01-soft-almond (fallback) -> leaves E01 untouched
  const r0 = await runCase({ nowIso: "2026-11-20T18:00:00Z" });
  assert.ok(r0.fetchedUrl.startsWith("/assets/brand/daily/manifest.ship.json?v="));
  assert.strictEqual(r0.preloadedSrc, null, "fallback E01 should not swap mask");
  assert.strictEqual(r0.els[0].style.maskImage, undefined);

  // 2. Nov 21, 2026 (America/Denver) -> index 1 = e05-big-round-highlight
  const r1 = await runCase({ nowIso: "2026-11-21T18:00:00Z" });
  const e1 = manifest.rotation[1];
  const expectedUrl1 = "/assets/brand/daily/" + e1.id + "/cat.svg?v=" + e1.svg_sha256.slice(0, 10);
  assert.strictEqual(r1.preloadedSrc, expectedUrl1);
  // Must NOT set mask before preload onload fires
  assert.strictEqual(r1.beforeLoadMasks[0].m, undefined);
  assert.strictEqual(r1.beforeLoadMasks[0].w, undefined);
  // After onload, both maskImage and webkitMaskImage are set on both elements
  for (const el of r1.els) {
    assert.strictEqual(el.style.maskImage, 'url("' + expectedUrl1 + '")');
    assert.strictEqual(el.style.webkitMaskImage, 'url("' + expectedUrl1 + '")');
    assert.strictEqual(el.attrs.title, "Today's cat: " + e1.name);
  }

  // 3. Full 31-day cycle (Nov 20 + 0..30) hits all 31 ids in order, including Week 5 c22/c23/c24 and Week 6 c25/c26/c27, and wraps on day 31
  for (let d = 0; d <= 31; d++) {
    const dt = new Date(Date.UTC(2026, 10, 20 + d, 19, 0, 0));
    const r = await runCase({ nowIso: dt.toISOString() });
    const entry = manifest.rotation[d % 31];
    if (entry.id === "e01-soft-almond") {
      assert.strictEqual(r.preloadedSrc, null, "day " + d + " should stay on fallback");
    } else {
      assert.strictEqual(
        r.preloadedSrc,
        "/assets/brand/daily/" + entry.id + "/cat.svg?v=" + entry.svg_sha256.slice(0, 10),
        "day " + d + " mismatch"
      );
    }
  }

  // 4. DST spring-forward (2027-03-14 in America/Denver) and fall-back (2027-11-07) step by 1 per calendar day
  const dstPairs = [
    ["2027-03-13T19:00:00Z", "2027-03-14T19:00:00Z", "2027-03-15T19:00:00Z"],
    ["2027-11-06T19:00:00Z", "2027-11-07T19:00:00Z", "2027-11-08T19:00:00Z"],
  ];
  for (const [d1, d2, d3] of dstPairs) {
    const getIdx = async (iso) => {
      const r = await runCase({ nowIso: iso });
      if (!r.preloadedSrc) return 0;
      const m = r.preloadedSrc.match(/\/assets\/brand\/daily\/([^/]+)\/cat\.svg/);
      return manifest.rotation.findIndex(x => x.id === m[1]);
    };
    const i1 = await getIdx(d1), i2 = await getIdx(d2), i3 = await getIdx(d3);
    assert.strictEqual((i1 + 1) % 31, i2, "DST step1 failed for " + d1 + "->" + d2);
    assert.strictEqual((i2 + 1) % 31, i3, "DST step2 failed for " + d2 + "->" + d3);
  }

  // 5. Poisoned rotation[].svg URL is ignored; long name is capped at 40 chars
  const poisoned = JSON.parse(JSON.stringify(manifest));
  poisoned.rotation[1].svg = "https://evil.example/payload.svg";
  poisoned.rotation[1].name = "A".repeat(80);
  const rp = await runCase({ nowIso: "2026-11-21T18:00:00Z", manifestOverride: poisoned });
  assert.strictEqual(rp.preloadedSrc, expectedUrl1);
  assert.strictEqual(rp.els[0].attrs.title, "Today's cat: " + "A".repeat(40));

  // 6. Failure modes leave E01 untouched
  for (const failOpts of [
    { nowIso: "2026-11-21T18:00:00Z", fetchFail: true },
    { nowIso: "2026-11-21T18:00:00Z", httpStatus: 500 },
    { nowIso: "2026-11-21T18:00:00Z", jsonFail: true },
    { nowIso: "2026-11-21T18:00:00Z", imgError: true },
  ]) {
    const rf = await runCase(failOpts);
    assert.strictEqual(rf.els[0].style.maskImage, undefined);
    assert.strictEqual(rf.els[0].style.webkitMaskImage, undefined);
  }

  // 7. Bad id regex leaves E01 untouched
  const badId = JSON.parse(JSON.stringify(manifest));
  badId.rotation[1].id = "../evil";
  const rBad = await runCase({ nowIso: "2026-11-21T18:00:00Z", manifestOverride: badId });
  assert.strictEqual(rBad.preloadedSrc, null);
  assert.strictEqual(rBad.els[0].style.maskImage, undefined);

  console.log("node runtime checks: OK (7 scenarios, full 31-day cycle + DST)");
})().catch(err => {
  console.error(err);
  process.exit(1);
});
"""
    res = subprocess.run(["node", "-e", js_test, addon_path, manifest_path], capture_output=True, text=True)
    assert res.returncode == 0, f"node runtime test failed:\n{res.stdout}\n{res.stderr}"


def test_topic_rooms_untouched():
    """Samwise (K1 scope gate): the daily cat add-on is hub-only; no topic-room file may reference it."""
    tdir = p("hub", "site", "t")
    bad = []
    for root, _, files in os.walk(tdir):
        for name in files:
            fp = os.path.join(root, name)
            with open(fp, "rb") as f:
                data = f.read()
            if b"factory-brand-daily.js" in data or b"data-cat-logo" in data:
                bad.append(os.path.relpath(fp, ROOT))
    assert not bad, "hub-only cat rotation leaked into topic rooms: %s" % bad
    hub = read_text("hub", "site", "index.html")
    assert "factory-brand-daily.js" in hub, "hub home must still load factory-brand-daily.js"


if __name__ == "__main__":
    test_manifest_and_assets()
    test_unchanged_invariants()
    test_dom_hooks_and_scripts()
    test_runtime_behavior_in_node()
    test_topic_rooms_untouched()
    print("hub_cat_rotation.test.py: ALL CHECKS PASSED (31 cats, manifest, SVGs, DOM, CSS, invariants, Node runtime)")
