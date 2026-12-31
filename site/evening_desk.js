// BEGIN GENERATED PUBLIC CONTRACT
var EveningFeedContract = (() => {
// Public attestations only. Scores and review ledgers stay with the sender.
const exact = (v, fields) => v && typeof v === 'object' && !Array.isArray(v) &&
  Object.keys(v).sort().join('|') === fields.split(' ').sort().join('|');
const text = (v, max=300) => typeof v === 'string' && v.trim() && v.length <= max &&
  !/[\x00-\x1f\x7f<>\u202a-\u202e\u2066-\u2069]/u.test(v);
function time(v) {
  if (typeof v !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+09:00$/.test(v)) throw Error('time');
  const ms=Date.parse(v);
  if (!Number.isFinite(ms) || new Date(ms+32400000).toISOString().slice(0,19)!==v.slice(0,19)) throw Error('time');
  return ms;
}
function date(v) { time(v+'T00:00:00+09:00'); return v; }
function editorial(entry, kind, cutoff) {
  if (!exact(entry, 'item review event_id claim_id evidence_published_kst data_date locator phase contribution access followup_of')) throw Error('fields');
  if (!exact(entry.review, 'method policy content_pass publication_pass') || entry.review.method!=='automated' ||
      entry.review.policy!=='editorial-2' || entry.review.content_pass!==true || entry.review.publication_pass!==true) throw Error('review');
  for (const key of ['event_id','claim_id']) if (!/^[a-z0-9][a-z0-9-]{0,79}$/.test(entry[key])) throw Error('identity');
  const released=time(entry.evidence_published_kst), published=time(entry.item.published_kst);
  if (date(entry.item.event_date)>new Date(cutoff+32400000).toISOString().slice(0,10)) throw Error('future_event');
  if (kind==='x') {
    const match=/\/status\/([1-9][0-9]*)$/.exec(entry.item.url);
    if (!match || Number((BigInt(match[1])>>22n)+1288834974657n)-published<0 ||
        Number((BigInt(match[1])>>22n)+1288834974657n)-published>=1000) throw Error('post_time');
  }
  if (released>cutoff || !text(entry.locator)) throw Error('evidence');
  date(entry.data_date);
  if (entry.data_date>entry.evidence_published_kst.slice(0,10)) throw Error('data_date');
  if (!['before_release','after_release'].includes(entry.phase) ||
      (entry.phase==='before_release' ? published>=released : published<released)) throw Error('phase');
  if (!['new_calculation','new_evidence','different_interpretation'].includes(entry.contribution)) throw Error('contribution');
  if (!['read','headline_only'].includes(entry.access) || (kind==='x' && entry.access!=='read')) throw Error('access');
  if (entry.access==='headline_only' && entry.item.claim!=='원문 미열람 — 공개 제목과 링크만 제공합니다.') throw Error('unread');
  if (entry.followup_of!==null && (!/^\d{4}-\d{2}-\d{2}$/.test(entry.followup_of) || date(entry.followup_of)>=new Date(cutoff+32400000).toISOString().slice(0,10))) throw Error('followup');
  if (/\/(?:last|latest|current)(?:\/|\.|$)/i.test(new URL(entry.item.evidence_url).pathname)) throw Error('moving_evidence');
  return entry;
}
function aggregate(value, count) {
  if (!exact(value,'queried reviewed adopted held reasons verified') || value.verified!==true ||
      !['queried','reviewed','adopted','held'].every(k=>Number.isSafeInteger(value[k]) && value[k]>=0 && value[k]<=1000000) ||
      value.queried<value.reviewed || value.reviewed!==value.adopted+value.held || value.adopted!==count ||
      !exact(value.reasons,'content access source timing duplicate format')) throw Error('aggregate');
  if (!Object.values(value.reasons).every(n=>Number.isSafeInteger(n)&&n>=0) ||
      Object.values(value.reasons).reduce((a,b)=>a+b,0)!==value.held) throw Error('reasons');
  return value;
}
// Only constants can leave the validator. Never copy error text or input values.
const rejectionCodes = {
  source:['source'],
  aggregate:['aggregate','aggregate_required','reasons'],
  editorial:['fields','review','identity','time','future_event','post_time','evidence',
    'data_date','phase','contribution','access','unread','followup','moving_evidence'],
  item:['item','size'],
  duplicate:['duplicate']
};
function issue(issues, kind, stage, index, error, probe, input) {
  if (!issues) return;
  try {
    const code=probe?.code || rejectionCodes[stage].find(value=>value===error?.message) || 'unknown';
    issues.push({kind,stage,index,code,input});
  } catch { /* Optional diagnostics must never change validation. */ }
}
function validateV2(input, now, validateV1, issues) {
  if (!exact(input,'schema_version cutoff_kst x foreign_press') || input.schema_version!==2) throw Error('envelope');
  const base=validateV1(JSON.stringify({schema_version:1,cutoff_kst:input.cutoff_kst,x:{status:'ok',items:[]},foreign_press:{status:'ok',items:[]}}),now);
  const seen=new Set();
  for (const [kind,max] of [['x',3],['foreign_press',1]]) {
    const s=input[kind];
    let sourceStage='source';
    try {
      if (!exact(s,'status items aggregate') || !['ok','partial','failed'].includes(s.status) || !Array.isArray(s.items) || s.items.length>max || (s.status==='failed' && s.items.length)) throw Error('source');
      sourceStage='aggregate';
      const counts=s.aggregate===null ? null : aggregate(s.aggregate,s.items.length);
      if (s.status==='ok' && !counts) throw Error('aggregate_required');
      sourceStage='source';
      const items=[]; let rejected=0;
      for (const [index,candidate] of s.items.entries()) {
        const inner=issues ? {code:null} : undefined;
        let stage='editorial';
        try {
          editorial(candidate,kind,Date.parse(input.cutoff_kst));
          stage='item';
          const probe={schema_version:1,cutoff_kst:input.cutoff_kst,x:{status:'ok',items:[]},foreign_press:{status:'ok',items:[]}};
          probe[kind].items=[candidate.item];
          const clean=validateV1(JSON.stringify(probe),now,undefined,inner)[kind].items[0];
          if (!clean) throw Error('item');
          stage='duplicate';
          const duplicate=clean.evidence_url+'|'+candidate.claim_id;
          const sameClaim=clean.evidence_url+'|'+clean.claim.normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim();
          if (seen.has(duplicate) || seen.has(sameClaim) || seen.has(clean.url)) throw Error('duplicate');
          seen.add(duplicate); seen.add(sameClaim); seen.add(clean.url);
          items.push({...clean,editorial:Object.fromEntries(Object.entries(candidate).filter(([k])=>k!=='item'))});
        } catch (error) {
          rejected++;
          issue(issues,kind,stage,index,error,inner);
        }
      }
      if (counts) {
        counts.adopted-=rejected; counts.held+=rejected; counts.reasons.format+=rejected;
      }
      base[kind]={status:rejected?'partial':s.status,items,rejected_count:rejected,aggregate:counts};
    } catch (error) {
      base[kind]={status:'failed',items:[],rejected_count:1,aggregate:null};
      issue(issues,kind,sourceStage,null,error,null,sourceStage==='aggregate' ? s.items.length : null);
    }
  }
  base.schema_version=2;
  return base;
}

// Public exports only. Never log request bodies, signatures, or rejected fields.
const MAX_BYTES = 32768;
const handles = new Set('Reuters ReutersJapan business BloombergJapan NikkeiAsia FT WSJ WSJmarkets federalreserve NewYorkFed USTreasury BOJ_Japan Bank_of_Japan_e MOF_Japan TraderAlpha_ DrJStrategy Pyamatrade piyo_kabu_robo leveredmansion TipsWatch hattori0819 learning_fellow YieldDocket'.toLowerCase().split(' '));
const press = new Set('www.reuters.com www.bloomberg.com www.ft.com www.wsj.com asia.nikkei.com www.nikkei.com www.euronews.com'.split(' '));
const official = new Set('www.treasurydirect.gov treasurydirect.gov auctiondata.treasurydirect.gov fiscaldata.treasury.gov api.fiscaldata.treasury.gov home.treasury.gov www.federalreserve.gov www.newyorkfed.org markets.newyorkfed.org fred.stlouisfed.org www.boj.or.jp www.mof.go.jp www.jsda.or.jp www.sec.gov www.ecb.europa.eu www.bankofengland.co.uk www.bok.or.kr ecos.bok.or.kr'.split(' '));
const limits = {title:180, source:80, url:1024, published_kst:25, event_date:10, claim:600, evidence:600, evidence_url:1024, question:300};
function keys(value, expected) {
  return value !== null && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).sort().join('|') === [...expected].sort().join('|');
}
function timestamp(s) {
  if (typeof s !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+09:00$/.test(s)) throw Error('date');
  const ms = Date.parse(s);
  if (!Number.isFinite(ms) || new Date(ms + 32400000).toISOString().slice(0,19) !== s.slice(0,19)) throw Error('date');
  return ms;
}
function link(s, hosts) {
  const u = new URL(s);
  if (u.protocol !== 'https:' || u.username || u.password || u.port || u.search || u.hash ||
      !hosts.has(u.hostname) || u.pathname === '/' || u.href !== s ||
      /(?:redirect|\/out\/|\/share\/|\/short\/)/i.test(u.pathname)) throw Error('link');
  return u;
}
function item(value, kind, cutoff) {
  if (!keys(value,Object.keys(limits))) throw Error('fields');
  for (const [key,max] of Object.entries(limits)) {
    const s = value[key];
    if (typeof s !== 'string' || !s.trim() || s.length > max || /[\x00-\x1f\x7f<>\u202a-\u202e\u2066-\u2069]/u.test(s)) throw Error('text');
  }
  const published = timestamp(value.published_kst);
  if (published <= cutoff - 86400000 || published > cutoff) throw Error('window');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value.event_date)) throw Error('event');
  timestamp(value.event_date + 'T00:00:00+09:00');
  link(value.evidence_url,official);
  if (kind === 'x') {
    const u = link(value.url,new Set(['x.com']));
    const m = /^\/([A-Za-z0-9_]+)\/status\/([1-9][0-9]{0,24})$/.exec(u.pathname);
    if (!m || !handles.has(m[1].toLowerCase()) || value.source.replace(/^@/,'').toLowerCase() !== m[1].toLowerCase()) throw Error('source');
  } else link(value.url,press);
  return Object.fromEntries(Object.keys(limits).map(k => [k,value[k]]));
}
function validate(raw, now = Date.now()) {
  return validateWire(raw,now);
}
// The browser exports only validate/validatePublic. Neither accepts a collector.
// Only the internal v2 probe uses the last argument, for its one v1 item.
function validateWire(raw, now=Date.now(), issues, probe) {
  if (new TextEncoder().encode(raw).length > MAX_BYTES) throw Error('size');
  const input = JSON.parse(raw);
  if (input.schema_version === 2) return validateV2(input,now,validateWire,issues);
  if (!keys(input,['schema_version','cutoff_kst','x','foreign_press']) || input.schema_version !== 1) throw Error('envelope');
  const cutoff = timestamp(input.cutoff_kst);
  if (!input.cutoff_kst.endsWith('T16:30:00+09:00') || cutoff > now) throw Error('cutoff');
  const result = {schema_version:1,cutoff_kst:input.cutoff_kst};
  for (const [kind,max] of [['x',3],['foreign_press',1]]) {
    const source = input[kind];
    if (!keys(source,['status','items']) || !['ok','partial','failed'].includes(source.status) ||
        !Array.isArray(source.items) || source.items.length > max || (source.status === 'failed' && source.items.length)) {
      result[kind] = {status:'failed',items:[],rejected_count:1}; continue;
    }
    const items = [], seen = new Set();
    let rejected = 0;
    for (const entry of source.items) {
      try {
        const clean = item(entry,kind,cutoff);
        if (seen.has(clean.url)) throw Error('duplicate');
        seen.add(clean.url); items.push(clean);
      } catch (error) {
        rejected++;
        if (probe) probe.code=['fields','text','date','window','event','link','source','duplicate']
          .find(code=>code===error?.message) || 'unknown';
      }
    }
    result[kind] = {status: rejected ? 'partial' : source.status,items,rejected_count:rejected};
  }
  return result;
}
function validatePublic(value, now=Date.now()) {
  if (!value || ![1,2].includes(value.schema_version)) throw Error('public_version');
  const wire={schema_version:value.schema_version,cutoff_kst:value.cutoff_kst};
  const notices={};
  for (const kind of ['x','foreign_press']) {
    const s=value[kind], max=kind==='x'?3:1;
    if (!s || !Array.isArray(s.items) || !Number.isInteger(s.rejected_count || 0) || (s.rejected_count || 0)<0) throw Error('public_source');
    notices[kind]=s.corrections || [];
    if (!Array.isArray(notices[kind]) || notices[kind].length>max) throw Error('notices');
    for (const n of notices[kind]) {
      if (!keys(n,['action','recorded_kst','reason']) || !['replace','withdraw'].includes(n.action) || !['factual','timing','source','duplicate','editorial'].includes(n.reason) || timestamp(n.recorded_kst)<timestamp(value.cutoff_kst) || timestamp(n.recorded_kst)>now) throw Error('notice');
    }
    wire[kind]={status:s.status,items:s.items.map(entry=>{
      if (!keys(entry,[...Object.keys(limits),...(value.schema_version===2?['editorial']:[])])) throw Error('public_item');
      const item=Object.fromEntries(Object.keys(limits).map(k=>[k,entry[k]]));
      return value.schema_version===2?{item,...entry.editorial}:item;
    })};
    if(value.schema_version===2) {
      wire[kind].aggregate=s.aggregate===null?null:structuredClone(s.aggregate);
      const withdrawn=notices[kind].filter(n=>n.action==='withdraw').length;
      if(wire[kind].aggregate) {
        // Validate the remaining items without changing the published review counts.
        wire[kind].aggregate.adopted-=withdrawn;
        wire[kind].aggregate.held+=withdrawn;
        wire[kind].aggregate.reasons.format+=withdrawn;
      }
    }
  }
  const clean=validate(JSON.stringify(wire),now);
  for(const kind of ['x','foreign_press']) {
    if(clean[kind].items.length!==value[kind].items.length || clean[kind].status!==value[kind].status || clean[kind].rejected_count) throw Error('public_items');
    clean[kind].rejected_count=value[kind].rejected_count || 0;
    clean[kind].corrections=notices[kind];
    if(value.schema_version===2) clean[kind].aggregate=value[kind].aggregate;
  }
  if(typeof value.received_at==='string' && Number.isFinite(Date.parse(value.received_at))) clean.received_at=value.received_at;
  return clean;
}

