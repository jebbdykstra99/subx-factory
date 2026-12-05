// Terms and Privacy links stay in the first viewport on a scaffold shell page.
// Static half always runs. Viewport half runs when Chrome is installed.
// node test/legal_footer_viewport.test.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { runViewport, staticProblems } from '../tools/legal_footer_viewport.mjs';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const css = fs.readFileSync(path.join(root, 'factory', 'styles.css'), 'utf8');
const shell = fs.readFileSync(path.join(root, 'shell', 'v1.2.12', 'styles.css'), 'utf8');
const problems = [];
if (css !== shell) problems.push('factory/styles.css is not byte-identical to shell/v1.2.12/styles.css');
staticProblems(css).forEach((p) => problems.push('css: ' + p));
const view = await runViewport();
if (view.skipped) console.log('skip viewport (' + view.reason + ')');
else view.problems.forEach((p) => problems.push('viewport: ' + p));
assert.deepEqual(problems, [], problems.join('\n'));
console.log('ok   Terms and Privacy are in the first viewport');
