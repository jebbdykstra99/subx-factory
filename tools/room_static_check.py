#!/usr/bin/env python3
"""Static clone-room checker for the shared room-static-check workflow.

Stdlib only. Local files only (no live fetch, no tokens). A thin caller in a
room repo pins this workflow to a subx-factory SHA and runs it against the
room checkout.

Checks: HTML structure and internal links; sitemap coverage and robots Allow
for lifted rooms; site.json schema (redditCrosspost must be false); typography
(no en/em dashes, no word Grok) in public copy; private-contact hashes (values
never printed); noindex/banner vs expect_indexable; factory.js byte budget via
tools/check_budget.sh; FACTORY.lock sha256 vs the room tree and vs this
factory release (STALE is a warning unless --fail-on-stale).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

PUBLIC_COPY_EXT = {'.html', '.txt', '.xml', '.json'}
PUBLIC_COPY_NAMES = {'llms.txt', 'robots.txt', 'sitemap.xml', 'site.json', 'taxonomy.json'}
TEXT_SCAN_EXT = {'.html', '.txt', '.xml', '.json', '.js', '.css', '.md'}
SKIP_DIR_NAMES = {'.git', 'node_modules', '__pycache__'}
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}
DASH_RE = re.compile(r'[\u2012\u2013\u2014\u2015]')
DASH_ENTITY_RE = re.compile(r'&(?:[nN][dD]ash|[mM][dD]ash);|&#(?:8210|8211|8212|8213|x201[2-5X]|X201[2-5]);', re.I)
GROK_WORD_RE = re.compile(r'(?<![A-Za-z0-9])Grok(?![A-Za-z0-9])')
EMAIL_RE = re.compile(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}')
PHONE_RE = re.compile(r'(?<!\d)(?:\+?1[\s.\-]+)?(?:\(\d{3}\)[\s.\-]*|\d{3}[\s.\-]+)\d{3}[\s.\-]+\d{4}(?!\d)')
DENVER_RE = re.compile(r'\bDenver\b.{0,40}\b(?:CO|Colorado)\b|\b(?:CO|Colorado)\b.{0,40}\bDenver\b|\b802\d{2}\b', re.I)
NOINDEX_META_RE = re.compile(r'<meta\b[^>]*\brobots\b[^>]*>', re.I)
PREVIEW_WORD_RE = re.compile(r'\bPreview\b')
BANNER_BLOCK_RE = re.compile(
    r'<([A-Za-z][A-Za-z0-9]*)\b[^>]*class=["\'][^"\']*preview-banner[^"\']*["\'][^>]*>(.*?)</\1>',
    re.I | re.S,
)
# Public contacts that may appear in legal pages. Any other email or phone fails.
ALLOW_EMAILS = {
    'takedown@subx.it',
    'you@email.com',  # the compose-field placeholder, not a mailbox
}
ALLOW_PHONES = {
    '16505395005',  # published SubX legal line
    '18008435678',  # NCMEC CyberTipline, printed on report pages
}

DEFAULT_BUDGET = 255000
# A local path longer than this is prose or a bad href, not a file. NAME_MAX is 255.
MAX_LOCAL_PATH = 255
# Kept forks, pinned by sha256 (EXCEPTIONS.md). A same-size file with another hash is not a fork.
FORK_FACTORY_SHA = {
    'gpchat': '87a6e29acfc1b393e4e9408082d7803c3bcd08c63ecfe5d6946bac58258f1e69',
    'airlineschat': '517d56cd0fce2a8a2fbcaa61882a89e0988fe16d1360eab42a44fdb881d8dc54',
}
# Room pins older than this checkout are stale. 4ca4946 is the parent of the
# guard that added this check; a commit is an ancestor of itself.
MIN_FACTORY_SHA = '4ca4946bc29fe5143588d283b9d35656c45c1c00'
# The shell legal bar. A room z-index above this can cover it.
BAR_Z = 2147483000
# Pages that may be noindex besides 404.html and report.html.
NOINDEX_EXTRA = {
    'gaichat': {'appeal.html'},
}
# These codes cannot be waived by .room_static_baseline.json.
UNBASELINEABLE = {'noindex', 'pii', 'path', 'lock', 'budget', 'minAge', 'legal', 'stale', 'static'}
SHELL_OPTINS = (
    'factory-md.js', 'factory-discover.js', 'factory-more.js',
    'factory-featured.js', 'factory-rail.js', 'factory-hero.js',
    'factory-signin.js',
)


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def parse_bool(s: str) -> bool:
    v = str(s).strip().lower()
    if v in ('1', 'true', 'yes', 'y'):
        return True
    if v in ('0', 'false', 'no', 'n'):
        return False
    raise argparse.ArgumentTypeError('expected true or false, got %r' % s)


class Finding:
    def __init__(self, level: str, code: str, msg: str):
        self.level = level  # error | stale | note
        self.code = code
        self.msg = msg

    def __repr__(self) -> str:
        return '%s %s: %s' % (self.level.upper(), self.code, self.msg)


def rel(root: Path, p: Path) -> str:
    """Lexical relative path for messages (does not follow symlinks)."""
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return p.name


def lexical_inside(room: Path, p: Path) -> bool:
    try:
        relp = p.relative_to(room)
    except ValueError:
        return False
    return '..' not in relp.parts


def path_too_long(target: str) -> bool:
    """True when a string cannot be a room file path.

    Longer than MAX_LOCAL_PATH, or it contains whitespace (a prayer, a sentence,
    a long href). Those are not files, and stat() raises 'File name too long'.
    """
    if not target:
        return False
    if len(target) > MAX_LOCAL_PATH or any(ch.isspace() for ch in target):
        return True
    for part in target.replace('\\', '/').split('/'):
        try:
            if len(part.encode('utf-8', 'surrogateescape')) > MAX_LOCAL_PATH:
                return True
        except UnicodeError:
            return True
    return False


def target_escapes(target: str) -> bool:
    """True if a room-relative target is absolute or climbs out with ..

    A string longer than MAX_LOCAL_PATH is not a path, so it does not escape.
    """
    if path_too_long(target):
        return False
    if not target:
        return True
    if target.startswith('/') or target.startswith('\\'):
        return True
    if len(target) >= 2 and target[1] == ':':
        return True
    try:
        parts = Path(target).parts
    except OSError:
        return False
    return '..' in parts or parts[:1] == ('..',)


def safe_under_room(room: Path, p: Path) -> bool:
    """True if p is a real (non-symlink) file whose resolve() stays in room."""
    try:
        if p.is_symlink():
            return False
        if not p.exists() or not p.is_file():
            return False
        p.resolve().relative_to(room.resolve())
    except (ValueError, OSError):
        return False
    return True


def well_known_status(room: Path, name: str) -> tuple[str, Path]:
    """Status of a room-root well-known file: ok, missing, symlink, or outside.

    Does not follow a symlink. The path returned for non-ok statuses is the
    lexical room/name join, never the resolved outside target.
    """
    p = room / name
    if target_escapes(name) or len(Path(name).parts) != 1:
        return 'outside', p
    try:
        p.relative_to(room)
    except ValueError:
        return 'outside', p
    if p.is_symlink():
        return 'symlink', p
    if not p.exists():
        return 'missing', p
    if not safe_under_room(room, p):
        return 'outside', p
    return 'ok', p


def well_known_error(name: str, status: str) -> str:
    if status == 'symlink':
        return '%s is a symlink' % name
    return '%s is outside the room root' % name


def redact_outside_paths(room: Path, text: str) -> str:
    """Replace absolute paths that are not under the room with factory.js.\n\n    Only matches a path that starts at a string/whitespace boundary with /,
    so a relative token like factory/tools/check_budget.sh is left alone.
    """
    room_r = room.resolve()

    def repl(m: re.Match) -> str:
        raw = m.group(1)
        try:
            Path(raw).resolve().relative_to(room_r)
        except (ValueError, OSError):
            return 'factory.js'
        return raw

    return re.sub(r'(?<![A-Za-z0-9_./-])(/[^\s:]+)', repl, text)


def walk_room(room: Path) -> tuple[list[Path], list[str]]:
    """Safe walk: no follow-symlinks. Returns (files, path-error messages)."""
    files: list[Path] = []
    errors: list[str] = []
    room_r = room.resolve()
    for dirpath, dirnames, filenames in os.walk(room, followlinks=False):
        dp = Path(dirpath)
        if any(part in SKIP_DIR_NAMES for part in dp.parts):
            dirnames[:] = []
            continue
        for d in list(dirnames):
            child = dp / d
            if d in SKIP_DIR_NAMES:
                dirnames.remove(d)
                continue
            if child.is_symlink():
                errors.append('symlink directory rejected: %s' % rel(room, child))
                dirnames.remove(d)
        for fn in filenames:
            child = dp / fn
            if child.is_symlink():
                errors.append('symlink rejected: %s' % rel(room, child))
                continue
            if not child.is_file():
                continue
            try:
                child.resolve().relative_to(room_r)
            except (ValueError, OSError):
                errors.append('path escapes the room root: %s' % rel(room, child))
                continue
            files.append(child)
    return files, errors


def iter_files(room: Path, *, ext: set[str] | None = None, names: set[str] | None = None,
               path_errors: list[str] | None = None):
    files, errors = walk_room(room)
    if path_errors is not None:
        path_errors.extend(errors)
    for p in files:
        if names and p.name in names:
            yield p
            continue
        if ext and p.suffix.lower() in ext:
            yield p


def public_copy_files(room: Path, path_errors: list[str] | None = None):
    for p in iter_files(room, ext=PUBLIC_COPY_EXT, names=PUBLIC_COPY_NAMES, path_errors=path_errors):
        if p.name == 'FACTORY.lock':
            continue
        yield p


def text_scan_files(room: Path, path_errors: list[str] | None = None):
    for p in iter_files(room, ext=TEXT_SCAN_EXT, path_errors=path_errors):
        yield p


def html_files(room: Path, path_errors: list[str] | None = None) -> list[Path]:
    return sorted(
        p for p in iter_files(room, ext={'.html'}, path_errors=path_errors)
    )


def is_start_path(room: Path, p: Path) -> bool:
    """True only for room-root start.html or /start(/): start, start.html, start/index.html."""
    r = rel(room, p).lower()
    return r in {'start.html', 'start', 'start/index.html'}


def page_rel(room: Path, p: Path) -> str:
    return rel(room, p)


def banner_text(html: str) -> list[str]:
    """Visible text of each .preview-banner element, including child tags."""
    out = []
    for _tag, inner in BANNER_BLOCK_RE.findall(html):
        text = re.sub(r'<[^>]+>', '', inner)
        text = re.sub(r'\s+', ' ', text).strip()
        out.append(text)
    return out


# ---- schema (subset of JSON Schema draft 2020-12 used by room_site.schema.json) ----

def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def validate_schema(instance: Any, schema: dict, path: str = '$') -> list[str]:
    errs: list[str] = []
    typ = schema.get('type')
    if typ == 'object':
        if not isinstance(instance, dict):
            return ['%s: expected object, got %s' % (path, type(instance).__name__)]
        for key in schema.get('required', []):
            if key not in instance:
                errs.append('%s: missing required property %s' % (path, key))
        props = schema.get('properties') or {}
        for key, val in instance.items():
            if key in props:
                errs.extend(validate_schema(val, props[key], '%s.%s' % (path, key)))
            elif schema.get('additionalProperties') is False:
                errs.append('%s: additional property %s is not allowed' % (path, key))
        return errs
    if typ == 'string':
        if not isinstance(instance, str):
            return ['%s: expected string, got %s' % (path, type(instance).__name__)]
        if 'minLength' in schema and len(instance) < schema['minLength']:
            errs.append('%s: string shorter than minLength %s' % (path, schema['minLength']))
        if 'const' in schema and instance != schema['const']:
            errs.append('%s: expected %r' % (path, schema['const']))
        return errs
    if typ == 'integer':
        if not _is_int(instance):
            return ['%s: expected integer, got %s' % (path, type(instance).__name__)]
        if 'minimum' in schema and instance < schema['minimum']:
            errs.append('%s: %s is below minimum %s' % (path, instance, schema['minimum']))
        if 'const' in schema and instance != schema['const']:
            errs.append('%s: expected %r' % (path, schema['const']))
        return errs
    if typ == 'boolean':
        if not isinstance(instance, bool):
            return ['%s: expected boolean, got %s' % (path, type(instance).__name__)]
        if 'const' in schema and instance != schema['const']:
            errs.append('%s: expected %s' % (path, 'true' if schema['const'] else 'false'))
        return errs
    if typ == 'array':
        if not isinstance(instance, list):
            return ['%s: expected array, got %s' % (path, type(instance).__name__)]
        return errs
    if typ == 'number':
        if isinstance(instance, bool) or not isinstance(instance, (int, float)):
            return ['%s: expected number, got %s' % (path, type(instance).__name__)]
        return errs
    if 'const' in schema and instance != schema['const']:
        errs.append('%s: expected %r' % (path, schema['const']))
    return errs


# ---- HTML ----

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.has_doctype = False
        self.stack: list[str] = []
        self.ids_seen: set[str] = set()
        self.dup_ids: list[str] = []
        self.refs: list[tuple[str, str, str]] = []  # kind, url, tag
        self.parse_errors: list[str] = []

    def error(self, message):  # html.parser API
        self.parse_errors.append(message)

    def handle_decl(self, decl):
        if decl.lower().startswith('doctype'):
            self.has_doctype = True

    def handle_starttag(self, tag, attrs):
        ad = {k: (v if v is not None else '') for k, v in attrs}
        if tag not in VOID:
            self.stack.append(tag)
        ident = ad.get('id') or ''
        if ident:
            if ident in self.ids_seen:
                self.dup_ids.append(ident)
            self.ids_seen.add(ident)
        for key in ('href', 'src', 'action', 'poster', 'data-src'):
            if key in ad and ad[key]:
                self.refs.append((key, ad[key], tag))
        if 'srcset' in ad and ad['srcset']:
            for part in ad['srcset'].split(','):
                u = part.strip().split(' ')[0]
                if u:
                    self.refs.append(('srcset', u, tag))

    def handle_endtag(self, tag):
        if tag in self.stack:
            while self.stack:
                t = self.stack.pop()
                if t == tag:
                    break

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.stack and self.stack[-1] == tag and tag not in VOID:
            self.stack.pop()


def _add_host(hosts: set[str], raw: str) -> None:
    d = (raw or '').strip().lower()
    d = d.split('://', 1)[-1].split('/', 1)[0]
    if not d:
        return
    hosts.add(d)
    if d.startswith('www.'):
        hosts.add(d[4:])
    else:
        hosts.add('www.' + d)


def room_hosts(room: Path, site: dict | None, factory: Path | None = None) -> set[str]:
    """Internal hosts from CNAME, site.json domain, and rooms.json only. Never sitemap locs."""
    hosts: set[str] = set()
    cname_status, cname = well_known_status(room, 'CNAME')
    if cname_status == 'ok':
        line = cname.read_text(encoding='utf-8', errors='replace').strip().splitlines()
        if line:
            _add_host(hosts, line[0])
    if site and isinstance(site.get('domain'), str) and site['domain']:
        _add_host(hosts, site['domain'])
    if factory is not None and isinstance(site, dict) and isinstance(site.get('siteId'), str):
        domain = rooms_domain(factory, site['siteId'])
        if domain:
            _add_host(hosts, domain)
    return hosts


def local_target(url: str, hosts: set[str]) -> tuple[str, bool] | None:
    """Return (room path, from_root), ('external', True), or None (skip).

    from_root is true for a same-host absolute URL or a path that starts with /.
    A relative href is resolved from the page that contains it.
    """
    if not url or url.startswith(('#', 'mailto:', 'tel:', 'javascript:', 'data:')):
        return None
    raw = url.strip()
    if raw.startswith('//'):
        parsed = urlparse('https:' + raw)
    else:
        parsed = urlparse(raw)
    if parsed.scheme and parsed.scheme not in ('http', 'https', ''):
        return 'external', True
    from_root = parsed.scheme in ('http', 'https') or raw.startswith('/') or raw.startswith('//')
    if parsed.scheme in ('http', 'https'):
        host = (parsed.netloc or '').lower()
        if host not in hosts:
            return 'external', True
        path = parsed.path
    else:
        path = parsed.path if parsed.scheme == '' else parsed.path
        if not path:
            path = raw.split('?', 1)[0].split('#', 1)[0]
    path = unquote(path.split('?')[0].split('#')[0])
    if path_too_long(path):
        return None
    if path == '' or path == '/':
        return 'index.html', True
    if path.startswith('/'):
        path = path[1:]
        from_root = True
    if path.endswith('/'):
        path = path + 'index.html'
    return path, from_root


def normalize_pretty(room: Path, target: str) -> str:
    """Map pretty paths (/oahu, /) to name.html when that file exists in the room."""
    if not target or target == 'external':
        return target
    if target_escapes(target):
        return target
    if not Path(target).suffix and safe_under_room(room, room / (target + '.html')):
        return (target + '.html')
    return target


def link_escapes(room: Path, base: Path, target: str) -> bool:
    """True when a page-relative target leaves the room. '..' inside the room does not."""
    if path_too_long(target):
        return False
    if not target:
        return True
    if target.startswith('/') or target.startswith('\\'):
        return True
    if len(target) >= 2 and target[1] == ':':
        return True
    try:
        resolved = (base / target).resolve()
        resolved.relative_to(room.resolve())
    except (ValueError, OSError):
        return True
    return False


def resolve_local(room: Path, target: str, base: Path | None = None) -> bool:
    if not target or target == 'external' or path_too_long(target):
        return False
    root = base or room
    if link_escapes(room, root, target):
        return False
    try:
        cand = root / target
        if cand.is_symlink():
            return False
    except OSError:
        return False
    if safe_under_room(room, cand):
        return True
    if not Path(target).suffix and not path_too_long(target + '.html'):
        return resolve_local(room, target + '.html', base)
    try:
        if safe_under_room(room, cand / 'index.html'):
            return True
    except OSError:
        return False
    return False


def has_noindex(html: str) -> bool:
    for tag in NOINDEX_META_RE.findall(html):
        if re.search(r'noindex', tag, re.I):
            return True
    return False


def parse_robots_star(text: str) -> list[str]:
    """Return directives (Allow/Disallow values not needed) for the User-agent: * group.

    Groups are separated by a blank line or a new User-agent after rules started.
    Consecutive User-agent lines share one rule block.
    """
    lines = text.splitlines()
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    agents: list[str] = []
    rules: list[tuple[str, str]] = []
    saw_rule = False

    def flush():
        nonlocal agents, rules, saw_rule
        if agents or rules:
            groups.append((agents, rules))
        agents, rules, saw_rule = [], [], False

    for raw in lines:
        line = raw.split('#', 1)[0].strip()
        if not line:
            if saw_rule:
                flush()
            continue
        if line.lower().startswith('user-agent:'):
            val = line.split(':', 1)[1].strip()
            if saw_rule:
                flush()
            agents.append(val)
            continue
        if line.lower().startswith('sitemap:'):
            continue
        if ':' in line:
            k, v = line.split(':', 1)
            rules.append((k.strip().lower(), v.strip()))
            saw_rule = True
    flush()
    out: list[tuple[str, str]] = []
    for ag, ru in groups:
        if any(a.strip() == '*' for a in ag):
            out.extend(ru)
            break
    return out


# ---- site.json local paths ----

ASSET_SUFFIX = ('.jpg', '.jpeg', '.png', '.webp', '.svg', '.js', '.css', '.html', '.json', '.mp3', '.gif', '.ico')


def walk_local_paths(obj: Any, path: str = '$'):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk_local_paths(v, '%s.%s' % (path, k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_local_paths(v, '%s[%d]' % (path, i))
    elif isinstance(obj, str):
        s = obj.strip()
        if path_too_long(s):
            return
        if s.startswith('http://') or s.startswith('https://') or s.startswith('//') or s.startswith('data:'):
            return
        looks = s.startswith('/') or s.startswith('assets/') or s.lower().endswith(ASSET_SUFFIX)
        if looks and ('/' in s or s.lower().endswith(ASSET_SUFFIX)):
            yield path, s


# ---- lock / release ----

def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding='utf-8'))


def rooms_domain(factory: Path, site_id: str | None) -> str | None:
    rooms_path = factory / 'rooms.json'
    if not rooms_path.is_file() or not site_id:
        return None
    try:
        cfg = load_json(rooms_path)
    except Exception:
        return None
    for e in cfg.get('rooms') or []:
        if e.get('siteId') == site_id or e.get('room') == site_id:
            return (e.get('domain') or '').strip() or None
    return None


def _css_comment_free(css: str) -> str:
    return re.sub(r'/\*.*?\*/', '', css, flags=re.S)


def iter_css_rules(css: str, prefix: str = ''):
    """Yield (selector, body). @media, @supports, @layer and nested rules are flattened."""
    css = _css_comment_free(css)
    i = 0
    n = len(css)
    while True:
        j = css.find('{', i)
        if j < 0:
            return
        selector = css[i:j].strip()
        k = j + 1
        depth = 1
        while k < n and depth:
            c = css[k]
            if c in '"\'':
                q = c
                k += 1
                while k < n and css[k] != q:
                    k += 2 if css[k] == '\\' else 1
                k += 1
                continue
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
            k += 1
        body = css[j + 1:k - 1] if k <= n else css[j + 1:]
        i = k
        head = selector.lstrip().lower()
        if head.startswith(('@media', '@supports', '@container', '@layer')):
            yield from iter_css_rules(body, prefix)
            continue
        if head.startswith('@') or not selector:
            continue
        full = (prefix + ' ' + selector).strip() if prefix else selector
        if '{' in body:
            yield from iter_css_rules(body, full)
        yield full, body


def _css_decls(body: str) -> list[tuple[str, str]]:
    body = _css_comment_free(body)
    parts = []
    buf = []
    quote = ''
    for ch in body:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = ''
            continue
        if ch in '"\'':
            quote = ch
            buf.append(ch)
            continue
        if ch == ';':
            parts.append(''.join(buf))
            buf = []
            continue
        buf.append(ch)
    if buf:
        parts.append(''.join(buf))
    out = []
    for part in parts:
        if ':' not in part:
            continue
        prop, val = part.split(':', 1)
        prop = prop.strip().lower()
        if prop:
            out.append((prop, val.strip()))
    return out


def _decl_value(val: str) -> str:
    return re.sub(r'\s+', '', val).lower().replace('!important', '')


def css_unescape(text: str) -> str:
    """Undo CSS hex escapes and one-char escapes so foo\\74 er still matches footer."""
    def hexesc(m: re.Match) -> str:
        try:
            return chr(int(m.group(1), 16))
        except (ValueError, OverflowError):
            return m.group(0)
    text = re.sub(r'\\([0-9a-fA-F]{1,6})\s?', hexesc, text)
    return re.sub(r'\\(.)', r'\1', text)


def selector_hits_bar(selector: str) -> bool:
    """True if a selector names the legal bar, contentinfo, or a footer element.

    .nav-legal and .legal-doc are the nav and the legal page, not the bar.
    A comment is not a selector.
    """
    raw = css_unescape(_css_comment_free(selector)).lower()
    if 'legal-footer' in raw or 'contentinfo' in raw:
        return True
    return re.search(r'(^|[^a-z0-9_-])footer([^a-z0-9_-]|$)', raw) is not None


def legal_css_hits(css: str) -> list[str]:
    """Room CSS that can restyle, cover, or import over the legal bar.

    factory-shell.css is the shell and is not passed here. There is no allowlist
    of legal-footer rules: a room does not style that bar.
    """
    raw = _css_comment_free(css)
    hits = []
    if re.search(r'@import\b', raw, re.I):
        hits.append('stylesheet @import')
    if re.search(r'(^|[^\w-])inert\s*:', raw, re.I):
        hits.append('inert')
    for selector, body in iter_css_rules(css):
        decls = _css_decls(body)
        z_vals = []
        fixed = False
        for prop, val in decls:
            if prop == 'z-index':
                m = re.search(r'-?\d+', val)
                if m:
                    z_vals.append(int(m.group(0)))
            if prop == 'position' and _decl_value(val) == 'fixed':
                fixed = True
            if prop == 'inert':
                hits.append('%s {inert}' % selector.strip())
        if selector_hits_bar(selector):
            hits.append(selector.strip())
        muted = next((_decl_value(v) for p, v in decls if p == '--text-muted'), None)
        bg = next((_decl_value(v) for p, v in decls if p == '--bg'), None)
        if muted is not None and bg is not None and muted.lower() == bg.lower():
            hits.append('%s {--text-muted equals --bg}' % selector.strip())
        if selector_hits_bar(selector):
            for prop, val in decls:
                bare = _decl_value(val).lower().replace(' ', '')
                if prop == 'color' and (bare == 'transparent' or re.search(r'rgba?\([^)]*,0(?:\.0+)?\)$', bare)):
                    hits.append('%s {transparent text}' % selector.strip())
                if prop == 'font-size' and re.fullmatch(r'0(?:px|rem|em|%)?', bare):
                    hits.append('%s {font-size:0}' % selector.strip())
        ancestor = re.fullmatch(r'(html|body)(\[[^\]]+\])?(\s+(html|body)(\[[^\]]+\])?)*', selector.strip(), re.I)
        if ancestor:
            for prop, val in decls:
                bare = _decl_value(val).lower()
                if prop == 'opacity' and bare not in ('1', '1.0'):
                    hits.append('%s {ancestor opacity}' % selector.strip())
                if prop == 'filter' and bare not in ('none', 'unset'):
                    hits.append('%s {ancestor filter}' % selector.strip())
        if any(z > BAR_Z for z in z_vals):
            hits.append('%s {z-index above %s}' % (selector.strip(), BAR_Z))
        elif fixed and any(z >= BAR_Z for z in z_vals):
            hits.append('%s {position:fixed over the bar}' % selector.strip())
    return hits


def external_stylesheets(html: str) -> list[str]:
    """Absolute http(s) stylesheets. Same-room relative links are fine."""
    found = []
    for tag in re.findall(r'<link\b[^>]*>', html, re.I):
        if not re.search(r'rel\s*=\s*["\'][^"\']*stylesheet', tag, re.I):
            continue
        href = re.search(r'href\s*=\s*["\']([^"\']+)["\']', tag, re.I)
        if not href:
            continue
        url = href.group(1).strip()
        if url.startswith('http://') or url.startswith('https://') or url.startswith('//'):
            found.append(url)
    return found


def static_legal_issues(room: Path, page: Path, text: str) -> list[str]:
    """Static legal pages must carry the shell attribute, a real stylesheet, and light markup.

    index.html is the app shell and is measured by factory-md.js. Every other page
    with a legal document or a legal footer is checked here.
    """
    rel_name = page_rel(room, page)
    if rel_name == 'index.html':
        return []
    if 'legal-doc' not in text and 'legal-footer' not in text:
        return []
    issues = []
    if not re.search(r'<html\b[^>]*\bdata-subx-shell\s*=\s*["\']1["\']', text, re.I):
        issues.append('%s: html lacks data-subx-shell="1"' % rel_name)
    if re.search(r'<html\b[^>]*\bdata-theme\s*=\s*["\']dark["\']', text, re.I):
        issues.append('%s: html defaults to dark' % rel_name)
    for style in re.findall(r'<style\b[^>]*>(.*?)</style>', text, re.I | re.S):
        compact = re.sub(r'\s+', '', style)
        if 'legal-footer{' in compact or 'bottom:34px' in compact:
            issues.append('%s: style contains a dead legal bar rule' % rel_name)
            break
    hrefs = re.findall(r'<link\b[^>]*href=["\']([^"\']*factory-shell\.css[^"\']*)["\']', text, re.I)
    if not hrefs:
        issues.append('%s: missing factory-shell.css' % rel_name)
    else:
        url = hrefs[0].split('?', 1)[0]
        target = (room / url.lstrip('/')) if url.startswith('/') else (page.parent / url)
        try:
            target.resolve().relative_to(room.resolve())
        except ValueError:
            issues.append('%s: factory-shell.css escapes the room' % rel_name)
            target = None
        if target is not None and not target.is_file():
            issues.append('%s: factory-shell.css does not resolve' % rel_name)
    return issues


def factory_head_sha(factory: Path) -> str | None:
    try:
        proc = subprocess.run(
            ['git', '-C', str(factory), 'rev-parse', 'HEAD'],
            capture_output=True, text=True, check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    sha = (proc.stdout or '').strip().lower()
    if re.fullmatch(r'[0-9a-f]{40}', sha):
        return sha
    return None


def forked_factory_js(site_id: str | None, digest: str) -> bool:
    return bool(site_id) and FORK_FACTORY_SHA.get(site_id) == digest


def sha_is_current_enough(factory: Path) -> bool:
    """True only when MIN_FACTORY_SHA is in this clone and is an ancestor of HEAD.

    A missing object fails closed. CI checks out the factory with a full
    history, or fetches the pinned commit, so a shallow clone is not a pass.
    """
    if not MIN_FACTORY_SHA or MIN_FACTORY_SHA.startswith('TODO'):
        return False
    try:
        present = subprocess.run(
            ['git', '-C', str(factory), 'cat-file', '-e', MIN_FACTORY_SHA + '^{commit}'],
            capture_output=True, text=True, check=False,
        )
    except OSError:
        return False
    if present.returncode != 0:
        return False
    try:
        anc = subprocess.run(
            ['git', '-C', str(factory), 'merge-base', '--is-ancestor', MIN_FACTORY_SHA, 'HEAD'],
            capture_output=True, text=True, check=False,
        )
    except OSError:
        return False
    return anc.returncode == 0


# ---- main check ----

def collect(room: Path, factory: Path, *, expect_indexable: bool, fail_on_stale: bool,
            core_budget_bytes: int, schema: dict) -> list[Finding]:
    findings: list[Finding] = []

    def err(code: str, msg: str):
        findings.append(Finding('error', code, msg))

    def stale(code: str, msg: str):
        findings.append(Finding('stale', code, msg))

    def note(code: str, msg: str):
        findings.append(Finding('note', code, msg))

    if not room.is_dir():
        err('room', 'room path is not a directory: %s' % room)
        return findings
    if not factory.is_dir():
        err('factory', 'factory path is not a directory: %s' % factory)
        return findings

    site = None
    site_status, site_path = well_known_status(room, 'site.json')
    if site_status == 'missing':
        err('site.json', 'site.json is missing')
    elif site_status != 'ok':
        err('path', well_known_error('site.json', site_status))
    else:
        try:
            site = load_json(site_path)
        except Exception as e:
            err('site.json', 'site.json is not valid JSON: %s' % e)
            site = None
        else:
            if not isinstance(site, dict):
                err('site.json', 'site.json root must be an object')
                site = None
            else:
                for e in validate_schema(site, schema):
                    err('minAge' if 'minAge' in e else 'site.json', e)

    site_id = site.get('siteId') if isinstance(site, dict) and isinstance(site.get('siteId'), str) else None

    tax_status, tax = well_known_status(room, 'taxonomy.json')
    if tax_status == 'ok':
        try:
            load_json(tax)
        except Exception as e:
            err('taxonomy.json', 'taxonomy.json is not valid JSON: %s' % e)
    elif tax_status != 'missing':
        err('path', well_known_error('taxonomy.json', tax_status))

    cname_status, cname_path = well_known_status(room, 'CNAME')
    cname_val = ''
    if cname_status == 'ok':
        cname_val = cname_path.read_text(encoding='utf-8', errors='replace').strip().splitlines()
        cname_val = cname_val[0].strip() if cname_val else ''
        if not cname_val:
            err('cname', 'CNAME is empty')
        else:
            site_id = (site or {}).get('siteId') if isinstance(site, dict) else None
            domain = rooms_domain(factory, site_id if isinstance(site_id, str) else None)
            if domain and cname_val.lower() != domain.lower():
                err('cname', 'CNAME %s does not match rooms.json domain %s' % (cname_val, domain))
    elif cname_status != 'missing':
        err('path', well_known_error('CNAME', cname_status))

    walk_files, walk_errs = walk_room(room)
    for e in walk_errs:
        err('path', e)

    hosts = room_hosts(room, site if isinstance(site, dict) else None, factory)

    # 1. HTML structure and internal links (all .html under the room, not only the root)
    html_pages = sorted(p for p in walk_files if p.suffix.lower() == '.html')
    if not html_pages:
        err('html', 'no *.html files in the room')
    for p in html_pages:
        rname = page_rel(room, p)
        text = p.read_text(encoding='utf-8', errors='replace')
        parser = PageParser()
        try:
            parser.feed(text)
            parser.close()
        except Exception as e:
            err('html', '%s: parse error: %s' % (rname, e))
            continue
        for e in parser.parse_errors:
            err('html', '%s: %s' % (rname, e))
        if not parser.has_doctype and not text.lstrip().lower().startswith('<!doctype'):
            err('html', '%s: missing doctype' % rname)
        if parser.dup_ids:
            err('html', '%s: duplicate id(s): %s' % (rname, ', '.join(parser.dup_ids)))
        for kind, url, tag in parser.refs:
            found = local_target(url, hosts)
            if found is None:
                continue
            target, from_root = found
            if target == 'external':
                continue
            base = room if from_root else p.parent
            if link_escapes(room, base, target):
                err('path', '%s: internal %s on <%s> escapes the room root' % (rname, kind, tag))
                continue
            if not resolve_local(room, target, base):
                err('links', '%s: broken internal %s on <%s>: %s (resolved %s)' % (rname, kind, tag, url, target))

    if isinstance(site, dict):
        for jpath, val in walk_local_paths(site):
            rel_path = val.split('?', 1)[0].lstrip('/')
            if not rel_path:
                continue
            if target_escapes(rel_path):
                err('path', 'site.json %s path escapes the room root' % jpath)
                continue
            if not resolve_local(room, rel_path):
                err('links', 'site.json %s path missing: %s' % (jpath, val))

    # Room CSS may not target the legal bar, cover it, or pull an external sheet.
    # factory-shell.css is the shell stamp and is the one file allowed to.
    for p in walk_files:
        if p.name == 'factory-shell.css':
            continue
        if p.suffix.lower() not in ('.css', '.html'):
            continue
        text = p.read_text(encoding='utf-8', errors='replace')
        rname = rel(room, p)
        if p.suffix.lower() == '.html':
            if re.search(r'<footer\b[^>]*\binert\b', text, re.I):
                err('legal', '%s: footer is inert' % rname)
            for url in external_stylesheets(text):
                err('stylesheet', '%s: external stylesheet %s' % (rname, url))
            css_text = '\n'.join(re.findall(r'<style\b[^>]*>(.*?)</style>', text, re.I | re.S))
        else:
            css_text = text
        for hit in legal_css_hits(css_text):
            err('stylesheet' if hit.startswith('stylesheet') else 'legal', '%s: %s' % (rname, hit))
        if p.suffix.lower() == '.html':
            for issue in static_legal_issues(room, p, text):
                err('static', issue)

    # 2. Sitemap + robots (lifted rooms)
    sm_path = room / 'sitemap.xml'
    indexable: list[str] = []
    noindex_pages: list[str] = []
    for p in html_pages:
        rname = page_rel(room, p)
        text = p.read_text(encoding='utf-8', errors='replace')
        if has_noindex(text):
            noindex_pages.append(rname)
        else:
            indexable.append(rname)

    if expect_indexable:
        if not sm_path.is_file() or sm_path.is_symlink():
            if not any(f.code == 'path' and 'sitemap.xml' in f.msg for f in findings):
                if not sm_path.is_file():
                    err('sitemap', 'sitemap.xml is missing')
            sm_paths: set[str] = set()
        else:
            sm_text = sm_path.read_text(encoding='utf-8', errors='replace')
            sm_paths = set()
            locs = re.findall(r'<loc>\s*([^<]+)\s*</loc>', sm_text)
            if not locs:
                err('sitemap', 'sitemap.xml has no <loc> entries')
            for loc in locs:
                raw_loc = loc.strip()
                found = local_target(raw_loc, hosts)
                if found is None:
                    continue
                t, _from_root = found
                if t == 'external':
                    err('sitemap', 'sitemap <loc> is not this room: %s' % raw_loc)
                    continue
                if target_escapes(t):
                    err('path', 'sitemap <loc> escapes the room root: %s' % raw_loc)
                    continue
                t = normalize_pretty(room, t)
                if not resolve_local(room, t):
                    err('sitemap', 'sitemap <loc> is missing in the room: %s' % raw_loc)
                    continue
                sm_paths.add(t)
        for name in indexable:
            if name not in sm_paths:
                err('sitemap', 'indexable page missing from sitemap.xml: %s' % name)
        robots_path = room / 'robots.txt'
        if not robots_path.is_file() or robots_path.is_symlink():
            if not robots_path.is_file():
                err('robots', 'robots.txt is missing')
        else:
            rules = parse_robots_star(robots_path.read_text(encoding='utf-8', errors='replace'))
            allows = [v for k, v in rules if k == 'allow']
            disallows = [v for k, v in rules if k == 'disallow']
            if '/' not in allows:
                err('robots', 'robots.txt User-agent: * group must include Allow: /')
            # Empty Disallow: means allow all; only Disallow: / is a blanket deny.
            if '/' in disallows:
                err('robots', 'robots.txt User-agent: * group must not blanket-Disallow: /')

    # 3. typography + Grok (public copy only; skip stamped shell)
    skip_copy = {'FACTORY.lock'}
    for p in walk_files:
        if p.name in skip_copy:
            continue
        if p.suffix.lower() not in PUBLIC_COPY_EXT and p.name not in PUBLIC_COPY_NAMES:
            continue
        if p.name.startswith('factory') and p.suffix == '.js':
            continue
        if p.name == 'styles.css':
            continue
        text = p.read_text(encoding='utf-8', errors='replace')
        rname = rel(room, p)
        for i, line in enumerate(text.splitlines(), 1):
            if DASH_RE.search(line) or DASH_ENTITY_RE.search(line):
                err('copy', '%s:%d: en or em dash (or entity) in public copy' % (rname, i))
            if GROK_WORD_RE.search(line):
                err('copy', '%s:%d: word Grok in public copy' % (rname, i))

    # 4. private contacts (public copy and other room text, including JS)
    for p in walk_files:
        if p.suffix.lower() not in PUBLIC_COPY_EXT and p.name not in PUBLIC_COPY_NAMES:
            continue
        if p.name.startswith('factory'):
            continue
        text = p.read_text(encoding='utf-8', errors='replace')
        rname = rel(room, p)
        for i, line in enumerate(text.splitlines(), 1):
            for em in EMAIL_RE.findall(line):
                if em.lower() not in ALLOW_EMAILS:
                    err('pii', '%s:%d: email in public copy' % (rname, i))
            for m in PHONE_RE.finditer(line):
                digits = re.sub(r'\D', '', m.group(0))
                forms = {digits}
                if len(digits) == 11 and digits.startswith('1'):
                    forms.add(digits[1:])
                if not forms & ALLOW_PHONES:
                    err('pii', '%s:%d: phone in public copy' % (rname, i))
            if DENVER_RE.search(line):
                err('pii', '%s:%d: Denver address pattern' % (rname, i))

    # 5. noindex / banner
    if expect_indexable:
        allowed_noindex = {'404.html', 'report.html'}
        allowed_noindex.update(NOINDEX_EXTRA.get(site_id or '', set()))
        for name in noindex_pages:
            if Path(name).name not in allowed_noindex:
                err('noindex', '%s has a noindex robots meta; only 404.html and report.html may' % name)
        for name in ('404.html', 'report.html'):
            root_page = room / name
            if safe_under_room(room, root_page) and name not in noindex_pages:
                err('noindex', '%s must keep noindex, nofollow' % name)
        for p in html_pages:
            rname = page_rel(room, p)
            text = p.read_text(encoding='utf-8', errors='replace')
            banners = banner_text(text)
            for body in banners:
                if re.search(r'Preview only', body, re.I):
                    err('banner', '%s preview-banner says Preview only' % rname)
                elif body and not body.startswith('Beta:'):
                    err('banner', '%s preview-banner must start with Beta:' % rname)
            for i, line in enumerate(text.splitlines(), 1):
                if not PREVIEW_WORD_RE.search(line):
                    continue
                stripped = line.strip()
                if re.search(r'class=["\'][^"\']*preview', stripped, re.I) and not re.search(r'>\s*[^<]*Preview', stripped):
                    if not PREVIEW_WORD_RE.search(re.sub(r'\b(?:class|id)=["\'][^"\']*["\']', '', stripped)):
                        continue
                if PREVIEW_WORD_RE.search(stripped):
                    without_attrs = re.sub(r'\b(?:class|id|href|src)=["\'][^"\']*["\']', '', stripped)
                    if PREVIEW_WORD_RE.search(without_attrs):
                        err('banner', '%s:%d: leftover Preview copy' % (rname, i))

    # 6. factory.js budget
    core_status, core = well_known_status(room, 'factory.js')
    budget_sh = factory / 'tools' / 'check_budget.sh'
    if core_status == 'missing':
        err('budget', 'factory.js is missing')
    elif core_status != 'ok':
        err('path', well_known_error('factory.js', core_status))
    elif not budget_sh.is_file():
        err('budget', 'tools/check_budget.sh is missing in the factory checkout')
    else:
        env = os.environ.copy()
        env['CORE_BUDGET_BYTES'] = str(int(core_budget_bytes))
        try:
            proc = subprocess.run(
                ['bash', str(budget_sh.resolve()), str(core.resolve()), str(int(core_budget_bytes))],
                cwd=str(factory.resolve()),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        except Exception as e:
            err('budget', 'check_budget.sh failed to run: %s' % e)
        else:
            out = redact_outside_paths(room, (proc.stdout or '') + (proc.stderr or ''))
            for line in out.splitlines():
                note('budget', line)
            if proc.returncode != 0:
                try:
                    core_digest = sha256_bytes(core.read_bytes())
                    core_size = core.stat().st_size
                except OSError:
                    core_digest = ''
                    core_size = -1
                if forked_factory_js(site_id, core_digest):
                    note('budget', 'factory.js is the declared fork (%s B, EXCEPTIONS.md)' % core_size)
                else:
                    err('budget', 'factory.js exceeds budget %s B' % int(core_budget_bytes))

    # 7. FACTORY.lock vs room and vs this release
    lock_status, lock_path = well_known_status(room, 'FACTORY.lock')
    lock = None
    if lock_status == 'missing':
        err('lock', 'FACTORY.lock is missing')
    elif lock_status != 'ok':
        err('path', well_known_error('FACTORY.lock', lock_status))
    else:
        try:
            lock = load_json(lock_path)
        except Exception as e:
            err('lock', 'FACTORY.lock is not valid JSON: %s' % e)
            lock = None
        if lock is not None and not isinstance(lock, dict):
            err('lock', 'FACTORY.lock root must be an object')
            lock = None
        files = (lock or {}).get('files') if isinstance(lock, dict) else None
        if lock is not None and not isinstance(files, dict):
            err('lock', 'FACTORY.lock is missing a files object')
            files = None
        if isinstance(files, dict):
            for fn, expected in files.items():
                if not isinstance(fn, str) or not fn:
                    err('lock', 'FACTORY.lock has a bad files key')
                    continue
                if target_escapes(fn):
                    err('path', 'FACTORY.lock path escapes the room root')
                    continue
                rp = room / fn
                if rp.is_symlink():
                    err('path', 'FACTORY.lock path is a symlink: %s' % fn)
                    continue
                if not safe_under_room(room, rp):
                    err('lock', 'FACTORY.lock lists %s but the file is missing in the room' % fn)
                    continue
                got = sha256_bytes(rp.read_bytes())
                if not isinstance(expected, str) or got != expected:
                    err('lock', '%s sha256 does not match FACTORY.lock (local DRIFT)' % fn)

    # release compare: factory.js + opt-in factory-*.js that exist on this SHA
    release_js = factory / 'factory' / 'factory.js'
    release_json = factory / 'FACTORY_RELEASE.json'
    release_sha = None
    if release_js.is_file():
        release_sha = sha256_bytes(release_js.read_bytes())
    if release_json.is_file():
        try:
            relj = load_json(release_json)
            rec = relj.get('factory.js') if isinstance(relj, dict) else None
            rec_sha = rec.get('sha256') if isinstance(rec, dict) else None
            if isinstance(rec_sha, str) and release_sha and rec_sha != release_sha:
                note('release', 'FACTORY_RELEASE.json factory.js sha256 does not match factory/factory.js on this SHA')
            if isinstance(rec_sha, str) and not release_sha:
                release_sha = rec_sha
        except Exception as e:
            note('release', 'FACTORY_RELEASE.json could not be read: %s' % e)

    lock_files = (lock or {}).get('files') if isinstance(lock, dict) else None
    if isinstance(lock, dict):
        pinned = lock.get('sourceCommit')
        head = factory_head_sha(factory)
        if isinstance(pinned, str) and head and pinned.lower() != head:
            stale('stale', 'FACTORY.lock sourceCommit %s does not match this factory SHA %s' % (pinned.lower(), head))
        if head and not sha_is_current_enough(factory):
            stale('stale', 'factory checkout is older than minimum SHA %s' % MIN_FACTORY_SHA)
    if isinstance(lock_files, dict) and release_sha:
        fj = lock_files.get('factory.js')
        core_digest = ''
        core_file = room / 'factory.js'
        try:
            if core_file.is_file() and not core_file.is_symlink():
                core_digest = sha256_bytes(core_file.read_bytes())
        except OSError:
            core_digest = ''
        if isinstance(fj, str) and fj != release_sha and not forked_factory_js(site_id, core_digest):
            stale('stale', 'factory.js lock does not match this factory release')
        for fn in SHELL_OPTINS:
            expected = lock_files.get(fn)
            if not isinstance(expected, str):
                continue
            fp = factory / 'factory' / fn
            if not fp.is_file():
                stale('stale', '%s is in the room lock but not on this factory release' % fn)
                continue
            if expected != sha256_bytes(fp.read_bytes()):
                stale('stale', '%s lock does not match this factory release' % fn)
        shell_css = lock_files.get('factory-shell.css')
        rel_css = factory / 'factory' / 'styles.css'
        if isinstance(shell_css, str) and rel_css.is_file():
            if shell_css != sha256_bytes(rel_css.read_bytes()):
                stale('stale', 'factory-shell.css lock does not match this factory release')
        # room styles.css is a skin; do not compare it to the shell

    _ = fail_on_stale  # used by report() / run_check()
    return findings


def report(findings: list[Finding], *, fail_on_stale: bool) -> int:
    errors = [f for f in findings if f.level == 'error']
    stales = [f for f in findings if f.level == 'stale']
    notes = [f for f in findings if f.level == 'note']
    for f in findings:
        print(f)
    print('---')
    print('%d error(s), %d stale, %d note(s)' % (len(errors), len(stales), len(notes)))
    if errors:
        return 1
    if stales and fail_on_stale:
        print('failing on STALE because --fail-on-stale is true')
        return 1
    if stales:
        print('STALE is a warning only (--fail-on-stale is false)')
    return 0


def default_schema_path() -> Path:
    return Path(__file__).resolve().parent / 'room_site.schema.json'


def run_check(room: str | Path, factory: str | Path, *, expect_indexable: bool = True,
              fail_on_stale: bool = False, core_budget_bytes: int = DEFAULT_BUDGET,
              schema_path: str | Path | None = None, print_report: bool = True) -> tuple[int, list[Finding]]:
    room_p = Path(room)
    factory_p = Path(factory)
    sp = Path(schema_path) if schema_path else default_schema_path()
    if not sp.is_file():
        findings = [Finding('error', 'schema', 'schema file is missing: %s' % sp)]
        rc = report(findings, fail_on_stale=fail_on_stale) if print_report else 1
        return rc, findings
    try:
        schema = load_json(sp)
    except Exception as e:
        findings = [Finding('error', 'schema', 'schema is not valid JSON: %s' % e)]
        rc = report(findings, fail_on_stale=fail_on_stale) if print_report else 1
        return rc, findings
    findings = collect(room_p, factory_p, expect_indexable=expect_indexable, fail_on_stale=fail_on_stale,
                       core_budget_bytes=int(core_budget_bytes), schema=schema)
    rc = report(findings, fail_on_stale=fail_on_stale) if print_report else (
        1 if any(f.level == 'error' for f in findings) or (fail_on_stale and any(f.level == 'stale' for f in findings)) else 0
    )
    return rc, findings


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description='Static clone-room checker (local files only).')
    ap.add_argument('--room', required=True, help='path to the room checkout')
    ap.add_argument('--factory', required=True, help='path to the subx-factory checkout')
    ap.add_argument('--expect-indexable', type=parse_bool, default=True,
                    help='true for a lifted room (default true)')
    ap.add_argument('--fail-on-stale', type=parse_bool, default=False,
                    help='true to fail when the lock is STALE vs this release (default false)')
    ap.add_argument('--core-budget-bytes', type=int, default=DEFAULT_BUDGET)
    ap.add_argument('--schema', default=None, help='override path to room_site.schema.json')
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    rc, _ = run_check(args.room, args.factory, expect_indexable=args.expect_indexable,
                      fail_on_stale=args.fail_on_stale, core_budget_bytes=args.core_budget_bytes,
                      schema_path=args.schema)
    return rc


if __name__ == '__main__':
    sys.exit(main())
