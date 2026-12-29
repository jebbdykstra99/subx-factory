#!/usr/bin/env python3
"""Featured-card WebP variants (deep audit 2026-12-29, item C).

For every hub/site/assets/feat/<room>/<name>-1200.jpg featured still, write
<name>-480.webp, <name>-800.webp and <name>-1200.webp next to it. The JPEG stays the
fallback. hub/src/build_highlights.py --featured points each card's <picture> at these files.

    python3 tools/hub_feat_webp.py          # write missing or stale variants
    python3 tools/hub_feat_webp.py --check  # exit 1 if a variant is missing (CI)

Needs Pillow with WebP support. Output is deterministic for a given Pillow/libwebp version.
"""
import glob, io, os, sys
from PIL import Image, features

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEAT = os.path.join(ROOT, 'hub', 'site', 'assets', 'feat')
WIDTHS = (480, 800, 1200)
QUALITY = 78


def variants():
    for src in sorted(glob.glob(os.path.join(FEAT, '*', '*-1200.jpg'))):
        base = src[:-len('-1200.jpg')]
        for w in WIDTHS:
            yield src, w, '%s-%d.webp' % (base, w)


def encode(src, w):
    im = Image.open(src).convert('RGB')
    if im.width != w:
        h = round(im.height * w / im.width)
        im = im.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, 'WEBP', quality=QUALITY, method=6)
    return buf.getvalue()


def main(argv):
    if not features.check('webp'):
        print('hub_feat_webp: this Pillow has no WebP support', file=sys.stderr)
        return 2
    check = '--check' in argv
    missing, wrote = [], 0
    for src, w, dst in variants():
        if check:
            if not os.path.isfile(dst):
                missing.append(os.path.relpath(dst, ROOT))
            continue
        data = encode(src, w)
        if not os.path.isfile(dst) or open(dst, 'rb').read() != data:
            open(dst, 'wb').write(data)
            wrote += 1
    if check:
        if missing:
            print('hub_feat_webp --check: missing ' + ', '.join(missing))
            return 1
        print('hub_feat_webp --check: every featured still has its WebP variants')
        return 0
    print('hub_feat_webp: wrote %d files' % wrote)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
