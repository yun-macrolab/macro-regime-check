// 연준 인물 페이지(site/people.js)의 자동 분류 발언 칸 — 아주 작은 가짜 DOM 위에서 저장소의 people-data.js와 people.js를 그대로 돌리고,
// 가짜 fetch로 지어낸 data/people_remarks.json을 준다. 발언 · 출처는 지어낸 것이다.
// 실행: node --test scripts/test_people_render.cjs
// 보는 것: 머리 띠(최신 10개, 이름을 누르면 그 사람 파일) · 사람 파일의 칸(최신 8개 + 접기) · 고정 문구(언어 모델 · 사람 확인 없음) ·
// 인용마다 출처와 전언 표시(띠에도) · 사람마다 기준선 확인 상태 · 이 사람 발언이 없을 때 파일이 담은 기간 · 늦게 온 띠의 스크롤 맞춤 ·
// 틀린 발언은 그것만 빠짐 · 머리의 꼴이 틀리거나 파일이 없거나 받지 못하면 '자동 발언 기록 없음' 한 줄 · 한 번만 · 같은 출처 ·
// no-store로 읽음 · 글은 글자로만 · 옛 기준선에 견준 발언의 기준일 표시 · 주의 줄의 사람마다 확인 셈 · 자료의 읽기 전에 글 그대로 ·
// 고정 시계로 날짜가 지난 회의(결과 미반영)와 회의 날의 꼬리말 · 2027년의 '2026' 표기 · 연도를 날짜에서(voter_<연도> · meetings_<연도>, 칸이 없으면 미반영) · 출처 줄의 '매체 미기재'와 '요약 제목' ·
// 지구의 근사 설명(표의 줄 · 두 지도의 표지) · 위치의 때 이름(자료의 stance_label) · 기준선 칸의 '주로 이 세 칸' ·
// 수집 출처 상태(2026-12-05 — 모두 끊기면 셈 대신 '출처 수집 중단', 일부면 꼬리, 틀린 sources는 파일 전체를 버림, schema 1도 읽음).
// 모양(칩 색 · 좁은 화면)은 여기서 볼 수 없다 — 그건 브라우저로 확인한다.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.join(__dirname, '..');
const read = name => fs.readFileSync(path.join(ROOT, 'site', name), 'utf8');
const HTML = read('people.html'), DATA_JS = read('people-data.js'), JS = read('people.js');
const IDS = [...HTML.matchAll(/\bid="([^"]+)"/g)].map(m => m[1]);
const SHELL_LABEL = /<[a-z]+\b[^>]*?\bid="([^"]+)"[^>]*?\baria-label="([^"]*)"/g;

class Text { constructor(t) { this.data = String(t); this.parent = null; } get nodeType() { return 3; } get textContent() { return this.data; } }
class Elem {
  constructor(tag, doc) {
    this.tag = tag; this.doc = doc; this.attrs = {}; this.kids = []; this.parent = null; this.on = {}; this.dataset = {};
    this.style = { setProperty() {} };
    const self = this;
    this.classList = {
      add: (...c) => { const s = new Set(self.cls()); c.forEach(x => s.add(x)); self.attrs.class = [...s].join(' '); },
      remove: (...c) => { self.attrs.class = self.cls().filter(x => !c.includes(x)).join(' '); },
      toggle: (c, on) => { const has = self.cls().includes(c); if (on === undefined ? !has : on) self.classList.add(c); else self.classList.remove(c); },
      contains: c => self.cls().includes(c)
    };
    this.offsetWidth = 800; this.offsetHeight = 40; this.clientWidth = 800;
  }
  get nodeType() { return 1; }
  cls() { return (this.attrs.class || '').split(' ').filter(Boolean); }
  set className(v) { this.attrs.class = String(v); }
  get className() { return this.attrs.class || ''; }
  set innerHTML(v) { throw new Error('innerHTML을 쓰면 안 된다'); }
  setAttribute(k, v) {
    this.attrs[k] = String(v);
    if (k.startsWith('data-')) this.dataset[k.slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase())] = String(v);
    if (k === 'id') this.doc.ids[v] = this;
  }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  adopt(x) { const n = x instanceof Elem || x instanceof Text ? x : new Text(x); n.parent = this; return n; }
  append(...xs) { for (const x of xs) this.kids.push(this.adopt(x)); }
  appendChild(x) { this.append(x); return x; }
  replaceChildren(...xs) { this.kids = []; this.append(...xs); }
  after(...xs) { const at = this.parent.kids.indexOf(this); this.parent.kids.splice(at + 1, 0, ...xs.map(x => this.parent.adopt(x))); }
  addEventListener(type, fn) { (this.on[type] = this.on[type] || []).push(fn); }
  click() { for (const fn of this.on.click || []) fn({ preventDefault() {} }); }
  get textContent() { return this.kids.map(k => k.textContent).join(''); }
  set textContent(v) { this.kids = [this.adopt(String(v))]; }
  get isConnected() { let n = this; while (n.parent) n = n.parent; return n === this.doc.root; }
  querySelectorAll() { return []; }
  querySelector() { return null; }
  getBoundingClientRect() { return { top: 0, left: 0, right: 800, bottom: 600, width: 800, height: 600, x: 0, y: 0 }; }
  getBBox() { return { x: 0, y: 0, width: 40, height: 12 }; }
  getTotalLength() { return 100; }
  focus() { this.doc.activeElement = this; }
  blur() {} scrollIntoView() {}
}
const all = (node, pred, out = []) => { if (node instanceof Elem) { if (pred(node)) out.push(node); node.kids.forEach(k => all(k, pred, out)); } return out; };
const byClass = (node, c) => all(node, n => n.cls().includes(c));
const settle = async () => { for (let i = 0; i < 6; i++) await new Promise(r => setImmediate(r)); };

function boot(answer, hash = '', prep = null, now = null) {
  const doc = { ids: Object.create(null), activeElement: null };
  doc.root = new Elem('html', doc);
  const body = new Elem('body', doc); doc.root.append(body);
  for (const id of IDS) { const n = new Elem(id === 'dmap' ? 'svg' : 'div', doc); n.setAttribute('id', id); body.append(n); }
  for (const [, id, lbl] of HTML.matchAll(SHELL_LABEL)) doc.ids[id].setAttribute('aria-label', lbl);   // 껍데기의 aria-label — 자바스크립트가 그 글을 고쳐 쓰는 곳(띠의 해)을 본다
  doc.documentElement = doc.root; doc.body = body;
  doc.createElement = tag => new Elem(tag, doc);
  doc.createElementNS = (ns, tag) => new Elem(tag, doc);
  doc.createTextNode = t => new Text(t);
  doc.getElementById = id => { const n = doc.ids[id]; return n && n.isConnected ? n : null; };
  doc.querySelector = sel => { const n = new Elem('span', doc); return sel === '.skip' || sel === '.mark' ? n : null; };
  doc.querySelectorAll = () => [];
  doc.addEventListener = () => {};
  const calls = [];
  const fetch = async (url, opts) => {
    calls.push({ url, opts });
    if (answer instanceof Error) throw answer;
    if (typeof answer === 'number') return { ok: false, status: answer, json: async () => ({}) };
    return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(answer)) };
  };
  const store = new Map();
  const scope = {
    document: doc, fetch, AbortController, setTimeout, clearTimeout, console, performance,
    setInterval: () => 0, requestAnimationFrame: () => 0, cancelAnimationFrame() {},
    getComputedStyle: () => ({ paddingLeft: '0px', paddingRight: '0px' }),
    matchMedia: () => ({ matches: false }), innerWidth: 1280, innerHeight: 800, addEventListener() {},
    localStorage: { getItem: k => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)) },
    location: { hash }, history: { replaceState: (a, b, h) => { scope.location.hash = h; } }
  };
  if (now != null) {                                                          // 고정 시계(ms) — new Date()와 Date.now()만 바꾼다
    const Real = Date;
    scope.Date = class extends Real { constructor(...a) { super(...(a.length ? a : [now])); } static now() { return now; } };
  }
  scope.window = scope;
  vm.createContext(scope);
  vm.runInContext(DATA_JS, scope, { filename: 'people-data.js' });
  if (prep) prep(scope.window.PEOPLE_DATA);                                   // 자료를 고쳐 본다(사람마다 review 등)
  vm.runInContext(JS, scope, { filename: 'people.js' });
  return { doc, calls, scope, strip: () => doc.getElementById('rm-strip'), sec: () => doc.getElementById('sec-new') };
}

