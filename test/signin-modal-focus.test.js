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
assert.ok(
  rules.includes('0 tab stops outside the dialog, including after 200ms'),
  'RULES.md states 0 tab stops outside the dialog, including after 200ms',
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

await page.focus('#cv-guest-login');
await page.keyboard.press('Tab');
await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => resolve())));
const afterTab = await page.evaluate(() => {
  const el = document.activeElement;
  const dialog = document.getElementById('cv-auth-overlay');
  return {
    inside: !!(el && dialog && dialog.contains(el)),
    body: el === document.body,
    hiddenPanel: !!(el && el.closest && el.closest('#cv-panel-register')),
  };
});
assert.equal(afterTab.body, false, 'Tab from guest login never lands on body');
assert.equal(afterTab.inside, true, 'Tab from guest login stays in #cv-auth-overlay');
assert.equal(afterTab.hiddenPanel, false, 'Tab skips #cv-panel-register display:none');
await page.waitForTimeout(200);
const afterWait = await page.evaluate(() => {
  const el = document.activeElement;
  const dialog = document.getElementById('cv-auth-overlay');
  return { inside: !!(el && dialog && dialog.contains(el)), body: el === document.body };
});
assert.equal(afterWait.body, false, 'focus is still not body after 200ms');
assert.equal(afterWait.inside, true, 'focus is still inside the dialog after 200ms');

await page.click('#cv-modal-close');
await page.waitForFunction(() => !document.getElementById('cv-auth-overlay').classList.contains('open'));
const closed = await page.evaluate(() => {
  const el = document.activeElement;
  const cs = el ? getComputedStyle(el) : null;
  return {
    footer: document.querySelector('.legal-footer').hasAttribute('inert'),
    main: document.querySelector('main').hasAttribute('inert'),
    focus: el && el.id,
    visible: !!(el && el !== document.body && cs && cs.display !== 'none' && cs.visibility !== 'hidden' && !el.inert),
  };
});
assert.equal(closed.footer, false, 'inert is removed from the legal footer on close');
assert.equal(closed.main, false, 'inert is removed from main on close');
assert.equal(closed.focus, 'auth-signin', 'focus returns to the Sign in button');
assert.equal(closed.visible, true, 'focus after close is a visible control');

await page.setViewportSize({ width: 390, height: 500 });
await page.evaluate(() => {
  document.getElementById('cv-auth-overlay').classList.add('open');
});
await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => resolve())));
const scriptOpen = await page.evaluate(() => {
  const el = document.activeElement;
  const dialog = document.getElementById('cv-auth-overlay');
  const cs = el ? getComputedStyle(el) : null;
  return {
    inside: !!(el && dialog && dialog.contains(el)),
    body: el === document.body,
    visible: !!(el && cs && cs.display !== 'none' && cs.visibility !== 'hidden'),
  };
});
assert.equal(scriptOpen.body, false, 'script-opened dialog at 390 does not leave focus on body');
assert.equal(scriptOpen.inside, true, 'script-opened dialog at 390 focuses a control inside the dialog');
assert.equal(scriptOpen.visible, true, 'script-opened dialog at 390 focuses a visible control');

const removed = await page.evaluate(() => {
  const pre = document.getElementById('cv-pre-inert');
  const footer = document.querySelector('.legal-footer');
  document.getElementById('cv-auth-overlay').remove();
  return new Promise((resolve) => {
    requestAnimationFrame(() => resolve({ pre: pre.inert, footer: footer.hasAttribute('inert') }));
  });
});
assert.equal(removed.footer, false, 'removing the overlay clears inert the trap set');
assert.equal(removed.pre, true, 'removing the overlay leaves inert the trap did not set');
await browser.close();
console.log('ok   sign-in dialog traps focus and clears inert on close');
