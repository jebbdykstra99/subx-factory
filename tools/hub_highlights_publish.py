#!/usr/bin/env python3
"""Publish the output of tools/hub_highlights_refresh.py as one draft PR. Normal pushes only; never merges or deploys."""
import base64, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFIX = 'chore/highlights-refresh'


def run(*args, check=True, cwd=ROOT, env=None):
    p = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, env=env)
    if check and p.returncode:
        raise SystemExit('command failed: %s\n%s%s' % (' '.join(args[:4]), p.stdout, p.stderr))
    return p


def git(*args, **kw):
    return run('git', *args, **kw).stdout


def allowed(path):
    return path == 'hub/src/data/highlights.json' or path.startswith('hub/site/')


def push(branch):
    token = os.environ.get('GH_TOKEN')
    cmd = ['git']
    env = dict(os.environ)
    if token:
        # Pass the token through the environment, not on the command line.
        auth = base64.b64encode(('x-access-token:' + token).encode()).decode()
        env.update({'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.https://github.com/.extraheader',
                    'GIT_CONFIG_VALUE_0': 'AUTHORIZATION: basic ' + auth})
    cmd += ['push', 'origin', 'HEAD:refs/heads/' + branch]
    run(*cmd, env=env)


def main():
    changed = [l[3:] for l in run('git', 'status', '--porcelain', '--untracked-files=all').stdout.splitlines() if l]
    if not changed:
        print('no changes; no pull request')
        return 0
    bad = [f for f in changed if not allowed(f)]
    if bad:
        raise SystemExit('unexpected changes: ' + ', '.join(bad))

    git('config', 'user.name', 'SubX, LLC')
    git('config', 'user.email', '2501365+jebbdykstra99@users.noreply.github.com')
    base = git('rev-parse', 'HEAD').strip()

    with tempfile.TemporaryDirectory() as tmp:
        for f in changed:
            os.makedirs(os.path.dirname(os.path.join(tmp, f)), exist_ok=True)
            shutil.copy2(os.path.join(ROOT, f), os.path.join(tmp, f))

        prs = json.loads(run('gh', 'pr', 'list', '--state', 'open', '--base', 'main', '--limit', '100',
                             '--json', 'number,headRefName,isCrossRepository').stdout)
        prs = [p for p in prs if not p.get('isCrossRepository') and
               (p['headRefName'] == PREFIX or p['headRefName'].startswith(PREFIX + '-'))]
        remote = {}
        for line in git('ls-remote', '--heads', 'origin').splitlines():
            sha, ref = line.split('\t', 1)
            remote[ref.replace('refs/heads/', '', 1)] = sha

        if len(prs) > 1:
            raise SystemExit('more than one open Highlights refresh PR; leaving them alone')
        if prs:
            branch = prs[0]['headRefName']
            existing = True
        else:
            branch, n, existing = PREFIX, 1, False
            while branch in remote:
                n += 1
                branch = '%s-%d' % (PREFIX, n)

        # The generated files are saved in tmp. Return the work tree to base before switching branches.
        for f in changed:
            tracked = run('git', 'ls-files', '--error-unmatch', '--', f, check=False).returncode == 0
            if tracked:
                git('checkout', base, '--', f)
            else:
                os.remove(os.path.join(ROOT, f))

        if existing:
            git('fetch', 'origin', 'refs/heads/' + branch)
            git('checkout', '-B', branch, 'FETCH_HEAD')
            # Keep the whole rendered hub consistent: merge main normally, then resolve conflicts in these
            # generated files in favor of main before writing the new snapshot.
            m = run('git', 'merge', '--no-edit', base, check=False)
            if m.returncode:
                conflicts = [f for f in git('diff', '--name-only', '--diff-filter=U').splitlines() if f]
                unexpected = [f for f in conflicts if not allowed(f)]
                if not conflicts or unexpected:
                    run('git', 'merge', '--abort', check=False)
                    raise SystemExit('merge conflicts; leaving the PR as it is: ' + ', '.join(unexpected))
                git('checkout', '--theirs', '--', *conflicts)
                git('add', '--', *conflicts)
                git('commit', '--no-edit')
            # Start from main's rendered state so stamps that main removed do not linger.
            main_files = set(git('ls-tree', '-r', '--name-only', base, '--', 'hub/src/data/highlights.json', 'hub/site').splitlines())
            cur_files = set(git('ls-files', '--', 'hub/src/data/highlights.json', 'hub/site').splitlines())
            for f in sorted(cur_files - main_files):
                git('rm', '-q', '--', f)
            git('checkout', base, '--', 'hub/src/data/highlights.json', 'hub/site')
        else:
            git('checkout', '-B', branch, base)

        for f in changed:
            os.makedirs(os.path.dirname(os.path.join(ROOT, f)), exist_ok=True)
            shutil.copy2(os.path.join(tmp, f), os.path.join(ROOT, f))
        git('add', '--', 'hub/src/data/highlights.json', 'hub/site')
        run(sys.executable, 'tools/brand_render.py', '--check')

        def items(ref):
            return json.loads(git('show', ref + ':hub/src/data/highlights.json')).get('items')

        # The previous open PR already shows the same posts: do not add another commit just for the time.
        if existing:
            prev = remote.get(branch)
            if prev and items(prev) == json.load(open(os.path.join(ROOT, 'hub/src/data/highlights.json'))).get('items'):
                print('open refresh PR already has these Highlights; no change')
                return 0

        staged = run('git', 'diff', '--cached', '--quiet', check=False).returncode != 0
        if staged:
            git('commit', '-m', 'hub: refresh the subx.it Highlights snapshot')
        push(branch)

    if not existing:
        run('gh', 'pr', 'create', '--draft', '--base', 'main', '--head', branch,
            '--title', 'hub: refresh the subx.it Highlights snapshot',
            '--body', 'Automated daily refresh of the subx.it Highlights snapshot and the cache stamps that follow it. '
                      'Only posts already published by room operators or stewards in live, unheld rooms with licensed imagery. '
                      'Nothing is deployed by this workflow. Review and merge by hand.')
    print('published on ' + branch)
    return 0


if __name__ == '__main__':
    sys.exit(main())
