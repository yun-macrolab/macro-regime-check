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
  return {setView,telegram};
})();