const LABEL = '언어 모델\\(AI\\)이 기사를 읽고 운영자가 정리한 ';
const TAIL = '에 견준 결과입니다\\. 사람 확인 없이 매일 올라가며 틀릴 수 있고, 예측이 아닙니다\\. 인용은 발언자 본인의 말을 15단어 이내로 옮긴 것입니다\\.';
const PEOPLE = (() => { const s = { window: {} }; vm.runInNewContext(DATA_JS, s); return s.window.PEOPLE_DATA.people; })();
const name = k => PEOPLE.find(p => p.key === k).name_ko;
const rid = (w, d, v) => crypto.createHash('sha1').update(`${w}|${d}|${v}`, 'utf8').digest('hex').slice(0, 12);
function remark(who, said_on, venue = '연설', more = {}) {
  return Object.assign({ id: rid(who, said_on, venue), who, said_on, venue, access: '직접', topic: `${who} 주제 ${said_on}`,
    quote: 'rates find the cracks', vs_base: '평소와 같음', basis: [{ path: 'baseline.usual[0]', text: '늘 하는 말' }],
    why: '늘 하던 말', conditional: '', dissent: '', source: '지어낸 매체', title: '지어낸 제목', tags: ['기준선 초안'],
    baseline_asof: '2026-10-31', baseline_review: 'draft' }, more);
}
const day = i => new Date(Date.UTC(2026, 10, 3) - i * 864e5).toISOString().slice(0, 10);
function file(list, more = {}) {
  return Object.assign({ schema: 'people-remarks/1', asof: '2026-11-04', window_from: '2025-11-04', remarks: list, held: 2 }, more);
}
// 워시 12개(하루씩), 쿡 · 해맥 하나씩 — 쿡은 반대표 · 매파, 해맥은 전언 · 조건 · 블랙아웃 꼬리표
const MANY = [...Array.from({ length: 12 }, (_, i) => remark('warsh', day(i + 1))),
  remark('cook', '2026-11-03', '투표', { quote: '', vs_base: '평소보다 매파', dissent: '인상', topic: '10월 결정' }),
  remark('hammack', '2026-10-01', '인터뷰', { access: '전언', vs_base: '새 주제', conditional: '물가가 다시 오르면',
    tags: ['블랙아웃 중 — 전언 확인', '기준선 초안'], basis: [{ path: 'baseline.not_news[0]', text: '자금시장' }, { path: 'baseline.usual[1]', text: '물가' }] })];

test('page strip shows the latest ten with the fixed label, newest first', async () => {
  const t = boot(file(MANY));
  assert.equal(t.calls.length, 1);
  assert.equal(t.calls[0].url, 'data/people_remarks.json');
  assert.equal(t.calls[0].opts.cache, 'no-store');
  await settle();
  const strip = t.strip();
  assert.ok(strip, '띠가 주의 줄 바로 뒤에 붙는다');
  const caveat = t.doc.getElementById('caveat');
  assert.equal(caveat.parent.kids[caveat.parent.kids.indexOf(caveat) + 1], strip);
  const text = strip.textContent;
  assert.match(text, /^최근 발언 — 기준선 대비\(자동 분류\)/);
  assert.match(text, /마지막 확인 2026-11-04\(내용이 같으면 5~7일마다 갱신\) · 14건 · 보류 2/);
  assert.match(text, new RegExp('자동 분류 — ' + LABEL + '기준선\\(사람마다 기준일 · 확인함/초안\\)' + TAIL));
  assert.doesNotMatch(text, /운영 규칙/);
  const rows = byClass(strip, 'rm-row');
  assert.equal(rows.length, 10);
  const dates = rows.map(r => r.kids[0].textContent);
  assert.deepEqual(dates, [...dates].sort().reverse());
  assert.equal(rows[0].kids[0].textContent, '2026-11-03');
  assert.deepEqual(rows.slice(0, 2).map(r => byClass(r, 'rm-who')[0].textContent), [name('cook'), name('warsh')]);   // 같은 날은 사람 순
  assert.match(rows[0].textContent, /투표.*▲ 평소보다 매파.*10월 결정/);
  assert.match(rows[1].textContent, /“rates find the cracks”/);
  // 마지막 확인(게시기가 내용이 같아도 5~7일마다 새로 적는다 — 2026-11-29)이 오늘(브라우저 시계의 KST 날짜)보다 10일 넘게 지났을 때만
  // 띠의 셈 끝에 덧붙인다 — 갱신이 멈춘 것
  for (const [now, more] of [['2026-11-14T23:59:00+09:00', ''], ['2026-11-15T00:00:00+09:00', ' · 10일 넘게 확인 없음 — 갱신이 멈췄을 수 있음']]) {
    const at = boot(file(MANY), '', null, Date.parse(now));
    await settle();
    assert.equal(byClass(at.strip(), 'rm-count')[0].textContent, '마지막 확인 2026-11-04(내용이 같으면 5~7일마다 갱신) · 14건 · 보류 2' + more, now);
  }
  assert.match(byClass(strip, 'rm-count')[0].attrs.title, /같으면 5~7일마다 이 날짜만 새로 적습니다\. 10일 넘게 그대로면 갱신이 멈춘 것입니다\./);
});

test('a name in the strip opens that person file', async () => {
  const t = boot(file(MANY));
  await settle();
  const btn = byClass(t.strip(), 'rm-who').find(b => b.dataset.key === 'cook');
  assert.equal(btn.tag, 'button');
  assert.equal(btn.attrs.type, 'button');
  btn.click();
  assert.equal(t.doc.getElementById('file').attrs['aria-label'], `${name('cook')} 파일`);
  assert.equal(t.scope.location.hash, '#cook');
  const sec = t.sec();
  assert.match(sec.textContent, /새 발언 — 기준선 대비\(자동 분류\)1건/);
  const card = byClass(sec, 'rm')[0];
  assert.match(card.textContent, /2026-11-03투표▲ 평소보다 매파반대표 ▲ 인상기준선 초안/);
  assert.ok(card.cls().includes('hawk'));
  assert.equal(byClass(card, 'rm-quote').length, 0);                         // 인용이 빈 발언은 인용 줄이 없다
});

