#!/usr/bin/env python3
"""SubX cat link (ensureSubxCat in factory/factory.js, built from the CAT string in build/rebuild.sh).

The small SubX cat in the phone header and the sidebar is a one-tap link to https://subx.it:
44x44 target, visible focus ring, no hover flash, and nothing can sit on top of it. On phone widths
the cat is fixed beside the hamburger and re-measured on resize, orientation change, load and when a
fixed top banner (.preview-banner, e.g. #kill-banner) appears or changes height, so it always sits
below the banner. Static checks always run; the DOM checks need Chrome (CHROME_BIN, google-chrome or
chromium) plus puppeteer-core from node_modules and are skipped, loudly, when they are missing.
"""
import json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACTORY = os.path.join(ROOT, 'factory', 'factory.js')
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


src = open(FACTORY, encoding='utf-8').read()
lines = [l for l in src.split('\n') if l.startswith('  function ensureSubxCat(){')]
ok(len(lines) == 1, 'factory.js has exactly one ensureSubxCat()')
fn = lines[0].strip() if lines else ''

ok("a.href='https://subx.it/'" in fn, 'cat links to https://subx.it/')
ok("aria-label','SubX home'" in fn, 'cat has an accessible name')
ok('width:44px;height:44px' in fn, 'cat target is 44x44')
ok('outline:none' not in fn and 'outline:0' not in fn, 'cat keeps the shell focus ring (html[data-subx-shell] :focus-visible, 2px solid --focus-ring)')
ok('-webkit-tap-highlight-color:transparent' in fn and 'transition:none' in fn, 'no tap or hover flash')
ok('touch-action:manipulation' in fn, 'touch-action manipulation (no double-tap delay)')
ok("querySelectorAll('.preview-banner')" in fn and 'getBoundingClientRect' in fn, 'cat clears the fixed top banner')
ok('ResizeObserver' in fn and 'MutationObserver' in fn and "'orientationchange'" in fn, 'cat is re-measured on layout changes')
ok('document.body.appendChild(a)' in fn and 'a.parentNode!=document.body' in fn, 'cat is only re-parented when needed (keeps focus)')
size = os.path.getsize(FACTORY)
ok(size <= 255000, 'core factory.js is within its 255000 B budget (%d B)' % size)

# DOM checks in headless Chrome against the real function text.
chrome = os.environ.get('CHROME_BIN') or shutil.which('google-chrome') or shutil.which('chromium') or shutil.which('chromium-browser')
pup = os.path.join(ROOT, 'node_modules', 'puppeteer-core', 'lib', 'esm', 'puppeteer', 'puppeteer-core.js')
if not (chrome and os.path.exists(pup) and shutil.which('node')):
    print('skip DOM checks: Chrome, node or puppeteer-core not found')
else:
    html = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><body style="margin:0">
<button id=hamburger style="position:fixed;top:40px;left:14px;width:42px;height:44px;z-index:500">=</button>
<style>@media(min-width:901px){.sidebar{left:0!important}}</style><aside class=sidebar style="position:fixed;left:-300px;width:300px;top:100px"><div class=sidebar-brand><a class=brand-mark href=/>R</a></div></aside>
<nav class=race-strip style="padding:60px 0 0 8px">strip</nav>
<script>var MOBILE_NAV_MQ=900;function addCss(id,c){var s=document.createElement('style');s.id=id;s.textContent=c;document.head.appendChild(s)}
%s
ensureSubxCat();</script>""" % fn
    js = r"""
import puppeteer from %s;
const b = await puppeteer.launch({executablePath: %s, args: ['--no-sandbox'], headless: 'new'});
const out = [];
const raf = (p) => p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
const probe = (p) => p.evaluate(() => {
  const a = document.querySelector('.subx-cat-link'), r = a.getBoundingClientRect();
  const e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2), c = getComputedStyle(a);
  return {w: r.width, h: r.height, top: r.top, href: a.href, hit: a.contains(e), pos: c.position, fixed: a.parentNode === document.body};
});
for (const w of [320, 375, 390, 1280]) {
  const p = await b.newPage();
  await p.setViewport({width: w, height: 800, isMobile: w < 600, hasTouch: w < 600});
  await p.goto('file://%s');
  await raf(p);
  const base = await probe(p);
  let late = null, shrunk = null;
  if (w <= 900) {
    await p.evaluate(() => { const s = document.createElement('div'); s.className = 'preview-banner'; s.style.cssText = 'position:fixed;top:0;left:0;right:0;height:20px;z-index:4000'; document.body.appendChild(s);
      const d = document.createElement('div'); d.className = 'preview-banner'; d.id = 'kill-banner';
      d.style.cssText = 'position:fixed;top:0;left:0;right:0;height:70px;z-index:4000;background:#123'; document.body.appendChild(d); });
    await raf(p);
    late = await probe(p);
    await p.evaluate(() => { document.getElementById('kill-banner').style.height = '90px'; });
    await raf(p);
    shrunk = await probe(p);
  }
  const t = await p.evaluate(() => { const a = document.querySelector('.subx-cat-link'); a.focus(); return getComputedStyle(a).outlineStyle; });
  out.push({w, base, late, grown: shrunk, outline: t});
  await p.close();
}
await b.close();
console.log(JSON.stringify(out));
""" % (json.dumps('file://' + pup), json.dumps(chrome), '%s')
    with tempfile.TemporaryDirectory() as d:
        hp = os.path.join(d, 'cat.html')
        open(hp, 'w').write(html)
        sp = os.path.join(ROOT, '_subx_cat_link_probe.mjs')  # inside ROOT so node resolves nothing external
        open(sp, 'w').write(js.replace('%s', hp))
        try:
            r = subprocess.run(['node', sp], capture_output=True, text=True, timeout=120)
        finally:
            os.remove(sp)
    if r.returncode != 0:
        ok(False, 'DOM probe ran: ' + r.stderr[-300:])
    else:
        for row in json.loads(r.stdout.strip().splitlines()[-1]):
            w, base = row['w'], row['base']
            ok(base['w'] == 44 and base['h'] == 44, '%dpx: cat is 44x44' % w)
            ok(base['hit'] and base['href'] == 'https://subx.it/', '%dpx: cat center is the cat link to subx.it' % w)
            ok(row['outline'] not in ('none', ''), '%dpx: focus ring is not suppressed' % w)
            if w <= 900:
                ok(base['pos'] == 'fixed' and base['fixed'], '%dpx: phone cat is fixed beside the hamburger' % w)
                ok(row['late']['top'] >= 70 and row['late']['hit'], '%dpx: a banner added later does not cover the cat (top %.0f)' % (w, row['late']['top']))
                ok(row['grown']['top'] >= 90 and row['grown']['hit'], '%dpx: a taller banner does not cover the cat (top %.0f)' % (w, row['grown']['top']))
            else:
                ok(base['pos'] == 'relative' and not base['fixed'], '%dpx: desktop cat stays in the sidebar flow' % w)

if fails:
    print('\n%d check(s) failed' % len(fails))
    sys.exit(1)
print('\nall subx cat link checks passed')