return {validate,validatePublic};
})();
// END GENERATED PUBLIC CONTRACT
// 저녁판 탐색. 텔레그램 본문은 기존 안전 검사를 통과해 그려진 노드만 옮긴다.
// X와 외신은 index.html 안의 정적 원고다. 글 원문, 외부 스크립트, 추가 수집은 없다.
window.EveningDesk = (() => {
  let last = "", selected = "", tab = "", tgDate = "", xPage = "jgb";
  const byId = id => document.getElementById(id);
  const narrow = () => window.matchMedia("(max-width: 760px)").matches;

  function topics(container, list, onPick) {
    const menu = container.querySelector(".side"), opener = menu.querySelector(".opener");
    const next = menu.querySelector(".forward"), report = container.querySelector(".detail");
    const open = yes => {
      menu.classList.toggle("open", yes);
      opener.setAttribute("aria-expanded", String(yes));
    };
    opener.onclick = () => {
      open(!menu.classList.contains("open"));
      if (menu.classList.contains("open")) list.find(a => a.hasAttribute("aria-current"))?.focus();
    };
    menu.onkeydown = e => {
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.key === "Escape" && menu.classList.contains("open")) {
        open(false); opener.focus(); e.preventDefault(); return;
      }
      const i = list.indexOf(e.target);
      if (i < 0) return;
      const j = { ArrowDown: i+1, ArrowUp: i-1, Home: 0, End: list.length-1 }[e.key];
      if (list[j]) { e.preventDefault(); list[j].focus(); }
    };
    menu.onfocusout = e => { if (e.relatedTarget && !menu.contains(e.relatedTarget)) open(false); };
    container.onclick = e => { if (!menu.contains(e.target)) open(false); };
    function choose(i) {
      if (!list[i]) return;
      const nextItem = list[(i+1)%list.length];
      for (const a of list) {
        if (a === list[i]) a.setAttribute("aria-current","true");
        else a.removeAttribute("aria-current");
      }
      opener.replaceChildren(el("small",{},(i+1)+" / "+list.length+"　목록 ▾"), el("strong",{},list[i].dataset.short));
      next.hidden = list.length === 1;
      next.replaceChildren(el("small",{}, i+1===list.length ? "처음으로 →" : "다음 →"),el("strong",{},nextItem.dataset.short));
      if (nextItem.hasAttribute("href")) next.setAttribute("href",nextItem.getAttribute("href"));
      else next.onclick = () => pick((i+1)%list.length);
      open(false);
      onPick(i);
    }
    function pick(i) {
      choose(i);
      (narrow() ? opener : report).focus();
    }
    list.forEach((a,i) => {
      if (!a.hasAttribute("href")) a.onclick = () => pick(i);
      else a.onclick = () => {
        const mobile = narrow();
        open(false);
        if (mobile) opener.focus({preventScroll:true});
        else report.focus({preventScroll:true});
      };
    });
    return choose;
  }

  function telegram(body, date) {
    const sections = [...body.children].filter(a => a.querySelector(".section-heading h2"));
    if (!sections.length) return;
    const labels = sections.map(s => s.querySelector(".section-heading h2").textContent);
    const emptyFirst = !!sections[0].querySelector(".empty-state");
    const nav = el("nav",{class:"list",id:"eve-tg-list","aria-label":"텔레그램 주제"});
    const buttons = (emptyFirst ? ["전체 보기",...labels.slice(1)] : [...labels,"전체 보기"]).map((label,i) => {
      const sub = sections[i]?.querySelector(".section-heading span")?.textContent || "";
      const btn = el("button",{type:"button","data-short":label},el("i",{},String(i+1)),
        el("span",{},el("strong",{},label),sub && sub.length<45 ? el("span",{},sub) : null));
      nav.append(btn); return btn;
    });
    const shell = el("div",{class:"desk tg-desk"},el("div",{class:"side"},
      el("div",{class:"pick"},el("button",{class:"opener",type:"button","aria-controls":"eve-tg-list","aria-expanded":"false"}),
        el("button",{class:"forward",type:"button"})),el("h2",{class:"tg-heading"},"텔레그램 · "+date),nav),
      el("div",{class:"detail",tabindex:"-1"}));
    sections[0].before(el("div",{class:"edition tg-holder"},shell));
    shell.querySelector(".detail").append(...sections);
    const choose = topics(shell,buttons,i => {
      last = date;
      const all = (i === 0 && emptyFirst) || i === sections.length;
      selected = all ? "*" : labels[i];
      sections.forEach((s,n) => { s.hidden = !all && i !== n; });
    });
    const previous = selected === "*" && !emptyFirst ? sections.length : labels.indexOf(selected);
    choose(last === date ? Math.max(0,previous) : 0);
  }

  function actions(root) {
    root.addEventListener("click", e => {
      const control = e.target.closest("button[data-swap],button[data-note]");
      if (!control) return;
      const area = control.closest(".report");
      if (control.hasAttribute("data-swap")) {
        area.dataset.sel = control.dataset.swap;
        area.querySelectorAll("[data-swap]").forEach(b => b.setAttribute("aria-pressed",String(b===control)));
        area.querySelectorAll("[data-view]").forEach(v => { v.hidden = v.dataset.view !== control.dataset.swap; });
      } else {
        area.querySelectorAll("[data-note]").forEach(b => b.setAttribute("aria-pressed",String(b===control)));
        area.querySelectorAll("[data-bond]").forEach(v => { v.hidden = v.dataset.bond !== control.dataset.note; });
      }
    });
  }

  let selectX, listX;
  // Owner-reviewed public export, 2026-12-27. Manual trial; no scheduled delivery yet.
  const initialPublic = {
    schema_version: 1,
    cutoff_kst: "2026-12-27T16:30:00+09:00",
    x: {status: "ok", items: []},
    foreign_press: {status: "partial", items: []}
  };
  let feed = initialPublic, feedState = "연결 확인 중", nextFeedRead = 0;
  const lastGood = {x:{cutoff_kst:initialPublic.cutoff_kst,...initialPublic.x},foreign_press:null};
  let history = [];
  const feedHosts = new Set("x.com www.reuters.com www.bloomberg.com www.ft.com www.wsj.com asia.nikkei.com www.nikkei.com www.euronews.com www.treasurydirect.gov treasurydirect.gov auctiondata.treasurydirect.gov fiscaldata.treasury.gov api.fiscaldata.treasury.gov home.treasury.gov www.federalreserve.gov www.newyorkfed.org markets.newyorkfed.org fred.stlouisfed.org www.boj.or.jp www.mof.go.jp www.jsda.or.jp www.sec.gov www.ecb.europa.eu www.bankofengland.co.uk www.bok.or.kr ecos.bok.or.kr".split(" "));
  function safeFeedLink(value) {
    try { const u = new URL(value); return u.protocol === "https:" && feedHosts.has(u.hostname) &&
      !u.username && !u.password && !u.port && !u.search && !u.hash && u.pathname !== "/" && u.href === value; }
    catch { return false; }
  }
  function validSource(value) {
    if (!value || !["ok","partial","failed"].includes(value.status) || !Array.isArray(value.items) || value.items.length > 3 ||
        !Number.isInteger(value.rejected_count || 0) || (value.rejected_count || 0) < 0) return false;
    return value.items.every(item => item && ["title","source","url","published_kst","event_date","claim","evidence","evidence_url","question"].every(key =>
      typeof item[key] === "string" && item[key].length <= 1024 && !/[\x00-\x1f\x7f<>]/.test(item[key])) && safeFeedLink(item.url) && safeFeedLink(item.evidence_url));
  }
  function validCutoff(value) {
    return typeof value === "string" && /^\d{4}-\d{2}-\d{2}T16:30:00\+09:00$/.test(value) &&
      Number.isFinite(Date.parse(value)) && Date.parse(value) <= Date.now();
  }
  function publicEdition(value) { return EveningFeedContract.validatePublic(value); }
  let requestSerial=0, appliedSerial=0, appliedRevision=0;
  async function readFeed() {
    if (Date.now() < nextFeedRead) return;
    nextFeedRead = Date.now() + 60000;
    const serial=++requestSerial;
    try {
      const response = await fetch("https://macro-evening-feed.pages.dev/v1/public/latest?history=1", {credentials:"omit",cache:"no-store",signal:AbortSignal.timeout(10000)});
      if (!response.ok) throw Error(response.status === 404 ? "missing" : "unavailable");
      const reader = response.body.getReader(), chunks = []; let size = 0;
      while (true) {
        const part = await reader.read(); if (part.done) break;
        size += part.value.length;
        if (size > 262144) { await reader.cancel(); throw Error("size"); }
        chunks.push(part.value);
      }
      const bytes = new Uint8Array(size); let offset = 0;
      for (const chunk of chunks) { bytes.set(chunk,offset); offset += chunk.length; }
      const result = JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes)), latest = result.latest;
      const revision=result.revision || 0;
      if(!Number.isSafeInteger(revision) || revision<appliedRevision) throw Error("revision");
      if (!latest || !validCutoff(latest.cutoff_kst) || latest.cutoff_kst < feed.cutoff_kst) throw Error("date");
      const updated = publicEdition(latest);
      const nextGood={x:null,foreign_press:null}, nextHistory=[];
      for (const source of ["x","foreign_press"]) {
        const good = result.last_good?.[source];
        if(good && (!validCutoff(good.cutoff_kst) || good.cutoff_kst>latest.cutoff_kst || good.status!=="ok")) throw Error("last_good");
        if (good && validCutoff(good.cutoff_kst) && good.cutoff_kst <= latest.cutoff_kst && good.status === "ok") {
          const probe={schema_version:good.schema_version || 1,cutoff_kst:good.cutoff_kst,x:{status:"partial",items:[]},foreign_press:{status:"partial",items:[]}};
          if(probe.schema_version===2) for(const k of ["x","foreign_press"]) probe[k].aggregate=null;
          probe[source]=good;
          nextGood[source]={cutoff_kst:good.cutoff_kst,...publicEdition(probe)[source]};
        } else nextGood[source]=null;
      }
      if (typeof latest.received_at === "string" && Number.isFinite(Date.parse(latest.received_at))) updated.received_at = latest.received_at;
      for(const old of (Array.isArray(result.history)?result.history:[]).slice(0,7)) {
        try { const clean=publicEdition(old); if(clean.cutoff_kst<updated.cutoff_kst && !nextHistory.some(e=>e.cutoff_kst===clean.cutoff_kst)) nextHistory.push(clean); } catch {}
      }
      if(serial<appliedSerial || updated.cutoff_kst<feed.cutoff_kst) return;
      feed=updated; Object.assign(lastGood,nextGood); history=nextHistory; appliedSerial=serial; appliedRevision=revision;
      feedState = "클라우드 수신 확인";
    } catch (error) { if(serial<appliedSerial) return; feedState = error.message === "missing" ? "공개 자료 미도착 — 마지막 확인본 유지" : "수신 확인 실패 — 마지막 확인본 유지"; }
    const reader = byId("edition-reads");
    if (reader && !reader.hidden && ["x","press"].includes(tab)) publicStatus(reader,tab === "x" ? "x" : "foreign_press");
  }
  function publicStatus(reader, source) {
    let box = byId("grok-public-status");
    if (!box) {
      box = el("section", {id:"grok-public-status", class:"public-feed", "aria-label":"수집 공개본 상태"});
      reader.prepend(box);
    }
    const record = feed[source];
    const cutoff = feed.cutoff_kst;
    const overdue = Date.now() > Date.parse(cutoff) + 86400000;
    const label = source === "x" ? "X" : "외신";
    const status = record.status==="failed" && record.rejected_count ? "수신 형식 오류" : {ok:"정상",partial:"일부 자료만 확인",failed:"수집 실패"}[record.status];
    const previous = lastGood[source];
    const reception=feedState === "클라우드 수신 확인" ? "" : feedState;
    const reasonNames={content:"내용 보류",access:"접근 제한",source:"출처 경계",timing:"시점 미충족",duplicate:"중복",format:"형식 거부"};
    const correctionNames={factual:"사실 정정",timing:"시점",source:"출처",duplicate:"중복",editorial:"편집 판단"};
    const withdrawals=(record.corrections || []).filter(c=>c.action==="withdraw");
    const reasons=record.aggregate ? Object.entries(record.aggregate.reasons).filter(([,n])=>n).map(([k,n])=>reasonNames[k]+" "+n).join(" · ") : "";
    const known=record.aggregate ? ["queried","reviewed","held"].filter(k=>record.aggregate[k]>0).map(k=>({queried:"조회",reviewed:"심사",held:"보류"}[k])+" "+record.aggregate[k]).join(" · ") : "";
    const aggregateLine=record.status==="failed" ? "전체 조회·심사 미확인"+(known?" · 실패 전 확인분: "+known:"") : record.aggregate ? "조회 "+record.aggregate.queried+" · 심사 "+record.aggregate.reviewed+" · 최초 채택 "+record.aggregate.adopted+" · 보류 "+record.aggregate.held : "조회·심사·보류 집계 미확인";
    box.replaceChildren(
      el("h2",{},label+" · "+(reception?"수신 미확인 · 마지막 자료":status)+(record.status==="failed"?"":withdrawals.length?" · 현재 게시 "+record.items.length+"건":" · 채택 "+record.items.length+"건")),
      el("p",{class:"feed-dates"},(reception?"확인된 마감 ":"최신 ")+cutoff.slice(0,10)+" 16:30 · 마지막 정상 "+(previous?previous.cutoff_kst.slice(0,10):record.status==="ok"?cutoff.slice(0,10):"미확인")),
      el("p",{class:"feed-receipt"},reception),
      el("p",{},(feed.schema_version===2?"자동 심사":"이전 형식 · 심사 방식 미확인")+" · "+(reasons || (record.status==="failed"?"수집 완료 여부 미확인":record.status==="partial"?"일부 범위 미확인":record.aggregate?"제한 사유 없음":"제한 사유 미확인"))),
      el("p",{},record.status==="failed"?aggregateLine:record.aggregate?.held?"보류 "+record.aggregate.held+"건":record.status==="ok" && record.aggregate?.queried===0?"후보 없음":""),
      el("p",{},record.rejected_count?"형식 거부 "+record.rejected_count+"건":""),
      el("p",{},withdrawals.length?"철회 "+withdrawals.length+"건 · "+withdrawals.map(c=>correctionNames[c.reason]).join(" · "):""),
      el("p",{},(record.corrections || []).filter(c=>c.action==="replace").map(c=>"정정 · "+c.recorded_kst).join(" · ")),
      el("details",{},el("summary",{},"집계·수신·검증 안내"),
        el("p",{},aggregateLine+" — 확인된 검색 표본이며 전체 보도를 뜻하지 않습니다."),
        el("p",{},feedState+(overdue?" · 다음 마감 자료 미도착":"")),
        el("p",{},"수신부는 형식과 통과 확인을 검사합니다. 내용의 사실성을 보증하지 않습니다. 실패는 정상 공백으로 판단하지 않음."),
        el("p",{},feed.received_at && Date.parse(feed.received_at)-Date.parse(cutoff)>3600000?"지연 수신 · 원래 마감 날짜 유지":""))
    );
    function articles(items, date) {
      const ordered=items.slice().sort((a,b)=>(a.editorial?.event_id || "").localeCompare(b.editorial?.event_id || "") || a.published_kst.localeCompare(b.published_kst));
      let event=null;
      for (const item of ordered) {
        if (item.editorial && event!==item.editorial.event_id) {
          event=item.editorial.event_id;
          box.append(el("h3",{},"같은 사건 · " + item.event_date));
        }
        box.append(el("details",{},el("summary",{},item.title+(item.editorial?.access==="headline_only"?" · 원문 미열람":"")),
        el("p",{},date + " · " + item.source + " · 게시 " + item.published_kst + " · 사건 " + item.event_date),
        el("p",{},"출처의 주장·해석: " + item.claim),el("p",{},"공식 근거: " + item.evidence),
        el("p",{},item.editorial ? "사건 " + item.editorial.event_id + " · 근거 공표 " + item.editorial.evidence_published_kst + " · 데이터 기준일 " + item.editorial.data_date + " · " + item.editorial.locator : ""),
        el("p",{},item.editorial ? (item.editorial.phase==="before_release" ? "발표 전 게시" : "발표 후 게시") + (item.editorial.followup_of ? " · " + item.editorial.followup_of + " 사건의 후속 확인" : "") : ""),
        el("p",{},item.editorial ? {new_calculation:"새 계산",new_evidence:"새 근거",different_interpretation:"다른 해석"}[item.editorial.contribution] : ""),
        el("p",{},item.editorial?.access==="headline_only" ? "기사 원문 미열람 · 위 공식 근거 설명은 편집자 설명이며 기사 본문 요약이 아닙니다." : ""),
        el("a",{href:item.url,rel:"noopener noreferrer",target:"_blank"},"원문")," · ",
        el("a",{href:item.evidence_url,rel:"noopener noreferrer",target:"_blank"},"공식 근거 원문"),
        el("p",{},"판단할 질문: " + item.question)));
      }
    }
    articles(record.items,cutoff.slice(0,10));
    if (record.status !== "ok" && previous && previous.cutoff_kst < cutoff) {
      box.append(el("h3",{},"마지막 정상판 · " + previous.cutoff_kst.slice(0,10)),
        el("p",{},previous.items.length ? "해당 날짜에 공개한 자료" : previous.corrections?.some(c=>c.action==="withdraw") ? "공개했던 자료 전부 철회" : "당시 정상 0건"));
      articles(previous.items,previous.cutoff_kst.slice(0,10));
      box.append(el("p",{},(previous.corrections || []).map(c=>(c.action==="withdraw" ? "철회" : "정정")+" · "+correctionNames[c.reason]+" · "+c.recorded_kst).join(" / ")));
    }
    for (const old of history.filter(e=>e.cutoff_kst<cutoff && (record.status==="ok" || e.cutoff_kst!==lastGood[source]?.cutoff_kst) && (e[source].items.length || e[source].corrections?.length))) {
      box.append(el("h3",{},"이전 공개판 · " + old.cutoff_kst.slice(0,10)));
      box.append(el("p",{},(old[source].corrections || []).map(c=>(c.action==="withdraw" ? "철회" : "정정")+" · "+correctionNames[c.reason]+" · "+c.recorded_kst).join(" / ")));
      articles(old[source].items,old.cutoff_kst.slice(0,10));
    }
    box.append(el("p",{class:"feed-examples"},"아래 사례 모음은 수동 편집한 과거 참고 자료입니다. 마지막 정상 수집판과 다릅니다."));
    if (record.items.length>1 && feed.schema_version===1) {
      const table = el("table",{},el("caption",{},"출처 비교 · 주장과 근거"),
        el("thead",{},el("tr",{},...["출처","주장·해석","공식 근거"].map(x=>el("th",{scope:"col"},x)))));
      table.append(el("tbody",{},...record.items.map(i=>el("tr",{},el("td",{},i.source),el("td",{},i.claim),el("td",{},i.evidence)))));
      box.append(table,el("h3",{},"게시·사건 타임라인"),el("ol",{},...record.items.slice().sort((a,b)=>a.published_kst.localeCompare(b.published_kst)).map(i=>
        el("li",{},i.published_kst + " 게시 · 사건 " + i.event_date + " · " + i.title))));
    }
  }
  function setView(view,arg,archive) {
    const nav = byId("edition-nav"), reader = byId("edition-reads");
    if (!nav || !reader) return null;
    nav.hidden = view !== "evening" || !!archive;
    reader.hidden = true;
    if (nav.hidden) return null;
    const path = arg.split("/");
    tab = path[0] === "x" ? "x" : path[0] === "press" ? "press" : "telegram";
    if (!selectX) {
      const desk = byId("edition-x");
      listX = [...desk.querySelectorAll(".list [data-topic]")];
      selectX = topics(desk,listX,i => {
        xPage = listX[i].dataset.topic;
        desk.querySelectorAll("[data-article]").forEach(a => { a.hidden = a.dataset.article!==xPage; });
      });
      actions(reader);
    }
    let want = arg;
    if (tab==="telegram") {
      if (path[0]==="telegram") want = path[1] || "";
      tgDate = /^\d{4}-\d{2}-\d{2}$/.test(want) ? "/"+want : "";
    } else {
      reader.hidden=false;
      publicStatus(reader, tab === "x" ? "x" : "foreign_press");
      readFeed();
      byId("edition-x").hidden = tab!=="x";
      byId("edition-press").hidden = tab!=="press";
      if (tab==="x") {
        const key = path[1]==="day" ? path[2] : path[1];
        selectX(Math.max(0,listX.findIndex(t=>t.dataset.topic===key)));
      }
    }
    for(const a of nav.querySelectorAll("[data-source]")) {
      const t = a.dataset.source;
      if (t==="telegram") a.setAttribute("href","#evening"+tgDate);
      if (t==="x") a.setAttribute("href","#evening/x/"+xPage);
      if (t===tab) a.setAttribute("aria-current","page"); else a.removeAttribute("aria-current");
    }
    byId("edition-status").textContent =
      tab==="x" ? "사례 모음 · 2026년 10~12월 · 수동 갱신" :
      tab==="press" ? "지난 기사 다시 읽기 · 외신 제목과 발행사 공시 대조" :
      byId("view-description").textContent;
    return { telegram:tab==="telegram", want };
  }
  setInterval(() => {
    const reader = byId("edition-reads");
    if (reader && !reader.hidden && ["x","press"].includes(tab)) readFeed();
  },60000);
  return {setView,telegram};
})();
