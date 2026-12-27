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
  async function readFeed() {
    if (Date.now() < nextFeedRead) return;
    nextFeedRead = Date.now() + 60000;
    try {
      const response = await fetch("https://macro-evening-feed.pages.dev/v1/public/latest", {credentials:"omit",cache:"no-store",signal:AbortSignal.timeout(10000)});
      if (!response.ok) throw Error(response.status === 404 ? "missing" : "unavailable");
      const reader = response.body.getReader(), chunks = []; let size = 0;
      while (true) {
        const part = await reader.read(); if (part.done) break;
        size += part.value.length;
        if (size > 65536) { await reader.cancel(); throw Error("size"); }
        chunks.push(part.value);
      }
      const bytes = new Uint8Array(size); let offset = 0;
      for (const chunk of chunks) { bytes.set(chunk,offset); offset += chunk.length; }
      const result = JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes)), latest = result.latest;
      if (!latest || latest.schema_version !== 1 || !validCutoff(latest.cutoff_kst) || latest.cutoff_kst < feed.cutoff_kst) throw Error("date");
      const updated = {schema_version:1,cutoff_kst:latest.cutoff_kst};
      for (const source of ["x","foreign_press"]) {
        updated[source] = validSource(latest[source]) ? latest[source] : {status:"failed",items:[],rejected_count:1};
        const good = result.last_good?.[source];
        if (good && validCutoff(good.cutoff_kst) && good.cutoff_kst <= latest.cutoff_kst && good.status === "ok" && validSource(good) &&
            (!lastGood[source] || good.cutoff_kst >= lastGood[source].cutoff_kst)) lastGood[source] = good;
      }
      if (typeof latest.received_at === "string" && Number.isFinite(Date.parse(latest.received_at))) updated.received_at = latest.received_at;
      feed = updated;
      feedState = "클라우드 수신 확인";
    } catch (error) { feedState = error.message === "missing" ? "공개 자료 미도착 — 마지막 확인본 유지" : "수신 확인 실패 — 마지막 확인본 유지"; }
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
    const status = {ok:"정상",partial:"일부 접근 제한·검증 제외",failed:"수집 실패"}[record.status];
    box.replaceChildren(
      el("h2", {}, "검토 통과 공개본 · " + cutoff.slice(0,10)),
      el("p", {}, "마감 16:30 KST · " + (cutoff === initialPublic.cutoff_kst ? "수동 시험" : "검토 통과 수집본") + " · " + feedState),
      el("p", {}, feed.received_at && cutoff !== initialPublic.cutoff_kst && Date.parse(feed.received_at) - Date.parse(cutoff) > 3600000 ?
        "지연 수신 · 마감 한 시간 뒤 도착. 원래 마감 날짜를 유지합니다." : ""),
      el("p", {}, label + " · " + status + " " + record.items.length + "건" +
        (record.status !== "ok" ? " — 정상 공백으로 판단하지 않음" : record.items.length ? "" : " — 공개할 항목 없음")),
      el("p", {}, record.rejected_count ? "반영하지 않은 항목 " + record.rejected_count + "건 · 별도 검토 필요" : ""),
      el("p", {}, overdue ? "다음 마감 자료 미도착 · 마지막 확인본의 날짜와 상태를 유지합니다." :
        (cutoff === initialPublic.cutoff_kst ? "다음 수신 대기 · 이 자료는 예약 실행 결과가 아닙니다." : "다음 마감 수신 대기")),
      el("p", {}, "아래는 이전 날짜의 참고 사례입니다. 오늘 수집 결과와 구분해 읽어 주세요.")
    );
    function articles(items, date) {
      for (const item of items) box.append(el("details",{},el("summary",{},item.title),
        el("p",{},date + " · " + item.source + " · 게시 " + item.published_kst + " · 사건 " + item.event_date),
        el("p",{},"출처의 주장·해석: " + item.claim),el("p",{},"공식 근거: " + item.evidence),
        el("a",{href:item.url,rel:"noopener noreferrer",target:"_blank"},"원문")," · ",
        el("a",{href:item.evidence_url,rel:"noopener noreferrer",target:"_blank"},"공식 근거 원문"),
        el("p",{},"판단할 질문: " + item.question)));
    }
    articles(record.items,cutoff.slice(0,10));
    const previous = lastGood[source];
    if (record.status !== "ok" && previous && previous.cutoff_kst < cutoff) {
      box.append(el("h3",{},"마지막 정상판 · " + previous.cutoff_kst.slice(0,10)),
        el("p",{},previous.items.length ? "아래 항목은 해당 날짜의 자료입니다." : "당시 정상 0건"));
      articles(previous.items,previous.cutoff_kst.slice(0,10));
    }
    if (record.items.length) {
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
