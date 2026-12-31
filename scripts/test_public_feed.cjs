// The regular Node discovery includes this bridge; service tests stay colocated.
const test = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');
test('public host lists remain identical and contain no duplicates', () => {
  const root = path.resolve(__dirname, '..');
  const service = fs.readFileSync(path.join(root, 'services/macro-evening-feed/feed.mjs'), 'utf8');
  const screen = fs.readFileSync(path.join(root, 'site/evening_desk.js'), 'utf8');
  const extract = name => {
    const match = service.match(new RegExp(`const ${name} = new Set\\('([^']+)'`));
    assert.ok(match, name);
    const values = match[1].toLowerCase().split(' ');
    assert.equal(new Set(values).size, values.length, `${name}: duplicate`);
    return values;
  };
  extract('handles');
  const expected = ['x.com', ...extract('press'), ...extract('official')].sort();
  const match = screen.match(/const feedHosts = new Set\("([^"]+)"/);
  assert.ok(match);
  const actual = match[1].split(' ').sort();
  assert.equal(new Set(actual).size, actual.length);
  assert.deepEqual(actual, expected);
});
test('embedded browser validator is reproducibly generated from the receiver', () => {
  const root=path.resolve(__dirname,'..');
  const editorial=fs.readFileSync(path.join(root,'services/macro-evening-feed/editorial.mjs'),'utf8').replaceAll('export function ','function ');
  const feed=fs.readFileSync(path.join(root,'services/macro-evening-feed/feed.mjs'),'utf8').split('export async function authenticate')[0]
    .replace("import {validateV2} from './editorial.mjs';\n",'').replaceAll('export const ','const ').replaceAll('export function ','function ');
  const expected='// BEGIN GENERATED PUBLIC CONTRACT\nvar EveningFeedContract = (() => {\n'+editorial+'\n'+feed+'\nreturn {validate,validatePublic};\n})();\n// END GENERATED PUBLIC CONTRACT\n';
  assert.ok(fs.readFileSync(path.join(root,'site/evening_desk.js'),'utf8').startsWith(expected));
});
test('public feed service regression suite', () => {
  const result = spawnSync(process.execPath, ['--test', 'services/macro-evening-feed/feed.test.mjs', 'services/macro-evening-feed/editorial.test.mjs', 'services/macro-evening-feed/validation-diagnostics.test.mjs', 'services/macro-evening-feed/private-validation.test.mjs'], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', timeout: 60000,
    env: Object.fromEntries(Object.entries(process.env).filter(([key]) => key !== 'NODE_TEST_CONTEXT'))
  });
  assert.ifError(result.error);
  assert.equal(result.status, 0, result.stdout + result.stderr);
});
