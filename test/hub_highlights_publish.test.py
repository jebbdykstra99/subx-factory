import json, os, shutil, subprocess, sys, tempfile
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d=tempfile.mkdtemp(prefix='pubtest-')
def sh(cmd,cwd=d,env=None,check=True):
 p=subprocess.run(cmd,cwd=cwd,shell=True,capture_output=True,text=True,env=env)
 if check and p.returncode: raise SystemExit(cmd+'\n'+p.stdout+p.stderr)
 return p
repo=os.path.join(d,'repo'); bare=os.path.join(d,'bare'); b=os.path.join(d,'bin')
os.makedirs(repo); os.makedirs(b)
sh(f'git init -q --bare -b main {bare}')
sh('git init -q -b main',repo)
for sub in ['hub/src/data','hub/site','tools']: os.makedirs(os.path.join(repo,sub))
shutil.copy(ROOT+'/tools/hub_highlights_publish.py',repo+'/tools/')
with open(repo+'/tools/brand_render.py','w') as f:
 f.write("import sys\na=open('hub/src/data/highlights.json').read()\nsys.exit(0 if a==open('hub/site/highlights.json').read() else 1)\n".replace('\\n','\n'))
state=os.path.join(d,'gh.json')
json.dump({'prs':[]},open(state,'w'))
gh=f"""#!/usr/bin/env python3
import json,sys
p={state!r}
d=json.load(open(p))
a=sys.argv[1:]
if a[:2]==['pr','list']: print(json.dumps(d['prs']))
elif a[:2]==['pr','create']:
 assert '--draft' in a
 d['prs'].append({{'number':len(d['prs'])+1,'headRefName':a[a.index('--head')+1],'isCrossRepository':False}})
 json.dump(d,open(p,'w'))
 print('created')
else: sys.exit(2)
"""
open(b+'/gh','w').write(gh); os.chmod(b+'/gh',0o755)
env=dict(os.environ,PATH=b+':'+os.environ['PATH']); env.pop('GH_TOKEN',None)

def write(items,t='1'):
 data=json.dumps({'generated':t,'items':items})
 for f in ['hub/src/data/highlights.json','hub/site/highlights.json']:
  open(repo+'/'+f,'w').write(data)
 open(repo+'/hub/site/index.html','w').write(t)
write(['a'],'0')
sh('git add -A && git -c user.name=t -c user.email=t@t commit -qm init && git remote add origin '+bare+' && git push -q origin main',repo)

def sync():
 sh('git fetch -q origin && git checkout -q -f -B main origin/main && git reset -q --hard origin/main',repo)

def publish():
 p=sh('python3 tools/hub_highlights_publish.py',repo,env,False)
 print(p.stdout.strip(),p.stderr.strip())
 assert p.returncode==0
sync()
write(['a','b'],'1'); publish()
prs=json.load(open(state))['prs']; assert len(prs)==1
show=lambda br,f: sh(f'git --git-dir={bare} show {br}:{f}').stdout
assert show('chore/highlights-refresh','hub/site/index.html')=='1'
h1=sh(f'git --git-dir={bare} rev-parse chore/highlights-refresh').stdout
sync(); write(['a','b'],'2'); publish()
assert h1==sh(f'git --git-dir={bare} rev-parse chore/highlights-refresh').stdout
sync(); write(['a','b','c'],'3'); publish()
assert json.loads(show('chore/highlights-refresh','hub/site/highlights.json'))['items']==['a','b','c']
assert len(json.load(open(state))['prs'])==1

# main changes the same files; merge still works
sync(); write(['z'],'4')
sh("git add -A && git -c user.name=t -c user.email=t@t commit -qm mainchange && git push -q origin main",repo)
sync(); write(['d'],'5'); publish()
assert json.loads(show('chore/highlights-refresh','hub/site/highlights.json'))['items']==['d']

# after the PR is closed, a new branch is used
st=json.load(open(state)); st['prs']=[]; json.dump(st,open(state,'w'))
sync(); write(['e'],'6'); publish()
assert json.load(open(state))['prs'][0]['headRefName']=='chore/highlights-refresh-2'
shutil.rmtree(d)
print('publisher OK')
