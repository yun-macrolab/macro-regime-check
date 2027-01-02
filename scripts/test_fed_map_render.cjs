// 연준 입체 지도(site/fed-map.js)의 화면 부분 — 아주 작은 가짜 DOM 위에서 저장소의 자료 파일과 fed-map.js를 그대로 돌린다.
// 3D는 켜지 않는다(THREE를 주지 않는다): 3D를 못 켜는 기기에서도 건물 단추와 카드가 돌아야 한다는 약속을 그대로 시험하는 셈이다.
// 발언은 지어낸 것이다. 실행: node --test scripts/test_fed_map_render.cjs
// 보는 것: 3D를 못 켤 때의 안내와 평면 지도 링크 · 건물 13곳의 단추 · 19명 × 모든 해의 투표권 · 조건 · 성향 · 초안 · 판단 보류 ·
// 걸어온 길의 개수 · 차례와 모자란 것의 안내 · 나라 밖 이력이 빠짐없이 알려진 곳인지 · 최근 발언(최신 · 전언 · 앞날 것은 빼기) ·
// 발언 파일이 깨지거나 없거나 출처가 끊겼을 때 '없음'이라고 하지 않는지 · 주소의 #키.
// 건물 모양 · 이름표 겹침 · 속도는 여기서 볼 수 없다 — 그건 브라우저로 확인한다.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const read = name => fs.readFileSync(path.join(__dirname, '..', 'site', name), 'utf8');
const HTML = read('fed-map.html'), PEOPLE = read('people-data.js'), BUILDINGS = read('fed-map-buildings.js'), JS = read('fed-map.js');
const IDS = [...HTML.matchAll(/\bid="([^"]+)"/g)].map(m => m[1]);
const DATA = (() => { const w = {}; new Function('window', PEOPLE)(w); return w.PEOPLE_DATA; })();
const YEARS = [...new Set(DATA.people.flatMap(p => Object.keys(p)).map(k => (/^voter_(\d{4})$/.exec(k) || [])[1]).filter(Boolean))].sort();