test('person file shows eight newest and folds the rest', async () => {
  const t = boot(file(MANY));
  await settle();
  const sec = t.sec();                                                        // 처음 연 파일은 워시
  assert.equal(t.doc.getElementById('file').attrs['aria-label'], `${name('warsh')} 파일`);
  assert.match(sec.textContent, new RegExp('^새 발언 — 기준선 대비\\(자동 분류\\)12건자동 분류 — ' + LABEL + '기준선\\(2026-10-31 · 초안\\)' + TAIL));
  const lists = byClass(sec, 'rm-list');
  assert.equal(lists.length, 2);
  assert.equal(lists[0].kids.length, 8);
  const more = byClass(sec, 'rm-more')[0];
  assert.equal(more.tag, 'details');
  assert.equal(more.kids[0].tag, 'summary');
  assert.equal(more.kids[0].textContent, '나머지 4건');
  assert.equal(lists[1].kids.length, 4);
  const first = lists[0].kids[0];
  assert.equal(byClass(first, 'rm-meta')[0].kids[0].textContent, '2026-11-02');
  assert.equal(byClass(first, 'rm-quote')[0].textContent, '“rates find the cracks”');
  assert.equal(byClass(first, 'rm-quote')[0].attrs.lang, 'en');
  assert.equal(byClass(first, 'rm-basis')[0].textContent, '견준 항목: 늘 하는 말');
  assert.equal(byClass(first, 'rm-src')[0].textContent, '출처: 지어낸 매체 · 요약 제목 ‘지어낸 제목’');   // 제목은 분류기가 쓴 한 줄 — 원제처럼 적지 않는다
  assert.match(byClass(first, 'vs')[0].textContent, /■ 평소와 같음/);
});

test('hearsay, condition, tags and several basis items', async () => {
  const t = boot(file(MANY), '#hammack');
  await settle();
  const card = byClass(t.sec(), 'rm')[0];
  assert.ok(card.cls().includes('new'));
  assert.match(card.textContent, /2026-10-01인터뷰전언◆ 새 주제블랙아웃 중 — 전언 확인기준선 초안/);
  assert.equal(byClass(card, 'rm-cond')[0].textContent, '조건: 물가가 다시 오르면');
  assert.equal(byClass(card, 'rm-basis')[0].textContent, '견준 항목: 자금시장 · 물가');
  assert.equal(byClass(card, 'guess')[0].textContent, '전언');
});

test('a verdict that rests on a wire headline says so — in the file and in the strip, never for votes, direct quotes or usual remarks', async () => {
  const list = [remark('hammack', '2026-11-02', '기타', { access: '전언', vs_base: '평소보다 매파' }),
    remark('hammack', '2026-11-01', '투표', { access: '전언', vs_base: '평소보다 매파' }),
    remark('hammack', '2026-10-31', '연설', { vs_base: '평소보다 비둘기' }),
    remark('hammack', '2026-10-30', '기타', { access: '전언', vs_base: '평소와 같음' })];
  const t = boot(file(list), '#hammack');
  await settle();
  const marks = box => byClass(box, 'guess').map(n => n.textContent);
  const want = [['전언', '속보 기준'], ['전언'], [], ['전언']];
  assert.deepEqual(byClass(t.sec(), 'rm').slice(0, 4).map(marks), want);
  assert.deepEqual(byClass(t.strip(), 'rm-row').slice(0, 4).map(marks), want);
});

const waiting = (who, said_on, venue = '기타', more = {}) => remark(who, said_on, venue, Object.assign({ access: '전언', topic: '', vs_base: '분류 전', basis: [],
  why: '', tags: [], title: '', source: 'FinancialJuice', baseline_asof: '2026-11-03', baseline_review: 'approved' }, more));
test('a collected remark that is not classified yet is shown as waiting — no verdict, no basis, its own note, and the baseline label ignores it', async () => {
  const list = [waiting('hammack', '2026-11-02'), waiting('hammack', '2026-11-01', '연설', { access: '직접', quote: '', title: 'Opening Remarks', source: 'Federal Reserve' }),
    remark('hammack', '2026-10-30')];
  const t = boot(file(list), '#hammack');
  await settle();
  const cards = byClass(t.sec(), 'rm');
  assert.equal(cards.length, 3);
  assert.equal(cards[0].textContent, '2026-11-02기타전언○ 분류 전“rates find the cracks”출처: FinancialJuice');          // 기준일 표시도 견준 항목도 없다
  assert.equal(cards[1].textContent, '2026-11-01연설○ 분류 전출처: Federal Reserve · 제목 ‘Opening Remarks’');       // 원제 — '요약 제목'이 아니다
  assert.ok(cards[0].cls().includes('wait'));
  assert.match(t.sec().textContent, /\(자동 분류\)3건\(분류 전 2\)/);
  assert.match(t.sec().textContent, /기준선\(2026-10-31 · 초안\)/);                                                   // 견준 발언의 기준선
  assert.match(t.sec().textContent, /‘분류 전’은 모으기만 하고 아직 견주지 않은 발언입니다\. 판정이 아니며, 분류가 끝나면 결과로 바뀝니다\./);
  assert.match(t.strip().textContent, / · 3건\(분류 전 2\) · 보류 2/);
  assert.match(byClass(t.strip(), 'rm-row')[1].textContent, /연설○ 분류 전출처: Federal Reserve · 제목 ‘Opening Remarks’$/);
  const only = boot(file([waiting('hammack', '2026-11-02')]), '#hammack');                                            // 견준 발언이 하나도 없어도 그린다
  await settle();
  assert.equal(byClass(only.sec(), 'rm').length, 1);
  assert.doesNotMatch(boot(file(MANY)).doc.getElementById('file').textContent, /분류 전/);
});

test('a waiting remark that carries a verdict text, or a verdict without basis, is dropped alone', async () => {
  for (const bad of [waiting('hammack', '2026-11-02', '기타', { why: '까닭' }), waiting('hammack', '2026-11-02', '기타', { source: '' }),
    waiting('hammack', '2026-11-02', '기타', { tags: null }), remark('hammack', '2026-11-02', '기타', { basis: [] })]) {
    const t = boot(file([bad, remark('hammack', '2026-10-30')]), '#hammack');
    await settle();
    assert.equal(byClass(t.sec(), 'rm').length, 1);
  }
});

test('baseline review: the section tag follows the person (else the page), the remark label follows the remark it was compared with', async () => {
  const baseTag = t => byClass(t.doc.getElementById('file'), 'tag').map(n => n.textContent).find(s => s.startsWith('운영자 정리'));
  const list = [remark('warsh', '2026-11-01', '연설', { baseline_review: 'draft' }), remark('cook', '2026-10-30', '연설', { baseline_review: 'approved' })];
  const t = boot(file(list), '', d => { d.review = 'draft'; d.people.find(p => p.key === 'warsh').review = 'approved'; delete d.people.find(p => p.key === 'cook').review; });
  await settle();
  assert.match(t.sec().textContent, /기준선\(2026-10-31 · 초안\)/);                            // 그 발언은 초안 기준선에 견줬다(고정)
  assert.equal(baseTag(t), '운영자 정리 · 확인함');                                            // 지금 프로필은 확인함
  byClass(t.strip(), 'rm-who').find(b => b.dataset.key === 'cook').click();
  assert.match(t.sec().textContent, /기준선\(2026-10-31 · 확인함\)/);                          // 발언이 확인된 기준선에 견줬다
  assert.equal(baseTag(t), '운영자 정리 · 초안');                                              // 사람의 review가 없으면 페이지의 review
  const a = boot(file(list), '#cook', d => { d.review = 'approved'; d.people.find(p => p.key === 'cook').review = 'bogus'; });
  await settle();
  assert.equal(baseTag(a), '운영자 정리 · 확인함');                                            // 모르는 값이면 페이지의 review
  const n = boot(file([remark('warsh', '2026-11-01')]), '#cook', d => { d.people.find(p => p.key === 'cook').review = 'approved'; });
  await settle();
  assert.match(n.sec().textContent, /기준선\(확인함\)/);                                       // 발언이 없으면 지금 프로필의 것
});

