// Deterministic regression test: account notices clear on sign-out, and 18+ consent UI is readable.
// Usage: node test/signout_notices_contrast.test.mjs [root-directory] [master|room]
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(process.argv[2] || path.join(here, '..'));
const mode = process.argv[3] || (fs.existsSync(path.join(root, 'factory', 'factory-signin.js')) ? 'master' : 'room');
const base = mode === 'master' ? path.join(root, 'factory') : root;
const read = f => fs.readFileSync(path.join(base, f), 'utf8');
const css = read(mode === 'master' || !fs.existsSync(path.join(base, 'factory-shell.css')) ? 'styles.css' : 'factory-shell.css');
const signin = read('factory-signin.js');
const core = read('factory.js');

function rgb(hex) {
  assert.match(hex, /^#[0-9a-f]{6}$/i);
  return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
}
function ratio(a, b) {
  const lum = c => {
    const v = c.map(x => { x /= 255; return x <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); });
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
  };
  const x = lum(a), y = lum(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}
const clean = css.replace(/\/\*[\s\S]*?\*\//g, '');
const rules = [...clean.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(m => ({ selectors: m[1].split(',').map(s => s.trim()), body: m[2] }));
function declaration(body, name) {
  const found = [...body.matchAll(new RegExp('(?:^|;)\\s*' + name + '\\s*:\\s*([^;]+)', 'g'))];
  return found.length ? found[found.length - 1][1].replace(/!important/g, '').trim() : null;
}
function declared(selector, name) {
  let value = null;
  for (const r of rules) if (r.selectors.includes(selector)) {
    const v = declaration(r.body, name);
    if (v !== null) value = v;
  }
  assert.notEqual(value, null, selector + ' must declare ' + name);
  return value;
}
const gp = mode === 'room' && core.includes('age-attest-go');
const themes = gp ? ['gpchat'] : ['light', 'dark'];

function token(name, theme) {
  let value = null;
  const scopes = gp ? [':root'] : ['html[data-subx-shell]'].concat(theme === 'dark' ? ['html[data-subx-shell][data-theme="dark"]'] : []);
  for (const scope of scopes) for (const r of rules) {
    if (r.selectors.includes(scope)) {
      const v = declaration(r.body, name);
      if (v !== null) value = v;
    }
  }
  assert.notEqual(value, null, theme + ' missing ' + name);
  const nested = value.match(/^var\((--[\w-]+)\)$/);
  return nested ? token(nested[1], theme) : value;
}
for (const theme of themes) {
  const prefix = gp ? '' : 'html[data-subx-shell] ';
  const links = gp ? ['.age-attest .conv-modal-check a'] :
    [prefix + '.conv-modal-check a', prefix + '.legal-consent a', prefix + '.age-attest .conv-modal-check a'];
  const button = gp ? '.age-attest .name-prompt-actions #age-attest-go:disabled' :
    prefix + '.age-attest .name-prompt-actions #age-attest-go:disabled';
  const resolve = v => {
    const m = v.match(/^var\((--[\w-]+)\)$/);
    assert(m, 'Use an existing design token, got ' + v);
    return rgb(token(m[1], theme));
  };
  for (const selector of links) {
    const fg = resolve(declared(selector, 'color'));
    for (const bgName of ['--surface', '--bg']) {
      const c = ratio(fg, rgb(token(bgName, theme)));
      assert(c >= 4.5, theme + ' ' + selector + ' contrast ' + c.toFixed(2) + ' < 4.5 on ' + bgName);
    }
  }
  const c = ratio(resolve(declared(button, 'color')), resolve(declared(button, 'background')));
  assert(c >= 4.5, theme + ' disabled Continue contrast ' + c.toFixed(2) + ' < 4.5');
  assert.equal(declared(button, 'opacity'), '1', 'disabled Continue must not fade its text');
  assert.match(declared(button, 'border'), /var\(--/);
  console.log('ok   ' + theme + ' consent link and disabled Continue tokens meet contrast thresholds');
}

function extract(name) {
  const start = core.indexOf('  function ' + name + '(');
  assert(start >= 0, 'missing ' + name);
  return core.slice(start, core.indexOf('\n  }', start) + 4);
}

const chrome = [process.env.CHROME, '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find(p => p && fs.existsSync(p));
let puppeteer = null;
try { puppeteer = (await import('puppeteer-core')).default; } catch { /* static checks still ran */ }
if (!chrome || !puppeteer) {
  console.log('skip browser notice checks (requires Chrome and puppeteer-core); static contrast checks passed');
} else {
  const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ['--no-sandbox'] });
  try {
    for (const viewport of [{width:1280,height:800},{width:390,height:844}]) {
      const page = await browser.newPage();
      await page.setViewport(viewport);
      page.on('pageerror',e=>console.error('pageerror',e.message));
      await page.setRequestInterception(true);
      page.on('request',r=>r.respond({status:200,contentType:'text/html',body:'<!doctype html><html><head></head><body></body></html>'}));
      await page.goto('http://local.test/');
      await page.setContent('<!doctype html><html><head></head><body><div id="thoughts-compose-wrap"></div><div id="chat-thread-view"><div class="chat-compose"></div></div><div id="stories-composer-err"></div><div id="nest-add-err"></div><div id="profile-edit-err"></div><div id="name-prompt" hidden><div id="name-prompt-err"></div></div><div id="name-prefix-nudge" hidden></div><div id="early-welcome" hidden></div></body></html>');
      await page.addStyleTag({content: css});
      const setup = [
        "window.listeners=[];",
        "window.observations=[];",
        "window.NativeMutationObserver=window.MutationObserver;",
        "window.MutationObserver=class extends window.NativeMutationObserver{observe(target,options){observations.push({target,options});return super.observe(target,options);}};",
        "window.auth={currentUser:null,onAuthStateChanged(fn){listeners.push(fn);return function(){};},getRedirectResult(){return Promise.resolve({user:null});}};",
        "window.setUser=function(u){auth.currentUser=u;listeners.slice().forEach(fn=>fn(u));};",
        ...['composeErr','chatErr','storiesErr','toast'].map(extract),
        "window.notices={composeErr,chatErr,storiesErr,toast};",
        "window.__subxSigninHost={install(api){window.api=api;},composeErr,fbAuth:null,authPersistPromise:Promise.resolve()};"
      ].join('\n');
      await page.addScriptTag({content: setup});
      await page.addScriptTag({content: signin});

      const fail = await page.evaluate(async () => {
        const tick=()=>new Promise(r=>setTimeout(r,20));
        const fail=[];
        const check=(ok,msg)=>{if(!ok)fail.push(msg);};
        const el=id=>document.getElementById(id);
        const text=id=>(el(id)||{textContent:''}).textContent;
        // Firebase may become available after the lazy module loads.
        window.__subxSigninHost.fbAuth=window.auth;
        await window.api.handleRedirectResult();
        check(window.listeners.length===1,'cleanup attaches when Firebase becomes available');
        await window.api.handleRedirectResult();
        check(window.listeners.length===1,'cleanup attaches only once');

        const verify='Verify your email before posting. Check your inbox, then refresh.';
        notices.composeErr('Could not load site.json');
        setUser(null); await tick();
        check(text('thoughts-compose-err')==='Could not load site.json','initial signed-out state preserves boot errors');

        for (let round=0;round<2;round++) {
          setUser({uid:'member'});
          notices.composeErr(verify);
          notices.chatErr('Chat account notice');
          notices.storiesErr('Story account notice');
          for(const id of ['nest-add-err','name-prompt-err','profile-edit-err']) el(id).textContent='Account notice';
          for(const id of ['name-prompt','name-prefix-nudge','early-welcome']) el(id).hidden=false;
          notices.toast('Account toast');
          await tick();
          check(text('thoughts-compose-err')===verify,'unverified member sees verification notice');
          setUser(null);
          check(text('thoughts-compose-err')==='','composer notice clears synchronously on sign-out');
          await tick();
          for(const id of ['thoughts-compose-err','chat-compose-err','stories-composer-err','nest-add-err','name-prompt-err','profile-edit-err'])
            check(text(id)==='','cleared #'+id+', got '+text(id));
          for(const id of ['name-prompt','name-prefix-nudge','early-welcome']) check(el(id).hidden,'hidden #'+id);
          check(![...document.body.children].some(e=>e.textContent==='Account toast'),'account toast removed');
        }

        setUser({uid:'member'});
        notices.composeErr(verify);
        setUser(null);
        notices.composeErr('Chat teardown error');
        await tick();
        check(text('thoughts-compose-err')==='','notice written during sign-out teardown is cleared');

        notices.composeErr('Account created. Verify your email before posting.');
        notices.chatErr('Verify your email before you chat.');
        notices.toast(verify);
        el('name-prefix-nudge').hidden=false;
        await tick();
        check(text('thoughts-compose-err')==='','late verification notice is suppressed');
        check(text('chat-compose-err')==='','late chat verification notice is suppressed');
        check(![...document.body.children].some(e=>e.textContent===verify),'late verification toast is suppressed');
        check(el('name-prefix-nudge').hidden,'late display-name notice is suppressed');

        notices.composeErr('Sign in to post. Guest can only browse.');
        setUser(null); await tick();
        check(text('thoughts-compose-err')==='Sign in to post. Guest can only browse.','repeated signed-out event preserves guest prompt');

        setUser({uid:'member'});
        notices.composeErr('Feed is not connected.');
        setUser(null); await tick();
        check(text('thoughts-compose-err')==='Feed is not connected.','public feed error is preserved');

        setUser({uid:'member'});
        notices.composeErr('This room account is suspended.');
        setUser(null); await tick();
        check(text('thoughts-compose-err')==='This room account is suspended.','suspension explanation is preserved');

        // Direct account switches, with either Firebase listener order.
        for (const coreFirst of [true,false]) {
          notices.composeErr('');
          const unverified={uid:'unverified',emailVerified:false};
          const verified={uid:'verified',emailVerified:true};
          const another={uid:'another-unverified',emailVerified:false};
          const coreListener=u=>{if(u&&!u.emailVerified)notices.composeErr(verify);};
          if(coreFirst)listeners.unshift(coreListener);else listeners.push(coreListener);
          try {
            setUser(unverified);await tick();
            check(text('thoughts-compose-err')===verify,'unverified account shows verification notice');
            setUser(unverified);await tick();
            check(text('thoughts-compose-err')===verify,'same unverified account keeps its verification notice');
            notices.chatErr('Verify your email before you chat.');
            notices.storiesErr(verify);
            notices.toast(verify);
            notices.composeErr(verify);
            el('profile-edit-err').textContent='Feed: public error';
            setUser(verified);
            check(text('thoughts-compose-err')==='','direct switch to verified account clears verification notice synchronously');
            await tick();
            check(!Object.values({
              a:text('thoughts-compose-err'),b:text('chat-compose-err'),c:text('stories-composer-err')
            }).some(v=>/Verify your email/i.test(v)),'direct switch clears all verification notices');
            check(![...document.body.children].some(e=>e.textContent===verify),'direct switch removes verification toast');
            check(text('profile-edit-err')==='Feed: public error','direct switch preserves unrelated public error');
            setUser(another);await tick();
            check(text('thoughts-compose-err')===verify,'switch to unverified account shows its own verification notice');
          } finally {
            listeners.splice(listeners.indexOf(coreListener),1);
          }
          setUser(null);await tick();
          el('profile-edit-err').textContent='';
        }

        setUser({uid:'member'});
        await tick();
        setUser(null);await tick();
        // Notices created for the first time after sign-out must still be suppressed.
        for(const id of ['thoughts-compose-err','chat-compose-err']) el(id)?.remove();
        await tick();
        notices.composeErr(verify);
        notices.chatErr(verify);
        await tick();
        check(text('thoughts-compose-err')==='','recreated composer notice is suppressed');
        check(text('chat-compose-err')==='','recreated chat notice is suppressed');
        const stories=document.createElement('div');
        stories.id='stories-composer';
        stories.innerHTML='<div><div id="stories-composer-err"></div></div>';
        el('stories-composer-err').remove();
        document.body.appendChild(stories);
        await tick();
        el('stories-composer-err').textContent=verify;
        await tick();
        check(text('stories-composer-err')==='','notice in a newly added dialog is suppressed');

        check(observations.some(o=>o.target===document.body&&o.options.childList&&!o.options.subtree),'observer watches direct body children');
        check(observations.every(o=>o.target!==document&&o.target!==document.documentElement&&
          (!o.options.subtree || /-err$/.test(o.target.id)||['name-prefix-nudge','early-welcome'].includes(o.target.id))),
          'observer does not watch the whole document');

        const dialog=document.createElement('div');
        dialog.innerHTML='<div class="name-prompt age-attest"><div class="name-prompt-card" style="background:var(--surface)"><label class="conv-modal-check"><a href="terms.html">Terms</a><a href="privacy.html">Privacy</a></label><div class="name-prompt-actions"><button id="age-attest-go" disabled>Continue</button></div></div></div><div id="cv-auth-overlay" style="background:var(--surface)"><label class="conv-modal-check"><a href="terms.html">Join terms</a></label><button class="conv-modal-submit" disabled>Sign In</button></div>';
        document.body.appendChild(dialog);
        return fail;
      });
      assert.deepEqual(fail, [], viewport.width + 'px: ' + fail.join('; '));

      for (const theme of themes) {
        const measured = await page.evaluate(theme => {
          if (theme!=='gpchat') {
            document.documentElement.setAttribute('data-subx-shell','');
            document.documentElement.setAttribute('data-theme',theme);
          }
          const parse=s=>(s.match(/[\d.]+/g)||[]).map(Number);
          const lum=c=>{const v=c.slice(0,3).map(x=>{x/=255;return x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4);});return .2126*v[0]+.7152*v[1]+.0722*v[2];};
          return [...document.querySelectorAll('.age-attest a,#age-attest-go,#cv-auth-overlay a')].map(e=>{
            let p=e,bg=[255,255,255];
            while(p){const c=parse(getComputedStyle(p).backgroundColor);if(c.length>=3&&(c.length<4||c[3]===1)){bg=c;break;}p=p.parentElement;}
            const a=lum(parse(getComputedStyle(e).color)),b=lum(bg);
            return {text:e.textContent,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};
          });
        },theme);
        for(const m of measured) assert(m.ratio>=4.5,theme+' rendered '+m.text+' contrast '+m.ratio.toFixed(2));
      }
      console.log('ok   ' + viewport.width + 'x' + viewport.height + ' sign-out notices and rendered contrast');
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
