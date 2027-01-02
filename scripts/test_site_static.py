"""화면(site/)의 정적 검사 — 브라우저 없이 글자만 본다. 네트워크 불필요."""
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


class PageTest(unittest.TestCase):
    def setUp(self):
        self.page = read("site", "index.html")
        self.css = read("site", "dashboard.css")

    def test_styles_live_in_the_stylesheet_only(self):
        self.assertIn('href="dashboard.css"', self.page)
        self.assertNotIn("<style", self.page)

    def test_only_fonts_come_from_outside(self):
        hosts = set(re.findall(r'<(?:link|script)\b[^>]*?(?:href|src)="https?://([^/"]+)', self.page))
        self.assertEqual(hosts, {"fonts.googleapis.com", "fonts.gstatic.com"})
        self.assertFalse(re.search(r'<script\b[^>]*\bsrc="(?:https?:)?//', self.page))   # 스크립트는 저장소의 것만

    def test_status_line_sits_outside_the_first_screen_box(self):
        # 수신 상태·안내는 다른 화면에서도, 공개본을 못 읽었을 때도 보여야 한다
        bridge = self.page.index('<div id="bridge"')
        for mark in ('<div id="status"', '<p id="notice"'):
            self.assertLess(self.page.index(mark), bridge, mark)     # 첫 화면 상자가 열리기 전에 나온다

    def test_tape_carries_no_channel_numbers(self):
        # 국고채 참고 자료(채널 글)의 숫자는 고지가 함께 보이는 절에서만 나간다
        start = self.page.index("function renderTape(")
        body = self.page[start:self.page.index("\nfunction ", start + 1)]
        for tok in ("latest", "tenor", "국고"):
            self.assertNotIn(tok, body)
        self.assertRegex(self.page, r"renderTape\([^,()]*(?:\([^()]*\))?[^,()]*, charts\)")

    def test_tape_skips_values_that_need_a_notice(self):
        # Moody's Baa−10년(2026-10-30 공개 — 회색 지대)은 고지가 함께 보이는 카드에서만: 띠는 그 규칙을 통째로 건너뛴다
        skip = re.search(r"const TAPE_SKIP = new Set\(\[([^\]]*)\]\);", self.page)
        self.assertIsNotNone(skip)
        self.assertIn('"credit_spread"', skip.group(1))
        start = self.page.index("function renderTape(")
        body = self.page[start:self.page.index("\nfunction ", start + 1)]
        loop = body[body.index("for (const r of"):]
        self.assertRegex(loop[:loop.index("items.push(")], r"if \(!r \|\| TAPE_SKIP\.has\(r\.key\)\) continue;")

    def test_source_section_matches_the_licence_decision(self):
        # '출처와 자료 상태'의 '싣지 않는 것' — ICE 값·S&P 값은 남고, Moody's·Nasdaq 정수 낙폭 %는 2026-10-30부터 싣는다
        start = self.page.index("<h3>싣지 않는 것</h3>")
        block = self.page[start:self.page.index("</article>", start)]
        for word in ("ICE BofA", "S&amp;P 500의 값·수익률·13주 변화 %", "낙폭 시계열", "EBP", "CMDI"):
            self.assertIn(word, block)
        self.assertNotIn("Moody", block)
        self.assertNotIn("낙폭 %는", block)
        source = self.page[self.page.index("<h3>미국 공개 자료 (FRED 경유)</h3>"):start]
        for word in ("Copyrighted: Citation Required", "Moody's 고지", "정수 낙폭 %", "민간 지수 3개"):
            self.assertIn(word, source)
        # 시리즈 상태 목록은 처음부터 펼쳐져 있다 — 제목에 '(펼쳐 보기)'를 달지 않는다(누르면 오히려 접혔다)
        self.assertIn('<details open>\n    <summary id="health-summary">', self.page)
        self.assertNotIn("펼쳐 보기", self.page)

    def test_motion_and_shortcuts_can_be_turned_off(self):
        self.assertIn('id="motion-toggle"', self.page)
        self.assertIn('id="keys-toggle"', self.page)
        self.assertIn('html[data-motion="off"]', self.css)
        self.assertIn("ev.repeat", self.page)                     # 키를 누르고 있어도 화면이 계속 넘어가지 않는다
        self.assertIn("ev.isComposing", self.page)                # 한글 조합 중에는 단축키로 보지 않는다

    def test_print_shows_lines_that_were_never_scrolled_into_view(self):
        block = self.css[self.css.index("@media print"):]
        self.assertIn("stroke-dasharray: none", block)

    def test_evening_and_notes_screens_are_wired(self):
        for view, key, script, style in (("evening", "8", "evening.js", "evening.css"), ("notes", "9", "notes.js", "notes.css")):
            self.assertIn(f'data-view="{view}" aria-keyshortcuts="{key}"', self.page)
            self.assertIn(f'<section id="{view}-wrap" hidden', self.page)
            self.assertIn(f'<script src="{script}"></script>', self.page)
            self.assertIn(f'href="{style}"', self.page)
            self.assertTrue(os.path.getsize(os.path.join(REPO, "site", script)) > 2000, script)   # 뼈대가 아니라 구현
        self.assertEqual(self.page.count("/^[1-9]$/"), 2)        # 명령줄과 숫자 키 둘 다 1~9
        self.assertIn("숫자 키 1~9로도 바꿉니다", self.page)     # 첫 화면 안내도 같은 범위(키 8·9를 더할 때 안내가 1~7로 남았었다)
        self.assertNotIn("1~7", self.page)

    def test_every_loaded_file_is_linked_and_every_script_exists(self):
        # 화면이 읽는 자료 파일은 꼬리말의 '원자료'에서도 열 수 있고, 싣는 스크립트는 site/에 실제로 있다
        loaded = set(re.findall(r'getJson\("(data/[\w.-]+\.json)"\)', self.page))
        self.assertGreaterEqual(len(loaded), 14)
        # 저녁판·읽기 노트는 파일 이름을 목록에서 만들어 읽는다(evening.js의 COMMON · notes.js의 FILES) — 그것도 센다(넷이 꼬리말에 없었다)
        common = re.search(r"const COMMON = \[([^\]]*)\];", read("site", "evening.js"))
        self.assertIn('getJson("data/" + name)', read("site", "evening.js"))
        evening = {"data/" + n for n in re.findall(r'"([\w.-]+\.json)"', common.group(1))}
        files = re.search(r"const FILES = \{([^}]*)\};", read("site", "notes.js"))
        notes = set(re.findall(r'"(data/[\w.-]+\.json)"', files.group(1)))
        self.assertGreaterEqual(len(evening), 6)
        self.assertGreaterEqual(len(notes), 3)
        loaded |= evening | notes
        footer = self.page[self.page.index("<footer>"):self.page.index("</footer>")]
        for path in sorted(loaded):
            self.assertIn(f'<a href="{path}">', footer, path)
        for src in re.findall(r'<script src="([\w.-]+\.js)"></script>', self.page):
            self.assertTrue(os.path.isfile(os.path.join(REPO, "site", src)), src)

    def test_reference_cards_fail_alone(self):
        # 참고 카드(2026-10-30 더한 넷 · 2026-11-03 연준 재무상태표 · 2026-11-15 국채–OIS 포함)는 그리기가 깨져도 그 카드만 빠진다 — 부르는 줄마다 try 안, 스크립트가 없어도 부르지 않는다
        for name in ("OilEnergy", "TpCard", "OisCard", "LiquidityCard", "FedBsCard", "CreditCard", "CdsCard"):
            line = next(l for l in self.page.splitlines() if f"window.{name}.render(" in l)
            self.assertRegex(line, rf"^\s*try \{{ if \(isObj\(\w+\) && window\.{name}\b", name)
        # 신용 긴축·CDS 절은 처음에 숨어 있고, 둘 중 하나라도 그렸을 때 AI 투자 화면에서만 열린다
        self.assertIn('<section id="ai-credit" hidden', self.page)
        self.assertIn('getElementById("ai-credit").hidden = !(available.aiCredit && activeView === "ai")', self.page)
        for slot in ("credit-slot", "cds-slot"):
            section = self.page[self.page.index('<section id="ai-credit"'):]
            self.assertIn(f'id="{slot}"', section[:section.index("</section>")], slot)
        self.assertIn(".credit-slot:empty", self.css)                               # 빈 자리는 보이지 않는다

    def test_boot_survives_a_throwing_line(self):
        # 부팅 흐름(2026-11-28 감사) — 몸통의 한 줄이 던져도 뒤의 참고 카드가 빠지지 않고, 화면 전환과 boot → ready는 반드시 일어난다
        start = self.page.index("\n(async () => {\n")
        boot = self.page[start:self.page.index("\n})();\n", start)]
        self.assertTrue(boot.startswith("\n(async () => {\n"), boot[:40])
        body = boot[boot.index("  try {\n  const macroJob"):]                         # 몸통 첫 줄부터 try 안
        self.assertNotIn("  try {\n", boot[:boot.index("  try {\n  const macroJob")])   # 그 앞에 다른 몸통이 없다
        self.assertEqual(boot.count("\n  } finally {\n"), 1)
        head, tail = body.split("\n  } finally {\n")
        self.assertIn("const [st, pub, ch,", head)                                   # 받기 · 그리기는 모두 finally 앞(try 안)
        self.assertIn("window.KoreaMarket.render(", head)
        self.assertEqual(tail.strip().splitlines()[-1].strip(), "}")                    # finally가 몸통의 끝
        self.assertIn("    try { applyView(); } catch (e) {", tail)                   # 화면 전환이 깨져도 아래 줄은 돈다
        self.assertLess(tail.index("applyView();"), tail.index('document.body.classList.replace("boot", "ready");'))
        self.assertIn('setTimeout(() => document.body.classList.remove("ready"), 1800);', tail)
        self.assertNotIn("applyView();", head[head.rindex("window.KoreaMarket.render("):])   # 끝의 전환은 finally에서 한 번만
        # 큰 그래프는 try 안에서 — 깨지면 큰 그래프만 빠진다
        line = next(l for l in head.splitlines() if "renderOverview(charts" in l)
        self.assertRegex(line, r"^\s*try \{ if \(charts\) renderOverview\(charts, isObj\(pub\) \? pub\.value\.date : null\); \}$")
        after = head[head.index(line) + len(line):].lstrip("\n").splitlines()[0]
        self.assertRegex(after, r"^\s*catch \(e\) \{ available\.overview = false;")
        self.assertEqual(head.count("renderOverview("), 1)
        # 규칙 수는 rules가 없는 공개본에도 멈추지 않는다
        self.assertIn("(publicData.rules || []).length", self.page)
        self.assertNotIn("publicData.rules.length", self.page)
        # 읽기 노트의 화면 전환도 evening.js처럼 예외를 삼킨다 — applyView의 다른 화면 전환을 막지 않게
        notes = read("site", "notes.js")
        set_view = notes[notes.index("  function setView(view, arg) {"):notes.index("  return { setView };")]
        self.assertIn("    try { paint(wrap, back); } catch (e) {", set_view)
        self.assertNotRegex(set_view, r"(?m)^\s*paint\(wrap, back\);")
        evening = read("site", "evening.js")
        self.assertIn("    try { turn(view, arg); } catch (e) {", evening)

    def test_ledger_view_is_wired(self):
        # 기록 장부(2026-11-18) — 첫 화면의 '이번 주 달라진 것'과 '기록 장부' 화면. 두 파일을 읽고, 그리기는 try 안에서 한 번,
        # 상자는 처음에 숨어 있고 그 화면에서만 열린다. 화면 키(숫자)는 없고 명령 낱말은 똑같을 때만(AI 투자와 같다)
        for snippet in ('getJson("data/changes.json")', 'getJson("data/ledger.json")', '<script src="ledger.js"></script>',
                        '<a href="#ledger" data-view="ledger">기록 장부<span>평가 약속 · 연표</span></a>',
                        '<section id="changes-wrap" hidden', '<section id="ledger-wrap" hidden', '<option value="기록 장부">',
                        '"korea-flows", "ledger", "sources", "ai"]',
                        '["기록", "장부", "기록 장부", "평가 약속", "연표", "판단 연표", "ledger"].includes(q) ? ["ledger"]',
                        'getElementById("changes-wrap").hidden = !(available.changes && activeView === "all")',
                        'getElementById("ledger-wrap").hidden = !(available.ledger && activeView === "ledger")',
                        'getElementById("ledger-empty").hidden = activeView !== "ledger" || available.ledger || !available.loaded'):
            self.assertIn(snippet, self.page, snippet)
        line = next(l for l in self.page.splitlines() if "window.LedgerView.render(" in l)
        self.assertRegex(line, r"^\s*try \{ if \(window\.LedgerView\)")
        self.assertNotIn('data-view="ledger" aria-keyshortcuts', self.page)
        # 이번 주 달라진 것은 안내 줄 바로 뒤, 첫 화면 상자 앞
        self.assertLess(self.page.index('<p id="notice"'), self.page.index('<section id="changes-wrap"'))
        self.assertLess(self.page.index('<section id="changes-wrap"'), self.page.index('<div id="bridge"'))
        self.assertLess(self.page.index('<script src="ledger.js">'), self.page.index("applyView();"))

    def test_first_screen_is_a_summary_with_a_door_to_the_map(self):
        # 첫 화면 줄이기 · 지도 입구 · 한글 글꼴(2027-01-02). 동작은 test_ledger_render.cjs가 돌려 본다
        for snippet in ('<div id="rules-brief" class="rules-brief" hidden></div>', '<div id="rule-toolbar" class="rule-toolbar">',
                        '<button type="button" id="rules-open" class="rules-open" aria-expanded="false" aria-controls="rules" hidden>',
                        '<section id="map-door" hidden aria-labelledby="map-door-title">', '<a class="map-door" href="fed-map.html">',
                        '<script src="fed-skyline.js"></script>', 'getElementById("ktb-wrap").hidden = !(available.korea && activeView === "korea")'):
            self.assertEqual(self.page.count(snippet), 1, snippet)
        self.assertLess(self.page.index('<div id="bridge"'), self.page.index('<section id="map-door"'))
        self.assertLess(self.page.index('<section id="map-door"'), self.page.index('<section id="snapshot-wrap"'))
        # 그림은 숫자와 선 명령 글자뿐이다
        art = read("site", "fed-skyline.js")
        paths = re.findall(r'^  ([a-z]): "([^"]+)"', art, re.M)
        self.assertEqual([k for k, _ in paths], ["b", "l", "g", "d", "a"])
        for k, d in paths:
            self.assertRegex(d, r"^[Mhvlz0-9 -]+$", k)
            self.assertIn(f".sky-{k} {{ fill: #", self.css)
        self.assertLess(len(art.encode()), 60_000)
        # 고정폭 글꼴(IBM Plex Mono)에는 한글이 없다 — 바로 뒤에 한글 글꼴을 둔다
        for name in (("site", "dashboard.css"), ("site", "people.css"), ("site", "study", "study.css")):
            self.assertIn('--f-mono: "IBM Plex Mono", "IBM Plex Sans KR", ', read(*name), name)

    def test_lp_card_is_wired(self):
        # 판단 격자 L × P(2026-11-18) — 첫 화면에서만, '주제별 점검' 절 바로 앞의 절. 자료 파일 하나를 읽고, 그리기는 try 안에서 한 번,
        # 절은 처음에 숨어 있고 첫 화면에서만 열린다. 자료 파일은 꼬리말의 '원자료'에도 있다
        for snippet in ('getJson("data/lp.json")', '<script src="lp.js"></script>',
                        '<section id="lp-ref" class="lp-ref" hidden aria-labelledby="lp-ref-title"></section>',
                        'ledger: false, lp: false, fiweekly: false };',
                        'getElementById("lp-ref").hidden = !(available.lp && activeView === "all")',
                        '<a href="data/lp.json">lp.json</a>(판단 격자 L × P)'):
            self.assertIn(snippet, self.page, snippet)
        line = next(l for l in self.page.splitlines() if "window.LpCard.render(" in l)
        self.assertRegex(line, r"^\s*try \{ if \(isObj\(lp\) && window\.LpCard\) available\.lp = window\.LpCard\.render\(lp\.value\) === true; \}$")
        # '주제별 점검' 절(#rules-wrap) 바로 앞, 그 절 밖 — 규칙 상태 고르기와 규칙 목록 사이에 끼지 않고, 13개 규칙 뒤로 묻히지도 않는다
        start = self.page.index('<section id="rules-wrap"')
        wrap = self.page[start:]
        wrap = wrap[:wrap.index('</section>\n\n')]
        self.assertNotIn('id="lp-ref"', wrap)
        before = self.page[:start].rstrip()
        self.assertTrue(before.endswith('<section id="lp-ref" class="lp-ref" hidden aria-labelledby="lp-ref-title"></section>'), before[-200:])
        self.assertLess(self.page.index('<p id="ledger-empty"'), self.page.index('<section id="lp-ref"'))
        self.assertEqual(self.page.count('id="lp-ref"'), 1)
        # 스크립트는 다른 카드 스크립트와 함께, 인라인 스크립트 앞
        self.assertLess(self.page.index('<script src="ledger.js">'), self.page.index('<script src="lp.js">'))
        self.assertLess(self.page.index('<script src="lp.js">'), self.page.index('<script>\n"use strict";'))
        self.assertTrue(os.path.getsize(os.path.join(REPO, "site", "lp.js")) > 2000)
        for sel in (".lp-scroll { max-width: 100%; overflow-x: auto; }", '.lp-grid td[aria-current="true"]'):
            self.assertIn(sel, self.css, sel)

    def test_timeline_is_wired(self):
        # 판단 연표(2026-11-19 운영자 결정 '5번도 공개') — '기록 장부' 화면에서만, 기록 장부(#ledger-wrap · #ledger-empty) 바로 뒤의 절.
        # 자료 파일 하나를 읽고, 그리기는 try 안에서 한 번(판단 격자 칸 이름을 lp.js의 표와 견주므로 LpCard 뒤), 절은 처음에 숨어 있다.
        # 자료 파일은 꼬리말의 '원자료'에도 있다. 화면 키(숫자)는 없고 명령 낱말 '연표' · '판단 연표'는 기록 장부 화면으로
        for snippet in ('getJson("data/timeline.json")', '<script src="timeline.js"></script>',
                        '<section id="timeline-wrap" hidden aria-labelledby="timeline-title"></section>',
                        'changes: false, timeline: false, ledger: false',
                        'getElementById("timeline-wrap").hidden = !(available.timeline && activeView === "ledger")',
                        '<a href="data/timeline.json">timeline.json</a>(판단 연표)',
                        '<option value="판단 연표">',
                        # 못 그린 날의 빈 줄(기록 장부와 같은 꼴) — 그 화면에서 읽기를 마친 뒤에만
                        '<p id="timeline-empty" class="empty-state" hidden>',
                        'getElementById("timeline-empty").hidden = activeView !== "ledger" || available.timeline || !available.loaded',
                        # 명령줄 '연표' · '판단 연표'는 기록 장부 화면으로 간 뒤 그 절로 내려간다
                        'jumpTo = ["연표", "판단 연표"].includes(q) ? ["timeline-title", "timeline-empty"] : null;'):
            self.assertIn(snippet, self.page, snippet)
        self.assertEqual(self.page.count('id="timeline-wrap"'), 1)
        self.assertIn("#timeline-title, #timeline-empty { scroll-margin-top:", self.css)       # 붙박이 머리에 가리지 않게
        line = next(l for l in self.page.splitlines() if "window.TimelineView.render(" in l)
        self.assertRegex(line, r"^\s*try \{ if \(isObj\(tl\) && window\.TimelineView\) available\.timeline = "
                               r"window\.TimelineView\.render\(tl\.value\) === true; \}$")
        self.assertLess(self.page.index("window.LpCard.render("), self.page.index("window.TimelineView.render("))
        # 자리: 기록 장부의 빈 줄 바로 뒤, 판단 격자 절 앞
        after = self.page[self.page.index('<p id="ledger-empty"'):]
        after = after[after.index("\n") + 1:]
        self.assertTrue(after.lstrip().startswith("<!-- 판단 연표") or after.lstrip().startswith('<section id="timeline-wrap"'),
                        after[:200])
        self.assertLess(self.page.index('<section id="timeline-wrap"'), self.page.index('<section id="lp-ref"'))
        # 스크립트는 lp.js 바로 뒤, 인라인 스크립트 앞
        self.assertIn('<script src="lp.js"></script>\n<script src="timeline.js"></script>', self.page)
        self.assertLess(self.page.index('<script src="timeline.js">'), self.page.index('<script>\n"use strict";'))
        self.assertTrue(os.path.getsize(os.path.join(REPO, "site", "timeline.js")) > 2000)
        # 화면 설명은 연표를 말하고, 탭 이름은 '기록 장부' 그대로
        desc = re.search(r'ledger:"([^"]*)"', next(l for l in self.page.splitlines() if "const descriptions = {" in l))
        self.assertIsNotNone(desc)
        self.assertIn("판단 연표", desc.group(1))
        self.assertIn("예측이 아니고", desc.group(1))
        for sel in (".tl-table tbody th, .tl-table thead th:first-child { position: sticky;", ".tl > .tl-label {"):
            self.assertIn(sel, self.css, sel)

    def test_supply_card_is_wired(self):
        # 미 국채 수급(2026-11-19 운영자 결정 '1번 카드로 꺼내고 TIC도 추가해') — 기간 프리미엄 읽는 법 안에 접혀 있던 '수급 참고' 칸을
        # 금리·커브 묶음의 참고 카드(#supply-slot, supply.js)로 꺼내고 재무부 TIC(data/tic.json)를 더했다. 두 파일을 읽고, 그리기는 try 안에서
        # 한 번(둘 중 하나라도 있으면 부른다 — 없는 쪽은 카드 안에서 '자료 없음'), 자료 파일은 꼬리말의 '원자료'에도 있다
        for snippet in ('getJson("data/supply.json")', 'getJson("data/tic.json")', '<script src="supply.js"></script>',
                        '<a href="data/tic.json">tic.json</a>(재무부 TIC 해외 보유)',
                        '<option value="국채 수급·해외 보유">',
                        'title: "읽는 법 — 흐름도 · Kim-Wright와 ACM",',
                        'panel: () => supplyPointer()',
                        'const supply = ["tic", "해외 보유", "국채 수급", "미 국채 수급", "국채 수급·해외 보유", "딜러 재고"].includes(q);',
                        'if (supply) jumpTo = ["supply-title"];',
                        ': supply ? ["rates"] : null;'):
            self.assertIn(snippet, self.page, snippet)
        # 옛 칸(읽는 법 안)의 함수·변수와 제목은 남지 않는다 — 숫자는 카드에만
        for gone in ("supplyPanel", "supplySide", "supplyData", "SUPPLY_SIDES", "흐름도 · 수급 참고"):
            self.assertNotIn(gone, self.page, gone)
        line = next(l for l in self.page.splitlines() if "window.SupplyCard.render(" in l)
        self.assertRegex(line, r"^\s*try \{ if \(\(isObj\(sp\) \|\| isObj\(tic\)\) && window\.SupplyCard\) supplyShown = "
                               r"window\.SupplyCard\.render\(isObj\(sp\) \? sp\.value : null, isObj\(tic\) \? tic\.value : null\) === true; \}$")
        # 카드를 두지 못한 날은 기간 프리미엄 읽는 법의 가리키는 줄을 '지금은 자료 없음'으로(2026-11-19 2차 검토) — 그리기 바로 뒤, 따로 try
        after = self.page[self.page.index(line):]
        self.assertLess(after.index("try { supplyCardDone(supplyShown); }"), after.index("window.LiquidityCard.render("))
        self.assertLess(self.page.index("window.OisCard.render("), self.page.index("window.SupplyCard.render("))
        # 자리: 금리·커브 묶음, 국채–OIS 바로 뒤(국채–OIS가 기간 프리미엄 바로 뒤라는 자리는 그대로) — 빈 자리는 .oil-slot:empty로 숨는다
        self.assertIn('g.id === "rates" ? el("div", {id:"supply-slot", class:"oil-slot supply-slot"}) : null,', self.page)
        lines = self.page.splitlines()
        i = next(i for i, l in enumerate(lines) if 'id:"ois-slot"' in l)
        rest = [l for l in lines[i + 1:i + 4] if not l.strip().startswith("//")]
        self.assertIn('id:"supply-slot"', rest[0])
        self.assertEqual(self.page.count('id:"supply-slot"'), 1)
        # 스크립트는 ois.js 바로 뒤, 인라인 스크립트 앞
        self.assertIn('<script src="ois.js"></script>\n<script src="supply.js"></script>', self.page)
        self.assertLess(self.page.index('<script src="supply.js">'), self.page.index('<script>\n"use strict";'))
        self.assertTrue(os.path.getsize(os.path.join(REPO, "site", "supply.js")) > 2000)
        # 출처 화면에 TIC가 있고, 수급 카드의 자리를 새 이름으로 적는다
        sources = self.page[self.page.index('<section id="sources-wrap"'):self.page.index("</section>", self.page.index('<section id="sources-wrap"'))]
        for word in ("Major Foreign Holders of Treasury Securities", "ticdata.treasury.gov", "사고판 양(순매입)이 아닙니다", "‘미 국채 수급’ 카드"):
            self.assertIn(word, sources, word)
        self.assertNotIn("수급 참고", sources)
        # 나라 표는 상자 안에서만 가로로 넘치고, 명령줄로 내려가면 붙박이 머리에 가리지 않는다
        # 바로 가기(월간 부분 · 한국 줄)로 내려간 자리도 붙박이 머리에 가리지 않는다(2026-11-19 검토 반영)
        for sel in (".tic-scroll { max-width: 100%; overflow-x: auto;",
                    "#supply-title, #supply-monthly-title, #supply-korea-row { scroll-margin-top:", ".oil-slot:empty { display: none; }",
                    ".supply-num {", ".nw { white-space: nowrap; }"):
            self.assertIn(sel, self.css, sel)
        # 나라는 보고한 기관이 '있는 곳'이 아니라 보고된 보유자(또는 해외 보관 기관)의 소재지(2026-11-19 검토 반영)
        self.assertIn("보유자(또는 국채를 맡긴 해외 보관 기관)의 소재지", sources)
        self.assertNotIn("보고한 보관 기관이 있는 곳", sources)
        self.assertNotIn(".rule-guide .supply", self.css)

    def test_ktb_table_panel_rule_reaches_the_table_panel(self):
        # 국고채 절의 표 상자는 머리글 다음 둘째 자식이라 :first-of-type에 걸리지 않았다(그래프 첫 상자에 걸렸다) — 자식 선택자로
        self.assertIn("#ktb-wrap > .panel {", self.css)
        self.assertNotRegex(self.css, r"#ktb-wrap[^{]*:first-of-type")
        sec = self.page[self.page.index('<section id="ktb-wrap"'):]
        sec = sec[:sec.index("</section>")]
        self.assertRegex(sec, r'\n {4}<div class="panel">\n {6}<table id="ktb-table"')       # 표 상자는 절의 바로 아래 자식
        self.assertIn('<div id="ktb-charts"></div>', sec)                                    # 그래프 상자는 그 안에(직계 자식 아님)

    def test_readme_states_the_pages_grace(self):
        # 배너·수신 표시가 예약 실행을 기다리는 시간(GRACE_MS)과 README가 적은 시간이 같다 — 5시간에서 6시간 30분으로 늘릴 때(2026-11-10)
        # 9시간(2026-11-28): 예약 실행이 6~7.9시간 늦어 거짓 지연 배너가 두 번 떴다(8시간은 여유가 6분뿐)
        grace = re.search(r"^const RUN_UTC = \{[^}]*\}, GRACE_MS = ([\d.]+) \* 36e5;$", self.page, re.M)
        self.assertIsNotNone(grace)
        stated = re.findall(r"(\d+)시간(?: (\d+)분)?까지 (?:허용합니다|기다립니다)", read("README.md"))
        self.assertEqual(len(stated), 2, stated)                      # '알려진 한계'의 허용 시간과 '실행 기록'의 기다리는 시간
        for hours, minutes in stated:
            self.assertEqual(int(hours) + int(minutes or 0) / 60, float(grace.group(1)), (hours, minutes))

    def test_phone_width_keeps_the_receive_lamp(self):
        # 휴대폰 폭에서도 수신 표시는 보인다(열어 둔 채 '갱신 지연'으로 바뀌는 것이 보이게) — 숨기는 것은 '갱신 뒤'뿐(2026-11-10)
        start = self.css.index("@media (max-width: 720px) {")
        block = self.css[start:self.css.index("\n}\n", start)]
        hidden = [sel.strip() for rule in re.findall(r"([^{}]+)\{[^}]*display:\s*none", block) for sel in rule.split(",")]
        self.assertIn(".clocks .since", hidden)
        self.assertFalse([sel for sel in hidden if "link-lamp" in sel], hidden)
        self.assertIn('<span id="link-lamp" class="link-lamp"', self.page)

    def test_morning_status_is_hidden_on_evening_and_notes(self):
        # 아침 갱신의 상태 줄·실패 배너가 저녁판·읽기 노트의 것처럼 읽히지 않게
        self.assertIn('dataset.view = activeView', self.page)
        for view in ("evening", "notes"):
            self.assertIn(f'main[data-view="{view}"] > :is(#status, #notice, #banner)', self.css)
        # 제목 옆 '아침 정기 갱신' 이름표도 — 두 화면 제목 옆에 남아 있었다
        self.assertIn('<span class="update-label">아침 정기 갱신</span>', self.page)
        self.assertIn('main[data-view="evening"] .update-label, main[data-view="notes"] .update-label { display: none; }', self.css)


if __name__ == "__main__":
    unittest.main()