test('every quote carries its source (no outlet is said so, the title is a summary title), and hearsay is marked in the strip too', async () => {
  const list = [remark('warsh', '2026-11-02', '연설', { source: '', title: '' }),
    remark('hammack', '2026-11-01', '인터뷰', { access: '전언', quote: 'we may need to do more', source: '', title: '지어낸 제목' }),
    remark('cook', '2026-10-31', '연설', { quote: '', source: '', title: '' }),
    remark('cook', '2026-10-30', '기고', { quote: '', source: '지어낸 매체', title: '' })];
  const t = boot(file(list));
  await settle();
  const rows = byClass(t.strip(), 'rm-row');
  const src = r => byClass(r, 'rm-src').map(n => n.textContent);
  assert.deepEqual(src(rows[0]), ['출처: 운영자가 모은 기사(매체 미기재)']);                     // 둘 다 비면 그렇다고
  assert.deepEqual(src(rows[1]), ['출처: 매체 미기재 · 요약 제목 ‘지어낸 제목’']);               // 제목만 있으면 매체가 없다고 말하고, 제목은 요약 제목으로
  assert.deepEqual(src(rows[2]), []);                                                           // 인용이 없는 줄에는 붙이지 않는다
  const kids = rows[1].kids.map(k => (k.cls ? k.cls().join(' ') : '#text'));
  assert.ok(kids.indexOf('rm-src') === kids.indexOf('rm-quote') + 1, kids.join(','));            // 인용 바로 뒤
  assert.deepEqual(byClass(rows[1], 'guess').map(n => n.textContent), ['전언']);                  // 띠에도 전언
  assert.ok(kids.indexOf('cert guess') === kids.indexOf('rm-venue') + 1, kids.join(','));
  assert.equal(byClass(rows[0], 'guess').length, 0);
  assert.equal(byClass(byClass(t.sec(), 'rm')[0], 'rm-src')[0].textContent, '출처: 운영자가 모은 기사(매체 미기재)');   // 사람 파일도
  byClass(t.strip(), 'rm-who').find(b => b.dataset.key === 'cook').click();
  const cards = byClass(t.sec(), 'rm');
  assert.equal(byClass(cards[0], 'rm-src').length, 0);                                          // 인용도 출처도 없으면 줄 없음
  assert.equal(byClass(cards[1], 'rm-src')[0].textContent, '출처: 지어낸 매체');
});

test('bad items are skipped, good ones stay', async () => {
  const bad = [
    remark('nobody', '2026-11-02'), remark('warsh', '2026-11-02', '방송'), remark('warsh', '2026-11-01', '연설', { why: '벨\u0007' }),
    remark('warsh', '2026-10-31', '연설', { title: 'https://example.invalid/x' }), remark('warsh', '2026-10-30', '연설', { quote: Array(16).fill('w').join(' ') }),
    remark('warsh', '2026-10-29', '연설', { dissent: '인상' }), remark('warsh', '2026-10-28', '연설', { topic: ' 앞 공백' }),
    remark('warsh', '2026-10-27', '연설', { basis: [] }), remark('warsh', '2026-10-26', '연설', { tags: ['딴 꼬리표'] }),
    remark('warsh', '2026-10-25', '연설', { extra: 1 }), remark('warsh', '2024-01-01'), remark('warsh', '2026-11-05'),
    remark('warsh', '2026-10-24', '연설', { id: 'XYZ' }), remark('warsh', '2026-10-23', '연설', { topic: '가'.repeat(41) }),
    remark('warsh', '2026-10-22', '연설', { why: '폭​없음' }), remark('warsh', '2026-10-21', '연설', { basis: [{ path: 'a..b', text: 'x' }] })];
  const good = [remark('warsh', '2026-10-20'), remark('cook', '2026-10-20'), remark('warsh', '2026-10-20')];   // 셋째는 겹침 — 빠진다
  const t = boot(file([...bad, ...good]));
  await settle();
  assert.match(t.strip().textContent, /마지막 확인 2026-11-04\(내용이 같으면 5~7일마다 갱신\) · 2건 · 보류 2/);
  assert.equal(byClass(t.strip(), 'rm-row').length, 2);
  assert.equal(byClass(t.sec(), 'rm').length, 1);
});

test('thirty per person at most', async () => {
  const t = boot(file(Array.from({ length: 32 }, (_, i) => remark('warsh', day(i)))));
  await settle();
  assert.match(t.sec().textContent, /\(자동 분류\)30건/);
});

test('a bad head, a missing file or a failed read is one quiet line', async () => {
  const bads = [file(MANY, { schema: 'people-remarks/2' }), file(MANY, { extra: 1 }), file(MANY, { held: -1 }), file(MANY, { held: 1.5 }),
    file(MANY, { asof: '2026-13-01' }), file(MANY, { window_from: '2026-11-05' }), Object.assign(file(MANY), { generated_at: 'x' }),
    file(Array.from({ length: 401 }, (_, i) => remark('warsh', day(i % 300)))), file('x'), [], null, 404, new Error('network')];
  for (const answer of bads) {
    const t = boot(answer);
    await settle();
    const s = t.strip().textContent, f = t.sec().textContent;
    assert.match(s, /자동 발언 기록 없음$/, String(answer && answer.schema));
    assert.doesNotMatch(s, /보류/);
    assert.match(f, /자동 발언 기록 없음$/);
    assert.equal(byClass(t.strip(), 'rm-row').length, 0);
  }
});

test('before the file arrives the sections say they are reading, and a person with none says so', async () => {
  const t = boot(file([remark('cook', '2026-11-01')]));
  assert.match(t.strip().textContent, /자동 발언 기록을 읽는 중…$/);
  assert.match(t.sec().textContent, /자동 발언 기록을 읽는 중…$/);
  await settle();
  assert.match(t.sec().textContent, /2025-11-04부터 2026-11-04까지 공개된 이 사람의 자동 분류 발언 없음$/);   // 워시는 없음
  const cut = boot(file([remark('cook', '2026-11-01')], { window_from: '2026-07-25' }));        // 상한으로 덜어 낸 파일 — 그 날을 말한다
  await settle();
  assert.match(cut.sec().textContent, /2026-07-25부터 2026-11-04까지 공개된 이 사람의 자동 분류 발언 없음 \(파일 상한으로 2026-07-25 앞의 발언은 싣지 않음\)$/);
  const e = boot(file([], { held: 0 }));
  await settle();
  assert.match(e.strip().textContent, /0건 · 보류 0.*자동 발언 기록 없음$/);
});

test('text from the file goes in as text nodes only', async () => {
  const evil = '<img src=x onerror=alert(1)>';
  const t = boot(file([remark('warsh', '2026-11-01', '연설', { topic: evil, why: evil, quote: '<b>x</b>', title: evil })]));
  await settle();
  const els = all(t.sec(), () => true).concat(all(t.strip(), () => true));
  assert.ok(els.every(n => !['img', 'script'].includes(n.tag)));
  assert.ok(els.every(n => Object.keys(n.attrs).every(k => !/^on/i.test(k))));
  assert.equal(byClass(t.sec(), 'rm-topic')[0].kids.length, 1);                 // 글 마디 하나 — 태그로 풀리지 않는다
  assert.ok(byClass(t.sec(), 'rm-topic')[0].kids[0] instanceof Text);
  assert.match(t.sec().textContent, /<img src=x onerror=alert\(1\)>/);
  assert.match(t.sec().textContent, /“<b>x<\/b>”/);
});

