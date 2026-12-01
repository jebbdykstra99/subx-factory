// Node unit test for factory-hero.js scrim allowlist (no Chrome).
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const code = fs.readFileSync(path.join(ROOT, 'factory/factory-hero.js'), 'utf8');

const document = {
  readyState: 'complete',
  getElementById() { return null; },
  querySelector() { return null; },
  createElement() { return { style: {}, setAttribute() {}, appendChild() {}, textContent: '' }; },
  addEventListener() {},
  head: { appendChild() {} },
  documentElement: {},
  body: { appendChild() {} }
};
const window = { SubxHero: undefined, document, addEventListener() {} };
document.defaultView = window;
vm.runInNewContext(code, { window, document, console });
const { scrimOk, skin } = window.SubxHero;
if (typeof scrimOk !== 'function') {
  console.error('FAIL SubxHero.scrimOk is not exported');
  process.exit(1);
}

let fails = 0;
function ok(cond, msg) {
  console.log((cond ? 'ok   ' : 'FAIL ') + msg);
  if (!cond) fails++;
}

const allow = [
  '#000',
  '#112233',
  '#11223344',
  'rgb(0, 0, 0)',
  'rgba(0,0,0,.45)',
  'rgb(0 0 0 / 45%)',
  'hsl(210, 50%, 10%)',
  'hsla(210 50% 10% / 0.4)',
  'linear-gradient(180deg, rgba(0,0,0,.45) 0%, rgba(0,0,0,0) 100%)',
  'linear-gradient(to bottom, #000 0%, #0000 100%)',
  'radial-gradient(circle, rgba(0,0,0,.5) 0%, rgba(0,0,0,0) 70%)',
  'radial-gradient(circle at center, #00000080 0%, #0000 100%)'
];
const deny = [
  '',
  'red',
  'transparent',
  'url(https://evil.example/x.png)',
  'u\\72l(https://evil.example/x.png)',
  'image-set(url(https://evil.example/x.png) 1x)',
  'expression(alert(1))',
  'javascript:alert(1)',
  'linear-gradient(url(https://evil.example/x.png), #000)',
  'linear-gradient(180deg, rgba(0,0,0,.45), url(x))',
  'linear-gradient(red, blue)',
  '#xyz',
  'rgb()',
  'a'.repeat(601)
];

allow.forEach((s) => ok(scrimOk(s) === true, 'allow: ' + s));
deny.forEach((s) => ok(scrimOk(s) === false, 'deny: ' + (s.length > 80 ? s.slice(0, 60) + '... (' + s.length + ' chars)' : s)));

// hxSkin must refuse a blocklist bypass and accept a real gradient.
function elStub() {
  return {
    style: {},
    querySelector() { return null; },
    appendChild(child) { this.child = child; return child; }
  };
}
const bad = elStub();
skin(bad, { scrim: 'u\\72l(https://evil.example/x.png)' });
ok(!bad.child, 'hxSkin refuses CSS-escape url bypass (no scrim node)');

const good = elStub();
const grad = 'linear-gradient(180deg, rgba(0,0,0,.45) 0%, rgba(0,0,0,0) 100%)';
skin(good, { scrim: grad });
ok(good.child && good.child.className === 'hx-scrim' && good.child.style.background === grad,
  'hxSkin applies an allowlisted gradient to .hx-scrim');

console.log('\n' + fails + ' failure(s)');
process.exit(fails ? 1 : 0);
