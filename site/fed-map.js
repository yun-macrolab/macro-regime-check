/* 연준 입체 지도 — 이사회와 지역 연은 12곳의 건물, 참가자 19명의 투표권 · 성향 · 최근 발언 · 걸어온 길(2027-01-01).
   자료는 인물 페이지와 같은 파일을 읽는다: people-data.js(PEOPLE_DATA) · data/people_remarks.json. 건물 윤곽만 fed-map-buildings.js.
   두 부분이다 — 화면(아래 'UI')은 3D 없이도 돈다. 3D(아래 'scene')를 켜지 못하면 건물 단추와 카드만 남고 평면 지도로 가는 링크를 보인다
   (주소에 ?no3d를 붙이면 일부러 그렇게 연다).
   그리기는 바뀔 때만(invalidate) — 가만히 두면 프레임을 쓰지 않는다. 검사: scripts/test_fed_map_site.py · 만든 법: README '연준 인물 — 입체 지도'. */
(() => {
"use strict";
const DATA = window.PEOPLE_DATA, BUILDINGS = window.FED_BUILDINGS, PEOPLE_PAGE = "people.html";
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
const query = new URLSearchParams(location.search);

/* ── 자료 ── */
const CAMP = { "매우 강경": "#ff3b24", "강경": "#ff6a55", "중립·강경 편향": "#ffb3a3", "중립": "#d8d1c0", "중립·온건 편향": "#a9d4ff", "온건": "#5ab1ff", "매우 온건": "#3b8fea" };
const campColor = p => CAMP[p.camp] || "#8f8f8f";
const people = DATA.people, byKey = Object.assign(Object.create(null), Object.fromEntries(people.map(p => [p.key, p])));
const surname = p => p.name_ko.split(" ").at(-1);
const sites = [{ n: 0, name: "이사회", full: "연준 이사회", lat: DATA.board.lat, lon: DATA.board.lon, who: people.filter(p => p.seat === "board") },
  ...DATA.districts.map(d => ({ n: d.n, name: d.bank_ko.replace(" 연은", ""), full: d.bank_ko, lat: d.lat, lon: d.lon, who: [byKey[d.president_key] || people.find(p => p.seat !== "board" && p.district === d.n)].filter(Boolean) }))]
  .map(s => ({ ...s, b: BUILDINGS.find(b => b.n === s.n) }));
const siteOf = p => sites.find(s => s.who.includes(p)) || sites[0];
const YEARS = [...new Set(people.flatMap(p => Object.keys(p)).map(k => /^voter_(\d{4})$/.exec(k)?.[1]).filter(Boolean).map(Number))].sort();
const votes = (p, y) => p["voter_" + y] === true, listed = (p, y) => typeof p["voter_" + y] === "boolean";
const maybe = (p, y) => votes(p, y) && !!p.voter_note && p.voter_note.includes(String(y));      /* 조건이 붙은 투표권 — voter_note가 그 해를 말한다 */
const voteText = (p, y) => !listed(p, y) ? "자료 없음" : maybe(p, y) ? "있음(조건부)" : votes(p, y) ? "있음" : "없음";
const campDay = (/(\d{4}-\d\d-\d\d)/.exec(DATA.camp_note || "") || [])[1] || "";
const today = new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 10);   /* 한국 날짜 */
const remarks = { state: "wait", list: [], asof: "", sources: [] };
/* ▼ 인물 페이지(people.js)의 발언 검사를 그대로 옮긴 것 — 고치려면 그쪽과 함께(test_fed_map_site.py가 글자까지 대조한다) */
const RM = {
  url: "data/people_remarks.json", schema: "people-remarks/2", schemaV1: "people-remarks/1",   // 전환기(2026-12-05) — 1도 받는다(sources 없음)
  top: ["schema", "asof", "window_from", "remarks", "held", "sources"],
  topV1: ["schema", "asof", "window_from", "remarks", "held"],
  // 수집 출처 상태(2026-12-05 운영자 결정 ③) — 발언 수집기마다 마지막 실행의 코드 · 시각 · 지금 상태가 시작된 시각. 모두 ok가 아니면 띠가 '0건' 대신 '출처 수집 중단'
  sourceNames: ["wb", "rss", "tg"], sourceCodes: ["ok", "fetch", "no_preview", "empty", "title", "budget", "roster", "error"],
  sourceEntry: ["code", "at", "since"],
  fields: ["id", "who", "said_on", "venue", "access", "topic", "quote", "vs_base", "basis", "why", "conditional", "dissent",
    "source", "title", "tags", "baseline_asof", "baseline_review"],
  venues: ["기자회견", "연설", "인터뷰", "의회 증언", "투표", "의사록", "기고", "기타"],
  access: ["직접", "전언"],
  vs: ["평소와 같음", "평소보다 매파", "평소보다 비둘기", "새 주제"],
  wait: "분류 전", waitEmpty: ["topic", "why", "conditional", "dissent", "basis", "tags"],   // 판정이 아니다 — 모았지만 아직 견주지 않은 발언(2027-01-03)
  sides: ["인상", "인하", "동결", "문구"],
  tags: ["블랙아웃 중 — 전언 확인", "기준선 초안"],
  reviews: ["draft", "approved"],
  limits: { topic: 40, why: 120, conditional: 80, source: 40, title: 80 },
  words: 15, cut: "…", basisMax: 4, basisText: 120, pathMax: 80, perPerson: 30, maxItems: 400, windowDays: 365, show: 8, strip: 10,
  staleDays: 10                                           // 마지막 확인이 이보다 묵으면 띠에 덧붙인다 — 게시기가 5~7일마다 갱신(TOUCH_DAYS), 아침 점검의 문턱과 같다
};
const RM_INVISIBLE = /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\p{Cs}]/u;      // 제어 · 서식(폭 없는 글자) · 줄/문단 구분 · 짝 없는 서로게이트
const RM_PATH = /^[A-Za-z_]\w*(?:\[\d{1,4}\])*(?:\.[A-Za-z_]\w*(?:\[\d{1,4}\])*)*$/;
function rmDay(v) {
  if (typeof v !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
  const t = Date.parse(v + "T00:00:00Z");
  return Number.isFinite(t) && new Date(t).toISOString().slice(0, 10) === v;
}
/* 글 칸: 앞뒤 공백 · 보이지 않는 글자 · 주소("://") 없음, 글자 수(코드 포인트) 상한 */
function rmText(v, limit, need) {
  return typeof v === "string" && (!need || v.length > 0) && v === v.trim() && !v.includes("://") && !RM_INVISIBLE.test(v)
    && (limit == null || [...v].length <= limit);
}
function rmKeys(o, keys) {
  return !!o && typeof o === "object" && !Array.isArray(o) && Object.keys(o).length === keys.length && keys.every(k => Object.prototype.hasOwnProperty.call(o, k));
}
function rmQuote(q) {
  const w = q.split(/\s+/).filter(Boolean);
  return w.length <= RM.words || (w.length === RM.words + 1 && w[w.length - 1] === RM.cut);
}
function rmItem(r, from, asof) {
  if (!rmKeys(r, RM.fields) || !rmText(r.who, null, true) || !/^[a-z]+$/.test(r.who) || !byKey[r.who]) return false;
  if (!rmDay(r.said_on) || r.said_on < from || r.said_on > asof || !rmDay(r.baseline_asof)) return false;
  if (!RM.venues.includes(r.venue) || !RM.access.includes(r.access) || !(RM.vs.includes(r.vs_base) || r.vs_base === RM.wait) || !RM.reviews.includes(r.baseline_review)) return false;
  if (typeof r.id !== "string" || !/^[0-9a-f]{12}$/.test(r.id)) return false;
  if (!Object.entries(RM.limits).every(([k, n]) => rmText(r[k], n))) return false;
  if (!rmText(r.quote) || (r.quote && !rmQuote(r.quote))) return false;
  if (!rmText(r.dissent) || (r.dissent && (!RM.sides.includes(r.dissent) || r.venue !== "투표"))) return false;
  const wait = r.vs_base === RM.wait;
  if (!Array.isArray(r.basis) || (!wait && r.basis.length < 1) || r.basis.length > RM.basisMax) return false;
  if (wait && (RM.waitEmpty.some(k => (r[k] || "").length) || !r.source)) return false;
  if (!r.basis.every(b => rmKeys(b, ["path", "text"]) && rmText(b.path, RM.pathMax, true) && RM_PATH.test(b.path) && rmText(b.text, RM.basisText, true))) return false;
  return Array.isArray(r.tags) && new Set(r.tags).size === r.tags.length && r.tags.every(t => RM.tags.includes(t));
}
/* 시간대가 있는 ISO 시각(초까지) */
function rmStamp(v) {
  return typeof v === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$/.test(v) && Number.isFinite(Date.parse(v));
}
/* 수집 출처 상태 → [{ name, code, at, since }](sourceNames 차례) 또는 null(꼴이 약속과 다르다). 비어도 된다 */
function rmSources(s) {
  if (!s || typeof s !== "object" || Array.isArray(s) || !Object.keys(s).every(k => RM.sourceNames.includes(k))) return null;
  const out = [];
  for (const name of RM.sourceNames) {
    if (!Object.prototype.hasOwnProperty.call(s, name)) continue;
    const e = s[name];
    if (!rmKeys(e, RM.sourceEntry) || !RM.sourceCodes.includes(e.code) || !rmStamp(e.at) || !rmStamp(e.since)
      || Date.parse(e.since) > Date.parse(e.at)) return null;
    out.push({ name, code: e.code, at: e.at, since: e.since });
  }
  return out;
}
/* 파일 → { asof, from, held, list, sources } 또는 null(머리의 꼴이 약속과 다르다 — 파일 전체를 버린다). schema 1은 sources 없이 */
function checkRemarks(doc) {
  const v2 = !!doc && typeof doc === "object" && doc.schema === RM.schema;
  if (!rmKeys(doc, v2 ? RM.top : RM.topV1) || (!v2 && doc.schema !== RM.schemaV1) || !rmDay(doc.asof) || !rmDay(doc.window_from) || doc.window_from > doc.asof
    || !Array.isArray(doc.remarks) || doc.remarks.length > RM.maxItems || !Number.isInteger(doc.held) || doc.held < 0) return null;
  const sources = v2 ? rmSources(doc.sources) : [];
  if (!sources) return null;
  const keys = new Set(), ids = new Set(), per = Object.create(null), list = [];
  for (const r of doc.remarks) {
    const ok = rmItem(r, doc.window_from, doc.asof), k = ok ? `${r.who}|${r.said_on}|${r.venue}` : "";
    if (!ok || keys.has(k) || ids.has(r.id) || (per[r.who] || 0) >= RM.perPerson) continue;          // 틀린 · 겹친 · 넘친 발언은 그것만 뺀다
    keys.add(k); ids.add(r.id); per[r.who] = (per[r.who] || 0) + 1;
    list.push(r);
  }
  const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  list.sort((a, b) => cmp(b.said_on, a.said_on) || cmp(a.who, b.who) || cmp(a.venue, b.venue));   // 최신순, 같으면 사람 · 자리
  return { asof: doc.asof, from: doc.window_from, held: doc.held, list, sources };
}
/* ▲ 여기까지 */
const rmDown = () => { const d = remarks.sources.filter(x => x.code !== "ok"); return d.length ? `출처 ${remarks.sources.length}곳 중 ${d.length}곳 중단, ${d.map(x => x.since.slice(0, 10)).sort()[0]}부터` : ""; };
const fresh = p => remarks.list.some(r => { const d = (Date.parse(today) - Date.parse(r.said_on)) / 864e5; return r.who === p.key && d >= 0 && d <= 7; });
/* 인물 페이지의 rmBlind()와 같은 뜻 — 출처가 하나도 ok가 아니면 '발언 없음'이 아니라 '볼 수 없었음' */
const blind = () => remarks.sources.length > 0 && remarks.sources.every(s => s.code !== "ok");

const thisYear = +today.slice(0, 4), hashKey = () => { try { return decodeURIComponent(location.hash.slice(1)); } catch (e) { return ""; } };
const state = { year: YEARS.includes(thisYear) ? thisYear : YEARS.at(-1), who: byKey[hashKey()] || byKey.warsh || people[0], open: !!byKey[hashKey()], path: false };      /* open: 사람을 골랐나(아니면 투표권 요약) */
let scene = null;

/* ── 걸어온 길 — people-data.js의 journey를 적힌 순서대로. 연도가 없는 이력이 많아 시간이 아니라 순서로 넘긴다 ── */
const KIND = { school: ["학교", "#35c6d8"], academia: ["학계", "#b79cff"], company: ["회사", "#e0a95c"], government: ["정부", "#8bd14f"], fed: ["연준", "#ff9e1b"], other: ["기타", "#b9b4a8"] };
const ABROAD = { "Seoul, South Korea": ["한국 서울", "asia"], "(도시 미상), Japan": ["일본", "asia"], "Oxford, United Kingdom": ["영국 옥스퍼드", "europe"], "London, United Kingdom": ["영국 런던", "europe"], "Scotland, United Kingdom": ["영국 스코틀랜드", "europe"], "Basel, Switzerland": ["스위스 바젤", "europe"], "(도시 미상), Senegal": ["세네갈", "africa"] };
const routes = new Map();
function routeOf(p) {
  if (routes.has(p)) return routes.get(p);
  const list = []; let main = null, host = null;      /* main: 바로 앞 자리 · host: 연도가 있는 마지막 자리 */
  (p.journey || []).forEach((j, i) => {
    const span = !j.from && !j.to && /(\d{4})~(\d{2,4}) 기간/.exec(j.note || ""), from = +j.from || (span ? +span[1] : 0), to = +j.to || (span ? +(span[2].length === 2 ? span[1].slice(0, 2) + span[2] : span[2]) : 0), abroad = ABROAD[j.place] || (/, ([A-Z]{2}|United States)$/.test(j.place) ? null : [j.place, "europe"]);
    const t = { i, j, abroad, site: j.kind === "fed" ? sites.find(s => s.full === j.org_ko) || null : null, doubt: j.cert === "사전 지식",
      undated: !from && !to, years: !from && !to || span ? "연도 미상" : j.now ? `${from || "?"}~` : !to ? `${from}~?` : !from ? `~${to}` : from === to ? String(from) : `${from}~${to}` };
    /* 앞 자리를 지키는 동안 겹친 자리 — 옮겨 간 것이 아니므로 곁가지로 그린다 */
    t.side = !!(host && (from > host.from || (span && from >= host.from)) && (host.t.j.now || (to && host.to - host.from > 1 && to <= host.to)));
    if (t.side) main = host; t.prev = main && main.t; t.loose = !!(t.prev && !t.side && (t.undated || t.prev.undated));      /* 둘 가운데 하나라도 연도가 없으면 옮겨 간 것인지 모른다 */ t.same = !!(t.prev && t.prev.j.place === j.place); t.soft = !t.doubt && /사전 지식|미확인|미재확인|미상|추정|추론/.test(j.note || ""); if (!t.side) { main = { t, from, to }; if (from && !span) host = main; } list.push(t); });
  routes.set(p, list); return list;
}


/* ── UI — 지도가 주인공이고, 글은 건물을 눌렀을 때만 작은 카드로 나온다 ── */
const short = p => (p.camp || "미정").replace(" 편향", "") + (p.camp && p.camp !== "미정" && p.stance_now == null ? "(보류)" : "");
const say = text => { $("say").textContent = text; };
function remarkState() {
  if (remarks.state === "wait") return { text: "", warn: false };
  if (remarks.state === "fail") return { text: "발언 자료를 읽지 못했다.", warn: true };
  if (blind()) return { text: `발언 수집 중단(${rmDown()}) — 기록이 없어도 발언이 없었다는 뜻이 아니다.`, warn: true };
  const down = rmDown(), late = (Date.parse(today) - Date.parse(remarks.asof)) / 864e5;
  return { text: `발언 자료 ${remarks.asof}까지${down ? ` · ${down}` : ""}${late > RM.staleDays ? ` · ${RM.staleDays}일 넘게 확인 없음` : ""}`, warn: !!down || late > RM.staleDays };
}
function buildUI() {
  for (const y of YEARS) { const b = el("button", "", `${y} 투표권`); b.type = "button"; b.dataset.y = y; b.addEventListener("click", () => { state.year = y; paint(); }); $("years").append(b); }
  for (const [c, v] of [...Object.entries(CAMP), ["미정", "#8f8f8f"]]) { const n = el("span", "", c), i = el("i"); i.style.background = v; n.prepend(i); $("lg-camp").append(n); }
  for (const [c, v] of Object.values(KIND)) { const n = el("span", "", c), i = el("i"); i.style.background = v; n.prepend(i); $("lg-path").append(n); }
  for (const s of sites) { const b = el("button", "", s.name); b.type = "button"; b.disabled = !s.who.length; b.addEventListener("click", () => selectSite(s)); s.row = b; $("banks").append(b); }
  $("home").addEventListener("click", goHome);
  $("more").addEventListener("click", () => { const open = $("about").hidden; $("about").hidden = !open; $("more").setAttribute("aria-expanded", open); $("more").textContent = open ? "설명 닫기" : "설명 보기"; });
  addEventListener("keydown", e => { if (e.key === "Escape" && state.open) goHome(); });
  addEventListener("hashchange", () => { const p = byKey[hashKey()]; if (p && (!state.open || p !== state.who)) select(p); });
}
const mark = h => { try { history.replaceState(null, "", h || location.pathname + location.search); } catch (e) { /* 파일로 열면 막힐 수 있다 */ } };
function goHome() { state.open = state.path = false; mark(""); paint(); if (scene) scene.home(); }
function select(p) { const same = state.open && !state.path && siteOf(p) === siteOf(state.who), inside = $("card").contains(document.activeElement); state.who = p; state.open = true; state.path = false; mark("#" + p.key); paint(); if (inside) $("card").querySelector(".seven [aria-pressed=true], h2").focus({ preventScroll: true }); say(`${p.name_ko}, ${siteOf(p).full}, 성향 ${p.camp || "미정"}, ${state.year} 투표권 ${voteText(p, state.year)}`); if (scene && !same) scene.focus(siteOf(p)); }
function selectSite(s) { if (s.who.length) select(state.open && s.who.includes(state.who) ? state.who : s.who[0]); }
function showPath() { state.path = !state.path; paint(); if (scene) { if (state.path) scene.fit(); else scene.focus(siteOf(state.who)); } }
function paint() {
  for (const b of $("years").children) b.setAttribute("aria-pressed", +b.dataset.y === state.year);
  $("lg-year").textContent = `${state.year}년`; $("lg-map").hidden = state.path; $("lg-path").hidden = !state.path; $("home").hidden = !state.open; $("card").hidden = !state.open;
  const r = remarkState(); $("lg-rm").textContent = r.text; $("lg-rm").className = r.warn ? "warn" : "";
  for (const s of sites) s.row.setAttribute("aria-pressed", state.open && s.who.includes(state.who));
  if (state.open) paintCard(state.who); if (scene) scene.paint();
}
function paintCard(p) {
  const box = $("card"), s = siteOf(p), y = state.year; box.replaceChildren();
  if (s.who.length > 1) { const row = el("div", "seven"); for (const q of s.who) { const b = el("button"), w = el("span", "sw"); b.type = "button"; w.style.background = campColor(q); b.append(w, surname(q)); b.setAttribute("aria-pressed", q === p); b.addEventListener("click", () => select(q)); row.append(b); } box.append(row); }
  const h = el("h2", "", p.name_ko); h.tabIndex = -1; const line = el("p"), w = el("span", "sw"); w.style.background = campColor(p); line.append(w, `${p.camp || "성향 미정"} · ${y} 투표권 ${voteText(p, y)}`);
  box.append(h, el("p", "sub", `${p.role_short} · ${s.full}${p.review !== "approved" ? " · 초안(사람이 확인하기 전)" : ""}`));
  if (!state.path) {      /* 길 보기에서는 목록이 바로 보이게 나머지를 접는다 */
    box.append(line); if (p.voter_note) box.append(el("p", "warn", p.voter_note)); if (p.camp && p.stance_now == null) box.append(el("p", "sub", `위치는 판단 보류: ${p.stance_basis || "근거 없음"}`));
    box.append(el("hr")); const r = remarks.list.find(q => q.who === p.key && q.said_on <= today), st = remarkState();
    box.append(r ? el("p", "", `최근 발언 ${r.said_on} · ${r.topic || r.venue} · ${r.vs_base}${/판정 보류/.test(r.why) ? "(판정 보류)" : r.access === "전언" && r.venue !== "투표" && /^평소보다 /.test(r.vs_base) ? "(속보 기준)" : ""}${r.conditional ? " · 조건부" : ""}`) : el("p", "sub", remarks.state === "ok" ? "자동 발언 기록 없음" : st.text)); if (r) box.append(el("p", "sub", `${r.vs_base === RM.wait ? "모으기만 하고 아직 분류하지 않은 발언이다." : "AI가 분류한 기록이며 사람이 확인하지 않았다."}${r.access === "전언" ? " 전언." : ""}`)); if (remarks.state === "ok" && st.warn) box.append(el("p", "warn", st.text));
  }
  const list = routeOf(p), und = list.filter(t => t.years === "연도 미상").length, dbt = list.filter(t => t.doubt).length, out = list.filter(t => t.abroad).length;
  if (state.path) { const ol = el("ol", "steps"); list.forEach((t, i) => { const n = el("li"), w = el("span", "sw"); w.style.background = (KIND[t.j.kind] || KIND.other)[1]; n.append(el("b", "", i + 1), w, t.j.org_ko, el("small", "", [t.years, t.doubt && "확인 전", t.abroad && "해외"].filter(Boolean).join(" · "))); ol.append(n); });
    box.append(el("hr"), el("p", "", `걸어온 길 ${list.length}곳`), ol, el("p", "sub", [`작은 건물은 실제 모습이 아니라 종류를 나타낸다`, `선은 연도가 확인된 이동만 그렸다`, und && `연도 미상 ${und}곳`, dbt && `확인 전 ${dbt}곳`, out && `해외 ${out}곳은 지도에 없음`].filter(Boolean).join(" · ") + ".")); }
  else if (s.b) box.append(el("p", "sub", `건물: ${NEW[s.n]}`));
  const acts = el("div", "acts"), b = el("button", "", state.path ? "건물 보기" : "걸어온 길"), a = el("a", "", "서류철 열기"); b.type = "button"; b.disabled = !scene; b.addEventListener("click", showPath); a.href = `${PEOPLE_PAGE}#${p.key}`; acts.append(b, a); box.append(acts);
}
const NEW = { 0: "대리석 정면, 기둥 현관과 그 위의 독수리, 긴 창이 늘어선 두 날개", 1: "두 기둥 사이에 걸린 탑, 층마다 내민 차양 띠, 트인 아래", 2: "거친 돌 밑단의 아치, 처마 위로 물러난 큰 아치, 모서리의 둥근 탑", 3: "갈색 벽의 띠창, 꼭대기의 깊은 테라스, 가운데 푸른 유리 틈", 4: "분홍빛 돌벽과 큰 아치, 문 양옆의 석상, 처마 위의 아치 회랑", 5: "은빛 세로 살과 검은 모서리 홈, 기둥 위에 뜬 탑", 6: "흰 대리석 탑과 모서리의 왕관 탑, 광장의 옛 기둥", 7: "여섯 기둥과 삼각 박공의 현관, 그 뒤로 솟은 탑", 8: "석회암 몸체와 세로로 긴 격자창, 모서리의 날개 조각, 앞에 붙은 현관동", 9: "기둥 위에 뜬 유리 곡면, 모서리의 유리 시계탑, 뒤의 돌벽", 10: "석회암 벽의 창 격자, 꺾인 지붕선, 낮은 유리 별관", 11: "모서리로 치솟는 돌벽, 기둥 위의 유리 탑, 뒤로 이어지는 낮은 동", 12: "층마다 물러나는 분홍 화강암 띠, 앞의 긴 회랑, 양 끝의 둥근 문장" };
async function loadRemarks() { try { const r = await fetch("data/people_remarks.json", { cache: "no-cache" }); if (!r.ok) throw new Error(r.status); const d = checkRemarks(await r.json()); if (!d) throw new Error("꼴"); Object.assign(remarks, d, { state: "ok" }); } catch (e) { remarks.state = "fail"; } paint(); }

/* ── 3D ── */
function buildScene(T) {
  const V = (x, y, z) => new T.Vector3(x, y, z), RAD = Math.PI / 180, CALM = matchMedia("(prefers-reduced-motion: reduce)").matches, narrow = () => innerWidth <= 760;
  const LAND = 7, FOOT = 5;      /* 땅 두께 · 받침 높이(지도 눈금) */
  /* 건물 자리 — 꺼내거나 벌린 곳은 실제 위치를 점과 선으로 잇는다 */
  const AT = { 0: [530, 76], 1: [560, -330], 2: [470, -226], 3: [572, -96], 4: [272, -84], 5: [384, 274], 6: [206, 132], 7: [140, -146], 8: [72, 48], 9: [-4, -206], 10: [-82, -50], 11: [-52, 162], 12: [-420, -36] };
  const PADS = { 0: 72, 1: 56, 8: 56, 9: 58, 11: 60 }, TALLEST = { 1: 152, 5: 116, 11: 108 }, FACE = { 0: -20, 1: 97, 2: 27, 3: 24, 4: -24, 5: -22, 6: -26, 7: -22, 8: -18, 9: -24, 10: -20, 11: -34, 12: 30 }, FROM = { 2: .2, 3: -.34, 11: .36, 12: -.34 };      /* 받침 반지름 · 높이 상한 · 잘 보이는 쪽으로 돌린 각도 */
  const canvas = $("c"), stage = $("stage");
  const renderer = new T.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); renderer.toneMapping = T.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.06;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFShadowMap; renderer.shadowMap.autoUpdate = false; renderer.shadowMap.needsUpdate = true;
  const world = new T.Scene(), camera = new T.PerspectiveCamera(24, 1, 10, 16000), controls = new T.OrbitControls(camera, canvas);
  Object.assign(controls, { enableDamping: !CALM, maxPolarAngle: 1.5, minDistance: 90, maxDistance: 7000, autoRotateSpeed: .9 });

  /* 해 질 녘 하늘 — 배경이면서 유리와 금속에 비치는 빛 */
  const AIR = "#2b4058", dome = (lift) => new T.Mesh(new T.SphereGeometry(9000, 32, 24), new T.ShaderMaterial({ side: T.BackSide, depthWrite: false, uniforms: { lift: { value: lift }, uAir: { value: new T.Color(AIR) } },
    vertexShader: "varying vec3 d;void main(){d=normalize(position);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
    fragmentShader: `varying vec3 d;uniform float lift;uniform vec3 uAir;void main(){float h=d.y;vec3 top=vec3(.012,.03,.075),mid=vec3(.05,.115,.2),low=vec3(.135,.17,.235),sea=vec3(.016,.036,.055);float w=pow(max(0.,dot(normalize(d.xz+vec2(1e-5)),normalize(vec2(-.8,-.5)))),2.);low=mix(low,vec3(.62,.3,.16),w*.8);vec3 edge=uAir;low=mix(edge,low,smoothstep(0.,.05,h));
      vec3 c=h>0.?mix(mix(low,mid,smoothstep(0.,.2,h)),top,smoothstep(.16,.8,h)):mix(edge,sea,smoothstep(0.,-.12,h));gl_FragColor=vec4(c*lift,1.);${lift === 1 ? "\n#include <colorspace_fragment>\n" : ""}}` }));
  { const env = new T.Scene(); env.add(dome(3.2)); const glow = new T.Mesh(new T.SphereGeometry(900, 16, 12), new T.MeshBasicMaterial({ color: new T.Color(14, 8.5, 4.6) })); glow.position.set(-3600, 1500, 2600); env.add(glow); const pm = new T.PMREMGenerator(renderer); world.environment = pm.fromScene(env, .02, 1, 16000).texture; world.environmentIntensity = .75; pm.dispose(); }
  const sky = dome(1); world.add(sky); world.fog = new T.Fog(AIR, 1500, 4000);
  world.add(new T.HemisphereLight("#a9c4ea", "#2a2320", .75));
  const sun = new T.DirectionalLight("#ffd3a0", 3.5), SUN = V(-520, 350, 330); sun.castShadow = true; const sm = narrow() ? 2048 : 4096; sun.shadow.mapSize.set(sm, sm); sun.shadow.bias = -.0005; sun.shadow.normalBias = .35; world.add(sun, sun.target);
  { const rim = new T.DirectionalLight("#86b4ff", 1.2); rim.position.set(360, 200, -460); world.add(rim); }
  function shade(s) { const c = sun.shadow.camera, r = s ? s.pad + 26 : 640; sun.target.position.copy(s ? s.pos : V(20, 0, 0)); sun.position.copy(sun.target.position).add(SUN); Object.assign(c, { left: -r, right: r, top: s ? r : 470, bottom: s ? -r : -470, near: 10, far: 1700 }); c.updateProjectionMatrix(); renderer.shadowMap.needsUpdate = true; }

  const M = DATA.map, P = M.proj, n_ = (Math.sin(P.p1 * RAD) + Math.sin(P.p2 * RAD)) / 2, C_ = Math.cos(P.p1 * RAD) ** 2 + 2 * n_ * Math.sin(P.p1 * RAD), rho = la => Math.sqrt(C_ - 2 * n_ * Math.sin(la * RAD)) / n_;
  const project = (la, lo) => { const t = n_ * (lo - P.lon0) * RAD; return V(P.ox + P.s * rho(la) * Math.sin(t) - M.w / 2, LAND, P.oy - P.s * (rho(P.lat0) - rho(la) * Math.cos(t)) - M.h / 2); };
  { const sea = new T.Mesh(new T.CircleGeometry(9000, 96), new T.MeshStandardMaterial({ color: "#0d2233", roughness: .78, metalness: 0, envMapIntensity: .55 })); sea.rotation.x = -Math.PI / 2; sea.receiveShadow = true; world.add(sea);
    const shapes = [], edge = [];
    for (const d of Object.values(M.paths)) for (const sub of d.split("M").slice(1)) { const q = sub.replace("Z", "").split("L").map(s => s.split(",").map(Number)).map(([x, y]) => new T.Vector2(x - M.w / 2, M.h / 2 - y)); if (q.length < 3) continue; shapes.push(new T.Shape(q)); q.forEach((a, k) => { const b = q[(k + 1) % q.length]; edge.push(a.x, LAND + .2, -a.y, b.x, LAND + .2, -b.y); }); }
    const g = new T.ExtrudeGeometry(shapes, { depth: LAND, bevelEnabled: false }); g.rotateX(-Math.PI / 2); const land = new T.Mesh(g, new T.MeshStandardMaterial({ color: "#33414d", roughness: .96, envMapIntensity: .5 })); land.receiveShadow = true; world.add(land);
    const e = new T.BufferGeometry(); e.setAttribute("position", new T.Float32BufferAttribute(edge, 3)); world.add(new T.LineSegments(e, new T.LineBasicMaterial({ color: "#6b7d8b", transparent: true, opacity: .42 }))); }

  /* 건물 부품 — 단위 m, x 동쪽 · y 북쪽 · z 위. 돌(색 있음)과 창(색 없음) 두 덩어리로 모아 건물마다 두 번만 그린다 */
  const tint = (g, color) => { const c = typeof color === "number" ? new T.Color(color, color, color) : new T.Color(color), n = g.attributes.position.count, a = new Float32Array(n * 3); for (let i = 0; i < n; i++) { a[i * 3] = c.r; a[i * 3 + 1] = c.g; a[i * 3 + 2] = c.b; } g.setAttribute("color", new T.Float32BufferAttribute(a, 3)); return g; };
  const plain = g => { const q = g.index ? g.toNonIndexed() : g; q.deleteAttribute("uv"); return q; };
  const area = r => r.reduce((s, a, i) => { const b = r[(i + 1) % r.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) / 2;
  function metres(ring, parts = []) {
    const [la, lo] = ring[0], k = 111320 * Math.cos(la * RAD); let r = ring.map(([a, o]) => [(o - lo) * k, (a - la) * 110540]).filter((p, i, A) => !i || Math.hypot(p[0] - A[i - 1][0], p[1] - A[i - 1][1]) > 2.2);
    if (Math.hypot(r[0][0] - r.at(-1)[0], r[0][1] - r.at(-1)[1]) < 2.2) r.pop(); if (area(r) < 0) r.reverse();
    const X = r.map(p => p[0]), Y = r.map(p => p[1]), cx = (Math.min(...X) + Math.max(...X)) / 2, cy = (Math.min(...Y) + Math.max(...Y)) / 2, out = r.map(([x, y]) => [x - cx, y - cy]);
    out.to = (a, o) => [(o - lo) * k - cx, (a - la) * 110540 - cy]; out.poly = (...at) => { const t = at.map(i => typeof i === "number" ? out.to(...ring[i]) : i); if (area(t) < 0) t.reverse(); return t; };      /* poly: 원래 꼭짓점 번호로 조각을 뗀다 */
    out.parts = parts.map(q => { const t = q.ring.slice(0, -1).map(([a, o]) => [(o - lo) * k - cx, (a - la) * 110540 - cy]); if (area(t) < 0) t.reverse(); t.levels = q.levels; return t; }); return out; }
  const offset = (r, d) => r.map((p, i) => { const a = r[(i - 1 + r.length) % r.length], b = r[(i + 1) % r.length], u = [p[0] - a[0], p[1] - a[1]], v = [b[0] - p[0], b[1] - p[1]], lu = Math.hypot(...u), lv = Math.hypot(...v), m = [u[1] / lu, -u[0] / lu], n = [v[1] / lv, -v[0] / lv], k = 1 + m[0] * n[0] + m[1] * n[1];
    return k < .3 ? [p[0] + m[0] * d, p[1] + m[1] * d] : [p[0] + (m[0] + n[0]) * d / k, p[1] + (m[1] + n[1]) * d / k]; });
  const clip = (r, a, n, d) => { const f = p => (p[0] - a[0]) * n[0] + (p[1] - a[1]) * n[1] - d, out = []; r.forEach((p, i) => { const q = r[(i + 1) % r.length], s = f(p), t = f(q); if (s >= 0) out.push(p); if (s * t < 0) { const k = s / (s - t); out.push([p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k]); } }); return out; };
  function kit() {
    const stone = [], glass = [], metal = [], aqua = [], glow = []; let dice = 7; const tone = on => on ?? ((dice = (dice * 16807) % 2147483647) / 2147483647 < .38 ? [1, .72, .5][dice % 3] : 0), lit = (g, on) => tint(g, tone(on)), rgb = {}, paint = c => rgb[c] || (rgb[c] = (typeof c === "number" ? new T.Color(c, c, c) : new T.Color(c)).toArray());
    const quad = (list, a, b, c, d, n, col) => { const q = list.raw || (list.raw = { p: [], n: [], c: [] }); q.p.push(...a, ...b, ...c, ...a, ...c, ...d); for (let i = 0; i < 6; i++) { q.n.push(n[0], n[1], n[2]); q.c.push(col[0], col[1], col[2]); } };
    const sheetAt = (x, y, z, ux, uy, w, h, on) => { const dx = ux * w / 2, dy = uy * w / 2; quad(glass, [x - dx, y - dy, z], [x + dx, y + dy, z], [x + dx, y + dy, z + h], [x - dx, y - dy, z + h], [uy, -ux, 0], paint(tone(on))); };
    const prism = (list, r, z, h, color) => { const A = area(r); if (!A) return false; if (A < 0) r = [...r].reverse(); const n = r.length; for (let i = 0; i < n; i++) { const a = r[i], b = r[(i + 1) % n], c = r[(i + 2) % n]; if ((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) < -1e-6) return false; }
      const C = paint(color), at = (q, t) => [q[0], q[1], t]; for (let i = 0; i < n; i++) { const a = r[i], b = r[(i + 1) % n], L = Math.hypot(b[0] - a[0], b[1] - a[1]); if (L > 1e-6) quad(list, at(a, z), at(b, z), at(b, z + h), at(a, z + h), [(b[1] - a[1]) / L, (a[0] - b[0]) / L, 0], C); }
      for (let i = 1; i < n - 1; i += 2) { const d = r[Math.min(i + 2, n - 1)]; quad(list, at(r[0], z + h), at(r[i], z + h), at(r[i + 1], z + h), at(d, z + h), [0, 0, 1], C); quad(list, at(r[0], z), at(d, z), at(r[i + 1], z), at(r[i], z), [0, 0, -1], C); } return true; };
    return { stone, glass, metal, aqua, glow,
      /* 벽 w(along)의 s 지점에 붙이는 것 — hole: 창, bar: 덧댄 판, brow: 아래가 나온 차양 띠 */
      hole(w, s, z, wide, high, out = .1, on) { const p = w.at(s, out); sheetAt(p[0], p[1], z, w.u[0], w.u[1], wide, high, on); },
      bar(w, s, z, wide, high, out, color) { const p = w.at(s, out / 2 + .1); this.box(p[0], p[1], z, wide, out, high, color, w.rot); },
      brow(w, z, high, o0, o1, color) { const s = new T.Shape([[-.4, high], [o0, high], [o1, .25], [o1, 0], [-.4, 0]].map(p => new T.Vector2(...p))), g = new T.ExtrudeGeometry(s, { depth: w.L, bevelEnabled: false }); g.applyMatrix4(new T.Matrix4().set(w.n[0], 0, -w.u[0], w.at(w.L)[0], w.n[1], 0, -w.u[1], w.at(w.L)[1], 0, 1, 0, z, 0, 0, 0, 1)); metal.push(tint(plain(g), color)); },
      /* archAt: 아치 창(색을 주면 돌 테두리), cut: 앞에서 본 모양을 y0~y1로 밀어낸 덩어리, cutX: 옆에서 본 모양, seal: 둥근 문장 */
      archAt(w, s, z, wide, high, out, color) { const t = high - wide / 2, p = w.at(s, out), N = [w.u[1], -w.u[0], 0], col = paint(color || tone()), at = (x, y) => [p[0] + w.u[0] * x, p[1] + w.u[1] * x, z + y], R = wide / 2, L = color ? stone : glass; quad(L, at(-R, 0), at(R, 0), at(R, t), at(-R, t), N, col); let a = at(R, t); for (let i = 2; i <= 8; i += 2) { const m = at(Math.cos((i - 1) * Math.PI / 8) * R, t + Math.sin((i - 1) * Math.PI / 8) * R), b = at(Math.cos(i * Math.PI / 8) * R, t + Math.sin(i * Math.PI / 8) * R); quad(L, at(0, t), a, m, b, N, col); a = b; } },
      cut(pts, y0, y1, color) { const g = new T.ExtrudeGeometry(new T.Shape(pts.map(p => new T.Vector2(...p))), { depth: y1 - y0, bevelEnabled: false }); g.rotateX(Math.PI / 2); g.translate(0, y1, 0); stone.push(tint(plain(g), color)); },
      cutX(pts, x0, x1, color) { const g = new T.ExtrudeGeometry(new T.Shape(pts.map(p => new T.Vector2(...p))), { depth: x1 - x0, bevelEnabled: false }); g.rotateX(Math.PI / 2); g.rotateZ(Math.PI / 2); g.translate(x0, 0, 0); stone.push(tint(plain(g), color)); },
      seal(w, s, z, rad, rim, face) { const put = (g, out, color) => { g.rotateX(Math.PI / 2); g.rotateZ(w.rot); const p = w.at(s, out); g.translate(p[0], p[1], z); stone.push(tint(plain(g), color)); }; put(new T.CircleGeometry(rad, 36), .14, face); put(new T.RingGeometry(rad * .86, rad, 36), .22, rim); put(new T.RingGeometry(rad * .5, rad * .58, 30), .22, rim); for (let i = 0; i < 12; i++) { const g = new T.PlaneGeometry(rad * .1, rad * .16); g.translate(0, rad * .72, 0); g.rotateZ(i * Math.PI / 6); put(g, .22, rim); } },
      sheet(r, z, h) { if (prism(aqua, r, z, h, .5)) return; aqua.push(tint(this.form(r, z, h), .5)); },
      lantern(r, z, h) { glow.push(tint(this.form(r, z, h), "#ffffff")); },
      lamp(x, y, z, rad, h) { const g = new T.BoxGeometry(rad * 2, rad * 2, h); g.translate(x, y, z + h / 2); glass.push(lit(plain(g), 2.2)); },
      clock(w, z, rad) { const put = (g, out, list, color) => { g.rotateX(Math.PI / 2); g.rotateZ(w.rot); const p = w.at(w.L / 2, out); g.translate(p[0], p[1], z); list.push(tint(plain(g), color)); }; put(new T.CircleGeometry(rad, 32), .12, stone, "#ffffff"); put(new T.RingGeometry(rad * .88, rad, 32), .18, stone, "#3b4a50"); for (let i = 0; i < 12; i++) { const g = new T.PlaneGeometry(rad * .07, rad * .17); g.translate(0, rad * .74, 0); g.rotateZ(i * Math.PI / 6); put(g, .18, stone, "#3b4a50"); } for (const [a, l, t] of [[-.9, .5, .1], [1.05, .72, .07]]) { const g = new T.PlaneGeometry(rad * t, rad * l); g.translate(0, rad * l / 2, 0); g.rotateZ(a); put(g, .2, stone, "#26343a"); } },
      form(r, z, h, hole) { const f = new T.Shape(r.map(p => new T.Vector2(...p))); if (hole) f.holes.push(new T.Shape(hole.map(p => new T.Vector2(...p)))); const g = new T.ExtrudeGeometry(f, { depth: h, bevelEnabled: false }); g.translate(0, 0, z); return plain(g); },
      slab(r, z, h, color, hole, kind) { if (!hole && prism(kind === "metal" ? metal : stone, r, z, h, color)) return; (kind === "metal" ? metal : stone).push(tint(this.form(r, z, h, hole), color)); },
      pane(r, z, h, hole) { if (!hole && prism(glass, r, z, h, 0)) return; glass.push(tint(this.form(r, z, h, hole), 0)); },      /* 통유리 덩어리 — 바깥에 돌 띠나 기둥을 덧댄다 */
      box(x, y, z, w, d, h, color, rot = 0) { const into = arguments[8] === "metal" ? metal : stone, c = Math.cos(rot), s = Math.sin(rot), P = (i, j, k) => [x + i * w / 2 * c - j * d / 2 * s, y + i * w / 2 * s + j * d / 2 * c, z + k * h], C = paint(color), f = (a, b, e, g, n) => quad(into, a, b, e, g, n, C); f(P(-1, -1, 0), P(1, -1, 0), P(1, -1, 1), P(-1, -1, 1), [s, -c, 0]); f(P(1, 1, 0), P(-1, 1, 0), P(-1, 1, 1), P(1, 1, 1), [-s, c, 0]); f(P(1, -1, 0), P(1, 1, 0), P(1, 1, 1), P(1, -1, 1), [c, s, 0]); f(P(-1, 1, 0), P(-1, -1, 0), P(-1, -1, 1), P(-1, 1, 1), [-c, -s, 0]); f(P(-1, -1, 1), P(1, -1, 1), P(1, 1, 1), P(-1, 1, 1), [0, 0, 1]); f(P(-1, 1, 0), P(1, 1, 0), P(1, -1, 0), P(-1, -1, 0), [0, 0, -1]); },
      drum(x, y, z, rad, h, color, n = 28) { const g = new T.CylinderGeometry(rad, rad, h, n); g.rotateX(Math.PI / 2); g.translate(x, y, z + h / 2); stone.push(tint(plain(g), color)); },
      windows(r, rows) { for (const o of rows) r.forEach((p, i) => { const b = r[(i + 1) % r.length], L = Math.hypot(b[0] - p[0], b[1] - p[1]); if (L < o.gap * 1.3) return;
        const ux = (b[0] - p[0]) / L, uy = (b[1] - p[1]) / L, n = Math.floor((L - 1.5) / o.gap), s0 = (L - (n - 1) * o.gap) / 2;
        for (let k = 0; k < n; k++) { let g; if (!o.arch) { const s = s0 + k * o.gap; sheetAt(p[0] + ux * s + uy * .35, p[1] + uy * s - ux * .35, o.z, ux, uy, o.w, o.h); continue; } if (o.arch) { const s = new T.Shape(); s.moveTo(-o.w / 2, -o.h / 2); s.lineTo(o.w / 2, -o.h / 2); s.lineTo(o.w / 2, o.h / 2 - o.w / 2); s.absarc(0, o.h / 2 - o.w / 2, o.w / 2, 0, Math.PI); g = new T.ShapeGeometry(s, 5); } else g = new T.PlaneGeometry(o.w, o.h);
          const s = s0 + k * o.gap; g.rotateX(Math.PI / 2); g.rotateZ(Math.atan2(uy, ux)); g.translate(p[0] + ux * s + uy * .35, p[1] + uy * s - ux * .35, o.z + o.h / 2); glass.push(lit(plain(g))); } }); } }; }
  const floors = (z0, z1, step, o) => Array.from({ length: Math.max(1, Math.floor((z1 - z0) / step)) }, (_, k) => ({ z: z0 + k * step, h: step * .58, w: 2.2, gap: 4.6, ...o }));
  const ROOF = "#4b5057", LOOK_FROM = { 1: [-1, .5, .45], 7: [.9, .55, .75], 9: [1, .8, .7], 11: [.15, .8, 1], 12: [-.94, .62, -.33] };      /* 특징이 보이는 쪽 */
  const LOOK = {
    0(k, r, h) { const a = "#e6e1d4", b = "#cbc5b6"; k.slab(offset(r, 1.6), 0, 2, b); k.slab(r, 2, h - 6.5, a); k.slab(offset(r, .9), h - 4.5, 1.3, b); k.slab(offset(r, -3.2), h - 3.2, 3.2, a); k.slab(offset(r, -3.9), h, .5, "#8d897f");
      k.windows(r, [{ z: 4, h: 3, w: 1.7, gap: 4.4 }, { z: 8.6, h: 8.4, w: 1.9, gap: 4.4 }, { z: 18.4, h: 2, w: 1.7, gap: 4.4 }]);
      const s = Math.min(...r.map(p => p[1])), X = r.filter(p => p[1] < s + 1.5).map(p => p[0]), cx = (Math.min(...X) + Math.max(...X)) / 2; for (const dx of [-8.4, -2.8, 2.8, 8.4]) k.box(cx + dx, s - 3.2, 2, 2.3, 2.3, 17.5, a);
      k.box(cx, s - 2.2, 19.5, 22, 5.6, 4.2, a); k.box(cx, s - 2.2, 23.7, 23, 6.4, .8, b); k.box(cx, s - 1.6, 24.5, 9, 3, 3.4, a); for (let i = 0; i < 4; i++) k.box(cx, s - 5 - i * 1.2, 0, 26 + i * 2, 2.4, 2 - i * .5, b); },
    2(k, r, h) { const a = "#b9ab93", b = "#a3957e", c = "#d1c4ab", top = "#7c5a44"; k.slab(offset(r, .9), 0, 11, b); for (let z = 1.2; z < 11; z += 1.6) k.slab(offset(r, 1.15), z, 1.05, a); k.slab(r, 11, h - 17, a); k.slab(offset(r, .8), 11, .8, c); k.slab(offset(r, .8), h - 10.5, .8, c);
      k.slab(offset(r, -.4), h - 9.7, 6, b); k.slab(offset(r, 2.3), h - 4, 1.5, c); k.slab(offset(r, 1.2), h - 2.5, 1, top); k.slab(offset(r, -9), h - 1.5, 5.5, a); k.slab(offset(r, -8.2), h + 4, 1, top);
      k.windows(offset(r, 1.2), [{ z: 2, h: 6.6, w: 3.2, gap: 7, arch: 1 }]); k.windows(r, [0, 1, 2, 3, 4, 5].map(i => ({ z: 13.6 + i * 4.3, h: 2.5, w: 1.5, gap: 3.9 }))); k.windows(offset(r, -.4), [{ z: h - 9, h: 4.4, w: 2.2, gap: 3.5, arch: 1 }]); },
    12(k, r, h) { const a = "#c9b7a4", c = "#ddd0c0", w = r.reduce((m, p) => p[0] < m[0] ? p : m), q = r.reduce((m, p) => p[1] > m[1] ? p : m), L = Math.hypot(q[0] - w[0], q[1] - w[1]), n = [(q[1] - w[1]) / L, -(q[0] - w[0]) / L];
      [[0, 0, 20], [11, 20, 15], [22, 35, 15], [33, 50, h - 50]].forEach(([d, z, t], i) => { const s = d ? clip(r, w, n, d) : r; k.slab(s, z, t, a); k.slab(offset(s, .6), z + t - 1.1, 1.1, c); k.slab(offset(s, -1.2), z + t, .5, "#6f675d"); k.windows(s, Array.from({ length: Math.floor((t - 2) / 4.2) }, (_, j) => ({ z: z + 1.9 + j * 4.2 + (i ? 0 : 1.2), h: 2.3, w: 2.6, gap: 3.9 }))); });
      for (let s = 5; s < L - 3; s += 6) k.box(w[0] + (q[0] - w[0]) * s / L - n[0] * 4, w[1] + (q[1] - w[1]) * s / L - n[1] * 4, 0, 1.6, 1.6, 9, c, Math.PI / 4); },
    1(k, r, h) { const a = "#c3c9cd", b = "#a9b0b5", u = [.485, .875], rot = Math.atan2(u[1], u[0]), c = [-45, -8], quad = (from, to, d) => [[from, -d], [to, -d], [to, d], [from, d]].map(([x, y]) => [c[0] + u[0] * x - u[1] * y, c[1] + u[1] * x + u[0] * y]), low = r.poly(27, 28, 29, 30, 31, 32, 34, 35, 37, 39, 40, 41, 43), top = h - 12, open = 20, mid = quad(-23, 23, 13.5);
      k.slab(low, 0, 22, b); k.slab(offset(low, .6), 20.6, 1.4, a); k.slab(offset(low, -2), 22, .4, ROOF); k.windows(low, floors(3, 20, 4.6));
      for (const m of [-1, 1]) { const q = quad(m * 28.5 - 5.5, m * 28.5 + 5.5, 15); k.slab(q, 0, h, a); k.slab(offset(q, -1.2), h, .4, ROOF); }
      k.pane(mid, open, top - open - 1); k.slab(offset(mid, .9), open - 1, 5.5, a); for (let z = open + 7; z < top - 4; z += 4.6) k.slab(offset(mid, .9), z, 2.7, a); k.slab(offset(mid, .9), top - 4, 4, a); k.slab(offset(mid, -1), top, .4, ROOF); },      /* 두 기둥 사이에 걸린 탑, 아래는 트여 있다 */
    3(k, r, h) { const a = "#a88d7b", b = "#8d7566", up = r.poly(2, 5, 10, 13), yard = [[39.953545, -75.151077], [39.953321, -75.151123], [39.953285, -75.150854], [39.95351, -75.150807]].map(p => r.to(...p)), main = h - 10; if (area(yard) < 0) yard.reverse();
      for (const q of [r.poly(0, 1, 2, 13), r.poly(5, 6, 9, 10)]) { k.slab(q, 0, 13, b); k.slab(offset(q, -.8), 13, .3, ROOF); }
      k.slab(up, 0, 5, b, yard); k.pane(up, 5, main - 6, yard); for (let z = 6.6; z < main - 3; z += 4.9) k.slab(offset(up, .7), z, 3, a, offset(yard, -.7)); k.slab(offset(up, .7), main - 3.2, 3.2, a, offset(yard, -.7)); k.slab(offset(up, -1.2), main, .4, ROOF, offset(yard, 1.2)); k.box(29, -5, main, 26, 30, 10, b, -.17); k.box(29, -5, h, 23, 27, .4, ROOF, -.17); },
    4(k, r, h) { const a = "#d3aea1", b = "#a69b94", c = "#e0c3b8", m = h - 11.8; k.slab(offset(r, 1), 0, 12, b); for (let z = 1.4; z < 11.6; z += 1.9) k.slab(offset(r, 1.3), z, 1.2, a); k.slab(r, 12, m - 12, a); k.slab(offset(r, .7), 12, 1, c); k.slab(offset(r, 2.4), m - 1.6, 1.8, c); k.slab(offset(r, 1.4), m - 3, 1.4, c); k.slab(offset(r, -1.6), m, h - m, a); k.slab(offset(r, -1), h - 1, 1, c); k.slab(offset(r, -3), h, .4, ROOF);
      k.windows(offset(r, 1.4), [{ z: 2.4, h: 7.6, w: 3.6, gap: 7.2, arch: 1 }]); k.windows(r, Array.from({ length: 8 }, (_, i) => ({ z: 14.6 + i * 4.1, h: 2.5, w: 1.9, gap: 4.3 }))); k.windows(offset(r, -1.6), [{ z: m + 1.6, h: 3, w: 1.9, gap: 4.3 }, { z: m + 6.4, h: 3, w: 1.9, gap: 4.3 }]); },      /* 위 두 층은 넓은 처마 뒤로 물러난다 */
    5(k, r, h) { const a = "#dcdfe0", body = r.poly(1, 2, 5, 6, 9, 10, 13, 14), foot = 10, core = offset(body, -5); k.pane(core, 0, foot); k.pane(offset(body, -.5), foot, h - foot - 2);
      for (const q of [[2, 3, 4, 5], [6, 7, 8, 9], [10, 11, 12, 13], [14, 15, 16, 1]]) { const c = r.poly(...q); k.pane(c, foot, h - foot - 1); k.slab(c, h - 4, 4, a); k.slab(c, 0, foot, a); }
      k.slab(body, foot - 1, 6, a); k.slab(body, h - 8, 8, a); k.slab(offset(body, -2), h, .4, ROOF);
      body.forEach((p, i) => { const q = body[(i + 1) % body.length], L = Math.hypot(q[0] - p[0], q[1] - p[1]); if (L < 20) return; const ux = (q[0] - p[0]) / L, uy = (q[1] - p[1]) / L, n = 12; for (let j = 0; j <= n; j++) { const t = 1 + (L - 2) * j / n, rot = Math.atan2(uy, ux); k.box(p[0] + ux * t - uy * .1, p[1] + uy * t + ux * .1, foot, 1.95, 1.4, h - foot - 1, a, rot); if (j % 3 === 0) k.box(p[0] + ux * t - uy * .6, p[1] + uy * t + ux * .6, 0, 2.2, 2.6, foot, a, rot); } }); },      /* 세로 틈이 난 알루미늄 벽, 다리 위에 선 탑 */
    6(k, r, h) { const a = "#e6e2d8", b = "#c4beb2", T1 = r.poly(1, 2, 7, 10, 11), wing = clip(r, [41.5, 0], [-1, 0], 0), tall = h - 11, c = [[57, -51], [78.5, -51], [78.5, -28], [57, -28]];
      k.slab(wing, 0, 16, a); k.slab(offset(wing, .6), 14.8, 1.2, b); k.slab(offset(wing, -1.6), 16, .3, ROOF); k.windows(wing, floors(3, 15, 4.6)); k.slab(T1, 0, tall, a); k.slab(offset(T1, .9), 5.6, .9, b); k.slab(offset(T1, .9), tall - 1.4, 1.4, b); k.slab(offset(T1, -2), tall, .4, ROOF); k.windows(T1, floors(7.4, tall - 2, 4.5)); k.windows(T1, [{ z: 1, h: 4, w: 3, gap: 5 }]);
      k.slab(c, tall, 11, a, offset(c, -3)); k.slab(offset(c, .7), h - 1.2, 1.2, b, offset(c, -3)); k.windows(c, [{ z: tall + 2.4, h: 5.6, w: 2.4, gap: 4.6 }]); for (let i = 0; i < 5; i++) { k.drum(60 + i * 5, -61, 1, .85, 9, a, 12); k.box(60 + i * 5, -61, 10, 2.2, 2.2, .8, b); } k.box(70, -61, 0, 26, 5, 1, b); },
    /* 아래 모형의 근거와 출처는 fed-map-buildings.js의 look · hnote와 docs/fed-map.md */
    7(k, r, h) { const a = "#bdb8ac", b = "#a7a297", c = "#d3cdbf"; k.slab(offset(r, 1.2), 0, 1.6, b); k.slab(offset(r, .7), 1.6, 18.4, a); k.slab(offset(r, 1.3), 19.4, 1.3, c); k.slab(r, 20.7, h - 22.4, a); k.slab(offset(r, .5), h - 1.9, 1.9, c); k.slab(offset(r, -2.5), h, .4, ROOF); k.box(-29, -2, h, 30, 23, 5, b);
      k.windows(offset(r, .7), [{ z: 3.5, h: 5, w: 2.6, gap: 6.2 }, { z: 10.5, h: 7, w: 2.6, gap: 6.2 }]); k.windows(r, Array.from({ length: 8 }, (_, i) => ({ z: 22.6 + i * 3.35, h: 2, w: 2, gap: 4.7 }))); k.windows(r, [{ z: h - 11.5, h: 8.4, w: 2.2, gap: 4.7 }]);
      r.forEach((p, i) => { const q = r[(i + 1) % r.length], L = Math.hypot(q[0] - p[0], q[1] - p[1]); if (L < 9) return; const ux = (q[0] - p[0]) / L, uy = (q[1] - p[1]) / L, n = Math.floor((L - 1.5) / 4.7), s0 = (L - (n - 1) * 4.7) / 2; for (let j = 0; j <= n; j++) { const t = Math.min(L - .8, Math.max(.8, s0 + (j - .5) * 4.7)); k.box(p[0] + ux * t + uy * .3, p[1] + uy * t - ux * .3, h - 12.6, 1.5, 1.5, 10.7, c, Math.atan2(uy, ux)); } });      /* 맨 위의 벽기둥 */
      const x = Math.max(...r.map(p => p[0])); for (const y of [-12.5, -7.5, -2.5, 2.5, 7.5, 12.5]) k.drum(x + 4.2, y, 1.6, 1.25, 17.4, c, 14); k.box(x + 3, 0, 0, 8, 30, 1.6, b); k.box(x + 2.8, 0, 19, 7.4, 30, 3.4, c); },
    8(k, r, h) { const a = "#c9c1b0", b = "#98938b", c = "#dbd3c3", body = r.filter(p => p[1] > -42.5 || p[0] < -40 || p[0] > 10), porch = [[-25, -43], [-7, -49], [-4, -40], [-22, -34]], arm = clip(clip(body, [-34, 29], [.28, .96], -22), [-7, 21], [.96, -.28], -6), low = h - 7;
      k.slab(offset(body, 1), 0, 5, b); k.slab(body, 5, low - 5, a); k.slab(offset(body, 1.4), low - 2.2, 2.2, c); k.slab(offset(body, -2), low, .4, ROOF); k.slab(arm, low, 7, "#b6b1a7"); k.slab(offset(arm, .8), h - 1.2, 1.2, c); k.slab(offset(arm, -2), h, .4, ROOF); k.slab(porch, 0, 9, c); k.windows(body, floors(7.5, low - 3, 4.4)); k.windows(arm, [{ z: low + 1.4, h: 3, w: 2.2, gap: 4.6 }]); },
    9(k, r, h) { const a = "#a9745a", b = "#c8bda9", at = i => r.parts[i], ops = r.filter(p => p[1] > -7.5 && !(p[0] > 12.5 && p[1] < 24)), n = [.88, .475], w = [36, 42];
      k.slab(r, 0, 1.2, "#857f75"); [0, 15, 30, 45].forEach((d, i) => { const q = clip(ops, w, n.map(v => -v), d); if (q.length < 3) return; k.slab(q, 1.2 + i * 3.8, 3.8, i % 2 ? b : a); k.slab(offset(q, -1.4), 5 + i * 3.8, .3, ROOF); k.windows(q, [{ z: 2.2 + i * 3.8, h: 2, w: 2.8, gap: 5 }]); });
      const arc = at(0), bar = at(1); k.slab(bar, 1.2, h - 1.2, b); k.slab(offset(bar, .5), h - 1.4, 1.4, a); k.slab(offset(bar, -1.2), h, .3, ROOF); k.windows(bar, floors(3, h - 2, 3.3)); k.slab(arc, 1.2, h - 4.4, "#55707f"); k.slab(offset(arc, .5), h - 3.4, .9, b); k.slab(offset(arc, -1.2), h - 2.5, .3, ROOF); k.windows(arc, Array.from({ length: 7 }, (_, i) => ({ z: 2.6 + i * 3.35, h: 2.7, w: 2.1, gap: 2.5 }))); },
    10(k, r, h) { const a = "#d2c6ae", b = "#b6ab96", c = "#e2d7c1", bl = (x, y, X, Y) => [[x, y], [X, y], [X, Y], [x, Y]], T1 = bl(28, 72, 77, 124), rest = clip(r, [0, -22], [0, 1], 0), base = clip(clip(rest, [0, 66], [0, 1], 0), [29, 0], [-1, 0], 0);
      k.slab(rest, 0, 5.5, b); k.slab(offset(rest, -1.5), 5.5, .3, ROOF); k.slab(base, 0, 10.5, c); k.slab(offset(base, .7), 9.3, 1.2, a); k.slab(offset(base, -1.5), 10.5, .3, ROOF); k.windows(base, [{ z: 1.5, h: 7, w: 3.4, gap: 4.6 }]);
      k.slab(T1, 0, h - 8.8, a); k.slab(offset(T1, .6), h - 10, 1.2, c); k.slab(offset(T1, -2), h - 8.8, .4, ROOF); k.slab(offset(T1, -11), h - 8.8, 8.8, b); k.windows(T1, floors(12, h - 11, 4.1, { w: 2.9, gap: 4.4 })); },
    11(k, r, h) { const a = "#d3c7ae", b = "#8f8c86", c = "#e3d8c2", step = h / 17, [p5, p9, p2, p14, p4] = r.parts, bar = (q, z) => { k.slab(q, 5, z - 5, a); k.slab(offset(q, .7), z - 1.5, 1.5, c); k.slab(offset(q, -1.6), z, .4, ROOF); k.windows(q, floors(7, z - 2, step * .96, { gap: 4.2 })); };
      k.slab(r, 0, 5, b); k.slab(offset(r, -.8), 5, .3, ROOF); bar(p2, step * 2 + 1.5); bar(p4, step * 4); bar(p5, step * 5); bar(p9, step * 9); bar(p14, h); k.drum(-74.5, 13, 0, 10, 8, c); k.drum(-74.5, 13, 8, 8.6, .5, ROOF); },
    /* 공통 틀 — 윤곽 · 높이 · 창 간격만. 겉모습의 특징은 근거를 확인한 뒤(3단계) 더한다 */
    plain(k, r, h) { const a = "#c4bcae", c = "#d8d0c2", step = h > 90 ? 7.5 : 4.4; k.slab(offset(r, 1.4), 0, 1.6, "#a59d8f"); k.slab(r, 1.6, h - 3, a); k.slab(offset(r, .8), h - 1.8, 1.8, c); k.slab(offset(r, -2), h, .5, "#77726a"); k.windows(r, floors(4, h - 4, step, h > 90 ? { w: 3.4, gap: 6.4 } : {})); } };

  /* ── 새로 만든 세 곳. 근거: hero/sources.md ── */
  const along = (a, b) => { const L = Math.hypot(b[0] - a[0], b[1] - a[1]), u = [(b[0] - a[0]) / L, (b[1] - a[1]) / L]; return { L, u, n: [u[1], -u[0]], rot: Math.atan2(u[1], u[0]), at: (s, o = 0) => [a[0] + u[0] * s + u[1] * o, a[1] + u[1] * s - u[0] * o] }; };      /* 벽 한 면: at(벽을 따라 s, 바깥으로 o) */
  const rect = (x0, y0, x1, y1) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
  Object.assign(LOOK, {
    0(k, r, h) {
      const a = "#efebe1", b = "#dcd7ca", c = "#f8f5ee", bz = "#33302a", wing = 18.6, SX = -15, S = -45, face = -52.2;
      /* H자 몸체 — 남북 두 날개와 가운데 다리 */
      k.slab(offset(r.filter(([x, y]) => 1), 1.3), 0, 1.6, b); const o = r.to(38.893161, -77.045626), g = (x0, y0, x1, y1) => rect(x0 + o[0], y0 + o[1], x1 + o[0], y1 + o[1]), south = g(-67.3, S, 37.6, -23), north = g(-67.3, -1, 37.7, 21.5), mid = g(-30.4, -24, 0, 0);
      for (const q of [south, north, mid]) { k.slab(q, 1.6, wing - 1.6, a); k.slab(offset(q, .35), 1.6, 1.5, b); k.slab(offset(q, .5), 13.2, .75, c); k.slab(offset(q, .45), wing - 1.1, 1.1, c); k.slab(offset(q, -1.2), wing, .25, "#a9a396"); }
      for (const q of [south, north]) { k.slab(offset(q, -5), wing, 2.6, b); k.slab(offset(q, -4.6), wing + 2.6, .4, c);
        q.forEach((p, i) => { const w = along(p, q[(i + 1) % 4]), n = Math.floor((w.L - 5) / 4.15), s0 = (w.L - (n - 1) * 4.15) / 2; for (let j = 0; j < n; j++) { const s = s0 + j * 4.15, mx = w.at(s)[0] - o[0]; if (q === south && i === 0 && Math.abs(mx - SX) < 12.6) continue;      /* 현관 자리 */
          k.hole(w, s, 3.9, 2, 8.4); k.bar(w, s, 7.6, 2, .9, .12, bz); k.bar(w, s, 3.9, .16, 8.4, .1, bz); k.hole(w, s, 15, 1.75, 1.75); } }); }
      /* 정면 가운데 — 기둥 현관, 들보, 그 위로 솟은 민벽 */
      const X = SX + o[0], Y = o[1], F = Y + face, wall = Y + S - 2.4, B = (x0, y0, x1, y1, z, t, col) => k.slab(rect(X + x0, y0, X + x1, y1), z, t, col);
      B(-11.6, wall, 11.6, Y - 26, 1.6, 18.2, a); for (const x of [-9.9, 9.9]) B(x - 1.9, F, x + 1.9, wall + .5, 1.6, 15.4, a);      /* 양 끝 벽기둥 */
      for (const x of [-3.15, 3.15]) { B(x - 1.05, F + .2, x + 1.05, F + 2.3, 2.5, 13.6, c); B(x - 1.35, F - .05, x + 1.35, F + 2.5, 1.6, .9, b); B(x - 1.3, F, x + 1.3, F + 2.5, 16.1, .9, b); }
      const back = along([X - 8, wall], [X + 8, wall]); for (const s of [2, 8, 14]) { k.hole(back, s, 3.2, 2.9, 12.6); for (let z = 6; z < 15; z += 3.1) k.bar(back, s, z, 2.9, .35, .15, bz); k.bar(back, s, 3.2, .2, 12.6, .15, bz); } k.bar(back, 8, 1.7, 3.4, 6.2, .5, c); k.bar(back, 8, 1.7, 2, 4.9, .62, bz); k.bar(back, 8, 7.9, 4.1, .6, .9, c);
      B(-12, F - .2, 12, wall + 1, 17, 2.1, c); B(-12.5, F - .8, 12.5, wall + 1, 19.1, .8, b); B(-12.1, F - .3, 12.1, wall + 1, 19.9, .5, c);
      B(-10.9, F + 2.6, 10.9, Y - 23, 19.8, 6.2, a); B(-11.3, F + 2.2, 11.3, Y - 22.6, 25.3, .7, c); B(-8.4, F + 6, 8.4, Y - 24, 26, 1.5, b);
      /* 독수리 — 날개를 접어 세운 앞모습 */
      { const E = (pts, depth, y, col, flip) => { const sh = new T.Shape(pts.map(([x, z]) => new T.Vector2(flip ? -x : x, z))), e = new T.ExtrudeGeometry(sh, { depth, bevelEnabled: true, bevelSize: .07, bevelThickness: .1, bevelSegments: 1 }); e.rotateX(Math.PI / 2); e.scale(1.2, 1, 1.15); e.translate(X, F + y, 21); k.stone.push(tint(plain(e), col)); };
        for (const m of [0, 1]) { E([[.45, 1.1], [.95, .55], [1.35, .2], [1.5, 1], [1.95, 1.5], [2.05, 2.5], [1.95, 3.35], [1.6, 3.85], [1.2, 3.75], [.8, 3.2], [.5, 2.6]], .35, 2.2, "#f4f0e6", m); for (const [a, b] of [[1.32, .55], [1.58, 1.15], [1.8, 1.75]]) E([[a - .5, 2.9], [a - .36, 2.95], [a, b], [a - .1, b - .04]], .08, 2.33 - .6, "#b9b2a2", m); E([[.1, 0], [.5, 0], [.52, .8], [.16, .95]], .6, 1.75, "#ffffff", m); }
        E([[-.42, .8], [.42, .8], [.6, 1.7], [.55, 2.7], [.34, 3.15], [-.34, 3.15], [-.55, 2.7], [-.6, 1.7]], .8, 1.9, "#ffffff"); E([[-.3, 3], [.3, 3], [.34, 3.6], [.2, 3.95], [-.2, 3.95], [-.34, 3.6]], .7, 1.7, "#ffffff"); E([[-.1, 3.2], [.1, 3.2], [.12, 3.5], [-.12, 3.5]], .3, 1, "#d8cfb8"); B(-1.5, F + .4, 1.5, F + 2.7, 20.3, .7, c); }
      /* 계단과 양옆 낮은 단 */
      for (let i = 0; i < 6; i++) B(-10.5 - i * .25, F - 1.1 * (i + 1), 10.5 + i * .25, F + .4, 0, 1.9 - i * .31, i % 2 ? b : c); for (const x of [-12.4, 12.4]) B(x - 1.3, F - 7, x + 1.3, F + 2, 0, 2.3, c); for (const x of [-12.4, 12.4]) k.lamp(X + x, F - 6, 2.3, .5, 1.1); },
    1(k, r, h) {
      const u = [.485, .875], c0 = [-45, -8], Q = (x0, x1, y0, y1) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([x, y]) => [c0[0] + u[0] * x - u[1] * y, c0[1] + u[1] * x + u[0] * y]), A = "#dfe5ea", D = "#b9c2ca", top = h - 12, open = 22, low = r.poly(27, 28, 29, 30, 31, 32, 34, 35, 37, 39, 40, 41, 43);
      /* 두 기둥 — 지붕보다 12m 높다 */
      for (const m of [-1, 1]) { const q = Q(m * 29 - 5.8, m * 29 + 5.8, -15.5, 15.5); k.slab(q, 0, h, A, null, "metal"); k.slab(offset(q, -.9), h, .5, "#7d868e"); }
      /* 3층 깊이 트러스와 꼭대기 민벽 */
      const mid = Q(-23.4, 23.4, -12.6, 12.6), rim = Q(-23.4, 23.4, -14, 14); k.slab(rim, open + 2.6, 10.4, A, null, "metal"); k.slab(offset(rim, -2.2), open, 2.6, D, null, "metal"); k.slab(rim, top - 12, 12, A, null, "metal"); k.slab(offset(rim, -1.5), top, .4, "#7d868e"); k.slab(offset(mid, -1.4), top - 16, 4, "#1d242b");
      /* 차양 띠 27단 — 아래로 갈수록 내민 '눈썹' */
      k.pane(mid, open + 13, top - 16 - open - 13); const n = 27, z0 = open + 13, step = (top - 15.5 - z0) / n;
      for (const side of [[mid[0], mid[1]], [mid[2], mid[3]]]) { const w = along(...side); for (let i = 0; i < n; i++) { const z = z0 + i * step + step * .44; k.brow(w, z, step * .56, .25, 1.75, A); for (let j = 0; j < 15; j++) if ((i * 7 + j * 11 + (i * j) % 5) % 4 === 0) k.hole(w, 1.6 + j * 3.1, z - step * .42, 2.7, step * .4, .12); } }
      /* 뒤의 낮은 별관 — 가로띠와 물러난 옥상 */
      k.slab(low, 0, 3.4, D); k.pane(offset(low, -1.2), 3.4, 13.4); for (const z of [4.8, 9.4, 14]) k.slab(offset(low, .5), z, 2.7, A, null, "metal"); k.slab(offset(low, -5), 16.7, 4.6, D, null, "metal"); k.slab(offset(low, -6), 21.3, .4, "#8b949b"); },
    9(k, r, h) {
      const tan = "#dcc59c", lt = "#ecdcb9", wh = "#eef1f2", at = i => r.parts[i], T0 = r.to(44.984494, -93.266783), pt = (x, y) => [x + T0[0], y + T0[1]];
      /* 뒤의 돌벽 동 */
      const bar = [pt(-15, 5.4), pt(-4.4, 15.7), pt(44.8, 63.7), pt(48, 66.8), pt(37.6, 77.2), pt(-25.3, 15.9)]; k.slab(bar, 0, h, tan); k.slab(offset(bar, .3), h - 1, 1, lt); k.slab(offset(bar, -1), h, .3, "#8f8570");
      for (const [i, n] of [[5, 1], [3, 1]]) { const w = along(bar[i], bar[(i + 1) % 6]); for (let z = 7; z < h - 4; z += 4.6) k.hole(w, w.L / 2, z, w.L - 4, 2.3); } { const w = along(bar[4], bar[5]); for (let z = 3; z < h - 4; z += 4.6) for (let s = 4; s < w.L - 3; s += 5.2) k.hole(w, s, z, 3.4, 2.3); }
      /* 유리 곡면 — 시계탑에서 강 쪽으로 휘어 간다 */
      let arc = [[7.6, 3.4], [23, 18.3], [28.3, 24.4], [33, 31.6], [37, 38.6], [40.8, 46.5], [43.6, 54.8], [45.9, 62.3]].map(p => pt(...p)); for (let t = 0; t < 2; t++) arc = [arc[0], ...arc.slice(1).flatMap((p, i) => { const q = arc[i]; return [[q[0] * .75 + p[0] * .25, q[1] * .75 + p[1] * .25], [q[0] * .25 + p[0] * .75, q[1] * .25 + p[1] * .75]]; }), arc.at(-1)];
      const band = (o0, o1) => { const line = arc.map((p, i) => { const q = arc[Math.max(0, i - 1)], e = arc[Math.min(arc.length - 1, i + 1)], L = Math.hypot(e[0] - q[0], e[1] - q[1]); return [(e[1] - q[1]) / L, -(e[0] - q[0]) / L]; }); return [...arc.map((p, i) => [p[0] + line[i][0] * o1, p[1] + line[i][1] * o1]), ...arc.map((p, i) => [p[0] + line[i][0] * o0, p[1] + line[i][1] * o0]).reverse()]; };
      const body = [...arc, pt(44.4, 63.3), pt(-4, 15.6), pt(1.6, 8)], G0 = 8, G1 = h - 7; k.pane([...band(-3.4, -3).slice(0, arc.length), pt(44.4, 63.3), pt(-4, 15.6)], .4, G0, null); k.slab(band(-9, .5), G0 - .9, 1, wh); k.sheet(body, G0, G1 - G0); arc.forEach((p, i) => { const q = arc[i + 1]; if (!q || Math.hypot(q[0] - p[0], q[1] - p[1]) < 2) return; const w = along(p, q); for (let f = 0; f < 7; f++) if ((i * 5 + f * 3 + (i * f) % 7) % 6 === 0) k.hole(w, w.L / 2, G0 + 1.2 + f * 4.64, w.L * .9, 2, .14, .8); }); k.slab(band(-7, .5), G1, 1.1, wh); k.slab(offset(body, -1), G1, .5, "#aab3b7");
      for (let z = G0 + 1.9, i = 0; z < G1 - .8; z += 2.32, i++) k.slab(band(-.1, i % 2 ? .28 : .62), z, i % 2 ? .12 : .24, i % 2 ? "#7f9aa3" : wh); for (let i = 2; i < arc.length - 1; i += 3) { const p = band(-1.5, -1.2)[i]; k.drum(p[0], p[1], 0, .62, G0 - .8, wh, 12); }
      { const e = arc.at(-1); k.box(e[0] - .2, e[1] + .3, G0 - .9, 2.4, 2.4, G1 - G0 + 2, wh, .8); }
      /* 모서리 시계탑 — 돌 몸통 위의 유리 등불 */
      const C = pt(2.6, 2.2), half = 3.9, sq = d => [[-1, 0], [0, -1], [1, 0], [0, 1]].map(([x, y]) => [C[0] + x * (half + d) * 1.414, C[1] + y * (half + d) * 1.414]), body2 = sq(0), H = h - .5; k.slab(body2, 0, H, tan); k.slab(sq(.25), 0, 1.6, lt); k.slab(sq(.25), H - .7, .7, lt); for (const i of [0, 1, 2, 3]) { const w = along(body2[i], body2[(i + 1) % 4]); if (i < 3) for (let z = 8; z < H - 3; z += 4.6) k.hole(w, w.L / 2, z, 2.5, 1.9); }
      k.lantern(sq(-.75), H, 8.6); k.slab(sq(.1), H + 8.6, .55, wh); for (const q of sq(-.75)) k.box(q[0], q[1], H, .5, .5, 8.6, wh, Math.PI / 4); for (const z of [2.9, 5.8]) k.slab(sq(-.68), H + z, .16, wh); for (let i = 0; i < 4; i++) k.clock(along(sq(-.66)[i], sq(-.66)[(i + 1) % 4]), H + 4.3, 2.35);
      /* 1번가 쪽의 낮은 동(윤곽 1~5번). 뒤로 길게 이어지는 운영동은 뺐다 */
const L1 = [pt(-3, -3.1), pt(-4.6, 15), pt(-25.3, 15.9), pt(-25.4, 34.9), pt(-58.5, 1.8), pt(-28.3, -29.1)]; if (area(L1) < 0) L1.reverse(); k.slab(L1, 0, 14, tan); k.slab(offset(L1, .35), 13, 1, lt); k.slab(offset(L1, -1.2), 14, .25, "#8f8570"); L1.forEach((p, j) => { const w = along(p, L1[(j + 1) % L1.length]); if (w.L > 18) for (let s = 4; s < w.L - 3; s += 4.6) for (const z of [1.2, 5.4, 9.6]) k.hole(w, s, z, 2.9, 2.2); }); } });

  /* ── 나머지 열 곳. 뉴욕만 실제 윤곽을 쓰고, 나머지는 정면을 앞(-y)에 둔 단순한 몸체다 ── */
  const wallOf = (q, i) => along(q[i], q[(i + 1) % q.length]), box4 = (x0, y0, x1, y1) => rect(x0, y0, x1, y1);
  /* 벽 w의 from~to에 n칸, 높이 목록 zs마다 창 */
  const bays = (k, w, n, zs, wide, high, o = {}) => { const a = o.from ?? 1.5, b = o.to ?? w.L - a, st = (b - a) / n; for (const z of zs) for (let j = 0; j < n; j++) { const s = a + st * (j + .5); if (o.skip && o.skip(j, z)) continue; if (o.pair) { k.hole(w, s - wide * .62, z, wide, high, o.out); k.hole(w, s + wide * .62, z, wide, high, o.out); } else k.hole(w, s, z, wide, high, o.out, o.on); } };
  const steps = (z0, n, st) => Array.from({ length: n }, (_, i) => z0 + i * st);
  const arch = (k, w, s, z, wide, high, rim, col, out = 0) => { k.archAt(w, s, z, wide + rim * 2, high + rim, out + .1, col); k.archAt(w, s, z, wide, high, out + .22); };
  Object.assign(LOOK, {
    2(k, r, h) {      /* 뉴욕 — 거친 돌 밑단의 아치, 짝창, 50m의 작은 아치 처마, 4m 물러난 위층의 큰 아치, 모서리의 둥근 탑(높이는 라이다) */
      const a = "#c6bda8", b = "#aaa08a", c = "#d8cfba", tl = "#7d5b47", q = r.poly(0, 1, 2, 3, 5, 7, 8), u = offset(q, -4), E = (P, f) => P.forEach((p, i) => { const w = wallOf(P, i); if (w.L > 12) f(w); });
      k.slab(offset(q, .7), 0, 12.6, b); for (let z = .6; z < 12.2; z += 1.5) k.slab(offset(q, 1), z, 1.12, a); k.slab(offset(q, 1.5), 12.6, .9, c); k.slab(q, 13.5, 33.5, a); k.slab(offset(q, .5), 46, .5, c); k.slab(offset(q, 1), 46.9, 2.6, a); k.slab(offset(q, 1.5), 49.5, 1.2, c);
      k.slab(u, 50.7, 18, a); k.slab(offset(u, .35), 55, .45, c); k.slab(offset(u, .8), 68.3, .9, c); k.slab(offset(u, .2), 69.2, .6, tl); k.slab(offset(u, -3), 69.2, h - 69.7, b); k.slab(offset(u, -2.6), h - .6, .6, tl);
      E(q, w => { const n = Math.floor((w.L - 3) / 6.6), st = (w.L - 3) / n; for (let j = 0; j < n; j++) { const s = 1.5 + st * (j + .5); arch(k, w, s, 1.6, 3.3, 7, .45, c, 1); k.hole(w, s, 9.9, 1.4, 1.6, 1.15); }
        const m = Math.floor((w.L - 3) / 5); bays(k, w, m, steps(18.6, 8, 3.45), 1.25, 2.05, { pair: 1 }); for (let j = 0; j < m; j++) for (const d of [-.8, .8]) k.archAt(w, 1.5 + (w.L - 3) / m * (j + .5) + d, 14.5, 1.25, 2.6, .12); const t = Math.floor(w.L / 1.9); for (let j = 0; j < t; j++) k.archAt(w, 1.5 + (w.L - 3) / t * (j + .5), 47, 1.05, 2.1, 1.14); });
      E(u, w => { const n = Math.floor((w.L - 4) / 6.4); bays(k, w, n * 2, [52], 1.5, 1.8, { from: 2 }); for (let j = 0; j < n; j++) { const s = 2 + (w.L - 4) / n * (j + .5); k.archAt(w, s, 56.6, 4.7, 8.4, .1, c); k.archAt(w, s, 56.9, 3.9, 7.7, .2); k.bar(w, s, 59.6, 3.9, .35, .3, c); } });
      const t = [36.4, -52], R = 4.8; k.drum(t[0], t[1], 50.7, R, 22.5, a, 28); k.drum(t[0], t[1], 55, R + .35, .45, c, 28); k.drum(t[0], t[1], 72.4, R + .7, 1, c, 28); k.drum(t[0], t[1], 73.4, R, .7, tl, 28); for (const g of [-130, -95, -60, -25]) { const v = [Math.cos(g * RAD), Math.sin(g * RAD)], w = { u: [-v[1], v[0]], n: v, rot: g * RAD + Math.PI / 2, L: 2, at: (s, o = 0) => [t[0] + v[0] * (R + o), t[1] + v[1] * (R + o)] }; for (const z of [52.4, 58, 63, 68]) k.hole(w, 1, z, .8, 1.7, .1); } },
    3(k, r, h) {      /* 필라델피아 — 앞으로 나온 낮은 단, 띠창, 꼭대기의 깊은 테라스, 가운데 푸른 유리 틈 */
      const a = "#a48f86", b = "#8b766d", dk = "#2c2624", T = 41, q = box4(-46, -38, 46, 46), p = box4(-46, -50, 46, -37), W = wallOf(q, 0), L = wallOf(q, 3), R = wallOf(q, 1);
      k.slab(q, 0, T - 5.4, a); k.slab(box4(-46, -31, 46, 46), T - 5.4, 5.4, a); for (const [x0, x1] of [[-46, -42.5], [-25, -23], [-7, 7], [23, 25], [42.5, 46]]) k.slab(box4(x0, -38, x1, -30.9), T - 5.4, 4, a); k.slab(box4(-46, -38, 46, -30.9), T - 1.5, 1.5, a); k.pane(box4(-45, -31.6, 45, -30.8), T - 5.3, 3.8);
      k.slab(p, 7.6, 6.2, b); k.slab(offset(p, .2), 13.2, .6, a); k.pane(box4(-44, -43, 44, -37), 0, 7.6); for (let x = -45; x <= 45; x += 9) k.box(x, -48.9, 0, 1.9, 1.9, 7.6, b); k.slab(box4(-46, -38, 46, 46), T, .5, b); k.slab(offset(q, -2), T + .5, .2, "#5b4d47");
      for (const z of steps(15.4, 4, 5)) for (const [f, t] of [[4, 20], [22, 38], [54, 70], [72, 88]]) { k.hole(W, (f + t) / 2, z, t - f, 2, .08, 0); bays(k, W, 5, [z + .15], 2.6, 1.7, { from: f, to: t, out: .12 }); } for (const w of [L, R]) for (const z of steps(10.4, 6, 5)) for (let s = 6; s < w.L - 12; s += 16) { k.hole(w, s + 7, z, 14, 2.1, .08, 0); bays(k, w, 4, [z + .15], 3, 1.8, { from: s, to: s + 14, out: .12 }); }
      k.sheet(box4(-5, -38.6, 5, -36), 13.8, T - 13.3); for (let z = 15; z < T; z += 2.5) k.box(0, -38.7, z, 10, .25, .16, "#8fb3bd"); for (const x of [-5, -1.7, 1.7, 5]) k.box(x, -38.7, 13.8, .2, .25, T - 13.3, "#8fb3bd"); k.slab(box4(-17, 2, 17, 32), T + .5, h - T - .5, b); k.slab(box4(-16, 3, 16, 31), h, .3, dk); },
    4(k, r, h) {      /* 클리블랜드 — 분홍빛 돌, 밑단의 큰 아치와 문 양옆의 석상, 52m의 넓은 처마, 그 위로 물러난 아치 회랑(높이는 라이다) */
      const a = "#dcc0ab", b = "#c7a791", c = "#ecd6c4", gr = "#6f9182", q = box4(-24, -31, 24, 31), X = f => [0, 1, 2, 3].forEach(i => f(wallOf(q, i), i));
      k.slab(offset(q, 1.3), 0, 2.2, b); k.slab(offset(q, .6), 2.2, 10.6, b); for (let z = 2.4; z < 12.4; z += 1.45) k.slab(offset(q, .9), z, 1.1, a); k.slab(offset(q, .9), 12.8, 2.1, c); k.slab(offset(q, 1.7), 14.9, 1, c); k.slab(q, 15.9, 34, a); k.slab(offset(q, .45), 45.2, .5, c); k.slab(offset(q, 1), 49.4, 1, c); k.slab(offset(q, 2.6), 50.4, 1.2, c); k.slab(offset(q, 2), 51.6, .4, gr); k.slab(offset(q, -1.8), 52, 6.2, a); k.slab(offset(q, -1.1), 57.9, .7, c); for (let i = 0; i < 6; i++) k.slab(offset(q, -1.7 - i * 1.1), 58.6 + i * .6, .6, gr); k.slab(box4(-13, -19, 13, 17), 62, 2.2, b); k.slab(box4(-9, -14, 9, 12), 64.2, 3.6, b); k.slab(box4(-9.4, -14.4, 9.4, 12.4), 67.8, .4, gr);
      X((w, i) => { const n = i % 2 ? 9 : 7, st = (w.L - 3) / n; for (let j = 0; j < n; j++) { const s = 1.5 + st * (j + .5), door = i === 0 && j === 3; arch(k, w, s, door ? 2.2 : 3.4, door ? 4.2 : 3.5, door ? 9 : 7.4, .6, c, .9); } bays(k, w, n * 2 - 2, steps(17.6, 7, 3.95), 1.45, 2.35); bays(k, w, n * 2 - 2, [46.4], 1.45, 2); { const u = wallOf(offset(q, -1.8), i), m = n + 4; for (let j = 0; j < m; j++) { const s = 1.5 + (u.L - 3) / m * (j + .5); k.archAt(u, s, 52.9, 2.7, 4.6, .08, c); k.archAt(u, s, 53.1, 2, 4, .16); } } for (let s = .5; s < w.L; s += 1.5) k.bar(w, s, 49.5, .7, .9, 2.1, c); });
      const f = wallOf(q, 0); k.bar(f, 24, 2.2, 3.4, 5.6, 1.3, c); k.bar(f, 24, 2.2, 2, 4.4, 1.42, "#1d1a18"); for (const x of [-4.6, 4.6]) { k.box(x, -33.4, 0, 2.6, 2.6, 2.6, b); k.drum(x, -33.4, 2.6, .78, 3.1, "#f6eee2", 12); k.drum(x, -33.4, 5.7, .36, .8, "#f6eee2", 10); k.box(x * .84, -33.5, 5.1, .28, .28, 2.2, "#f6eee2"); } k.box(0, 0, 68, .35, .35, 12, "#cfcfcf"); k.box(2.6, 0, 76.8, 5, .12, 2.8, "#b8414a"); k.box(1.2, -.02, 78.2, 2.2, .2, 1.4, "#2f4270"); },
    5(k, r, h) {      /* 리치먼드 — 은빛 세로 살과 검은 모서리 홈, 통짜 꼭대기 띠, 기둥 위에 뜬 탑 */
      const a = "#e7ebee", b = "#c5ccd2", H = 21, q = box4(-H, -H, H, H); k.pane(box4(-H - 2.4, -H - 2.4, H + 2.4, H + 2.4), 11, h - 13); k.pane(box4(-H + 5, -H + 5, H - 5, H - 5), 0, 11); k.slab(offset(q, -1), 9.6, 1.6, b);
      for (let i = 0; i < 4; i++) { const o = offset(q, 3.2), w = wallOf(o, i), e = 4.6, n = 22; const P = (s0, s1, d0, d1) => [w.at(s0, d1), w.at(s1, d1), w.at(s1, d0), w.at(s0, d0)]; k.slab(P(e, w.L - e, -1.6, .5), h - 8.5, 8.5, a, null, "metal"); k.slab(P(e, w.L - e, -1.6, .5), 10.6, 3.6, a, null, "metal"); for (let j = 0; j <= n; j++) { const s = e + .6 + (w.L - 2 * e - 1.2) * j / n, p = w.at(s, -.3); k.box(p[0], p[1], 12, .92, 1.7, h - 18, a, w.rot, "metal"); if (j % 4 === 0 || j === n) { const g = w.at(Math.min(w.L - e - 1.1, Math.max(e + 1.1, s)), -.6); k.box(g[0], g[1], 0, 2.1, 2.2, 11, b, w.rot, "metal"); } }
        for (const s of [e + .5, w.L - e - .5]) { const p = w.at(s, -.3); k.box(p[0], p[1], 10.6, 1.4, 2, h - 10.6, a, w.rot, "metal"); } } k.slab(offset(q, 1.2), h - 1, .6, "#6f767c"); k.slab(offset(q, 9), 0, .6, "#9b978e"); k.slab(offset(q, 7.5), .6, .6, "#b2aea4"); },
    6(k, r, h) {      /* 애틀랜타 — 흰 대리석 탑, 남쪽 끝 모서리의 왕관 탑, 낮은 별관, 광장의 옛 기둥 */
      const a = "#f0eee8", b = "#d8d5cc", c = "#faf8f3", T = 47, t = box4(-19, -48, 19, 46), L = box4(-52, -34, -18, 34); k.slab(offset(t, .6), 0, 6.4, b); k.slab(t, 6.4, T - 6.4, a); k.slab(offset(t, .5), 6, .8, c); k.slab(offset(t, .45), T - 5.6, .6, c); k.slab(offset(t, .6), T - 1, 1, c); k.slab(offset(t, -1.5), T, .3, "#bdb9af");
      k.slab(L, 0, 15, a); k.slab(offset(L, .4), 14, 1, c); k.slab(offset(L, -1.5), 15, .3, "#bdb9af"); for (const i of [0, 2, 3]) bays(k, wallOf(L, i), 7, [2, 6.4, 10.4], 2.3, 2.5); for (const i of [0, 1, 2, 3]) { const w = wallOf(t, i), n = i % 2 ? 15 : 6; bays(k, w, n, [1.2], 2.9, 4, { out: .75 }); bays(k, w, n, steps(8, 8, 4.15), 1.25, 2.5, { pair: 1, skip: (j, z) => i === 3 && z < 15 && j > 1 && j < 13 }); bays(k, w, n, [T - 4.4], 1.2, 2.2, { pair: 1 }); for (let j = 0; j <= n; j++) k.bar(w, Math.min(w.L - .7, Math.max(.7, 1.5 + (w.L - 3) * j / n)), 7, 1.1, T - 13, .35, c); }
      const s1 = box4(-7, -48, 19.2, -18), s2 = box4(-4, -47.5, 19.2, -21); k.slab(s1, T, 3.4, a); k.slab(offset(s1, .3), T + 2.8, .6, c); k.slab(s2, T + 3.4, h - T - 5.6, a); k.slab(offset(s2, .5), h - 2.6, .9, c); k.slab(offset(s2, -1), h - 1.7, .9, a); k.slab(offset(s2, -2.4), h - .8, .8, c); for (let i = 0; i < 4; i++) { const w = wallOf(s2, i); bays(k, w, 3, [T + 4.4], 2.5, 5.6, { from: 4, to: w.L - 4 }); }
      for (let i = 0; i < 5; i++) { const x = -44 + i * 5; k.drum(x, -44, 1, .9, 9, c, 14); k.box(x, -44, 10, 2.5, 2.5, .9, c); k.box(x, -44, .5, 2.4, 2.4, .8, b); } k.box(-34, -44, 0, 25, 4.4, .6, b); },
    7(k, r, h) {      /* 시카고 — 여섯 기둥과 삼각 박공의 현관, 세 층 밑단, 물러나지 않고 곧게 오르는 몸체, 옥상의 큰 덩어리(높이는 라이다) */
      const a = "#cfc8b8", b = "#b2ab9c", c = "#e2dccd", dk = "#37332e", B = 19, D = 38, p = box4(-25.5, -D, 25.5, D), t = box4(-25, -D + .5, 25, D - .5), F = wallOf(p, 0), y = -D; k.slab(offset(p, 1), 0, 1.3, b); k.slab(p, 1.3, B - 1.3, a); k.slab(offset(p, .4), 5.4, .6, c); k.slab(offset(p, .5), B - 3, .6, c); k.slab(offset(p, 1.5), B - .6, 1.1, c);
      k.slab(t, B, h - B - 1.5, a); k.slab(offset(t, .45), B + 4.6, .5, c); k.slab(offset(t, .9), h - 9.6, .9, c); k.slab(offset(t, .9), h - 1.5, 1.5, c); k.slab(offset(t, -1.5), h, .3, "#77716a"); k.slab(box4(-17, -22, 8, D - 5), h, 14, b); k.slab(box4(-17.4, -22.4, 8.4, D - 4.6), h + 13.3, .9, c); k.slab(box4(7, -6, 18, 8), h, 16, b); for (const i of [0, 3]) bays(k, wallOf(box4(-17, -22, 8, D - 5), i), i ? 8 : 4, [h + 3, h + 7.6], 1.5, 2);
      for (let i = 0; i < 4; i++) { const w = wallOf(t, i), n = i % 2 ? 17 : 11, st = (w.L - 2.4) / n; bays(k, w, n, [B + 1.3, ...steps(B + 6, Math.floor((h - B - 16) / 3.72) + 1, 3.72), h - 8, h - 4.6], 1.3, 2.25, { pair: 1, from: 1.2 }); for (let j = 0; j <= n; j++) k.bar(w, Math.min(w.L - .7, Math.max(.7, 1.2 + st * j)), h - 8.6, 1, 7, .4, c); }
      for (const i of [1, 2, 3]) { const w = wallOf(p, i), n = i === 2 ? 9 : 14; bays(k, w, n, [2], 2.5, 2.6); bays(k, w, n, [6.8], 3, 8.6); for (let j = 0; j < n; j++) k.bar(w, 1.5 + (w.L - 3) / n * (j + .5), 10.8, 3, .9, .3, dk); }
      for (const s of [3.1, 7.3, 11.3]) for (const m of [s, 51 - s]) { k.hole(F, m, 2, 2.3, 2.6); k.hole(F, m, 6.8, 2.7, 8.6); k.bar(F, m, 10.8, 2.7, .9, .3, dk); k.bar(F, m, 6.8, .16, 8.6, .3, dk); }
      const X0 = -11.5, g = 4.6; for (let j = 0; j < 5; j++) { const s = 25.5 + X0 + g / 2 + j * g; k.hole(F, s, 1.4, 2.8, 3.7, .1, j === 2 ? .9 : .6); k.hole(F, s, 6.4, 2.9, 7.6); k.bar(F, s, 10, 2.9, .8, .14, dk); k.bar(F, s, 6.4, .16, 7.6, .14, dk); }
      for (let j = 0; j < 6; j++) { const x = X0 + j * g; k.box(x, y - 3.3, .4, 2.5, 2.5, 1, b); k.drum(x, y - 3.3, 1.4, .98, 11.6, c, 18); k.drum(x, y - 3.3, 13, 1.2, 1, c, 18); k.box(x, y - 3.3, 13.9, 2.6, 2.6, .6, c); } k.slab(box4(-13.3, y - 4.7, 13.3, y), 14.5, 1.9, a); k.slab(box4(-13.9, y - 5.3, 13.9, y), 16.4, .6, c);
      k.cut([[-13, 17], [13, 17], [0, 20.8]], y - 4.1, y, a); k.cut([[-14.2, 17], [-12.9, 17], [0, 20.9], [12.9, 17], [14.2, 17], [0, 21.7]], y - 5.2, y, c); k.seal(along([-5, y - 4.1], [5, y - 4.1]), 5, 18.5, .95, c, b); for (let i = 0; i < 3; i++) k.slab(box4(-14 - i * .5, y - 5.4 - i, 14 + i * .5, y), 0, 1.4 - i * .45, i % 2 ? b : c); for (const x of [-20, 20]) k.box(x, y - 2.8, 0, 8, 1.7, 1.4, b); },
    8(k, r, h) {      /* 세인트루이스 — 물러나지 않는 30m 석회암 몸체, 세로로 긴 격자창, 모서리의 날개 조각과 둥근 문장, 앞에 붙은 13m 현관동(높이는 라이다) */
      const a = "#d3c9b4", b = "#b6ab95", c = "#e4dbc8", dk = "#2f2b26", p = box4(-41, -33, 41, 34), V = box4(-10, -41, 10, -32), F = wallOf(V, 0);
      k.slab(offset(p, .6), 0, 1.6, b); k.slab(p, 1.6, h - 1.6, a); k.slab(offset(p, .3), 21, .7, c); k.slab(offset(p, .8), 27.7, .5, c); k.slab(offset(p, 1.1), 28.2, .5, c); k.slab(offset(p, .3), 28.7, h - 28.2, a); k.slab(offset(p, .5), h + .3, .35, c); k.slab(offset(p, -1.2), h + .3, .25, "#8e8674");
      k.slab(box4(-10, -19, 11, 2), h, 18, b); k.slab(box4(-10.4, -19.4, 11.4, 2.4), h + 17.4, .8, c); bays(k, along([-10, -19], [11, -19]), 5, [h + 4, h + 8.4, h + 12.8], 1.3, 2); k.slab(box4(12, 13, 31, 33), h, 7, b); k.slab(box4(11.7, 12.7, 31.3, 33.3), h + 6.6, .6, c);
      for (let i = 0; i < 4; i++) { const w = wallOf(p, i), n = i % 2 ? 9 : 12, st = (w.L - 5) / n; for (let j = 0; j < n; j++) { const s = 2.5 + st * (j + .5), end = !j || j === n - 1; if (i === 0 && Math.abs(s - w.L / 2) < 10) { for (const [z, t] of [[16.6, 2.7], [22.2, 2.2], [25, 2.2]]) for (const d of [-1, 1]) k.hole(w, s + d, z, 1.35, t); continue; }
          for (const [z, t] of [[16.6, 2.7], [22.2, 2.2], [25, 2.2]]) for (const d of [-1, 1]) k.hole(w, s + d, z, 1.35, t); k.bar(w, s, 24.45, 3.2, .4, .16, c);
          if (end) { k.hole(w, s, 2.8, 2.7, 3, .1); k.hole(w, s, 7.6, 2.7, 3.2, .1); k.seal(w, s, 13.8, 1.45, c, b); } else { k.hole(w, s, 2.3, 3.1, 9, .14, (j * 5 + i) % 4 ? 0 : .6); for (const d of [-.8, 0, .8]) k.bar(w, s + d, 2.3, .11, 9, .2, dk); for (let z = 3.6; z < 11; z += 1.3) k.bar(w, s, z, 3.1, .1, .2, dk); k.hole(w, s, 12.9, 1, 1.1, .1, 0); } for (const d of [-.9, -.3, .3, .9]) k.bar(w, s + d, 29, .36, .55, .42, b); }
        for (const [s, d] of [[0, 1], [w.L, -1]]) for (let e = 0; e < 6; e++) { const L = 3.6 - e * .5; k.bar(w, s + d * L / 2, 27.1 - e * .42, L, .28, .2 + .05 * (e % 2), c); } }
      /* 현관동 — 겹겹이 들어간 틀, 양옆 문장 */
      k.slab(offset(V, .5), 0, 1.4, b); k.slab(V, 1.4, 11.9, a); k.slab(offset(V, .35), 12.6, .7, c); k.slab(offset(V, -.8), 13.3, .2, "#8e8674"); for (const [x, d, z] of [[4.7, 1.5, 10.8], [3.9, 1.1, 10.1], [3.2, .75, 9.4]]) { const col = x > 4 ? c : a; for (const m of [-1, 1]) k.box(m * (x - .4), -41 - d / 2, 0, .8, d, z, col); k.box(0, -41 - d / 2, z - .8, x * 2, d, .8, col); }
      const G = along([-3, -41], [3, -41]); k.hole(G, 3, .5, 2.2, 2.6, .2, 1); k.hole(G, 3, 3.9, 3.4, 2, .2, .9); k.hole(G, 3, 6.5, 3.4, 2, .2, .8); k.bar(G, 3, 5.9, 3.8, .6, .4, c); k.bar(G, 3, 3.1, 3.8, .7, .4, c); for (const d of [-.8, 0, .8]) for (const z of [3.9, 6.5]) k.bar(G, 3 + d, z, .1, 2, .3, dk);
      for (const s of [2.5, 17.5]) { for (const z of [2.2, 6.4]) { k.hole(F, s, z, 1.9, 2.9, .1, .8); for (const d of [-.45, .45]) k.bar(F, s + d, z, .09, 2.9, .2, dk); k.bar(F, s, z + 1.4, 1.9, .09, .2, dk); } k.seal(F, s, 11, 1.1, c, b); } for (const w of [wallOf(V, 1), wallOf(V, 3)]) for (const z of [2.2, 6.4]) k.hole(w, w.L / 2, z, 2, 2.9);
      for (const x of [-12.5, 12.5]) { k.lamp(x, -42, 2, .4, 1); k.box(x, -42, 0, 1, 1, 2, b); } },
    10(k, r, h) {      /* 캔자스시티 — 한쪽을 비운 석회암 벽에 창 격자, 꺾인 지붕선, 아래 다섯 칸, 옆으로 긴 유리 별관 */
      const a = "#d6ccb8", b = "#b9ae99", c = "#e6ddca", bl = "#3b5a6a", W = 25, D = 23, T = h - 9, t = box4(-W, -D, W, D), F = wallOf(t, 0), R = wallOf(t, 1); k.slab(box4(-W, -D + 3, W, D), 0, 13.5, a); k.slab(t, 13.5, T - 13.5, a); k.cut([[-W, T], [W, T], [W, h - .6], [W * .55, h - 2.8], [-W, h]], -D, -D + 1.3, a); { const q = [[-D, T], [D, T], [D, h + 1.5], [-D * .2, h - 2.6], [-D, h - .6]]; k.cutX(q, W - 1.3, W, a); k.cutX([[-D, T], [D, T], [D, h], [-D, h]], -W, -W + 1.3, a); } k.slab(box4(-W, D - 1.3, W, D), T, 8.6, a); k.slab(offset(t, -1.3), T, .4, ROOF); k.slab(box4(-9, -4, 12, 14), T, 9.5, b);
      const from = 8.5; for (const z of steps(17.6, 11, 4.05)) for (let j = 0; j < 5; j++) { const s = from + (F.L - from - 1.6) / 5 * (j + .5); k.bar(F, s, z - .35, 6.9, .35, .55, c); k.hole(F, s, z, 6.4, 2.5, .1); k.bar(F, s, z, .14, 2.5, .2, bl); k.bar(F, s + 2, z, .1, 2.5, .2, bl); } bays(k, F, 11, [T - 4.6], 2.4, 3.9, { from, to: F.L - 1.6 });
      for (const z of steps(17.6, 11, 4.05)) bays(k, R, 6, [z], 2, 2.5, { pair: 1, from: 2, to: 44 }); bays(k, R, 12, [T - 4.6], 2.2, 3.9, { from: 2, to: 44 }); for (const i of [2, 3]) for (const z of steps(17.6, 12, 4.05)) bays(k, wallOf(t, i), 6, [z], 2, 2.5, { pair: 1, from: 6 });
      for (let j = 0; j <= 5; j++) k.box(-W + from - .6 + (50 - from - .5) / 5 * j, -D + 1.1, 0, 1.9, 2.2, 13.5, a); k.slab(box4(-W, -D, -W + from - 1, -D + 3), 0, 13.5, a); k.sheet(box4(-W + from - 1, -D + 2.6, W - 1, -D + 3.2), .3, 12); k.slab(box4(-W, -D - .25, W, -D + 2), 12.6, 1.4, c);
      const g = box4(W, -D + 7, W + 52, D - 2), G = wallOf(g, 0); k.slab(g, 0, 14.6, a); k.slab(offset(g, .3), 13.8, .8, c); k.slab(offset(g, -1.5), 14.6, .3, ROOF); k.sheet(box4(W + 1, -D + 6.5, W + 40, -D + 7.2), .5, 8.6); for (let x = W + 1; x <= W + 40.2; x += 2.6) k.box(x, -D + 6.45, .5, .2, .3, 8.6, bl); for (const z of [3.2, 6, 9.1]) k.box(W + 20.5, -D + 6.45, z, 39, .3, .18, bl); k.seal(G, 47, 8, 1.9, c, "#4a463c"); k.box(W + 30, -D + 4.5, 0, 16, 4, 3.6, c); k.hole(along([W + 23, -D + 2.5], [W + 37, -D + 2.5]), 7, .4, 9, 2.7, .1, 1);
      for (let i = 0; i < 4; i++) k.box(W + 8 + i * 12, -D - 3, 0, .35, .35, 15, "#d8d8d8"); },
    11(k, r, h) {      /* 댈러스 — 기둥 위의 유리 탑, 오른쪽 모서리로 치솟는 돌벽, 뒤로 꺾이며 이어지는 낮은 동과 안뜰(배치와 높이는 라이다) */
      const a = "#e4dccb", b = "#cfc6b3", ln = "#9fb6c2", wh = "#dfe3e4", gt = h * .76, base = h * .135, x0 = -22, x1 = 28, g = box4(x0, 0, x1, 22);
      k.sheet(g, base, gt - base - 1.2); for (const i of [0]) { const w = wallOf(g, i), n = Math.round(w.L / 1.5); for (let j = 0; j <= n; j++) k.bar(w, w.L * j / n, base, .14, gt - base - 1.2, .3, wh); for (let z = base + 3.85, f = 0; z < gt - 2; z += 3.85, f++) { k.bar(w, w.L / 2, z, w.L, .16, .16, ln); for (let j = 0; j < 14; j++) if ((f * 5 + j * 7) % 11 < 2) k.hole(w, w.L / 14 * (j + .5), z + .5, w.L / 15, 2.4, .1, .75); } }
      k.slab(offset(g, .4), base - .9, 1, b); k.slab(box4(x0 - 9, 2.5, x0, 22), 0, gt - .5, a); for (const w of [along([x0 - 9, 2.5], [x0, 2.5]), along([x0 - 9, 22], [x0 - 9, 2.5])]) bays(k, w, w.L > 12 ? 7 : 4, steps(8, Math.floor((gt - 12) / 3.85), 3.85), 1.2, 2.6, { from: .8 });
      for (const z of [gt, gt + .8]) k.slab(box4(x0 - 1, -3, x1, 0), z, .2, wh); for (let j = 0; j < 26; j++) k.box(x0 + (x1 - x0) * j / 25, -1.5, gt + .2, .18, 3, .6, wh); k.slab(box4(x0 - 6, 1, x1, 21), gt - .6, .6, b); k.slab(box4(-16, 5, 20, 20), gt, 9, a);
      /* 돌벽 — 앞에서 보면 오목하게 올라가고, 옆에서 보면 뒤로 비스듬히 내려간다 */
      k.cut([[x1, 0], [36, 0], [36, h], [34, h * .955], [31.5, h * .917], [28, h * .884]], -.6, .9, a); k.cut([[10, gt], [x1 + .1, gt], [x1 + .1, h * .884], [22, h * .855], [16, h * .838], [10, h * .83]], 1, 3, a); k.cutX([[-.6, 0], [24, 0], [24, gt], [12, h * .893], [4, h * .953], [-.6, h]], 32, 36, a); k.slab(box4(x1, 2, 33, 22), 0, gt, a); { const w = along([36, -.6], [36, 24]); for (let z = 7; z < gt - 2; z += 3.85) k.hole(w, 4, z, .7, 1.5, .1, 0); k.bar(w, 17, gt * .93, 13, .35, 1.2, wh); }
      k.pane(box4(x0 + 2, 4, x1, 21), 0, base - .9); for (let z = 1.2; z < base - 1.2; z += .95) k.box(3, 3.9, z, 46, .22, .18, "#c9d3d4"); for (const x of [-10, 2, 14, 25]) k.drum(x, 1.6, 0, 1.05, base - .8, b, 18); k.slab(box4(-31, -5, -13, 3), 4.4, .4, wh); k.sheet(box4(-29, -2, -15, 3), 0, 4.4);
      /* 낮은 동 */
      const low = (q, t, n, zs, wd, hi, sides = [0, 1, 3]) => { k.slab(q, 0, t, a); k.slab(offset(q, .25), t - .7, .7, b); for (const i of sides) { const w = wallOf(q, i); bays(k, w, Math.max(2, Math.round(w.L / n)), zs, wd, hi); } };
      low(box4(-30, 22, -4, 48), 33, 3.1, steps(9, 6, 3.8), 1.2, 2.5, [1, 3]); low(box4(-30, 48, -6, 63), 50, 9, [], 1, 1, []); low(box4(-6, 49, 46, 63), 24, 2.6, [16.5, 20], 1.1, 2.3); low(box4(-34, 62, 56, 76), 14, 6, [3], 1.4, 1.5); low(box4(44, 30, 56, 63), 14, 6, [3], 1.4, 1.5, [0, 1]); low(box4(36, 26, 50, 40), 21, 7, [], 1, 1, []);
      { const w = along([56, 31], [56, 75]); k.hole(w, w.L / 2, 8.6, w.L - 8, 2.6, .12, 0); k.bar(w, w.L / 2, 11.5, w.L - 5, .3, 2.6, wh); } { const q = box4(41, 23.5, 49, 27); k.sheet(q, 7, 9); for (let i = 0; i < 2; i++) { const w = wallOf(q, i); for (let s = 0; s <= w.L; s += 1.3) k.bar(w, s, 7, .14, 9, .2, wh); } } k.slab(box4(-4, 23, 44, 49), 0, 6.5, b); k.slab(box4(-2, 25, 36, 48), 6.5, .5, "#6f8f5c"); k.slab(box4(8, 32, 26, 41), 7, .3, "#a59e90"); },
    12(k, r, h) {      /* 샌프란시스코 — 분홍 화강암과 띠창, 앞면이 층마다 조금씩 물러나 기운 듯한 몸체, 앞의 긴 회랑과 양 끝의 둥근 문장, 뒤의 낮은 동(라이다) */
      const a = "#c9a698", b = "#a9887b", gy = "#c3bbae", gl = "#9a9388", tl = "#3f8d94", P = 12.4, Y = -24, n = 11, T = h - 3, st = (T - P - 4.4) / n, Z = Y + 40, ya = i => Y + i * .86;
      for (let i = 0; i < n; i++) { const q = box4(-41, ya(i), 41, Z), z = P + i * st; k.pane(offset(q, -.45), z, st * .52); k.slab(q, z + st * .5, st * .5, a); k.slab(offset(q, .22), z + st * .46, .22, tl); for (const e of [0, 1, 2, 3]) { const w = wallOf(q, e), m = Math.floor(w.L / 5); bays(k, w, m, [z + .1], 4, st * .36, { out: -.35, skip: j => (j * 7 + i * 5 + e) % 8 > 1 }); for (let j = 1; j < m; j++) k.bar(w, w.L * j / m, z, .14, st * .5, .06, b); } }
      { const q = box4(-41, ya(n) - .3, 41, Z); k.slab(q, T - 4.4, 4.4, a); for (const e of [0, 1, 3]) { const w = wallOf(q, e); for (let s = 5; s < w.L; s += 5) k.bar(w, s, T - 4.4, .12, 4.4, .05, b); } k.slab(offset(q, -1.2), T, .3, "#7d6f68"); k.slab(box4(-38, Z - 17, 38, Z - 1), T, 3, b); } k.pane(box4(-40, Y + .5, 40, Z), 0, P - .6); k.slab(box4(-41, Y, 41, Z), P - 1.4, 1.4, a); for (const x of [-41, 41]) for (let y = Y + 1; y <= Z; y += 7.6) k.box(x * .985, y, 0, 1.4, 1.6, P - 1, b);
      /* 뒤의 낮은 동과 옥상 정원 */
      { const q = box4(-41, Z, 41, Z + 24); k.slab(q, 0, 17, a); k.slab(box4(-41, Z + 15, 41, Z + 24), 17, 5, a); for (const e of [1, 2, 3]) bays(k, wallOf(q, e), e === 2 ? 13 : 4, [3, 8, 12.6], 4, 2.2); for (const x of [-32, -16, 4, 24]) k.slab(box4(x - 5, Z + 2, x + 5, Z + 13), 17, 1.6, "#6f8f5c"); }
      /* 회랑 */
      const f = Y - 11, s = box4(-42, f, 42, Y - 1); k.slab(s, P - 3, 2.4, gy); k.slab(offset(s, .4), P - .9, .9, gl); for (let j = 0; j <= 13; j++) { const x = -41 + 82 * j / 13; k.box(x, f + .9, 0, 1.5, 1.6, P - 3, gy); k.box(x, f + .9, P - 4.3, 2.7, 1.8, 1.3, gy); if (j) { k.box(x - 3.15, f + 5, P, 4.7, 7.6, .5, gl); k.box(x - 3.15, f + 5, P + .4, 3.9, 6.6, .9, "#6f8f5c"); } }
      /* 양 끝의 문 — 둥근 문장 */
      for (const m of [-1, 1]) { const X = (u, v) => m < 0 ? [u, v] : [-v, -u], [l, e] = X(-43.6, -38), w = m < 0 ? along([l, Y - .4], [l, f - .6]) : along([e, f - .6], [e, Y - .4]); k.slab(box4(l, f - .6, e, f + 2.2), 0, P + 2.6, gy); k.slab(box4(l, Y - 3.2, e, Y - .4), 0, P + 2.6, gy); k.slab(box4(l, f - .6, e, Y - .4), P - 2.4, 5, gy); k.slab(box4(l - .3, f - 1, e + .3, Y), P + 2.6, .7, gl); k.seal(w, w.L / 2, P - 2.4, 3.4, "#d9a441", "#2a2622"); } } });
  /* 돌 — 가까이 가면 줄눈이 보이고, 아래에서 비추는 조명이 벽을 타고 오른다 */
  function stoneMat(size, course, up, more, stag = .5) { const m = new T.MeshStandardMaterial({ vertexColors: true, roughness: .78, ...more }); m.onBeforeCompile = s => { s.uniforms.uM = { value: 1 / size }; s.uniforms.uC = { value: course }; s.uniforms.uUp = { value: up }; s.uniforms.uS = { value: stag };
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vO;varying vec3 vOn;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvO=position;vOn=normal;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying vec3 vO;varying vec3 vOn;uniform float uM,uC,uUp,uS;\nfloat seam(float x){float w=fwidth(x);return (1.-smoothstep(0.,w*1.1+.012,min(fract(x),1.-fract(x))))*(1.-smoothstep(.12,.42,w));}")
      .replace("#include <color_fragment>", "#include <color_fragment>\nvec3 on=normalize(vOn);float side=1.-smoothstep(.3,.7,abs(on.y));float yy=(vO.y-1.5)*uM/uC;float xx=dot(vO.xz,normalize(vec2(-on.z,on.x)+1e-5))*uM/(uC*1.9)+uS*mod(floor(yy),2.);diffuseColor.rgb*=1.-side*.2*max(seam(yy),seam(xx));")
      .replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\nfloat hm=max(0.,(vO.y-1.5)*uM);totalEmissiveRadiance+=diffuseColor.rgb*vec3(1.,.6,.27)*side*uUp*(exp(-hm/9.)+.12);"); }; m.customProgramCacheKey = () => "stone"; return m; }
  function paneMat(more, base = "#1b2a39") { const m = new T.MeshStandardMaterial({ vertexColors: true, color: "#ffffff", roughness: .16, metalness: .55, emissive: "#ffb45c", emissiveIntensity: 1, envMapIntensity: 1.25, ...more }); m.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace("#include <color_fragment>", "float lit=vColor.r;diffuseColor.rgb*=uBase;").replace("#include <common>", "#include <common>\nuniform vec3 uBase;").replace("#include <emissivemap_fragment>", "totalEmissiveRadiance*=lit;"); s.uniforms.uBase = { value: new T.Color(base) }; }; m.customProgramCacheKey = () => "pane"; return m; }

  /* 부품 k를 한 건물로 — 정면을 turn만큼 돌리고, 반지름 wide · 높이 tall 안에 맞춰 foot 높이에 세운다 */
  function assemble(k, turn, wide, tall, foot, course) {
    const all = [k.stone, k.glass, k.metal, k.aqua, k.glow]; const solid = all.map(list => { const q = list.raw; if (q) { const g = new T.BufferGeometry(); for (const [n, v] of [["position", q.p], ["normal", q.n], ["color", q.c]]) g.setAttribute(n, new T.Float32BufferAttribute(v, 3)); list.push(g); } if (!list.length) return null; const g = T.mergeGeometries(list); list.forEach(x => x.dispose()); return g; }), tc = Math.cos(turn), ts = Math.sin(turn);
    const box = [1e9, -1e9, 1e9, -1e9, 0], each = f => [solid[0], solid[2]].forEach(g => { if (g) for (let a = g.attributes.position.array, i = 0; i < a.length; i += 3) f(a[i] * tc - a[i + 1] * ts, a[i] * ts + a[i + 1] * tc, a[i + 2]); }); each((x, y, z) => { if (x < box[0]) box[0] = x; if (x > box[1]) box[1] = x; if (y < box[2]) box[2] = y; if (y > box[3]) box[3] = y; if (z > box[4]) box[4] = z; });
    const ox = (box[0] + box[1]) / 2, oy = (box[2] + box[3]) / 2; let far = 0; each((x, y) => { far = Math.max(far, (x - ox) ** 2 + (y - oy) ** 2); }); far = Math.sqrt(far);
    const size = Math.min(wide / far, tall / box[4]);
    const body = new T.Group(), mats = [stoneMat(size, course, .34), paneMat(), stoneMat(size, 4.6, .1, { metalness: .5, roughness: .36, envMapIntensity: 1.3 }, 0), paneMat({ roughness: .1, metalness: .35, envMapIntensity: 1.5, emissive: "#1b4f63", emissiveIntensity: .8 }, "#5d93a3"), new T.MeshStandardMaterial({ vertexColors: true, color: "#bfe6e0", roughness: .3, emissive: "#9fe3d6", emissiveIntensity: .62 })];
    const M4 = new T.Matrix4().set(size * tc, -size * ts, 0, -ox * size, 0, 0, size, foot, -size * ts, -size * tc, 0, oy * size, 0, 0, 0, 1);      /* 돌리고 · 가운데로 옮기고 · 줄이고 · 세우기를 한 번에 */
    solid.forEach((geo, i) => { if (!geo) return; geo.applyMatrix4(M4); const m = new T.Mesh(geo, mats[i]); m.castShadow = i !== 1; m.receiveShadow = true; body.add(m); });
    return { body, top: box[4] * size + foot, half: (box[1] - box[0] + box[3] - box[2]) / 4 * size * 1.1 };
  }

  /* 걸어온 길의 작은 건물 — 그 학교 · 회사의 실제 모습이 아니라 종류를 나타내는 기호다. 처음 볼 때 한 번 만들고 나눠 쓴다 */
  const cone = (k, x, y, z, r0, h, n, color) => { const g = new T.CylinderGeometry(0, r0, h, n); g.rotateX(Math.PI / 2); g.rotateZ(Math.PI / 4); g.translate(x, y, z + h / 2); k.stone.push(tint(plain(g), color)); };
  const cap = (k, x, y, z, r, color) => { const g = new T.SphereGeometry(r, 24, 10, 0, Math.PI * 2, 0, Math.PI / 2); g.rotateX(Math.PI / 2); g.translate(x, y, z); k.stone.push(tint(plain(g), color)); };
  const SMALL = {
    school(k) { const a = "#a65f4b", c = "#e4d8c4", r = "#4f5b66"; k.slab(box4(-24, -7, 24, 8), 0, 13, a); k.slab(box4(-24.5, -7.5, 24.5, 8.5), 12.4, 1, c); k.cutX([[-8.6, 13.4], [9.6, 13.4], [.5, 21]], -25, 25, r); for (const x of [-24, 15]) k.slab(box4(x, -12, x + 9, 8), 0, 13, a);
      const q = box4(-5.5, -12, 5.5, -1); k.slab(q, 0, 30, a); k.slab(offset(q, .7), 19, 1, c); k.slab(offset(q, .8), 29.4, 1.2, c); cone(k, 0, -6.5, 30.6, 8.6, 13, 4, r); k.clock(wallOf(q, 0), 24.8, 3.3); k.archAt(wallOf(q, 0), 5.5, 0, 5, 9, .3, c); k.archAt(wallOf(q, 0), 5.5, 0, 3.4, 7.8, .5); k.windows(box4(-24, -7, 24, 8), [{ z: 2.2, h: 3.4, w: 2, gap: 4.2 }, { z: 7.6, h: 3.4, w: 2, gap: 4.2 }]); },      /* 벽돌 본관과 시계탑 */
    academia(k) { const a = "#cfc3a8", b = "#a99d84", r = "#5c6670", q = box4(-9, -9, 9, 9); for (const m of [-1, 1]) { const w = m < 0 ? box4(-25, -7, -9, 9) : box4(9, -7, 25, 9); k.slab(w, 0, 14, a); k.slab(offset(w, .6), 13, 1.2, b); k.slab(offset(w, -1.2), 14, .5, r); k.windows(w, [{ z: 3, h: 7.6, w: 2.4, gap: 4.6, arch: 1 }]); }
      k.slab(q, 0, 38, a); for (const z of [14, 26, 36.6]) k.slab(offset(q, .7), z, 1.4, b); for (const e of [0, 1, 2, 3]) { const w = wallOf(q, e); for (const s of [5, 9, 13]) k.archAt(w, s, 17, 2.4, 7.6, .15); for (const s of [6, 12]) k.archAt(w, s, 28, 3, 7.4, .15); } k.archAt(wallOf(q, 0), 9, 0, 7, 11, .4, b); k.archAt(wallOf(q, 0), 9, 0, 5, 9.4, .6);
      for (const x of [-8.4, 8.4]) for (const y of [-8.4, 8.4]) { k.box(x, y, 38, 2.6, 2.6, 3, b); cone(k, x, y, 41, 2, 5, 4, a); } },      /* 돌탑 도서관 */
    company(k) { const q = box4(-11, -10, 11, 10), c = "#c9d0d6"; k.slab(box4(-19, -14, 19, 13), 0, 6, "#8f979e"); k.windows(box4(-19, -14, 19, 13), [{ z: 1, h: 3.8, w: 4, gap: 5 }]); k.pane(q, 6, 50); for (let z = 9; z < 55; z += 4.2) k.slab(offset(q, .3), z, 1, c); for (const e of [0, 1, 2, 3]) { const w = wallOf(q, e); bays(k, w, 6, steps(10.2, 11, 4.2), 2.4, 2.6, { out: .2 }); for (const s of [.5, w.L - .5]) k.bar(w, s, 6, 1.2, 50, .5, c); } k.slab(offset(q, .5), 55, 1.4, c); k.slab(box4(-5, -4, 6, 5), 56.4, 4, "#7c858d"); },      /* 유리 사무 탑 */
    government(k) { const a = "#ece8dc", b = "#cdc7b8", w = box4(-34, -8, 34, 9), m = box4(-13, -12, 13, 12); k.slab(offset(w, 1.5), 0, 2, b); k.slab(w, 2, 12, a); k.slab(offset(w, .8), 13, 1.3, b); k.slab(m, 2, 15, a); k.slab(offset(m, .9), 16, 1.4, b); k.windows(w, [{ z: 3.6, h: 3.2, w: 1.8, gap: 4.2 }, { z: 8.6, h: 3.2, w: 1.8, gap: 4.2 }]);
      for (let i = 0; i < 6; i++) k.drum(-10 + i * 4, -16, 2, 1, 12.6, a, 10); k.box(0, -15, 14.6, 25, 5, 1.6, b); k.cut([[-12.5, 16.2], [12.5, 16.2], [0, 21]], -17.4, -12, a); for (let i = 0; i < 3; i++) k.box(0, -18 - i * 1.3, 0, 25, 2.6, 2 - i * .6, b);
      k.drum(0, 0, 17.4, 9.6, 2, b); k.drum(0, 0, 19.4, 7, 9, a); for (let i = 0; i < 14; i++) { const q = i / 14 * Math.PI * 2; k.drum(Math.cos(q) * 8.4, Math.sin(q) * 8.4, 19.4, .7, 8.4, a, 8); } k.drum(0, 0, 27.8, 9.4, 1.4, b); cap(k, 0, 0, 29.2, 8.4, a); k.drum(0, 0, 37, 1.6, 3, b, 12); cone(k, 0, 0, 40, 1.8, 4, 10, a); },      /* 흰 둥근 지붕 */
    home(k) { const a = "#d9cdb8", r = "#7b4a3c"; k.slab(box4(-9, -6, 9, 7), 0, 7, a); k.cutX([[-7.2, 7], [8.2, 7], [.5, 14]], -10, 10, r); k.box(5.5, 3, 8, 2.2, 2.2, 8, "#8d5a49"); k.windows(box4(-9, -6, 9, 7), [{ z: 2.2, h: 2.8, w: 2.2, gap: 5 }]); k.box(0, -7.4, 0, 9, 3, .8, "#a99d84"); for (const x of [-3.8, 3.8]) k.box(x, -8.4, .8, .7, .7, 4.6, "#f0eadc"); k.box(0, -7.6, 5.4, 9.6, 3.6, .7, r); k.drum(-14, 1, 0, .8, 4, "#6b4d37", 8); { const g = new T.SphereGeometry(4.2, 12, 8); g.translate(-14, 1, 7); k.stone.push(tint(plain(g), "#56744f")); } },      /* 고향 · 성장지 */
    other(k) { const q = box4(-17, -9, 17, 9), a = "#b9b4a8"; k.slab(q, 0, 15, a); k.slab(offset(q, .6), 14, 1.3, "#8d897f"); k.slab(offset(q, -1.4), 15.3, .4, ROOF); k.windows(q, floors(2, 14, 4.2, { gap: 4.2 })); k.box(0, -10.5, 0, 9, 4, 5.4, "#d5cfc0"); k.box(0, 0, 15, .5, .5, 13, "#d5cfc0"); k.box(3.4, 0, 23.4, 6.4, .3, 4, "#c98a4a"); },      /* 기관 · 선거 등 나머지 */
  };
  const smallOf = t => t.j.kind === "other" && /^(고향|성장지|출생지)/.test(t.j.org_ko) ? "home" : SMALL[t.j.kind] ? t.j.kind : "other", stock = new Map(), R = 21, LOW = 3.2;      /* 받침 반지름 · 높이 */
  function toy(name, site) {      /* 받침과 건물 한 벌. 연준 자리는 그 건물을 줄여 쓴다 */
    const key = site ? "s" + site.n : name; if (!stock.has(key)) { const g = new T.Group(), color = KIND[site ? "fed" : name === "home" ? "other" : name][1], plate = new T.CylinderGeometry(R, R + .6, LAND + LOW, 56), rim = new T.RingGeometry(R - 1.9, R, 64); plate.translate(0, (LOW - LAND) / 2, 0); rim.rotateX(-Math.PI / 2); rim.translate(0, LOW + .08, 0);
      const base = new T.Mesh(plate, new T.MeshStandardMaterial({ color: "#77756f", roughness: .8 })); base.receiveShadow = base.castShadow = true; g.add(base, new T.Mesh(rim, new T.MeshBasicMaterial({ color, toneMapped: false, side: T.DoubleSide }))); let top;
      if (site) { const f = Math.min((R - 2.5) / (site.pad - 4), 46 / (site.top - FOOT)), b = site.body.clone(); b.scale.setScalar(f); b.position.y = LOW - FOOT * f; g.add(b); top = LOW + (site.top - FOOT) * f; } else { const k = kit(); SMALL[name](k); const m = assemble(k, -22 * RAD, R - 2.5, name === "home" ? 17 : 38, LOW, 1.5); g.add(m.body); top = m.top; }
      stock.set(key, { g, top }); } const s = stock.get(key); return { g: s.g.clone(), top: s.top }; }
  const stems = [], hits = [], LAMPS = 30;
  for (const s of sites) {
    const real = project(s.lat, s.lon), pad = s.pad = PADS[s.n] || 51, fresh3 = !!NEW[s.n]; s.pos = V(AT[s.n][0], LAND, AT[s.n][1]); s.real = real;
    const r = metres(s.b.ring, s.b.parts), k = kit(), h = s.b.h; (LOOK[s.n] || LOOK.plain)(k, r, h);
    const lf = LOOK_FROM[s.n], turn = (FACE[s.n] ?? (lf ? Math.atan2(-lf[0], lf[2]) / RAD * 1 - 16 : -14)) * RAD, made = assemble(k, turn, pad - 4, TALLEST[s.n] || 96, FOOT, s.n === 9 ? 1.9 : 1.5);
    s.top = made.top; s.half = Math.min(pad, made.half); const g = new T.Group(); g.position.copy(s.pos); world.add(g); s.g = g; s.body = made.body; g.add(made.body);
    /* 받침 — 두 단의 돌 광장, 성향 색 테두리, 투표권이 있으면 둘레에 불이 켜진다 */
    { const t = LAND + 2.4, a = new T.CylinderGeometry(pad + 3, pad + 3.6, t, 96), b = new T.CylinderGeometry(pad, pad, FOOT - 2.4, 96); a.translate(0, 2.4 - t / 2, 0); b.translate(0, 2.4 + (FOOT - 2.4) / 2, 0); const m = new T.Mesh(T.mergeGeometries([tint(plain(a), "#3a4450"), tint(plain(b), "#8b8880"), ...[.56, .8].map(q => { const l = new T.RingGeometry(pad * q, pad * q + .7, 96); l.rotateX(-Math.PI / 2); l.translate(0, FOOT + .06, 0); return tint(plain(l), "#5f5d58"); })]), new T.MeshStandardMaterial({ vertexColors: true, roughness: .8 })); m.receiveShadow = m.castShadow = true; g.add(m); }
    const crew = s.who.length ? s.who : [{}], step = Math.PI * 2 / crew.length, gap = crew.length > 1 ? .07 : 0, rings = crew.map((p, i) => { const t = new T.RingGeometry(pad + .2, pad + 3.2, Math.ceil(120 / crew.length), 1, i * step + gap / 2, step - gap); t.rotateX(-Math.PI / 2); t.translate(0, 2.55, 0); const w = new T.CylinderGeometry(pad + 3.2, pad + 3.3, 1.6, Math.ceil(120 / crew.length), 1, true, Math.PI / 2 + i * step + gap / 2, step - gap); w.translate(0, 1.76, 0); return [tint(plain(t), campColor(p)), tint(plain(w), campColor(p))]; }).flat();
    g.add(new T.Mesh(T.mergeGeometries(rings), new T.MeshBasicMaterial({ vertexColors: true, toneMapped: false })));
    { const q = []; for (let i = 0; i < LAMPS; i++) { const a = i / LAMPS * Math.PI * 2, b = new T.SphereGeometry(.6, 8, 6); b.translate(Math.cos(a) * (pad - 1.4), FOOT + .5, Math.sin(a) * (pad - 1.4)); q.push(plain(b)); const c = new T.CircleGeometry(2.5, 14); c.rotateX(-Math.PI / 2); c.translate(Math.cos(a) * (pad - 2.6), FOOT + .08, Math.sin(a) * (pad - 2.6)); s.pools = s.pools || []; s.pools.push(plain(c)); } s.lamps = new T.Mesh(T.mergeGeometries(q), new T.MeshBasicMaterial({ color: new T.Color(2.2, 1.45, .7) })); s.pool = new T.Mesh(T.mergeGeometries(s.pools), new T.MeshBasicMaterial({ color: "#ffb45c", transparent: true, opacity: .22, depthWrite: false, blending: T.AdditiveBlending })); g.add(s.lamps, s.pool); }
    if (Math.hypot(real.x - s.pos.x, real.z - s.pos.z) > pad * .6) { const a = V(real.x, LAND + .5, real.z), d = s.pos.clone().sub(real).setY(0).normalize(), b = V(s.pos.x, LAND + .5, s.pos.z).addScaledVector(d, -pad - 3), L = Math.max(.1, a.clone().sub(s.pos).setY(0).length() - pad - 3); if (L > 2) { const bar = new T.BoxGeometry(L, .4, 1); bar.rotateY(-Math.atan2(b.z - a.z, b.x - a.x)); bar.translate((a.x + b.x) / 2, LAND + .5, (a.z + b.z) / 2); stems.push(plain(bar)); } const dot = new T.SphereGeometry(2.6, 14, 8); dot.translate(a.x, a.y, a.z); stems.push(plain(dot)); }
    const hit = new T.Mesh(new T.CylinderGeometry(pad + 3, pad + 3, s.top + 6, 14), new T.MeshBasicMaterial()); hit.position.set(s.pos.x, s.pos.y + s.top / 2, s.pos.z); hit.updateMatrixWorld(); hit.userData.site = s; hits.push(hit);
    const b = el("button", "lb"); b.type = "button"; s.text = el("span"); s.small = el("small"); b.append(s.text, s.small); b.addEventListener("click", () => selectSite(s)); $("labels").append(b); s.label = b; }
  const stemMesh = new T.Mesh(T.mergeGeometries(stems), new T.MeshBasicMaterial({ color: "#8296a6" })); world.add(stemMesh);
  const over = new T.Mesh(new T.TorusGeometry(1, .012, 6, 96), new T.MeshBasicMaterial({ color: "#fff3d8", toneMapped: false })); over.rotation.x = -Math.PI / 2; over.visible = false; world.add(over);

  /* 걸어온 길 — 거친 곳마다 작은 건물 하나(같은 기관은 하나로), 선은 연도가 확인된 이동만. 연준 건물은 거친 곳만 줄여서 남긴다 */
  const road = new T.Group(), town = new T.Group(); world.add(road, town); let spots = [], lines = [], area3 = null, S = 1, RS = R;      /* S: 길이 멀리 퍼질수록 건물을 키운다 */
  function spread(list) {      /* 몰린 곳을 벌린다 — 실제 위치로 당기면서 서로 겹치지 않게. 세로는 비스듬히 보여 눌리므로 더 띄운다 */
    const SQ = .58, GAP = 2 * RS + 11; list.forEach((q, i) => { const a = i * 2.4; q.pos = q.real.clone().add(V(Math.cos(a), 0, Math.sin(a)).multiplyScalar(1 + i * .2)); });
    for (let n = 0; n < 420; n++) { if (n < 360) for (const q of list) q.pos.lerp(q.real, .03); for (let i = 0; i < list.length; i++) for (let j = 0; j < i; j++) { const a = list[i].pos, b = list[j].pos, dx = a.x - b.x, dz = (a.z - b.z) * SQ, d = Math.hypot(dx, dz) || .01; if (d < GAP) { const m = (GAP - d) / d * .5; a.x += dx * m; b.x -= dx * m; a.z += dz * m / SQ; b.z -= dz * m / SQ; } } } }
  function paintRoad() {
    road.traverse(o => { if (o.geometry) { o.geometry.dispose(); o.material.dispose(); } }); road.clear(); town.clear(); lines = []; area3 = null; for (const q of spots) q.label.remove(); spots = []; if (!state.path) return;
    const list = routeOf(state.who), at = new Map(), where = new Map(), seen = {}, bar = [];
    list.forEach((t, i) => { if (t.abroad) return; const key = t.site ? "s" + t.site.n : t.j.place + "|" + t.j.org_ko; if (!at.has(key)) { const q = { key, site: t.site, real: t.site ? t.site.real.clone().setY(LAND) : project(t.j.lat, t.j.lon), items: [], no: [] }; at.set(key, q); spots.push(q); } const q = at.get(key); q.items.push(t); q.no.push(i + 1); where.set(t, q); });
    const xs = spots.map(q => q.real.x), zs = spots.map(q => q.real.z); S = Math.min(1.75, Math.max(1, Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...zs) - Math.min(...zs)) / 480)); RS = R * S; spread(spots);
    for (const q of spots) { const o = toy(smallOf(q.items[0]), q.site); o.g.position.copy(q.pos); town.add(o.g); q.top = o.top * S; const far = Math.hypot(q.pos.x - q.real.x, q.pos.z - q.real.z);
      if (far > RS) { const L = far - RS, g = new T.BoxGeometry(L, .4, .9), d = q.pos.clone().sub(q.real).normalize(), c = q.real.clone().addScaledVector(d, L / 2); g.rotateY(-Math.atan2(d.z, d.x)); g.translate(c.x, LAND + .5, c.z); bar.push(plain(g)); } const dot = new T.SphereGeometry(2, 12, 8); dot.translate(q.real.x, LAND + .6, q.real.z); bar.push(plain(dot));
      const ys = [...new Set(q.items.map(t => t.years))]; q.label = el("span", "lb dot" + (q.items.every(t => t.doubt) ? " soft" : "")); q.label.append(el("b", "", q.no.join("·")), el("span", "", q.site ? q.site.full : q.items[0].j.org_ko), el("small", "", ys.length > 1 ? `${ys[0]} 외` : ys[0])); $("labels").append(q.label); }
    if (bar.length) road.add(new T.Mesh(T.mergeGeometries(bar), new T.MeshBasicMaterial({ color: "#8296a6" })));
    for (const t of list) { const a = where.get(t.prev), b = where.get(t); if (!a || !b || a === b || t.side || t.loose || t.doubt || t.prev.doubt) continue; const d = b.pos.clone().sub(a.pos).setY(0).normalize(), A = a.pos.clone().addScaledVector(d, RS - 1).setY(LAND + LOW * S + 1), B = b.pos.clone().addScaledVector(d, 1 - RS).setY(LAND + LOW * S + 1), key = [a.key, b.key].sort().join(), n = seen[key] = (seen[key] || 0) + 1, c = A.clone().lerp(B, .5); c.y += 14 + A.distanceTo(B) * (.24 + n * .06); const g = new T.LineGeometry(); g.setPositions(new T.QuadraticBezierCurve3(A, c, B).getPoints(60).flatMap(p => [p.x, p.y, p.z])); const m = new T.Line2(g, new T.LineMaterial({ color: "#ffb04a", linewidth: 2.4 })); m.material.resolution.set(W, H); m.frustumCulled = false; road.add(m); lines.push([t.prev.i, t.i]); } }

  /* 카메라 */
  let solo = 0, trip = 0, fly = null, queued = false, busy = false, W = 1, H = 1, near = null, until = 0, hover = null, view = () => home(0);
  const v = V(0, 0, 0), side = () => narrow() ? 0 : 332;
  function size() { W = stage.clientWidth; H = stage.clientHeight; renderer.setSize(W, H, false); camera.aspect = W / H; camera.updateProjectionMatrix(); }
  const cover = () => narrow() ? Math.min(H * .5, $("card").offsetHeight) : 0; let now = [0, 0];
  function shift(px, py = 0) { now = [px, py]; if (px || py) camera.setViewOffset(W, H, px / 2, py / 2, W, H); else camera.clearViewOffset(); }      /* 카드가 가린 만큼 그림을 왼쪽으로 */
  function goTo(pos, target, ms, off, up = 0) { const [o0, u0] = now; until = 0; controls.autoRotate = false; if (CALM || !ms) { fly = null; camera.position.copy(pos); controls.target.copy(target); shift(off, up); controls.update(); solo = near ? 1 : 0; trip = state.path ? 1 : 0; alone(); arrive(); } else fly = { p0: camera.position.clone(), q0: controls.target.clone(), p1: pos, q1: target, o0, o1: off, u0, u1: up, k0: solo, k1: near ? 1 : 0, r0: trip, r1: state.path ? 1 : 0, s: performance.now(), ms }; invalidate(); }
  let kept = null; function alone() { if (near) kept = near; for (const s of sites) { const k = Math.max(0, (s === kept ? 1 : 1 - solo) - trip); s.g.visible = k > .02; s.g.scale.setScalar(Math.max(.02, k)); } stemMesh.visible = solo < .5 && trip < .5; town.children.forEach(g => g.scale.setScalar(Math.max(.02, trip) * S)); }      /* 가까이 가면 이웃이 줄어 사라진다 */
  function arrive() { shade(near || (state.path && area3)); if (near && !CALM && !busy) { controls.autoRotate = true; until = performance.now() + 66000; } }      /* 한 바퀴 돌고 멈춘다 */
  function frame(points, dir, mid, pad, off) { const c = camera.clone(); c.clearViewOffset(); let d = 200; for (; d < 7000; d += 8) { c.position.copy(mid).addScaledVector(dir, d); c.lookAt(mid); c.updateMatrixWorld(); if (points.every(e => { v.copy(e).project(c); const x = (v.x + 1) / 2 * W, y = (1 - v.y) / 2 * H; return x > pad[3] + off / 2 && x < W - pad[1] - off / 2 && y > pad[0] && y < H - pad[2]; })) break; } return d; }
  function home(ms = 1500) { view = () => home(0); near = null; const small = narrow(), dir = V(0, small ? .8 : .57, small ? .6 : .82).normalize(), mid = V(38, 0, small ? 10 : 22), pts = sites.flatMap(s => [V(s.pos.x - s.pad, LAND, s.pos.z), V(s.pos.x + s.pad, LAND, s.pos.z), V(s.pos.x, LAND, s.pos.z + s.pad), V(s.pos.x, LAND + s.top, s.pos.z)]); goTo(mid.clone().addScaledVector(dir, frame(pts, dir, mid, small ? [60, 4, 8, 4] : [26, 12, 64, 12], 0)), mid, ms, 0); }
  function focus(s, ms = 1900) { view = () => focus(s, 0); near = s; const t = s.pos.clone().setY(LAND + FOOT + (s.top - FOOT) * .46), dir = V(FROM[s.n] ?? (s.n === 1 ? .3 : .34), s.top > 110 ? .1 : .17, 1).normalize(), w = W - side(), up = cover(), free = (H - up - (narrow() ? 80 : 60)) / H, fov = Math.tan(12 * RAD), dist = Math.max((s.top * .5 + 15) / fov / free, (s.pad + 4) / (fov * w / H)) * 1.06 + s.pad * .55; goTo(t.clone().addScaledVector(dir, dist), t, ms, side(), up ? up - 70 : 70); }
  function fit(ms = 1500) { view = () => fit(0); near = null; const pts = spots.flatMap(q => [V(q.pos.x - RS, LAND, q.pos.z), V(q.pos.x + RS, LAND, q.pos.z), V(q.pos.x, LAND, q.pos.z + RS + 14), V(q.pos.x, LAND + q.top, q.pos.z)]); if (!pts.length) return home(ms);
    const X = pts.map(p => p.x), Z = pts.map(p => p.z), mid = V((Math.min(...X) + Math.max(...X)) / 2, 0, (Math.min(...Z) + Math.max(...Z)) / 2), dir = V(0, .7, .72).normalize(); area3 = { pos: mid, pad: Math.max(Math.max(...X) - mid.x, Math.max(...Z) - mid.z) * 1.1 }; const low = narrow() ? H - ($("card").getBoundingClientRect().top - stage.getBoundingClientRect().top) : 90, top = narrow() ? 138 : 80, m = (low + top) / 2 + 4; goTo(mid.clone().addScaledVector(dir, Math.max(narrow() ? 1000 : 780, frame(pts, dir, mid, narrow() ? [m, 12, m, 12] : [80, 50, 90, 50], side()))), mid, ms, side(), narrow() ? low - top : 0); }      /* 휴대폰: 머리와 카드 사이 빈 곳의 한가운데에 맞춘다 */
  function invalidate() { if (!queued) { queued = true; requestAnimationFrame(draw); } }
  function draw(t) {
    queued = false; let more = busy;
    if (fly) { const k = Math.min(1, Math.max(0, (t - fly.s) / fly.ms)), e = k < .5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2; camera.position.lerpVectors(fly.p0, fly.p1, e); controls.target.lerpVectors(fly.q0, fly.q1, e); shift(fly.o0 + (fly.o1 - fly.o0) * e, fly.u0 + (fly.u1 - fly.u0) * e); solo = fly.k0 + (fly.k1 - fly.k0) * e; trip = fly.r0 + (fly.r1 - fly.r0) * e; alone(); if (k >= 1) { fly = null; arrive(); } more = true; }
    if (controls.autoRotate) { if (t > until) controls.autoRotate = false; else more = true; }
    if (controls.update()) more = true;
    const d = camera.position.distanceTo(controls.target); world.fog.near = d * 1.15; world.fog.far = d * 1.15 + (near ? 900 : 2800); sky.position.copy(camera.position).setY(0);
    renderer.render(world, camera); placeLabels(); if (more) invalidate();
  }
  const crash = (x, y, w, h, list) => list.some(u => Math.abs(u[0] - x) < (u[2] + w) / 2 - 3 && y < u[1] + u[3] && u[1] < y + h); let walls = [];
  function placeLabels() {
    const fb = document.querySelector("footer").getBoundingClientRect(), hb = document.querySelector("header").getBoundingClientRect(), used = [[fb.left + fb.width / 2, fb.top, fb.width, fb.height], ...(state.path ? [[hb.left + hb.width / 2, hb.top, hb.width, hb.height]] : [])], E = camera.matrixWorld.elements, face = V(E[8], 0, E[10]).normalize(), right = V(E[0], E[1], E[2]), small = narrow(), px = p => { v.copy(p).project(camera); return [(v.x + 1) / 2 * W, (1 - v.y) / 2 * H, v.z]; }, edge = W - (state.open ? side() : 0);
    walls = state.path ? spots.map(s => { const a = px(s.pos.clone().addScaledVector(right, -RS * .8)), b = px(s.pos.clone().addScaledVector(right, RS * .8)), t = px(s.pos.clone().setY(LAND + s.top)), q = px(s.pos.clone().setY(LAND).addScaledVector(face, RS * .5)); return Object.assign([(a[0] + b[0]) / 2, t[1], b[0] - a[0], q[1] - t[1]], { s }); }) : sites.map(s => { const a = px(s.pos.clone().addScaledVector(right, -s.half)), b = px(s.pos.clone().addScaledVector(right, s.half)), t = px(s.pos.clone().setY(LAND + s.top)), q = px(s.pos.clone().setY(LAND + FOOT).addScaledVector(face, s.half * .6)); return Object.assign([(a[0] + b[0]) / 2, t[1], b[0] - a[0], q[1] - t[1]], { s }); });
    const own = state.open ? siteOf(state.who) : null, rows = state.path ? spots.map(q => ({ n: q.label, q, p: q.pos.clone().addScaledVector(face, RS + 3), r: RS })) : [...sites.filter(s => s === own || s === hover), ...sites.filter(s => s !== own && s !== hover)].map(s => ({ n: s.label, s, p: s.pos.clone().addScaledVector(face, s.pad + 5), r: s.pad })); if (state.path) for (const s of sites) s.label.classList.add("hide");
    for (const o of rows) { const [x0, y0, z] = px(o.p), others = walls.filter(q => q.s !== (o.q || o.s)), seen = z < 1 && x0 > 0 && x0 < edge && y0 > 0 && y0 < H + (o.s && !small ? 60 : 0) && !(near && o.s !== near) && !(small && o.s && o.s !== own && o.s !== hover); let at = null;
      const find = () => { const w = o.n.offsetWidth, h = o.n.offsetHeight, at = (x, y) => [Math.min(Math.max(x, w / 2 + 2), edge - w / 2 - 2), y, w, h];
        for (const [dx, y] of [[0, y0 + 2], ...(o.q ? [[0, px(o.q.pos.clone().setY(LAND + o.q.top))[1] - h - 2]] : []), [0, y0 - h * .5], [w * .3, y0 + 2], [-w * .3, y0 + 2], [w * .5, y0 - h * .7], [-w * .5, y0 - h * .7], [0, y0 + h], [w * .5, y0 + 2], [w * .5, y0 - h * 1.6], [-w * .5, y0 - h * 1.6], [0, y0 - h * 2.6], [0, Math.min(y0, fb.top) - h - 6]]) { const r = at(x0 + dx, y); if (y + h < H && !crash(...r, used) && !crash(...r, others)) return r; }
        return o.q && o.n.classList.contains("mini") ? at(x0, y0 - h * .5) : null; };
      if (o.q) o.n.classList.toggle("mini", small); if (seen) { at = find(); if (!at && o.q && !small) { o.n.classList.add("mini"); at = find(); } }      /* 길 보기: 자리가 없으면 번호만 남긴다 — 이름은 카드에 있다 */
      if (at) used.push(at); o.n.classList.toggle("hide", !at); if (at) o.n.style.transform = `translate(${at[0].toFixed(1)}px,${at[1].toFixed(1)}px) translateX(-50%)`; } }
  function paintScene() {
    for (const s of sites) { const y = state.year, on = s.who.some(p => votes(p, y)), many = s.who.length > 1; s.lamps.visible = s.pool.visible = on; s.label.classList.toggle("v", on);
      s.text.textContent = (!on ? "" : s.who.every(p => !votes(p, y) || maybe(p, y)) ? "△ " : "✓ ") + s.name; s.small.textContent = !s.who.length ? "총재 자료 없음" : many ? `${s.who.length}명${s.who.some(p => maybe(p, y)) ? `(조건부 ${s.who.filter(p => maybe(p, y)).length})` : ""}` : surname(s.who[0]);
      s.label.setAttribute("aria-label", `${s.full} — ${s.who.map(p => `${p.name_ko}(${p.camp || "미정"}, ${y} 투표권 ${voteText(p, y)})`).join(", ") || "총재 자료 없음"}`); }
    paintRoad(); if (state.path) point(null); invalidate(); }
  const ray = new T.Raycaster(), m2 = new T.Vector2(); let down = null, asked = false;
  const pick = (cx, cy) => { if (state.path) return null; const r = canvas.getBoundingClientRect(); m2.set((cx - r.left) / r.width * 2 - 1, 1 - (cy - r.top) / r.height * 2); ray.setFromCamera(m2, camera); const h = ray.intersectObjects(hits, false)[0]; return h ? h.object.userData.site : null; };
  function point(s) { if (s === hover) return; hover = s; canvas.style.cursor = s ? "pointer" : ""; over.visible = !!s && !near; if (s) { over.scale.setScalar(s.pad + 5); over.position.set(s.pos.x, s.pos.y + 2, s.pos.z); } invalidate(); }
  const rest = () => { controls.autoRotate = false; until = 0; };
  canvas.addEventListener("pointermove", e => { if (e.pointerType !== "mouse" || e.buttons || asked) return; asked = true; requestAnimationFrame(() => { asked = false; point(pick(e.clientX, e.clientY)); }); });
  canvas.addEventListener("pointerleave", () => point(null));
  canvas.addEventListener("pointerdown", e => { down = e.isPrimary ? [e.clientX, e.clientY] : null; fly = null; rest(); });
  canvas.addEventListener("pointerup", e => { if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 8) return; down = null; const s = pick(e.clientX, e.clientY); if (s && s !== near) { if (state.open && s.who.includes(state.who) && !state.path) focus(s); else selectSite(s); } });
  canvas.addEventListener("wheel", () => { fly = null; rest(); }, { passive: true }); controls.addEventListener("change", invalidate);
  new ResizeObserver(() => { if (stage.clientWidth === W && stage.clientHeight === H) return; size(); view(); }).observe(stage);
  canvas.addEventListener("webglcontextlost", () => no3d("3D 화면이 멈췄다. 새로고침하면 다시 켜진다."));
  if (document.fonts) document.fonts.ready.then(invalidate);
  size(); home(0);
  return { home, focus, fit, paint: paintScene, shot: () => { renderer.render(world, camera); renderer.getContext().finish(); } };
}
function no3d(text) { const n = $("no3d"); n.replaceChildren(text + " ", Object.assign(el("a", "", "평면 지도로 보기"), { href: PEOPLE_PAGE + "#sec-dmap" })); n.hidden = false; $("c").hidden = true; $("labels").hidden = true; document.body.classList.add("flat"); scene = null; paint(); }

buildUI();
try { if (query.has("no3d")) throw new Error("no3d"); scene = buildScene(window.THREE); } catch (e) { no3d("이 기기에서는 3D를 켤 수 없다."); }
paint(); if (scene) { if (state.open) scene.focus(siteOf(state.who), 0); scene.shot(); }
loadRemarks();
})();