test('a strip painted above the view scrolls by the change, and only then', async () => {
  for (const [before, after, want] of [[-200, 500, [[0, 700]]], [-200, -200, []], [-50, -120, [[0, -70]]], [10, 600, []], [0, 300, [[0, 300]]]]) {
    const t = boot(file(MANY), '#warsh');
    const moves = [];
    t.scope.scrollBy = (x, y) => moves.push([x, y]);
    let painted = false;
    const strip = t.strip(), paint = strip.replaceChildren.bind(strip);
    strip.replaceChildren = (...xs) => { painted = true; paint(...xs); };
    strip.getBoundingClientRect = () => ({ top: 0, bottom: painted ? after : before });
    await settle();
    assert.ok(painted);
    assert.deepEqual(moves, want, `${before} → ${after}`);           // 화면 위(아래 끝 ≤ 0)였을 때만, 띠 아래 끝이 움직인 만큼
  }
});

test('an older remark compared with an earlier baseline shows that date, under the newest remark\'s label', async () => {
  const list = [remark('cook', '2026-11-03', '연설', { baseline_asof: '2026-11-04' }),
    remark('cook', '2026-10-30', '연설', { baseline_asof: '2026-11-04' }),
    remark('cook', '2026-10-20', '인터뷰', { baseline_asof: '2026-10-31' })];
  const t = boot(file(list), '#cook');
  await settle();
  assert.match(t.sec().textContent, /기준선\(2026-11-04 · 초안\)에 견준 결과입니다/);          // 머리 문구는 가장 새 발언의 기준선
  const cards = byClass(t.sec(), 'rm');
  const chips = c => byClass(c, 'cert').map(n => n.textContent);
  assert.deepEqual(chips(cards[0]), ['기준선 초안']);                                          // 머리와 같은 기준일 — 날짜 없음
  assert.deepEqual(chips(cards[1]), ['기준선 초안']);
  assert.deepEqual(chips(cards[2]), ['기준선 초안', '기준선 2026-10-31']);                     // 옛 기준선에 견줬다(고정)
  assert.match(byClass(cards[2], 'cert')[1].attrs.title, /처음 공개한 날/);
});

test('the caveat counts who was checked, per person', async () => {
  const cav = t => t.doc.getElementById('caveat').textContent;
  const ok = 3;                                                                                  // 지금 자료가 아니라 아는 섞임으로 — 나머지를 승인해도 테스트가 그대로
  const mix = boot(file([]), '', d => { d.review = 'draft'; d.people.forEach((p, i) => { p.review = i < ok ? 'approved' : 'draft'; }); });
  assert.ok(cav(mix).startsWith(`초안 섞임 — ${ok}명 확인함 · ${PEOPLE.length - ok}명 사람 확인 전|`), cav(mix));
  assert.doesNotMatch(cav(boot(file([]))), /대부분 2차 보도/);                                    // 지금 자료: 옛 고정 문구가 없다
  const none = boot(file([]), '', d => { d.review = 'draft'; d.people.forEach(p => { delete p.review; }); });
  assert.ok(cav(none).startsWith('초안 사람 확인 전|'), cav(none));                               // 사람 칸이 없으면 페이지 전체(초안)
  const all = boot(file([]), '', d => { d.review = 'approved'; });
  assert.ok(cav(all).startsWith('확인 사람이 출처를 확인함|'), cav(all));
});

test('the notes are shown as the data writes them', async () => {
  const s = { window: {} }; vm.runInNewContext(DATA_JS, s);
  const D = s.window.PEOPLE_DATA;
  const t = boot(file([]));
  const li = t.doc.getElementById('notes').kids.map(k => k.textContent);
  assert.deepEqual(li.slice(0, D.notes.length + 1), [...D.notes, D.camp_note]);                 // 글자를 바꾸지 않는다(파일 이름 us-states.json 등)
  assert.ok(li.some(x => x.includes('us-states.json')));
});

test('a meeting whose date has passed without a result is not called upcoming (fixed clock, Korean date)', async () => {
  const kst = s => Date.parse(s + '+09:00');
  const ledgerTitles = t => all(t.doc.getElementById('ledger'), n => (n.attrs.title || '').includes('2026-12-09')).map(n => n.attrs.title);
  // 마지막 회의를 결과 없는 12-08~09로 고정한다 — 지금 자료에 12월 결과를 옮겨도 테스트가 그대로. 다음 해 칸(2026-12-24에 자료에
  // 넣었다 — meetings_2027 · events_2027 · 사람마다 dissents_2027 · stance_start_2027)도 걷어 '옮기기 전'의 자료로 되돌린다
  const pinDec = d => {
    delete d.meetings_2027; delete d.events_2027;
    d.people.forEach(p => { delete p.dissents_2027; delete p.stance_start_2027; });
    Object.assign(d.meetings_2026[d.meetings_2026.length - 1],
      { first_day: '2026-12-08', date: '2026-12-09', decision: '예정', vote: null, dissents: [] });
  };
  // 회의 첫날(한국 12-08) — 꼬리말은 '회의 중', '첫날까지 회의 중'이 아니다
  const d8 = boot(file([]), '', pinDec, kst('2026-12-08T10:00:00'));
  const foot8 = byClass(d8.doc.getElementById('ledger'), 'soon');
  assert.equal(foot8.length, 1);
  assert.equal(foot8[0].textContent, '회의 중');
  assert.equal(foot8[0].attrs.title, '회의 중(한국 날짜)');
  assert.match(d8.doc.getElementById('tape').textContent, /FOMC 예정 12-08~09/);
  // 결정일 다음 날(한국 12-10) — 올해 일정은 끝났고(내년 칸 없음 — 아래 연도 검사), 결과를 옮기기 전의 12월 회의는 '미반영'
  const d10 = boot(file([]), '', pinDec, kst('2026-12-10T10:00:00'));
  assert.equal(d10.doc.getElementById('dday').textContent, '다음 해 일정 미입력(2027 · 기준일 2026-11-04)');
  const dec = byClass(d10.doc.getElementById('ledger'), 'r-dec')[0];
  assert.equal(dec.kids[dec.kids.length - 1].textContent, '미반영');
  const foot = byClass(d10.doc.getElementById('ledger'), 'soon');
  assert.deepEqual(foot.map(n => [n.textContent, n.attrs.title]), [['미반영', '날짜는 지났고 결과를 아직 옮기지 않음']]);
  const titles = ledgerTitles(d10);
  assert.ok(titles.length > 1);
  assert.ok(titles.every(s => !s.includes('아직 열리지 않음') && !/· 예정/.test(s)), titles.join('\n'));
  assert.match(d10.doc.getElementById('tape').textContent, /FOMC 결과 미반영 12-08~09/);
  assert.doesNotMatch(d10.doc.getElementById('tape').textContent, /FOMC 예정/);
  const meets = d10.doc.getElementById('meets').kids;
  assert.match(meets[meets.length - 1].textContent, /결과 미반영/);
  const cells = byClass(d10.doc.getElementById('file'), 'mcell');                               // 처음 연 파일(워시, 투표권자)의 회의 띠
  const last = cells[cells.length - 1];
  assert.equal(byClass(last, 'mv')[0].textContent, '미반영');
  assert.match(last.attrs.title, /날짜는 지났고 결과를 아직 옮기지 않음/);
  // 전날(한국 12-07) — 아직 열리지 않은 회의는 그대로 '예정'
  const d7 = boot(file([]), '', pinDec, kst('2026-12-07T10:00:00'));
  assert.equal(byClass(byClass(d7.doc.getElementById('ledger'), 'r-dec')[0], 'plan')[0].textContent, '예정');
  assert.ok(ledgerTitles(d7).some(s => s.includes('아직 열리지 않음')));
  // 2027년 초 — 투표권 줄은 '올해'가 아니라 '2026'
  const y27 = boot(file([]), '#barkin', pinDec, kst('2027-01-05T10:00:00'));                    // 회의 칸(meetings_2027)을 넣기 전
  const ft = y27.doc.getElementById('file').textContent;
  assert.match(ft, /2026 투표권 없음 — 토론·점도표만/);
  assert.doesNotMatch(ft, /올해 (투표권|반대 기록)/);
});

