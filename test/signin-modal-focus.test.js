// Focus stays inside the sign-in dialog. A standard-room fixture, not gpchat.
// node test/signin-modal-focus.test.js
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { chromium } from 'playwright';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const rules = fs.readFileSync(path.join(root, 'RULES.md'), 'utf8');
assert.ok(
  rules.includes('While an aria-modal dialog is open, the fixed legal bar has 0 tab stops.'),
  'RULES.md states the legal bar has 0 tab stops while a dialog is open',
);

const fixture = path.join(root, 'test', 'fixtures', 'standard-signin', 'index.html');
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 390, height: 500 } });
await page.goto(pathToFileURL(fixture).href, { waitUntil: 'load' });
await page.click('#auth-signin');
await page.waitForFunction(() => document.getElementById('cv-auth-overlay').classList.contains('open'));

const opened = await page.evaluate(() => ({
  footer: document.querySelector('.legal-footer').inert,
  main: document.querySelector('main').inert,
  nav: document.querySelector('nav').inert,
  dialog: document.getElementById('cv-auth-overlay').inert,
}));
assert.equal(opened.footer, true, 'legal footer is inert while the dialog is open');
assert.equal(opened.main, true, 'main is inert while the dialog is open');
assert.equal(opened.nav, true, 'nav is inert while the dialog is open');
assert.equal(opened.dialog, false, 'the dialog itself is not inert');

async function walk(shift, times) {
  const hits = [];
  for (let i = 0; i < times; i++) {
    await page.keyboard.press(shift ? 'Shift+Tab' : 'Tab');
    const where = await page.evaluate(() => {
      const el = document.activeElement;
      const dialog = document.getElementById('cv-auth-overlay');
      const bar = el && el.closest && el.closest('.legal-footer');
      return {
        inside: !!(el && dialog.contains(el)),
        bar: !!bar,
        id: el && el.id,
      };
    });
    hits.push(where);
  }
  return hits;
}

const forward = await walk(false, 40);
const back = await walk(true, 40);
const left = [...forward, ...back].filter((h) => !h.inside || h.bar);
assert.equal(left.length, 0, 'Tab and Shift+Tab stay inside the dialog, 0 stops on .legal-footer a ' + JSON.stringify(left.slice(0, 3)));

await page.click('#cv-modal-close');
await page.waitForFunction(() => !document.getElementById('cv-auth-overlay').classList.contains('open'));
const closed = await page.evaluate(() => ({
  footer: document.querySelector('.legal-footer').hasAttribute('inert'),
  main: document.querySelector('main').hasAttribute('inert'),
  focus: document.activeElement && document.activeElement.id,
}));
assert.equal(closed.footer, false, 'inert is removed from the legal footer on close');
assert.equal(closed.main, false, 'inert is removed from main on close');
assert.equal(closed.focus, 'auth-signin', 'focus returns to the Sign in button');
await browser.close();
console.log('ok   sign-in dialog traps focus and clears inert on close');
