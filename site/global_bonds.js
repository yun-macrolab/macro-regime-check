/* 해외 채권 화면 (2026-12-26) — global_bonds_data.js의 자료를 그린다. 자동 갱신이 아니라 원문과 대조해 손으로 올린 것이다.
     #evening            최신 판 위에 요약 한 칸
     #evening/<날짜>     지난 판 — 그 날짜까지 올라온 항목만. 없으면 칸째 없다
     #evening/global     전용 화면. 뒤에 /<항목 id>가 붙으면 그 항목으로 내려간다
   index.html의 applyView()가 setView(화면, 뒤에 붙은 값)를 부르고, 전용 화면이면 true를 돌려받아 저녁판 자리를 감춘다.
   글자는 el()의 텍스트 노드로만 넣는다. 바깥 요청은 없다 — 바깥으로 나가는 것은 읽는 사람이 누르는 https 링크뿐이다. */
"use strict";
window.GlobalBonds = (() => {
  const HOME = "#evening/global", DAY = /^\d{4}-\d{2}-\d{2}$/, DOW = "일월화수목금토";
  const book = () => window.GLOBAL_BONDS || { entries: [], analysts: [] };
  const comma = n => String(Math.abs(n)).replace(/\B(?=(\d{3})+$)/g, ",");
  const change = r => (r.to === r.from ? "그대로" : (r.to > r.from ? "+" : "−") + comma(r.to - r.from));
  const percent = r => (r.to === r.from ? "" : (r.to > r.from ? "+" : "−") + Math.abs((r.to / r.from - 1) * 100).toFixed(1) + "%");
  const md = d => `${d}(${DOW[new Date(d + "T00:00:00Z").getUTCDay()]})`;
  const time = (d, text) => el("time", { datetime: d }, text || d);

  function out(url, text) {                                               // 바깥 링크는 여기서만 — https가 아니면 글자만 남긴다
    return /^https:\/\/[^\s"'<>]+$/.test(url)
      ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text, el("span", { class: "sr" }, " (새 창)")) : el("span", {}, text);
  }
  // 보는 판에 보여도 되는 항목 — 지난 판이면 그 날짜까지 이 사이트에 올라온 것만
  const visible = day => book().entries.filter(e => !day || e.posted <= day);

  // ---------- 저녁판 위의 요약 ----------
  function brief(e) {
    return el("section", { class: "gb-brief", "aria-labelledby": "gb-brief-title" },
      el("div", { class: "gb-brief-head" }, el("p", {}, el("strong", {}, "해외 채권"), " 공식 발표를 원문과 대조해 따로 올립니다. 자동 갱신이 아닙니다."),
        el("p", {}, `${e.market} · 공표 `, time(e.published), " · 확인 ", time(e.posted))),
      el("h2", { id: "gb-brief-title" }, el("a", { href: `${HOME}/${e.id}` }, e.title)),
      el("p", { class: "gb-unit" }, `${e.measure}, ${e.unit} · ${e.base} → ${e.target}`),
      el("dl", { class: "gb-figures" }, ...e.rows.filter(r => r.brief).map(r => el("div", {}, el("dt", {}, r.name),
        el("dd", {}, el("span", { class: "gb-from" }, comma(r.from), el("span", { class: "sr" }, "에서")), el("span", { "aria-hidden": "true" }, " → "),
          el("strong", {}, comma(r.to)), el("small", { class: r.to === r.from ? "gb-same" : "" }, change(r)))))),
      el("p", { class: "gb-go" }, el("a", { class: "gb-more", href: `${HOME}/${e.id}` }, "만기별 비교와 해석 보기"), out(e.proof[0].url, `원문: ${e.proof[0].by}`)));
  }

  // ---------- 전용 화면 ----------
  function table(e) {
    const most = Math.max(...e.rows.filter(r => !r.total).map(r => Math.max(r.from, r.to)));
    const bar = (cls, v) => el("span", { class: "gb-bar " + cls, style: `width:${(v / most * 100).toFixed(1)}%` });
    return el("table", { class: "gb-table" },
      el("caption", {}, `만기별 ${e.measure} (${e.unit})`),
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "남은 만기"),
        el("th", { scope: "col" }, el("span", { class: "gb-key gb-old", "aria-hidden": "true" }), e.base.replace(" ", "\n")),
        el("th", { scope: "col" }, el("span", { class: "gb-key gb-new", "aria-hidden": "true" }), e.target.replace(" ", "\n")), el("th", { scope: "col" }, "변화"))),
      el("tbody", {}, ...e.rows.map(r => el("tr", { class: r.total ? "gb-total" : r.to === r.from ? "gb-flat" : "" },
        el("th", { scope: "row" }, r.name, r.total ? null : el("span", { class: "gb-bars", "aria-hidden": "true" }, bar("gb-old", r.from), bar("gb-new", r.to))),
        el("td", {}, comma(r.from)), el("td", {}, el("strong", {}, comma(r.to))),
        el("td", {}, change(r), percent(r) ? el("small", {}, percent(r)) : null)))));
  }
  function entry(e) {
    const k = e.korea;
    return el("article", { class: "gb-entry", id: "gb-" + e.id, "aria-labelledby": `gb-${e.id}-title` },
      el("header", {}, el("p", { class: "gb-kicker" }, `${e.market} · 공식 발표`), el("h2", { id: `gb-${e.id}-title` }, e.title), el("p", { class: "gb-lead" }, e.lead),
        el("dl", { class: "gb-dates" }, ...[["공표", time(e.published)], ["대상 기간", e.target], ["비교 기간", e.base], ["원문과 대조한 날", time(e.posted)]]
          .map(([a, b]) => el("div", {}, el("dt", {}, a), el("dd", {}, b))))),
      el("div", { class: "gb-cols" },
        el("div", {}, table(e), el("p", { class: "gb-small" }, e.note),
          el("h3", {}, "숫자를 확인한 곳"),
          el("ul", { class: "gb-proof" }, ...e.proof.map(p => el("li", {}, out(p.url, p.by), el("span", {}, p.text))))),
        el("div", {}, el("h3", {}, "해석과 반론"),
          ...e.readings.map(r => el("div", { class: "gb-reading" }, el("p", { class: "gb-claim" }, r.claim), el("p", {}, r.reply), r.url ? el("p", { class: "gb-small" }, out(r.url, r.by)) : null)),
          el("h3", {}, "다음에 확인할 지표"),
          el("ol", { class: "gb-next" }, ...e.next.map(n => el("li", {}, time(n.date, md(n.date)), el("div", {}, el("p", {}, n.text), el("p", { class: "gb-small" }, out(n.url, n.by)))))))),
      k ? el("div", { class: "gb-korea" }, el("h3", {}, "한국 국고채로 이어 보면"), el("p", { class: "gb-question" }, k.question), el("p", {}, k.test),
        el("p", { class: "gb-small" }, k.caveat),
        el("p", { class: "gb-result" }, el("strong", {}, "결과"), " ", k.result || `관찰 예정. 첫 관찰은 ${md(k.due)} 입찰부터`),
        el("p", { class: "gb-small" }, el("a", { href: "#korea" }, "한국 금리·커브 화면"))) : null);
  }
  // X 글의 질문을 공식 통계로 다시 계산한 것 — 답과 숫자는 펼쳐 두고 식과 출처는 접어 둔다
  function checks(rows) {
    return rows.length ? el("section", { class: "gb-checks", "aria-labelledby": "gb-checks-title" },
      el("h2", { id: "gb-checks-title" }, "X에서 나온 질문, 공식 통계로 다시 계산"),
      el("p", { class: "gb-small" }, "글을 쓴 계정을 보증하거나 추천하지 않습니다. 계정의 전망은 다루지 않고, 확인할 수 있는 숫자만 다시 계산했습니다."),
      ...rows.map(c => el("article", { id: "gb-" + c.id }, el("div", {}, el("h3", {}, c.question), el("p", {}, c.answer),
        el("details", {}, el("summary", {}, "계산과 출처 펼치기"), el("ul", {}, ...c.calc.map(t => el("li", {}, t))),
          el("p", { class: "gb-small" }, ...c.sources.flatMap((s, i) => [i ? " · " : "", out(s.url, s.by)]), " · 대조 ", time(c.posted)))),
      el("div", {}, el("dl", { class: "gb-tally" }, ...c.figures.map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v, el("small", {}, " " + c.unit))))),
        el("p", { class: "gb-small" }, out(c.x.url, "X @" + c.x.handle), ` ${c.x.what} · `, time(c.x.date)))))) : null;
  }
  // 한 발표를 두 매체가 다르게 읽은 예
  function twoViews(v) {
    return el("section", { class: "gb-views", id: "gb-" + v.id, "aria-labelledby": `gb-${v.id}-title` },
      el("h2", { id: `gb-${v.id}-title` }, v.title), el("p", {}, v.lead),
      el("div", { class: "gb-sides" }, ...v.sides.map(s => el("div", {}, el("h3", {}, s.who), el("p", { class: "gb-claim" }, s.focus), el("p", {}, s.check),
        el("p", { class: "gb-small" }, out(s.src, s.by), " · ", out(s.url, "X 글"), " ", time(s.at.replace(" ", "T") + "+09:00", s.at))))),
      el("p", {}, v.both), el("p", { class: "gb-small" }, v.note));
  }
  function analysts(rows) {
    return rows.length ? el("section", { class: "gb-analysts", "aria-labelledby": "gb-analysts-title" },
      el("h2", { id: "gb-analysts-title" }, "참고할 분석"),
      el("p", { class: "gb-small" }, "저자 소개와 실제 글을 대조한 것만 싣습니다. 추천이나 순위가 아니고, 전망이 맞았는지는 평가하지 않았습니다. 요지는 AI(Claude)가 글을 읽고 썼습니다."),
      ...rows.map(a => el("article", {}, el("div", {}, el("h3", {}, a.name), el("p", {}, a.who), el("p", { class: "gb-small" }, out(a.whoUrl, a.whoBy))),
        el("div", {}, el("p", { class: "gb-claim" }, a.topic), el("p", {}, a.gist), el("p", {}, a.use),
          el("p", { class: "gb-small" }, out(a.url, a.by), " · ", time(a.date), " · ", out("https://x.com/" + a.x, "X @" + a.x), " · 확인 ", time(a.checked)))))) : null;
  }
  function page() {
    return [el("p", { class: "gb-back" }, el("a", { href: "#evening" }, "← 저녁판으로")),
      ...book().entries.map(entry), checks(book().checks || []), ...(book().views || []).map(twoViews), analysts(book().analysts),
      el("p", { class: "gb-small gb-foot" }, "공개 원문을 AI(Claude)로 대조하고 정리해 올리는 화면입니다. 틀릴 수 있으니 원문에서 확인해 주세요. 저녁판의 자동 수집과 따로 고치며 실시간 정보가 아닙니다. " +
        "매입 예정액은 실제 매입액이 아니고, 투자 권유나 금리 전망이 아닙니다. 일본은행을 비롯한 각 기관과 매체, 저자, 계정은 이 사이트와 관계가 없습니다.")].filter(Boolean);
  }

  // 전용 화면을 그렸으면 true. 여기서 난 예외가 다른 화면을 막지 않게 삼킨다
  function setView(view, arg) {
    const wrap = document.getElementById("global-bonds-wrap");
    if (!wrap) return false;
    try {
      const [head, id] = String(arg || "").split("/"), full = view === "evening" && head === "global";
      const shown = view !== "evening" ? [] : full ? page() : visible(DAY.test(arg) ? arg : "").slice(0, 1).map(brief);
      wrap.replaceChildren(...shown);
      wrap.hidden = !shown.length;
      if (full && id && id !== (book().entries[0] || {}).id)               // 맨 앞 항목은 이미 맨 위에 있다. hashchange가 맨 위로 올린 뒤에 내려간다
        setTimeout(() => document.getElementById("gb-" + id)?.scrollIntoView({ block: "start" }), 0);
      return full;
    } catch (e) {
      wrap.replaceChildren();
      wrap.hidden = true;
      return false;
    }
  }
  return { setView, TITLE: "해외 채권 · 공식 발표로 읽기", ABOUT: "해외 국채 발표에서 달라진 숫자와 엇갈리는 해석, 다음에 확인할 일정을 원문과 함께 봅니다." };
})();
