// Chrome fixture: a hostile stylesheet cannot hide or cover the legal bar.
// node test/legal-bar-hostile.test.js
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const fixture = path.join(root, 'test', 'fixtures', 'legal-bar-hostile.html');
const chrome = ['/usr/local/bin/google-chrome', '/usr/bin/google-chrome', '/usr/bin/chromium'].find((p) => fs.existsSync(p));
assert.ok(chrome, 'Chrome is required for the legal-bar fixture');
const require = createRequire(import.meta.url);
const { chromium } = require('/tmp/pw/node_modules/playwright-core');
const browser = await chromium.launch({ executablePath: chrome, args: ['--no-sandbox', '--disable-gpu'] });
const page = await browser.newPage({ viewport: { width: 390, height: 500 } });
await page.goto(pathToFileURL(fixture).href, { waitUntil: 'load' });
const result = await page.evaluate(() => ({
  mark: document.documentElement.getAttribute('data-legal-bar'),
  debug: document.documentElement.getAttribute('data-legal-debug'),
}));
await browser.close();
assert.equal(result.mark, 'ok', 'legal bar stays visible and clickable (' + result.debug + ')');
console.log('ok   legal bar stays visible and clickable');