class Elem {
  constructor(tag, doc) {
    this.tag = tag; this.doc = doc; this.attrs = {}; this.kids = []; this.on = {}; this.dataset = {}; this.style = {}; this.className = ''; this.hidden = false;
    this.classList = { add: c => { this.className += ' ' + c; }, toggle() {} };
  }
  set innerHTML(v) { throw new Error('innerHTML을 쓰면 안 된다'); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  append(...xs) { this.kids.push(...xs); }
  prepend(...xs) { this.kids.unshift(...xs); }
  replaceChildren(...xs) { this.kids = xs; }
  addEventListener(type, fn) { (this.on[type] = this.on[type] || []).push(fn); }
  click() { for (const fn of this.on.click || []) fn({}); }
  get children() { return this.kids.filter(k => k instanceof Elem); }
  get textContent() { return this.kids.map(k => (k instanceof Elem ? k.textContent : String(k))).join(''); }
  set textContent(v) { this.kids = [String(v)]; }
  contains() { return false; }
}
const all = (n, pred, out = []) => { if (n instanceof Elem) { if (pred(n)) out.push(n); n.kids.forEach(k => all(k, pred, out)); } return out; };
const button = (n, text) => all(n, x => x.tag === 'button' && x.textContent === text)[0];

/* answer: 발언 파일(객체) · 숫자(HTTP 오류) · Error(받지 못함) */
async function boot(answer, { hash = '', now = '2027-01-15T03:00:00Z' } = {}) {
  const doc = { ids: {}, activeElement: null, createElement: tag => new Elem(tag, doc), getElementById: id => doc.ids[id] || null };
  for (const id of IDS) doc.ids[id] = new Elem('div', doc);
  doc.body = new Elem('body', doc);
  const calls = [], Real = Date, at = Real.parse(now);
  const scope = {
    document: doc, console, performance, URLSearchParams, addEventListener() {}, matchMedia: () => ({ matches: false }),
    location: { hash, search: '', pathname: '/fed-map.html' }, history: { replaceState: (a, b, h) => { scope.location.hash = h.startsWith('#') ? h : ''; } },
    fetch: async url => { calls.push(url); if (answer instanceof Error) throw answer; return typeof answer === 'number' ? { ok: false, status: answer } : { ok: true, json: async () => structuredClone(answer) }; },
    Date: class extends Real { constructor(...a) { super(...(a.length ? a : [at])); } static now() { return at; } },
  };
  scope.window = scope; vm.createContext(scope);
  for (const [name, code] of [['people-data.js', PEOPLE], ['fed-map-buildings.js', BUILDINGS], ['fed-map.js', JS]]) vm.runInContext(code, scope, { filename: name });
  for (let i = 0; i < 6; i++) await new Promise(r => setImmediate(r));
  const $ = id => doc.ids[id], open = p => { const s = p.seat === 'board' ? '이사회' : DATA.districts.find(d => d.president_key === p.key).bank_ko.replace(' 연은', ''); button($('banks'), s).click(); if (p.seat === 'board') button($('card'), p.name_ko.split(' ').at(-1)).click(); return $('card').textContent; };
  return { $, calls, open, scope };
}
const remark = (who, said_on, more = {}) => ({ id: '0123456789ab', who, said_on, venue: '연설', access: '직접', topic: '지어낸 주제', quote: '', vs_base: '평소와 같음', basis: [{ path: 'baseline.usual', text: '지어낸 근거' }], why: '', conditional: '', dissent: '', source: '지어낸 출처', title: '', tags: [], baseline_asof: '2026-12-01', baseline_review: 'draft', ...more });
const file = (remarks, sources = {}) => ({ schema: 'people-remarks/2', asof: '2027-01-14', window_from: '2026-06-01', remarks, held: 0, sources });
const src = code => ({ code, at: '2027-01-14T08:00:00+09:00', since: '2027-01-02T08:00:00+09:00' });

test('3D를 못 켜면 안내와 평면 지도 링크를 보이고 건물 단추 13개는 그대로 쓴다', async () => {
  const { $, calls } = await boot(file([]));
  assert.equal($('no3d').hidden, false);
  assert.ok($('no3d').textContent.includes('3D를 켤 수 없다'));
  assert.deepEqual(all($('no3d'), n => n.tag === 'a').map(a => a.href), ['people.html#sec-dmap']);
  assert.equal($('banks').children.length, 13);
  assert.equal($('card').hidden, true);
  assert.deepEqual(calls, ['data/people_remarks.json']);
});

test('19명 × 모든 해 — 투표권 · 조건 · 성향 · 초안 · 판단 보류가 자료와 같다', async () => {
  assert.equal(DATA.people.length, 19);
  const { $, open } = await boot(file([]));
  for (const y of YEARS) {
    button($('years'), `${y} 투표권`).click();
    for (const p of DATA.people) {
      const card = open(p), v = p['voter_' + y], word = typeof v !== 'boolean' ? '자료 없음' : !v ? '없음' : (p.voter_note || '').includes(y) ? '있음(조건부)' : '있음';
      assert.ok(card.includes(p.name_ko), p.key);
      assert.ok(card.includes(`${p.camp || '성향 미정'} · ${y} 투표권 ${word}`), `${p.key} ${y}: ${card}`);
      assert.equal(card.includes('초안(사람이 확인하기 전)'), p.review !== 'approved', p.key);
      assert.equal(card.includes('위치는 판단 보류'), !!p.camp && p.stance_now == null, p.key);
      if (p.voter_note) assert.ok(card.includes(p.voter_note), p.key);
    }
  }
});

test('걸어온 길 — 이력이 빠지지 않고, 그리지 않은 것을 카드가 말한다', async () => {
  const { $, open } = await boot(file([]));
  for (const p of DATA.people) {
    open(p); button($('card'), '걸어온 길').click();
    const card = $('card').textContent, doubt = p.journey.filter(j => j.cert === '사전 지식').length;
    assert.ok(p.journey.length > 0 && card.includes(`걸어온 길 ${p.journey.length}곳`), p.key);
    if (p.journey.some(j => !j.from && !j.to)) assert.match(card, /연도 미상 \d+곳/, p.key);
    if (doubt) assert.ok(card.includes(`확인 전 ${doubt}곳`), p.key);
  }
});

test('걸어온 길 — 곳마다 번호 · 이름 · 연도가 차례로 있고, 발언과 투표권은 건물 보기로 돌아가야 나온다', async () => {
  const { $, open } = await boot(file(DATA.people.map((p, i) => remark(p.key, '2027-01-12', { id: String(i).padStart(12, '0') }))));
  for (const p of DATA.people) {
    assert.ok(open(p).includes('최근 발언'), p.key); button($('card'), '걸어온 길').click();
    const rows = all($('card'), n => n.tag === 'li');
    assert.equal(rows.length, p.journey.length, p.key);
    rows.forEach((n, i) => assert.ok(/^\d+/.exec(n.textContent)[0].startsWith(String(i + 1)) && / |~|\d{4}|연도 미상/.test(n.children.at(-1).textContent), `${p.key} ${i}`));
    assert.deepEqual(rows.map(n => n.kids[2]).sort(), p.journey.map(j => j.org_ko).sort(), p.key);
    assert.ok(!/최근 발언|투표권/.test($('card').textContent), p.key);
    assert.equal($('card').textContent.includes('초안(사람이 확인하기 전)'), p.review !== 'approved', p.key);
    button($('card'), '건물 보기').click(); assert.ok($('card').textContent.includes('최근 발언'), p.key);
  }
});

test('나라 밖 이력은 모두 알려진 곳이다 — 새 곳이 생기면 fed-map.js의 ABROAD에 더한다', () => {
  const known = vm.runInNewContext('(' + /const ABROAD = (\{.*?\});/.exec(JS)[1] + ')');
  for (const p of DATA.people) for (const j of p.journey) assert.ok(known[j.place] || /, ([A-Z]{2}|United States)$/.test(j.place), `${p.key}: ${j.place}`);
});

test("속보 머리글로 내린 '평소보다' 판정에는 (속보 기준)을 붙인다 — 본인 말 · 투표에는 붙이지 않는다", async () => {
  for (const [extra, on] of [[{ access: '전언' }, true], [{}, false], [{ access: '전언', venue: '투표' }, false]]) {
    const r = remark('logan', '2026-12-20', { id: '00000000000a', vs_base: '평소보다 매파', ...extra });
    const page = await boot(file([r])), card = page.open(DATA.people.find(p => p.key === 'logan'));
    assert.equal(card.includes('평소보다 매파(속보 기준)'), on, card);
  }
});

test("아직 분류하지 않은 발언은 '분류 전'으로 적고 AI가 분류했다고 하지 않는다", async () => {
  const r = remark('logan', '2026-12-20', { id: '00000000000a', venue: '기타', access: '전언', topic: '', vs_base: '분류 전', basis: [], why: '', conditional: '', tags: [], source: 'FinancialJuice' });
  const page = await boot(file([r])), card = page.open(DATA.people.find(p => p.key === 'logan'));
  assert.ok(card.includes('최근 발언 2026-12-20 · 기타 · 분류 전모으기만 하고 아직 분류하지 않은 발언이다. 전언.'), card);
  assert.ok(!card.includes('AI가 분류한'), card);
});

test('최근 발언 — 가장 새것 하나, 전언 표시, 오늘 뒤의 날짜는 쓰지 않는다', async () => {
  const list = [remark('logan', '2026-12-20', { id: '00000000000a', topic: '옛 주제' }), remark('logan', '2027-01-12', { id: '00000000000b', topic: '새 주제', access: '전언' })];
  const who = k => DATA.people.find(p => p.key === k);
  let page = await boot(file(list)), card = page.open(who('logan'));
  assert.ok(card.includes('최근 발언 2027-01-12 · 새 주제') && card.includes('전언.') && !card.includes('옛 주제'), card);
  assert.ok(card.includes('사람이 확인하지 않았다'));
  assert.ok(page.open(who('daly')).includes('자동 발언 기록 없음'));
  page = await boot(file(list), { now: '2027-01-10T03:00:00Z' }); card = page.open(who('logan'));
  assert.ok(card.includes('옛 주제') && !card.includes('새 주제'), card);
});

test('발언 파일이 깨지거나 없거나 출처가 끊기면 발언이 없다고 하지 않는다', async () => {
  const p = DATA.people.find(q => q.key === 'logan');
  for (const bad of [{}, 404, new Error('끊김'), { ...file([]), schema: 'people-remarks/9' }]) {
    const card = (await boot(bad)).open(p);
    assert.ok(card.includes('발언 자료를 읽지 못했다') && !card.includes('자동 발언 기록 없음'), card);
  }
  const blind = (await boot(file([], { wb: src('fetch'), rss: src('error') }))).open(p);
  assert.ok(blind.includes('발언 수집 중단') && blind.includes('발언이 없었다는 뜻이 아니다'), blind);
  assert.ok((await boot(file([], { wb: src('fetch'), rss: src('ok') }))).open(p).includes('출처 2곳 중 1곳 중단, 2027-01-02부터'));
});

test('주소의 #키로 그 사람을 열고, 카드에서 서류철로 간다', async () => {
  const { $ } = await boot(file([]), { hash: '#daly' });
  assert.equal($('card').hidden, false);
  assert.ok($('card').textContent.includes('데일리'));
  assert.deepEqual(all($('card'), n => n.tag === 'a').map(a => a.href), ['people.html#daly']);
  assert.equal((await boot(file([]), { hash: '#nobody' })).$('card').hidden, true);
});
