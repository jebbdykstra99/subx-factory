#!/usr/bin/env python3
"""Deep audit 2026-12-29: subx.it redirects and featured hero markup (static checks, no Pillow needed)."""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, 'hub', 'site')
fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)
        print('FAIL ' + msg)


def read(p):
    with open(p, 'rb') as f:
        return f.read()


fb = json.loads(read(os.path.join(ROOT, 'hub', 'firebase.json')))
for name in ('about', 'terms', 'privacy'):
    hits = [r for r in fb['hosting'].get('redirects', []) if r.get('source') == '/' + name]
    check(hits == [{'source': '/' + name, 'destination': '/' + name + '.html', 'type': 301}], '301 redirect for /' + name)
    check(os.path.isfile(os.path.join(SITE, name + '.html')), name + '.html exists')

home = read(os.path.join(SITE, 'index.html')).decode('utf-8')
check(not re.search(r'href="/(about|terms|privacy)"', home), 'home page has no footer link to a bare legal URL')

vendor = {e.get('to') for e in json.loads(read(os.path.join(ROOT, 'hub', 'src', 'config.json'))).get('vendor', []) if isinstance(e, dict)}
media = re.findall(r'<div class="feat-media">(.*?)</div>', home, re.S)
check(len(media) == 14, '14 featured media blocks, got %d' % len(media))
for m in media:
    img = re.search(r'<img [^>]*>', m)
    check(bool(img), 'media has an img')
    if not img:
        continue
    img = img.group(0)
    src = re.search(r'src="([^"]+)"', img).group(1)
    check(src.split('?')[0].endswith('.jpg') and os.path.isfile(os.path.join(SITE, src.split('?')[0].lstrip('/'))), 'JPEG fallback exists: ' + src)
    check(bool(re.search(r'width="\d+"', img) and re.search(r'height="\d+"', img)), 'width and height kept: ' + src)
    check('<picture>' in m and 'type="image/webp"' in m, 'WebP source: ' + src)
    srcset = re.search(r'srcset="([^"]+)"', m)
    check(bool(srcset) and 'sizes="' in m, 'srcset and sizes: ' + src)
    if srcset:
        for part in srcset.group(1).split(','):
            rel = part.strip().split(' ')[0].split('?')[0].lstrip('/')
            p = os.path.join(SITE, rel)
            check(os.path.isfile(p), 'WebP exists: ' + rel)
            check(rel in vendor, 'WebP in config.json vendor: ' + rel)
            if os.path.isfile(p):
                data = read(p)
                check(data[:4] == b'RIFF' and data[8:12] == b'WEBP', 'valid WebP: ' + rel)
check(len(re.findall(r'<img [^>]*loading="eager" fetchpriority="high"', ''.join(media))) == 1, 'exactly one eager high-priority hero')
check(len(re.findall(r'<img [^>]*loading="lazy"', ''.join(media))) == len(media) - 1, 'every other hero is lazy')
check(len(re.findall(r'class="feat-credit"', home)) >= 14, 'credit lines kept')

print('hub_deep_audit: ' + ('OK' if not fails else '%d FAILED' % len(fails)))
sys.exit(1 if fails else 0)
