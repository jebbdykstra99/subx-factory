#!/usr/bin/env python3
"""Regression: the display-name dialog (Edit profile / 'Pick a display name') must stack ABOVE the
Profile/Chat/Notifications/Explore overlays. factory.js injects .name-prompt on <body> at z-index:80;
the overlays are z-index:300, so on 2026-12-06 tapping 'Edit profile' opened the dialog behind the
Profile page (subx.it and every room on the shell). Offline; reads committed files only."""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def read(p):
    return open(os.path.join(ROOT, p), encoding='utf-8').read()


factory = read('hub/site/shell/v1.2.10/factory.js')
js_z = re.search(r'\.name-prompt\{position:fixed;inset:0;z-index:(\d+)', factory)
ok(js_z is not None, 'factory.js injects .name-prompt with a z-index')
js_z = int(js_z.group(1)) if js_z else 0

# overlay z-index in the base room stylesheet
base = read('hub/site/styles.css')
m = re.search(r'\.profile-overlay,[^{]*\{[^}]*?z-index:\s*(\d+)', base)
ok(m is not None, 'base styles.css gives .profile-overlay a z-index')
overlay_z = int(m.group(1)) if m else 0
ok(js_z <= overlay_z, 'precondition: the shell-injected z-index (%d) is below the overlays (%d), so a CSS lift is required' % (js_z, overlay_z))

for path in ('hub/site/hub.css', 'factory/styles.css', 'shell/v1.2.12/styles.css'):
    css = read(path)
    rules = re.findall(r'html body \.name-prompt\s*\{\s*z-index:\s*(\d+)\s*;?\s*\}', css)
    ok(bool(rules), '%s lifts .name-prompt with html body specificity (beats the late-injected rule)' % path)
    ok(bool(rules) and int(rules[-1]) > overlay_z, '%s .name-prompt z-index %s > overlay z-index %d' % (path, rules[-1] if rules else '-', overlay_z))

ok(read('factory/styles.css') == read('shell/v1.2.12/styles.css'), 'shell/v1.2.12/styles.css == factory/styles.css')

# S2 (Aegis, #114): the display-name dialog must stay below the legal footer
# (z-index 2147483000) so the legal bar is never covered.
legal = None
for path in ('hub/site/hub.css', 'factory/styles.css', 'hub/site/styles.css'):
    m = re.search(r'\.legal-footer\s*\{[^}]*?z-index:\s*(\d+)', read(path))
    if m:
        legal = int(m.group(1))
        break
ok(legal is not None, 'legal footer z-index is declared')
if legal is not None:
    ok(legal >= 2147483000, 'legal footer is at or above the recorded bar (%d >= 2147483000)' % legal)
    for path in ('hub/site/hub.css', 'factory/styles.css', 'shell/v1.2.12/styles.css'):
        css = read(path)
        rules = re.findall(r'html body \.name-prompt\s*\{\s*z-index:\s*(\d+)\s*;?\s*\}', css)
        ok(bool(rules) and int(rules[-1]) < legal, '%s .name-prompt z-index %s is below the legal bar %d' % (path, rules[-1] if rules else '-', legal))

sys.exit(1 if fails else 0)
