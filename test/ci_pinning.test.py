#!/usr/bin/env python3
"""Samwise CI-pinning lock (Dec 21 audit): every workflow pins actions to 40-char SHAs,
checkout never persists credentials, npm installs use npm ci, Node >= 22."""
import glob, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = sorted(set(glob.glob(os.path.join(ROOT, '.github', 'workflows', '*.yml'))
                   + glob.glob(os.path.join(ROOT, '.github', 'workflows', '*.yaml'))
                   + glob.glob(os.path.join(ROOT, '**', '*workflow*', '*.yml'), recursive=True)))
FILES = [f for f in FILES if '/node_modules/' not in f]
SHA = re.compile(r'^[^@\s]+@[0-9a-f]{40}$')
fails = []


def steps(lines):
    """Yield (start_index, block_lines) for each '- ' step item."""
    idx = [i for i, l in enumerate(lines) if re.match(r'^\s*- ', l)]
    for n, i in enumerate(idx):
        ind = len(lines[i]) - len(lines[i].lstrip())
        j = i + 1
        while j < len(lines) and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip()) > ind):
            j += 1
        yield i, lines[i:j]


for f in FILES:
    rel = os.path.relpath(f, ROOT)
    lines = open(f).read().split('\n')
    for n, l in enumerate(lines, 1):
        m = re.match(r'^\s*(?:- )?uses:\s*(\S+)', l)
        if m:
            ref = m.group(1).strip('"\'')
            if not ref.startswith('./') and not SHA.match(ref):
                fails.append(f'{rel}:{n}: uses not pinned to a 40-char SHA: {ref}')
        if re.search(r'\bnpm (install|i)\b', l) and not l.lstrip().startswith('#'):
            fails.append(f'{rel}:{n}: bare npm install (use npm ci)')
        m = re.search(r'node-version:\s*[\'"]?(\d+)', l)
        if m and int(m.group(1)) < 22:
            fails.append(f'{rel}:{n}: node-version {m.group(1)} < 22')
    for i, block in steps(lines):
        text = '\n'.join(block)
        if re.search(r'uses:\s*actions/checkout@', text) and not re.search(r'persist-credentials:\s*false', text):
            fails.append(f'{rel}:{i + 1}: actions/checkout without persist-credentials: false')

assert FILES, 'no workflow files found'
if fails:
    print('\n'.join(fails))
    sys.exit(1)
print(f'ci_pinning: {len(FILES)} workflow files OK')