test('the year comes from the Korean date: voter_<year> and meetings_<year>, and a missing year says so (fixed clocks)', async () => {
  // 해마다 코드를 고치지 않는다 — 올해(Y)는 한국 날짜의 해, 장부의 해(MY)는 회의 칸이 있는 가장 늦은 해(올해까지). 지어낸 날짜 넷:
  // 2026년 중 · 마지막 회의 뒤(2026-12-10) · 교대 뒤(2027-01-02, voter_2027 있음) · 칸 없는 해(2028-01-02)
  const kst = s => Date.parse(s + '+09:00');
  // pinDec = 12월 결과와 다음 해 칸을 옮기기 전의 자료(위 테스트와 같다 — 2026-12-24에 자료에 둘 다 넣었다)
  const pinDec = d => {
    delete d.meetings_2027; delete d.events_2027;
    d.people.forEach(p => { delete p.dissents_2027; delete p.stance_start_2027; });
    Object.assign(d.meetings_2026[d.meetings_2026.length - 1],
      { first_day: '2026-12-08', date: '2026-12-09', decision: '예정', vote: null, dissents: [] });
  };
  const txt = (t, id) => t.doc.getElementById(id).textContent;
  const vrow = t => byClass(t.doc.getElementById('file'), 'vrow')[0].kids.map(k => [k.textContent, k.cls().filter(c => c !== 'lamp').join(' ')]);
  const note = t => byClass(t.doc.getElementById('file'), 'badge-note')[0].textContent;
  const diss = t => byClass(t.doc.getElementById('file'), 'diss')[0].textContent;
  const railHead = t => byClass(t.doc.root, 'rail-head')[0].textContent;
  const ledgerNames = t => all(t.doc.getElementById('ledger'), n => n.tag === 'tbody')[0].kids.map(r => r.attrs['data-key']);
  const swapHeads = t => all(t.doc.getElementById('swap'), n => n.tag === 'h4').map(n => n.textContent);
  const RAW = (() => { const s = { window: {} }; vm.runInNewContext(DATA_JS, s); return s.window.PEOPLE_DATA; })();   // 지금 자료 그대로
  const D = (() => { const s = { window: {} }; vm.runInNewContext(DATA_JS, s); pinDec(s.window.PEOPLE_DATA); return s.window.PEOPLE_DATA; })();
  const count = y => D.people.filter(p => p['voter_' + y]).length;
  // 교대하는 사람 수는 자료에서 센다 — 2027년에 받는 쪽은 넷이 아니라 셋(애틀랜타는 임시 총재라 표가 없다, 2027-01-02)
  const gone = (a, b) => D.people.filter(p => p['voter_' + a] && !p['voter_' + b]).length;
  const SWAP = [`2027년에 투표권을 내려놓는 ${gone(2026, 2027)}명`, `2027년에 투표권을 받는 ${gone(2027, 2026)}명`];
  assert.equal(D.people.find(p => p.key === 'barkin').voter_2026, false);                       // 이 검사가 기대는 자료(바킨 2027 교대)
  assert.equal(D.people.find(p => p.key === 'barkin').voter_2027, true);
  assert.ok(!('voter_2028' in D.people[0]) && !('meetings_2027' in D));                          // D는 옮기기 전으로 되돌린 사본

  // ① 2026년 중 — 올해 2026 · 내년 2027, 다음 회의까지 D-n
  const mid = boot(file([]), '#barkin', pinDec, kst('2026-06-01T10:00:00'));
  assert.equal(txt(mid, 'dday'), 'FOMC 06-16~17 D-15');
  assert.deepEqual(vrow(mid), [['2026 투표 없음', ''], ['2027 투표', 'on']]);
  assert.equal(note(mid), '운영자 분류 · 투표권 없음');
  assert.equal(diss(mid), '2026 투표권 없음 — 토론·점도표만');
  assert.equal(txt(mid, 'ledger-year'), '2026');
  assert.match(txt(mid, 'status'), new RegExp(`2026 투표 ${count(2026)}`));
  assert.match(railHead(mid), /19명 · 26\/27 투표$/);
  assert.deepEqual(swapHeads(mid), SWAP);
  assert.ok(ledgerNames(mid).includes('miran'));                                                  // 2026 장부의 명단 밖 위원

  // ② 2026-12-10 — 그 해 마지막 회의가 지났고 다음 해 일정이 없다. 다음 해 칸을 넣으면 그 회의를 센다
  const dec = boot(file([]), '#barkin', pinDec, kst('2026-12-10T10:00:00'));
  assert.equal(txt(dec, 'dday'), '다음 해 일정 미입력(2027 · 기준일 2026-11-04)');
  const jan27 = { first_day: '2027-01-26', date: '2027-01-27', decision: '예정', vote: null, chair: 'warsh', dissents: [] };
  const decNext = boot(file([]), '#barkin', d => { pinDec(d); d.meetings_2027 = [jan27]; }, kst('2026-12-10T10:00:00'));
  assert.equal(txt(decNext, 'dday'), 'FOMC 01-26~27 D-47');
  assert.equal(txt(decNext, 'ledger-year'), '2026');                                    // 장부는 아직 올해 것

  // ③ 2027-01-02 — 교대 뒤: 투표권은 voter_2027(1월 1일부터), 회의 칸이 아직 없어 장부 · 반대표는 2026 이름 그대로
  const y27 = boot(file([]), '#barkin', pinDec, kst('2027-01-02T10:00:00'));
  assert.deepEqual(vrow(y27), [['2027 투표', 'on'], ['2028 명단 미반영', 'na']]);
  assert.equal(note(y27), '운영자 분류 · 투표권 있음');
  assert.equal(diss(y27), '2026 투표권 없음 — 토론·점도표만');
  assert.equal(txt(y27, 'dday'), '2027 일정 미입력(기준일 2026-11-04)');
  assert.equal(txt(y27, 'ledger-year'), '2026');
  assert.match(txt(y27, 'status'), new RegExp(`2027 투표 ${count(2027)}`));
  const held26 = D.meetings_2026.filter(m => m.vote).length;                                      // 회의·반대표는 장부의 해(2026)라 그 해를 붙인다 — 올해(2027) 숫자와 섞이지 않게
  assert.match(txt(y27, 'status'), new RegExp(`2026 회의 ${held26}/${D.meetings_2026.length}2026 반대표 \\d+\\(\\d+명\\)`));
  assert.match(railHead(y27), /19명 · 27\/28 투표$/);
  assert.deepEqual(swapHeads(y27), SWAP);
  assert.equal(ledgerNames(y27).length, count(2026) + 1);                                        // 2026 투표권자 + 마이런
  const ham = boot(file([]), '#hammack', pinDec, kst('2027-01-02T10:00:00'));                   // 2026에 투표 · 2027엔 없음
  assert.equal(note(ham), '운영자 분류 · 투표권 없음');
  assert.match(diss(ham), /^반대 3회 — /);
  //    2027 회의 칸을 넣으면 장부가 2027로 — 2026 장부의 명단 밖 위원은 빠지고, 2028 명단이 없어 교대는 견주지 않는다
  const y27m = boot(file([]), '#barkin', d => { d.meetings_2027 = [jan27]; }, kst('2027-01-02T10:00:00'));
  assert.equal(txt(y27m, 'ledger-year'), '2027');
  assert.match(txt(y27m, 'status'), /2027 회의 0\/12027 반대표 0\(0명\)/);
  const tapeLabel = HTML.match(/id="tape"[^>]*?aria-label="(\d{4})년([^"]+)"/);                   // 껍데기의 띠 이름표가 'NNNN년…' 꼴이어야 해를 고쳐 쓴다
  assert.ok(tapeLabel, '껍데기(people.html)의 띠 aria-label이 해로 시작하지 않는다');
  assert.equal(y27.doc.getElementById('tape').attrs['aria-label'], '2026년' + tapeLabel[2]);
  assert.equal(y27m.doc.getElementById('tape').attrs['aria-label'], '2027년' + tapeLabel[2]);
  assert.equal(txt(y27m, 'dday'), 'FOMC 01-26~27 D-24');
  assert.ok(!ledgerNames(y27m).includes('miran'));
  assert.equal(ledgerNames(y27m).length, count(2027));
  assert.equal(txt(y27m, 'swap'), '2028 투표권 명단 미반영(기준일 2026-11-04) — 교대를 견주지 않음');
  assert.equal(diss(y27m), '2027 반대 기록 없음');

  // ④ 2028-01-02 — 그 해 칸(voter_2028)이 없다: '투표권 있음/없음'이라 하지 않고 '올해 명단 미반영'
  const y28 = boot(file([]), '#barkin', pinDec, kst('2028-01-02T10:00:00'));
  assert.equal(note(y28), '운영자 분류 · 올해 명단 미반영');
  assert.deepEqual(vrow(y28), [['2028 명단 미반영', 'na'], ['2029 명단 미반영', 'na']]);
  assert.match(txt(y28, 'status'), /2028 투표 명단 미반영/);
  assert.equal(txt(y28, 'dday'), '2028 일정 미입력(기준일 2026-11-04)');
  assert.equal(txt(y28, 'ledger-year'), '2026');
  const board = boot(file([]), '#warsh', pinDec, kst('2028-01-02T10:00:00'));                   // 이사는 명단과 무관하게 당연직
  assert.equal(note(board), '운영자 분류 · 당연직');
  for (const t of [y27, y28]) assert.match(txt(t, 'file'), /04말하는 방식과 2026 기록/);       // '올해 기록'이라 하지 않는다 — 보이는 것은 2026 기록
  assert.match(txt(y27m, 'file'), /04말하는 방식과 2027 기록/);

  // ⑤ 지금 자료 그대로(고치지 않고) — 다음 해 회의 칸이 있으면 1월 2일의 장부는 그 해 것이고, 그 전 12월에는 다음 회의를 찾는다
  if ('meetings_2027' in RAW) {
    const real27 = boot(file([]), '#barkin', null, kst('2027-01-02T10:00:00'));
    assert.equal(txt(real27, 'ledger-year'), '2027');
    assert.equal(diss(real27), '2027 반대 기록 없음');
    const real26 = boot(file([]), '#barkin', null, kst('2026-12-28T10:00:00'));
    assert.equal(txt(real26, 'ledger-year'), '2026');
    assert.doesNotMatch(txt(real26, 'dday'), /미입력/);
  }
});

