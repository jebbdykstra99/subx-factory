// factory.js stays inside the 255000 byte core cap, and the big features
// stay in opt-in files instead of the core.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const corePath = path.join(root, 'factory', 'factory.js');
const core = fs.readFileSync(corePath);
const text = core.toString('utf8');
const rel = JSON.parse(fs.readFileSync(path.join(root, 'FACTORY_RELEASE.json'), 'utf8'));
const budget = rel.coreBudgetBytes || 255000;

assert.ok(budget <= 255000, 'release budget is at most 255000');
assert.ok(core.length <= budget, 'factory.js is ' + core.length + ' B, budget ' + budget);
assert.equal(rel['factory.js'].bytes, core.length);

const stubs = [
  ['renderWatchlist', 'factory-gp.js'],
  ['fetchF1Cards', 'factory-gp.js'],
  ['fetchNwsCards', 'factory-rail.js'],
  ['fetchBartCards', 'factory-rail.js'],
  ['reportTriage', 'factory-reports.js']
];
for (const [fn, file] of stubs) {
  const stub = new RegExp('function ' + fn + '\\([^)]*\\) \\{ // ' + file);
  assert.match(text, stub, fn + ' stays a stub for ' + file);
}
assert.ok(text.indexOf("new Error('factory-gp.js not loaded')") !== -1);
assert.ok(text.indexOf("new Error('factory-rail.js not loaded')") !== -1);
assert.ok(text.indexOf('function loadSigninModule()') !== -1);
assert.ok(text.indexOf('factory-signin.js') !== -1);
assert.equal(text.indexOf('signInWithPopup'), -1, 'Google popup stays in factory-signin.js');
assert.equal(text.indexOf('signInWithRedirect'), -1, 'Google redirect stays in factory-signin.js');

for (const file of ['factory-gp.js', 'factory-rail.js', 'factory-reports.js', 'factory-signin.js', 'factory-hero.js', 'factory-featured.js']) {
  const body = fs.readFileSync(path.join(root, 'factory', file));
  assert.ok(body.length > 500, file + ' is a real opt-in file');
  assert.ok(!core.equals(body));
}
const signin = fs.readFileSync(path.join(root, 'factory', 'factory-signin.js'), 'utf8');
assert.ok(signin.indexOf('signInWithPopup') !== -1, 'popup lives in the lazy sign-in file');

console.log('ok   factory.js ' + core.length + ' B <= ' + budget + ' and big features stay lazy');
