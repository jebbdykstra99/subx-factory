#!/usr/bin/env python3
"""Run the full Python and JS suites under test/.

Discovers test/**/*.test.py, *.test.js, *.test.mjs, *.test.sh, and *.headless.mjs.
test/xfail.list names checks that are expected to fail on current main.
SUBX_SUITE=1 tells shell_pin.test.py not to run the same files again.
"""
import glob, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME_CANDIDATES = (
    os.environ.get('CHROME') or '',
    '/usr/bin/google-chrome',
    '/usr/bin/google-chrome-stable',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
)
# These launch Chrome themselves and do not skip when it is missing.
# more.test.js and wcag_dom.test.mjs stay in the normal list: the first is
# already required by CI, the second exits 0 when Chrome is absent.
NEEDS_CHROME = {
    'test/hero.test.js',
    'test/accounts-gate.headless.mjs',
    'test/hub_notif_stub.headless.mjs',
}


def chrome():
    for path in CHROME_CANDIDATES:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return ''


def load_xfail():
    out = {}
    path = os.path.join(ROOT, 'test', 'xfail.list')
    for raw in open(path, encoding='utf-8'):
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        rel, _, why = line.partition('\t')
        if not why:
            rel, _, why = line.partition(' ')
        out[rel.strip()] = why.strip() or 'expected failure'
    return out


def discover():
    patterns = (
        'test/**/*.test.py',
        'test/**/*.test.js',
        'test/**/*.test.mjs',
        'test/**/*.test.sh',
        'test/**/*.headless.mjs',
    )
    found = []
    for pattern in patterns:
        found.extend(glob.glob(os.path.join(ROOT, pattern), recursive=True))
    rels = sorted(os.path.relpath(p, ROOT) for p in found)
    # shell_pin nests these when SUBX_SUITE is unset. Run them once, directly.
    return rels


def command(rel):
    path = os.path.join(ROOT, rel)
    if rel.endswith('.py'):
        return [sys.executable, path]
    if rel.endswith('.sh'):
        return ['bash', path]
    return ['node', path]


def main():
    xfail = load_xfail()
    browser = chrome()
    env = os.environ.copy()
    env['SUBX_SUITE'] = '1'
    if browser:
        env['CHROME'] = browser
    rows = []
    hard = 0
    for rel in discover():
        if rel in NEEDS_CHROME and not browser:
            print('SKIP %s (no Chrome)' % rel)
            rows.append((rel, 'skip', 0.0, 'no Chrome'))
            continue
        print('---- %s' % rel, flush=True)
        t0 = time.time()
        proc = subprocess.run(command(rel), cwd=ROOT, env=env)
        dt = time.time() - t0
        if proc.returncode == 0:
            status = 'xpass' if rel in xfail else 'pass'
        else:
            status = 'xfail' if rel in xfail else 'fail'
        if status in ('fail', 'xpass'):
            hard += 1
        rows.append((rel, status, dt, xfail.get(rel, '')))
        print('%s %s (%.1fs)' % (status.upper(), rel, dt), flush=True)
    print('\nsuite summary')
    for rel, status, dt, why in rows:
        extra = '  %s' % why if status in ('xfail', 'xpass') and why else ''
        print('  %-5s %6.1fs  %s%s' % (status, dt, rel, extra))
    passed = sum(1 for _, s, _, _ in rows if s == 'pass')
    print('passed %d, xfail %d, skip %d, fail %d, xpass %d' % (
        passed,
        sum(1 for _, s, _, _ in rows if s == 'xfail'),
        sum(1 for _, s, _, _ in rows if s == 'skip'),
        sum(1 for _, s, _, _ in rows if s == 'fail'),
        sum(1 for _, s, _, _ in rows if s == 'xpass'),
    ))
    return 1 if hard else 0


if __name__ == '__main__':
    sys.exit(main())