test('each district shows its state-level approximation on hover — the table row and the map seals', async () => {
  // 주의 줄(notes)이 '지구마다 근사 설명이 붙어 있다'고 말한다 — 자료의 approx를 표의 줄(단추)과 두 지도의 표지(SVG title)에 싣는다(2026-11-10 점검)
  const s = { window: {} }; vm.runInNewContext(DATA_JS, s);
  const D = s.window.PEOPLE_DATA;
  assert.equal(D.districts.filter(d => typeof d.approx === 'string' && d.approx.trim()).length, 12);
  const t = boot(file([]), '#collins');
  const rows = all(t.doc.getElementById('dtable'), n => n.tag === 'tr' && 'data-key' in n.attrs);
  assert.equal(rows.length, D.districts.length);
  D.districts.forEach((d, i) => {
    const btns = all(rows[i], n => n.tag === 'button');
    assert.equal(btns.length, 5);
    assert.deepEqual([...new Set(btns.map(b => b.attrs.title))], [`주 단위 근사: ${d.approx}`], `${d.n}지구`);
  });
  const titleOf = g => g.kids.find(k => k.tag === 'title').textContent;
  const seals = all(t.doc.getElementById('dmap'), n => n.tag === 'g' && n.cls().includes('seal'));
  assert.equal(seals.length, 12);
  for (const d of D.districts) {
    const g = seals.find(x => x.attrs['aria-label'].startsWith(`${d.n}지구 `));
    assert.ok(titleOf(g).endsWith(` (주 단위 근사: ${d.approx})`), titleOf(g));
  }
  const route = all(t.doc.getElementById('file'), n => n.tag === 'title' && /^\d+지구 .* — 표지 [A-L]/.test(n.textContent)).map(n => n.textContent);
  assert.equal(route.length, 12);                                                                // 노선도의 흐린 표지에도
  for (const d of D.districts) assert.ok(route.includes(`${d.n}지구 ${d.bank_ko} — 표지 ${'ABCDEFGHIJKL'[d.n - 1]} (주 단위 근사: ${d.approx})`), `${d.n}지구`);
  const bare = boot(file([]), '', x => { delete x.districts[0].approx; });                         // 설명이 없는 지구는 이름만
  const row0 = all(bare.doc.getElementById('dtable'), n => n.tag === 'tr' && 'data-key' in n.attrs)[0];
  assert.ok(all(row0, n => n.tag === 'button').every(b => !('title' in b.attrs)));
});

test('the "now" positions are named by the data (stance_label), not by a fixed month', async () => {
  // 위치 눈금이 가리키는 때 — 기준일(asof)과 따로 자료의 stance_label에서 읽는다(2026-11-10 점검: '10월'이 여덟 곳에 박혀 있었다)
  const s = { window: {} }; vm.runInNewContext(DATA_JS, s);
  const D = s.window.PEOPLE_DATA;
  assert.equal(boot(file([])).doc.getElementById('t-now').textContent, D.stance_label);
  const lbl = '12월 중순';
  const t = boot(file([]), '', d => { d.stance_label = lbl; });
  const $ = id => t.doc.getElementById(id);
  const notes = $('notes').kids.map(k => k.textContent).join('\n');
  const foot = byClass($('rail'), 'rail-foot')[0].textContent;
  assert.equal($('t-now').textContent, lbl);
  assert.ok($('spec-lede').textContent.includes(`연초 → ${lbl}, 위원회 전체가`), $('spec-lede').textContent);
  assert.ok($('tiles').textContent.includes(`중간값 · ${lbl}`));
  assert.ok($('spec-key').textContent.includes(`찬 점 = ${lbl} · 빈 원 = 1월 연초`));
  assert.ok(foot.includes(`찬 점 ${lbl},`), foot);
  assert.ok(notes.includes(`운영자 해석 — ${lbl} 매파 쪽`));
  const rows = byClass($('spec'), 'spec-row');
  assert.ok(rows.length > 0 && rows.every(r => r.attrs['aria-label'].includes(`: ${lbl} `)));
  const shown = [$('t-now'), $('spec-lede'), $('tiles'), $('spec-key')].map(n => n.textContent).join('\n') + foot + notes
    + rows.map(r => r.attrs['aria-label']).join('\n');
  assert.doesNotMatch(shown, /10월/);
  $('t-jan').click();                                                                            // 1월로 — '지금' 쪽 이름은 빈 원 · 지난 값으로
  assert.ok($('spec-key').textContent.includes(`찬 점 = 1월 연초 · 빈 원 = ${lbl}`));
  const was = byClass($('tiles'), 'was').map(n => n.textContent);
  assert.ok(was.length === 4 && was.every(x => x.startsWith(`${lbl} `)), was.join(' | '));
  assert.ok(byClass($('spec'), 'spec-row').every(r => r.attrs['aria-label'].includes(`, ${lbl} `)));
  const none = boot(file([]), '', d => { delete d.stance_label; });                              // 칸이 없으면 '지금'
  assert.equal(none.doc.getElementById('t-now').textContent, '지금');
});

test('the baseline section says remarks are compared mainly with its three columns, and names the other profile lines', async () => {
  // 자동 분류는 지금 입장 · 뉴스 아님 · 반대표 기록에도 견준다 — 그 글이 '견준 항목'에 실리므로 '이 세 칸에 견준다'고만 하지 않는다(2026-11-10 점검)
  const t = boot(file([remark('warsh', '2026-11-02', '연설', { basis: [{ path: 'baseline.stance_now', text: '지어낸 지금 입장' }] })]));
  await settle();
  const base = t.doc.getElementById('sec-base').textContent;
  assert.match(base, /새 발언은 주로 이 세 칸에 견준다/);
  assert.match(base, /이 칸 밖의 운영자 정리\(지금 입장 · 뉴스 아님 목록 · 반대표 기록\)에 견준 발언은 그 줄을 ‘견준 항목’에 그대로 싣는다/);
  assert.doesNotMatch(base, /새 발언은 이 세 칸에 견준다/);
  assert.equal(byClass(byClass(t.sec(), 'rm')[0], 'rm-basis')[0].textContent, '견준 항목: 지어낸 지금 입장');
});

// 수집 출처 상태(2026-12-05 'people-remarks/2' — 운영자 결정 ③): 발언 수집기가 모두 ok가 아니면 띠의 셈 자리에 '0건' 대신 '출처 수집 중단 — 이름: 코드(…부터)'를,
// 일부만 끊기면 셈 뒤에 '일부 출처 중단(…)'을 붙인다. 발언이 없는 사람의 칸도 볼 수 없었다고 덧붙인다. 전환기의 'people-remarks/1'(sources 없음)은 그대로 읽는다
const SRC = {
  wb: { code: 'no_preview', at: '2026-11-04T13:00:02+09:00', since: '2026-10-30T13:00:11+09:00' },
  rss: { code: 'ok', at: '2026-11-04T12:59:50+09:00', since: '2026-11-03T12:59:51+09:00' }
};
const AT = Date.parse('2026-11-05T12:00:00+09:00');                          // 고정 시계 — '10일 넘게' 꼬리가 붙지 않게
function file2(list, sources, more = {}) {
  return Object.assign(file(list, { schema: 'people-remarks/2' }), { sources }, more);
}
test('collectors that are all down replace the count, and the empty body says the remarks could not be seen', async () => {
  const down = { wb: Object.assign({}, SRC.wb, { since: '2026-11-01T13:00:11+09:00' }),
    rss: { code: 'fetch', at: '2026-11-04T12:59:50+09:00', since: '2026-11-02T12:59:50+09:00' } };
  const t = boot(file2([], down, { held: 0 }), '#warsh', null, AT);
  await settle();
  const count = byClass(t.strip(), 'rm-count')[0].textContent;
  assert.equal(count, '마지막 확인 2026-11-04(내용이 같으면 5~7일마다 갱신) · 출처 수집 중단 — wb: no_preview(2026-11-01부터) · rss: fetch(2026-11-02부터) · 보류 0');
  assert.doesNotMatch(count, /0건/);
  assert.match(t.strip().textContent, /출처 수집 중단 — 새 발언을 볼 수 없었습니다\(발언이 없었다는 뜻이 아닙니다\)$/);
  assert.match(byClass(t.strip(), 'rm-count')[0].attrs.title, /wb = 텔레그램 미리보기 속보 · tg = 같은 채널을 전용 계정의 텔레그램 클라이언트로 읽은 속보 · rss = 연준 이사회 · 지역 연은의 연설 · 증언 RSS/);
  assert.match(t.sec().textContent, /자동 분류 발언 없음 — 지금 출처 수집 중단\(wb: no_preview\(2026-11-01부터\) · rss: fetch\(2026-11-02부터\)\)이라 새 발언을 볼 수 없음$/);
  // 옛 발언이 남아 있어도 셈 자리는 '중단'(옛 발언은 그대로 보인다)
  const kept = boot(file2(MANY, down), '', null, AT);
  await settle();
  assert.match(byClass(kept.strip(), 'rm-count')[0].textContent, /· 출처 수집 중단 — wb: no_preview\(2026-11-01부터\) · rss: fetch\(2026-11-02부터\) · 보류 2$/);
  assert.equal(byClass(kept.strip(), 'rm-row').length, 10);
});

test('one collector down is a note after the count, all ok and the old schema read as before', async () => {
  const some = boot(file2(MANY, SRC), '', null, AT);
  await settle();
  assert.equal(byClass(some.strip(), 'rm-count')[0].textContent,
    '마지막 확인 2026-11-04(내용이 같으면 5~7일마다 갱신) · 14건 · 보류 2 · 일부 출처 중단(wb: no_preview(2026-10-30부터))');
  const fine = { wb: Object.assign({}, SRC.wb, { code: 'ok' }), rss: SRC.rss };
  for (const answer of [file2(MANY, fine), file2(MANY, {}), file(MANY)]) {
    const t = boot(answer, '', null, AT);
    await settle();
    assert.equal(byClass(t.strip(), 'rm-count')[0].textContent, '마지막 확인 2026-11-04(내용이 같으면 5~7일마다 갱신) · 14건 · 보류 2', answer.schema);
  }
  const quiet = boot(file2([], SRC, { held: 0 }), '#warsh', null, AT);                                 // 하나라도 돌면 '기록 없음'은 그대로
  await settle();
  assert.match(quiet.strip().textContent, /자동 발언 기록 없음$/);
  assert.match(quiet.sec().textContent, /자동 분류 발언 없음$/);
});

test('a bad sources head drops the whole file like any bad head', async () => {
  const w = SRC.wb;
  const bads = [file2(MANY, { xx: w }), file2(MANY, { wb: Object.assign({}, w, { code: 'down' }) }), file2(MANY, []), file2(MANY, null),
    file2(MANY, { wb: Object.assign({}, w, { at: '2026-11-04T13:00:02' }) }), file2(MANY, { wb: Object.assign({}, w, { extra: 1 }) }),
    file2(MANY, { wb: Object.assign({}, w, { since: '2026-12-30T13:00:11+09:00', at: '2026-11-04T13:00:02+09:00' }) }),
    Object.assign(file(MANY), { sources: SRC })];                                            // 1에 sources — 꼴이 다르다
  for (const answer of bads) {
    const t = boot(answer);
    await settle();
    assert.match(t.strip().textContent, /자동 발언 기록 없음$/, JSON.stringify(answer.sources));
    assert.equal(byClass(t.strip(), 'rm-row').length, 0);
  }
});
