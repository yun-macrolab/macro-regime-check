"""연준 인물 페이지(site/people.html · people.css · people.js · people-data.js)의 정적 검사 — 브라우저 없이 글자만 본다.
표준 라이브러리만, 네트워크 불필요.

  껍데기   문서 머리(문자 집합 · 화면 폭 · 제목) · 바깥에서는 글꼴만 · 스크립트는 자료 → 그리기 순 · 점검 페이지와 서로 잇는다
  표시     '참고 — 예측 아님'이 머리에 보이고 '초안'은 자료의 review가 draft일 때만 · 비공개 쪽 낱말(비공개 · 분석실 · 발언 판정의 꼴)이
           없다 · 기관 로고(이미지)가 없다 · 바깥에서 싣는 것은 글꼴뿐(CSP meta · url( · href · src)
  사진     (2026-11-16 운영자 결정) 사람 사진은 site/photos/<키>.jpg 사본만 — 자료의 photo가 그 파일 · 허락(PHOTO_LICENCES)의
           출처 줄 · 그 기관 주소의 원래 쪽을 갖고, 폴더의 사진은 모두 누군가의 것이다. 그림을 만드는 곳은 people.js의 한 곳뿐
           (파일 꼴 · 메타데이터 없음 · 크기는 test_site_origin.py)
  자료     people-data.js가 window.PEOPLE_DATA = {JSON}; 꼴이고, 사람 · 회의 · 지구 · 지도의 칸과 범위가 맞는다(지구마다 근사 설명) ·
           위치 눈금의 때 이름(stance_label)은 자료에서만 · '다음 확인'이 기준일 앞의 날짜로 시작하지 않는다 ·
           출처 주소는 https · 이메일 주소가 없다 · 회의 반대표 ↔ 사람 반대표(양쪽) · 지구 총재 ↔ 그 사람의 지구 ·
           인용마다 같은 날짜의 출처 · 사람이 나오는 사건마다 출처 · 진영 꼬리표마다 라벨 출처(없으면 '사전 지식') ·
           이름에 앞뒤 · 겹 공백 없음(띠의 이름 표시가 빈 글자로 멈추지 않게) · 지구 총재는 지구 번호 순
  저장     움직임 · 단축키는 점검 페이지와 같은 저장 이름(motion · keys)만 쓴다

실행:  python -X utf8 scripts/test_people_site.py   (아침 묶음 `python -m unittest discover -s scripts`가 함께 돈다)
자료를 고칠 때: 사람 · 출처를 더하면 이 검사가 꼴을 본다. 비공개 저장소의 인물 프로필과 이름 · 자리 · 투표권 · 진영 · 반대표가
같은지는 그쪽 테스트(형제 폴더가 있을 때)가 본다.
"""
import json
import os
import re
import sys
import unittest
from datetime import date

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(REPO, "site")
FILES = ("people.html", "people.css", "people.js", "people-data.js", "people-notes.js")

SEATS = {"board", "ny", "bank"}
# 성향(2026-11-16~ 운영자 분류 — 강경 → 온건, 정하지 않았으면 미정). people.js의 CAMP_ORDER와 같은 차례(아래 검사)
CAMP_ORDER = ("매우 강경", "강경", "중립·강경 편향", "중립", "중립·온건 편향", "온건", "매우 온건", "미정")
CAMPS = set(CAMP_ORDER)
KINDS = {"school", "fed", "academia", "company", "government", "other"}
CERTS = {"1차", "2차", "사전 지식"}
SIDES = {"인상", "인하", "동결", "문구"}              # 문구 = 성명 문구에 반대(비공개 프로필의 반대표 종류와 같다)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}$")
VS_BASE = ("평소와 같음", "평소보다 매파", "평소보다 비둘기", "새 주제")   # 자동 분류 칸의 판정(scripts/people_push.py의 VS_BASE와 같다)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IMAGE_EXT = re.compile(r"\.(?:png|jpe?g|gif|webp|avif)\b", re.I)
# 사진의 허락 → (출처 줄에 들어 있어야 하는 글, 원래 쪽의 호스트). README '연준 인물'의 사진 절에 같은 이름과 근거가 있다.
# 허락을 확인하지 못한 사람은 photo 칸이 없다(화면은 성의 첫 글자 칸) — 새 허락은 여기 · README에 함께 더한다
PHOTO_LICENCES = {
    "frb-public-domain": (("연준 이사회 공식 사진(공공 영역)",), "www.federalreserve.gov", ("board",)),
    # 뉴욕 연은 이용 약관(2023-06-09 판) — 사진도 Content, 복사 · 배포 · 고침 허락, 정해진 출처 줄 · 고친 것은 고쳤다고 적는다
    "nyfed-terms-of-use": (("Federal Reserve Bank of New York. Content from the New York Fed subject to the Terms of Use at newyorkfed.org.",
                            "이 사이트가 잘라 크기를 줄인 사본"), "www.newyorkfed.org", ("ny",)),
    # 운영자 결정(2026-11-16 '상업적 목적이 아니니 출처만 밝히면 된다') — 허락이 확인되지 않은 사진(보먼 · 지구 총재 11명)을
    # 이사회 누리집 게재본으로, 기관(파일 안에 사진가가 있으면 사진가)을 밝혀 싣는다. 위험을 알고 받아들인 것 — 요청이 오면 내린다
    "operator-noncommercial-credit": (("비상업적 이용, 출처 표기(운영자 결정 2026-11-16)", "사본"), "www.federalreserve.gov",
                                      ("board", "bank")),
}
PHOTO_KEYS = {"file", "credit", "src", "licence"}


def read(name):
    with open(os.path.join(SITE, name), encoding="utf-8") as f:
        return f.read()


def load_data(text):
    """people-data.js → dict. 꼴이 다르면 ValueError(머리 주석 + window.PEOPLE_DATA = {JSON}; 한 문장만)."""
    m = re.fullmatch(r"\s*(?:/\*(?:(?!\*/).)*\*/\s*)?window\.PEOPLE_DATA = (\{.*\});\s*", text, re.S)
    if not m:
        raise ValueError("people-data.js는 머리 주석과 window.PEOPLE_DATA = {...}; 한 문장이어야 한다")
    return json.loads(m.group(1))


class ShellTest(unittest.TestCase):
    def setUp(self):
        self.page = read("people.html")

    def test_document_head(self):
        self.assertTrue(self.page.startswith("<!doctype html>\n<html lang=\"ko\">"))
        for tag in ('<meta charset="utf-8">', '<meta name="viewport" content="width=device-width, initial-scale=1',
                    '<meta name="color-scheme" content="dark">', '<link rel="stylesheet" href="people.css">'):
            self.assertIn(tag, self.page)
        self.assertRegex(self.page, r"<title>매크로 관측실 · 연준 인물</title>")
        self.assertNotIn("<style", self.page)                      # 모양은 people.css에만

    def test_only_fonts_come_from_outside(self):
        hosts = set(re.findall(r'<(?:link|script)\b[^>]*?(?:href|src)="https?://([^/"]+)', self.page))
        self.assertEqual(hosts, {"fonts.googleapis.com", "fonts.gstatic.com"})

    def test_data_loads_before_the_drawing_and_both_exist(self):
        srcs = re.findall(r'<script src="([\w.-]+\.js)"></script>', self.page)
        self.assertEqual(srcs, ["people-data.js", "people-notes.js", "people.js"])        # 자료 둘(프로필 · 발언 정리) → 그리기
        for s in srcs:
            self.assertTrue(os.path.isfile(os.path.join(SITE, s)), s)
        self.assertLess(self.page.index('<script src="people.js">'), self.page.index("</body>"))

    def test_pages_link_each_other(self):
        self.assertIn('<a class="brand" href="./"', self.page)
        self.assertIn('<a href="./">← 매크로 관측실 점검 페이지</a>', self.page)
        nav = read("index.html")
        nav = nav[nav.index('<nav id="category-nav"'):]
        self.assertIn('<a href="people.html">연준 인물<span>', nav[:nav.index("</nav>")])

    def test_reference_and_draft_marks_are_visible(self):
        head = self.page[self.page.index('<header'):self.page.index('</header>')]
        self.assertIn("참고 — 예측 아님", head)
        self.assertIn("참고 — 예측 아님`", read("people.js"))    # 큰 제목 줄
        data = load_data(read("people-data.js"))
        self.assertIn(data["review"], ("draft", "approved"))
        if data["review"] == "draft":                               # 승인하면 자료의 review만 바꾼다 — 머리 표시는 people.js가 바꾼다
            self.assertIn("초안", head)
            self.assertTrue(data["notes"][0].startswith("초안"))
        self.assertIn('DATA.review !== "approved"', read("people.js"))

    def test_only_fonts_are_loaded_from_outside(self):
        # 싣는 것(link href · src · css url( · @import)은 같은 폴더의 파일 · 페이지 안 조각(#) · 글꼴 두 곳 · 빈 아이콘(data:,)뿐
        css = re.sub(r"/\*.*?\*/", "", read("people.css"), flags=re.S)
        self.assertNotIn("@import", css)
        for target in re.findall(r"url\(\s*['\"]?([^'\")\s]*)", css):
            self.assertTrue(target.startswith("#"), target)
        icon = '<link rel="icon" href="data:,">'                      # /favicon.ico를 찾지 않게 하는 빈 아이콘 — 요청 0회
        self.assertEqual(self.page.count(icon), 1)
        page = self.page.replace(icon, "")
        loads = re.findall(r'<link\b[^>]*\bhref="([^"]*)"', page) + re.findall(r'\bsrc="([^"]*)"', page)
        for u in loads:
            host = re.match(r"(?:https:)?//([^/]+)", u)
            ok = (host and host.group(1) in ("fonts.googleapis.com", "fonts.gstatic.com")) or re.fullmatch(r"[\w.-]+", u)
            self.assertTrue(ok, u)
        csp = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', self.page)
        self.assertIsNotNone(csp)
        for part in ("default-src 'none'", "script-src 'self'", "font-src https://fonts.gstatic.com", "connect-src 'self'",
                     "object-src 'none'", "base-uri 'none'", "trusted-types 'none'", "require-trusted-types-for 'script'"):
            self.assertIn(part, csp.group(1))
        # 그림은 같은 출처와 data:(빈 아이콘 — 없으면 CSP가 그 아이콘을 막는다)뿐
        self.assertEqual(re.findall(r"img-src ([^;]+)", csp.group(1)), ["'self' data:"])
        # 읽기(fetch)는 같은 출처의 자동 분류 발언 파일 하나뿐 — connect-src에 바깥 주소가 없다(2026-11-04 'none' → 'self')
        self.assertEqual(re.findall(r"connect-src ([^;]+)", csp.group(1)), ["'self'"])

    def test_attributes_from_data_cannot_be_handlers(self):
        js = read("people.js")
        self.assertEqual(js.count("/^on/i.test(k)"), 2)            # el() · sv() 둘 다 on* 속성을 버린다
        self.assertEqual(re.findall(r"\bhref:", js), ["href:"])    # 바깥 링크는 safeLink 하나(https만)로
        self.assertIn('/^https:\\/\\//.test(u)', js[js.index("function safeLink"):js.index("function safeLink") + 200])

    def test_no_private_wording(self):
        for name in FILES:
            text = read(name)
            for word in ("비공개", "분석실", "my_path", "fed_people", "알림 줄", "page_data", "corrected_profile",
                         "닿은 항목", "기준선 갱신 검토", "프로필에 없는 반대표", "agree", "평가 로그"):
                self.assertNotIn(word, text, f"{name}: {word}")

    def test_verdict_words_only_in_the_automatic_section(self):
        # 2026-11-04 사용자 결정 — 발언 판정은 자동 분류로 이 페이지에 싣는다. 판정의 낱말은 그 칸의 열거값(people.js)에만 있고,
        # 사람이 고치는 프로필 자료 · 껍데기 · 모양에는 없다
        js = read("people.js")
        for word in VS_BASE:
            for name in ("people.html", "people.css", "people-data.js", "people-notes.js"):
                self.assertNotIn(word, read(name), f"{name}: {word}")
            self.assertEqual(js.count(f'"{word}"'), 2, word)       # 열거값(RM.vs) · 칩 모양(VS_LOOK) 두 곳

    def test_no_logos_and_pictures_only_from_the_photo_folder(self):
        for name in FILES:
            text = read(name)
            for pat in (r"<img\b", r"<picture\b", r"<video\b", r'createElement\("img"\)', r"new Image", r"data:image/"):
                self.assertIsNone(re.search(pat, text, re.I), f"{name}: {pat}")
        for name in ("people.html", "people.css"):
            self.assertIsNone(IMAGE_EXT.search(read(name)), name)
        js = read("people.js")
        self.assertEqual(js.count('el("img"'), 1)                                  # 그림을 만드는 곳은 한 곳(faceNode)
        hits = [ln for ln in js.splitlines() if IMAGE_EXT.search(ln)]
        self.assertEqual(len(hits), 1)
        self.assertIn("PHOTO_FILE = /^photos", hits[0])                             # 파일 꼴은 이 폴더의 .jpg뿐
        files = [p["photo"]["file"] for p in load_data(read("people-data.js"))["people"] if "photo" in p]
        self.assertEqual(len(IMAGE_EXT.findall(read("people-data.js"))), len(files))   # 자료의 그림 이름은 photo.file뿐

    def test_photos_have_a_licence_and_a_file(self):
        used = set()
        for p in load_data(read("people-data.js"))["people"]:
            if "photo" not in p:
                continue
            ph, key = p["photo"], p["key"]
            self.assertEqual(set(ph), PHOTO_KEYS, key)
            self.assertEqual(ph["file"], f"photos/{key}.jpg", key)
            self.assertTrue(os.path.isfile(os.path.join(SITE, "photos", key + ".jpg")), key)
            self.assertIn(ph["licence"], PHOTO_LICENCES, key)
            needs, host, seat = PHOTO_LICENCES[ph["licence"]]
            for text in needs:
                self.assertIn(text, ph["credit"], key)
            self.assertRegex(ph["src"], r"^https://" + re.escape(host) + "/", key)
            self.assertIn(p["seat"], seat, key)                                      # 그 허락이 닿는 자리의 사람에게만
            used.add(ph["file"])
        folder = os.path.join(SITE, "photos")
        have = {"photos/" + n for n in os.listdir(folder)} if os.path.isdir(folder) else set()
        self.assertEqual(have, used, "사진 폴더의 파일은 모두 자료의 photo.file이어야 한다(쓰지 않는 사진은 지운다)")
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        for lic in {p["photo"]["licence"] for p in load_data(read("people-data.js"))["people"] if "photo" in p}:
            self.assertIn(f"`{lic}`", readme, lic)

    def test_no_email_addresses(self):
        for name in FILES:
            self.assertEqual(EMAIL.findall(read(name)), [], name)

    def test_storage_names_match_the_dashboard(self):
        names = set(re.findall(r'localStorage\.(?:get|set)Item\("([^"]+)"', read("people.js")))
        self.assertEqual(names, {"motion", "keys"})
        dash = set(re.findall(r'localStorage\.(?:get|set)Item\("([^"]+)"', read("index.html")))
        self.assertLessEqual(names, dash)                          # 한쪽에서 끄면 다른 쪽도 꺼진 채로 연다

    def test_readme_tells_the_page_and_counts(self):
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("## 참고: 연준 인물", readme)
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        py_part, node_part = m.group(3).split(" / node: ")
        self.assertRegex(py_part, rf"(^|· )연준 인물 화면 {mine}( ·|$)")
        with open(os.path.join(REPO, "scripts", "test_people_render.cjs"), encoding="utf-8") as f:
            cjs = len(re.findall(r"^test\(", f.read(), flags=re.M))
        self.assertRegex(node_part, rf"(^| · )연준 인물 그리기 {cjs}( · |$)")
        self.assertIn("node --test scripts/test_people_render.cjs", readme)
        with open(os.path.join(REPO, ".github", "workflows", "daily.yml"), encoding="utf-8") as f:
            wf = f.read()
        import test_page_parse
        self.assertEqual(test_page_parse.missing_in_node_job(wf, ["test_people_render.cjs"]), [])   # 배포 앞의 검사

    def test_missing_data_stops_with_a_message(self):
        js = read("people.js")
        start = js[:js.index("function el(")]
        self.assertIn("const DATA = window.PEOPLE_DATA || {};", start)
        self.assertIn('throw new Error("people-data.js 없음")', start)


def remarks_block():
    """people.js의 '새 발언 — 기준선 대비(자동 분류)' 묶음(머리 주석부터 위원 모니터 앞까지)."""
    js = read("people.js")
    return js[js.index("/* ───────── 새 발언 — 기준선 대비(자동 분류)"):js.index("/* ───────── 위원 모니터 (명단)")]


def js_array(block, name):
    """RM 안의 `name: [ "..", .. ]` → 목록(JSON 꼴 문자열만)."""
    m = re.search(rf"\b{name}: (\[[^\]]*\])", block)
    return json.loads(m.group(1))


@unittest.skipUnless(os.path.exists(os.path.join(REPO, "scripts", "people_push.py")),
                     "scripts/people_push.py를 지웠다(발언 칸 전체를 내림 — README '보류 · 내리기')")
class RemarksCodeTest(unittest.TestCase):
    """자동 분류 발언 칸(2026-11-04) — 같은 출처 파일 하나를 읽고, 게시기(scripts/people_push.py)와 같은 약속으로 다시 검사하고, 글자로만 넣는다.
    칸 전체를 내려 게시기를 지운 저장소에서는 건너뛴다 — 아침 검사가 떨어져 내리는 push가 배포되지 않는 일이 없게(test_people_push.TakedownTest)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(REPO, "scripts"))
        import people_push
        cls.P = people_push
        cls.block = remarks_block()

    def test_one_relative_uncached_read(self):
        js = read("people.js")
        self.assertEqual(js.count("fetch("), 1)
        self.assertIn('url: "data/people_remarks.json"', self.block)            # 같은 폴더 기준 상대 주소(배포는 data/를 site 옆에 둔다)
        self.assertIn('await fetch(RM.url, { cache: "no-store", signal: ctl ? ctl.signal : undefined })', self.block)
        self.assertIn("setTimeout(() => { if (ctl) ctl.abort(); }, 15000)", self.block)   # 응답이 멈춰도 15초 뒤 '없음'으로
        self.assertEqual(self.P.PATH, "data/people_remarks.json")
        self.assertIn("paintStrip(); loadRemarks();", js[js.index("/* ───────── 시작"):])

    def test_contract_matches_the_publisher(self):
        b, P = self.block, self.P
        self.assertIn(f'schema: "{P.SCHEMA}"', b)
        for name, want in (("top", P.PUBLIC_KEYS), ("fields", P.FIELDS), ("venues", P.VENUES), ("access", P.ACCESS), ("vs", P.VS_BASE),
                           ("sides", P.SIDES), ("tags", P.TAGS), ("reviews", P.REVIEWS)):
            self.assertEqual(tuple(js_array(b, name)), want, name)
        self.assertEqual(VS_BASE, P.VS_BASE)
        self.assertIn(f'wait: "{P.WAIT}"', b)                                    # '분류 전'은 판정 목록 밖에 있다
        self.assertEqual(tuple(js_array(b, "waitEmpty")), P.WAIT_EMPTY)
        # 전환기(2026-12-05) — 화면도 'people-remarks/1'을 sources 없이 읽고, 수집 출처 상태의 이름 · 코드 · 칸은 게시기와 같다
        self.assertEqual((f'schemaV1: "{P.SCHEMAS[0]}"' in b, tuple(js_array(b, "topV1"))), (True, P.PUBLIC_KEYS_V1))
        for name, want in (("sourceNames", P.SOURCE_NAMES), ("sourceCodes", P.SOURCE_CODES), ("sourceEntry", P.SOURCE_ENTRY)):
            self.assertEqual(tuple(js_array(b, name)), want, name)
        limits =dict((k, int(v)) for k, v in re.findall(r"(\w+): (\d+)", re.search(r"limits: \{([^}]*)\}", b).group(1)))
        self.assertEqual(limits, P.LIMITS)
        nums = {k: int(v) for k, v in re.findall(r"\b(words|basisMax|basisText|pathMax|perPerson|maxItems|windowDays): (\d+)", b)}
        self.assertEqual(nums, {"words": P.QUOTE_WORDS, "basisMax": P.BASIS_MAX, "basisText": P.BASIS_TEXT, "pathMax": P.PATH_MAX,
                                "perPerson": P.PER_PERSON, "maxItems": P.MAX_ITEMS, "windowDays": P.WINDOW_DAYS})
        self.assertIn(f'cut: "{P.CUT}"', b)
        self.assertIn("show: 8, strip: 10", b)                                  # 파일 칸 8개(나머지는 접기) · 머리 띠 10개
        self.assertIn(r"/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\p{Cs}]/u", b)              # 보이지 않는 글자 = 게시기의 INVISIBLE
        self.assertEqual(P.INVISIBLE, ("Cc", "Cf", "Zl", "Zp", "Cs"))

    def test_whole_file_is_dropped_on_a_bad_head_and_bad_items_are_skipped(self):
        check = self.block[self.block.index("function checkRemarks"):self.block.index("const reviewKo")]
        self.assertIn("return null;", check)                                    # 머리의 꼴이 다르면 파일 전체를 버린다
        self.assertIn("(per[r.who] || 0) >= RM.perPerson) continue;", check)   # 틀린 발언은 그 발언만
        self.assertNotIn("skipped", check)                                      # 뺀 수는 아무도 읽지 않았다(2026-11-10 점검 — 세지 않는다)
        load = self.block[self.block.index("async function loadRemarks"):]
        self.assertIn('{ state: "none", list: [] }', load)
        self.assertIn('rmNone("자동 발언 기록 없음")', self.block)

    def test_text_goes_in_as_text(self):
        b = self.block
        for word in ("innerHTML", "outerHTML", "insertAdjacent", "setAttribute(", "href", "document.write", "createElement("):
            self.assertNotIn(word, b, word)                                      # 요소는 el()로만 — el은 글을 textContent · 글 마디로 넣는다
        self.assertIn('if (k === "class") n.className = v; else if (k === "text") n.textContent = v;', read("people.js"))
        self.assertNotIn("lang: \"en\", text: r.quote", b)                       # 인용은 따옴표 안에
        self.assertEqual(b.count("text: `“${r.quote}”`"), 2)

    def test_fixed_label_and_headings(self):
        # 판정 · 까닭 · 인용 고르기는 언어 모델이 쓴다 — '운영 규칙'(이 사이트에서 규칙 = 정해 둔 계산)이라 하지 않는다(2026-11-04 검토)
        b = self.block
        label = ("자동 분류 — 언어 모델(AI)이 기사를 읽고 운영자가 정리한 ${base}에 견준 결과입니다. 사람 확인 없이 매일 올라가며 "
                 "틀릴 수 있고, 예측이 아닙니다. 인용은 발언자 본인의 말을 15단어 이내로 옮긴 것입니다.")
        self.assertIn(label, b)
        self.assertNotIn("운영 규칙", b)
        self.assertIn("기준선(${r.baseline_asof} · ${reviewKo(r.baseline_review)})", b)     # 발언 칸 = 그 발언이 견준(고정된) 기준선
        self.assertIn("기준선(${reviewKo(reviewOf(p))})", b)                                  # 발언이 없으면 지금 프로필의 것
        self.assertIn('v === "approved" ? "확인함" : "초안"', b)
        self.assertEqual(b.count("remarkLabel("), 3)                            # 정의 · 사람 파일 · 머리 띠
        for text in ('"최근 발언 — 기준선 대비(자동 분류)"', '"새 발언 — 기준선 대비(자동 분류)"', "견준 항목: ", "반대표 ", '"전언"'):
            self.assertIn(text, b, text)

    def test_baseline_review_is_per_person(self):
        # 사람마다 자료의 review(approved · draft), 없거나 다른 값이면 페이지 전체(DATA.review) — 기준선 칸과 발언 칸의 문구 둘 다
        js = read("people.js")
        self.assertIn("function reviewOf(p) { return p && RM.reviews.includes(p.review) ? p.review : DATA.review; }", self.block)
        body = js[js.index("function renderFile("):js.index("function routeTexts(")]
        self.assertIn('"운영자 정리 · " + reviewKo(reviewOf(p))', body)
        self.assertIn("remarkLabel(ref, p)", self.block)
        self.assertNotIn("DATA.review === \"approved\" ? \"확인함\"", js)
        for p in load_data(read("people-data.js"))["people"]:
            if "review" in p:
                self.assertIn(p["review"], ("draft", "approved"), p["key"])

    def test_quotes_carry_their_source(self):
        # 인용마다 출처(매체 — 비면 '매체 미기재' · 제목은 '요약 제목 ‘…’', 둘 다 비면 '운영자가 모은 기사(매체 미기재)') — 머리 띠에도
        # 인용 바로 뒤에, 전언 표시도 함께. 제목(title)은 분류할 때 언어 모델이 쓴 한 줄이라 기사 원제처럼 적지 않는다(2026-11-10 점검)
        b = self.block
        self.assertIn('if (!r.source && !r.title) return "출처: 운영자가 모은 기사(매체 미기재)";', b)
        self.assertIn('return "출처: " + (r.source || "매체 미기재") + (r.title ? ` · ${rmWaiting(r) ? "제목" : "요약 제목"} ‘${r.title}’` : "");', b)
        self.assertEqual(b.count("rmHearsay(r)"), 3)                             # 정의 · 사람 파일 · 머리 띠
        strip = b[b.index("function paintStrip"):b.index("async function loadRemarks")]
        self.assertLess(strip.index("r.quote ? el(\"span\", { class: \"rm-quote\""), strip.index("rmSource(r)"))
        self.assertIn('r.quote || r.source || r.title ? el("p", { class: "rm-src", text: rmSource(r) })', b)

    def test_empty_person_names_the_window_of_the_file(self):
        # 파일이 담은 기간(window_from ~ asof)을 그대로 말하고, 상한으로 덜어 낸 파일(window_from이 365일 창보다 늦다)이면 그렇다고 한다
        b = self.block
        self.assertIn("`${remarks.from}부터 ${remarks.asof}까지 공개된 이 사람의 자동 분류 발언 없음`", b)
        self.assertIn("(span < RM.windowDays - 1 ? ` (파일 상한으로 ${remarks.from} 앞의 발언은 싣지 않음)` : \"\")", b)
        self.assertNotIn("이후 이 사람의", b)
        self.assertEqual(int(re.search(r"\bwindowDays: (\d+)", b).group(1)), self.P.WINDOW_DAYS)

    def test_a_late_strip_keeps_the_view(self):
        # 띠가 화면 위에 있을 때 늘어난 만큼 스크롤을 맞춘다(스크롤 고정이 없는 브라우저 — 사람 주소로 연 좁은 화면의 파일이 밀리지 않게)
        load = self.block[self.block.index("async function loadRemarks"):]
        self.assertLess(load.index("getBoundingClientRect().bottom <= 0"), load.index("paintStrip();"))
        self.assertLess(load.index("paintStrip();"), load.index("window.scrollBy(0, dy)"))

    def test_names_open_the_file_the_way_the_page_navigates(self):
        b = self.block
        self.assertIn('el("button", { type: "button", class: "rm-who", "data-key": p.key', b)
        self.assertIn("select(p.key, { push: true, scroll: true, focus: true })", b)
        self.assertIn('$("caveat").after(box)', b)                               # 껍데기(people.html)는 CSP 말고 바꾸지 않는다

    def test_section_sits_after_the_baseline(self):
        js = read("people.js")
        body = js[js.index("function renderFile("):js.index("function routeTexts(")]
        self.assertLess(body.index("f.append(base);"), body.index('el("section", { id: "sec-new"'))
        self.assertLess(body.index('id: "sec-new"'), body.index('const routeSec = el("section"'))
        css = read("people.css")
        for cls in (".vs.same", ".vs.hawk", ".vs.dove", ".vs.new", ".rm-strip", ".rm-row", ".rm-list", ".rm-more summary"):
            self.assertIn(cls + " ", css, cls)

    def test_data_note_tells_the_section_is_automatic(self):
        notes = load_data(read("people-data.js"))["notes"]
        hit = [n for n in notes if "자동" in n and "사람 확인 없이" in n]
        self.assertEqual(len(hit), 1)
        self.assertIn("예측이 아니다", hit[0])
        self.assertIn("15단어", hit[0])


class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data(read("people-data.js"))
        cls.people = cls.data["people"]
        cls.keys = {p["key"] for p in cls.people}

    def test_file_shape_is_one_assignment(self):
        self.assertRaises(ValueError, load_data, "window.PEOPLE_DATA = {};\nalert(1);")
        self.assertRaises(ValueError, load_data, "var x = 1;")
        self.assertRaises(ValueError, load_data, "/* a */ alert(1); /* b */\nwindow.PEOPLE_DATA = {};\n")   # 두 주석 사이의 코드
        self.assertEqual(load_data("/* 주석 */\nwindow.PEOPLE_DATA = {\"a\": 1};\n"), {"a": 1})

    def test_header_fields(self):
        self.assertRegex(self.data["asof"], DATE)
        self.assertTrue(any("초안" in n for n in self.data["notes"]))
        self.assertTrue(any("참고 — 예측 아님" in n for n in self.data["notes"]))
        scale = self.data["stance_scale"]
        self.assertEqual((scale["min"], scale["max"], scale["step"]), (-2, 2, 0.5))

    def test_now_label_comes_from_the_data(self):
        # 위치 눈금(stance_now)이 가리키는 때는 자료의 stance_label 하나에서 읽는다 — 화면 · 껍데기에 달 이름을 박지 않는다(2026-11-10 점검:
        # '10월'이 여덟 곳에 박혀 12월 회의 뒤 위치를 고치면 모두 틀릴 뻔했다). 기준일 asof와 따로 둔다(위치를 고치지 않고 asof만 옮긴 날이 있다)
        self.assertRegex(self.data["stance_label"], r"^(1[0-2]|[1-9])월( 초| 중순| 말)?$")
        js, page = read("people.js"), read("people.html")
        self.assertIn('const NOW_LBL = typeof DATA.stance_label === "string"', js)
        self.assertIn('$("t-now").textContent = NOW_LBL;', js)
        self.assertIn('id="t-now" aria-pressed="true">지금</button>', page)
        for name, text in (("people.js", js), ("people.html", page)):
            self.assertNotIn("10월", re.sub(r"/\*.*?\*/", "", text, flags=re.S), name)

    def test_watch_items_do_not_start_with_a_past_date(self):
        # '다음 확인'이 날짜(MM-DD)로 시작하면 그날은 기준일(asof)보다 앞이 아니다 — 지난 날을 '다음'이라 하지 않는다(2026-11-10 점검: 굴스비 11-02).
        # 해는 기준일에 가까운 쪽(그해 또는 다음 해 — 12월 기준일의 '01-10'은 다음 해)
        for p in self.people:
            asof = date.fromisoformat(p.get("asof") or self.data["asof"])      # 사람 칸의 기준일이 있으면 그것(2027-01-02~)
            m = re.match(r"(\d{2})-(\d{2})(?!\d)", p["watch"])
            if not m:
                continue
            days = []
            for y in (asof.year, asof.year + 1):
                try:
                    days.append(date(y, int(m.group(1)), int(m.group(2))))
                except ValueError:                                  # 평년의 02-29
                    pass
            self.assertTrue(days, (p["key"], p["watch"]))
            when = min(days, key=lambda d: abs((d - asof).days))
            self.assertGreaterEqual(when, asof, f"{p['key']}: '{p['watch']}' — 기준일 {asof} 앞의 날을 다음 확인으로 둔다")

    def test_names_have_no_stray_spaces(self):
        # 띠는 사건 글에서 성(이름의 마지막 낱말)을 찾는다 — 끝 공백이면 성이 빈 글자가 된다(2026-11-01 검토: 페이지가 멈춤)
        for p in self.people:
            for f in ("name_ko", "name_en"):
                self.assertEqual(p[f], p[f].strip(), (p["key"], f))
                self.assertNotIn("  ", p[f], (p["key"], f))
            self.assertTrue(p["name_ko"].split()[-1], p["key"])

    def test_bank_presidents_follow_district_order(self):
        bank = [p["district"] for p in self.people if p["seat"] == "bank"]
        self.assertEqual(bank, sorted(bank))
        seats = [p["seat"] for p in self.people]
        self.assertEqual(seats, sorted(seats, key=["board", "ny", "bank"].index))

    def test_quotes_have_a_source_of_the_same_date(self):
        for p in self.people:
            dates = {s["date"] for s in p["sources"]}
            for q in p["phrases"]:
                self.assertIn(q["date"], dates, (p["key"], q["text"][:30]))
                self.assertLessEqual(len(q["text"].split()), 15, (p["key"], q["text"][:30]))

    def test_events_carry_a_level_and_people_events_a_source(self):
        for e in self.data["events_2026"]:
            self.assertIn(e["cert"], ("1차", "2차"), e["date"])
            for s in e["src"]:
                self.assertRegex(s["url"], r"^https://[a-z0-9.-]+\.[a-z]{2,}/", e["date"])
            if e.get("keys"):
                self.assertTrue(e["src"], f"{e['date']}: 사람이 나오는 사건은 출처가 있어야 한다")
        self.assertIn('확인 수준 ${e.cert', read("people.js"))           # 띠의 title에 확인 수준 · 출처

    def test_camp_is_the_operator_scale(self):
        # 2026-11-16 사용자 결정 — 성향은 운영자 분류(강경 ↔ 온건 일곱 단계 + 미정). 옛 진영 꼬리표의 라벨 출처 칸은 없다
        for p in self.people:
            self.assertIn(p["camp"], CAMPS, p["key"])
            self.assertNotIn("camp_src", p, p["key"])
            self.assertNotIn("camp_cert", p, p["key"])
        m = re.search(r"const CAMP_ORDER = (\[[^\]]*\]);", read("people.js"))
        self.assertEqual(tuple(json.loads(m.group(1))), CAMP_ORDER)
        self.assertIn("운영자", self.data["camp_note"])

    def test_people_have_unique_plain_keys(self):
        self.assertGreaterEqual(len(self.people), 12)
        self.assertEqual(len(self.keys), len(self.people))
        for p in self.people:
            self.assertRegex(p["key"], r"^[a-z]+$")

    def test_person_fields(self):
        for p in self.people:
            k = p["key"]
            for f in ("name_ko", "name_en", "role_short", "bg_type", "bg_line", "watch", "conf"):
                self.assertTrue(isinstance(p[f], str) and p[f].strip(), f"{k}.{f}")
            self.assertIn(p["seat"], SEATS, k)
            self.assertIn(p["camp"], CAMPS, k)
            self.assertIsInstance(p["voter_2026"], bool, k)
            self.assertIsInstance(p["voter_2027"], bool, k)
            if p["seat"] == "bank":
                self.assertIn(p["district"], range(1, 13), k)
            for f in ("stance_now", "stance_start_2026"):
                v = p[f]
                if v is not None:
                    self.assertTrue(-2 <= v <= 2 and abs(v * 2 - round(v * 2)) < 1e-9, f"{k}.{f}={v}")
            for side in ("usual", "hawk_surprise", "dove_surprise"):
                items = p["baseline"][side]
                self.assertTrue(items and all(isinstance(t, str) and t.strip() for t in items), f"{k}.baseline.{side}")
            for d in p["dissents_2026"]:
                self.assertRegex(d["date"], DATE)
                self.assertIn(d["side"], SIDES, k)

    def test_person_asof_is_newer_than_the_page(self):
        # 몇 사람만 고친 날은 머리의 asof를 옮기지 않고 그 사람 칸에 asof를 적는다(2027-01-02 — 안 고친 사람까지 새 자료로 보이지 않게)
        for p in self.people:
            if "asof" in p:
                self.assertRegex(p["asof"], DATE, p["key"])
                self.assertGreater(p["asof"], self.data["asof"], p["key"])
        self.assertIn('p.asof ? el("span", { class: "tag"', read("people.js"))

    def test_an_unscaled_person_is_not_called_silent(self):
        # 위치 눈금이 없는 까닭은 사람마다 다르다 — 화면이 '금리 발언 없음'이라 못박지 않는다(2027-01-02: 데일리는 11월에 금리를 여러 번 말했다)
        self.assertNotIn("금리 발언 없음", read("people.js"))

    def test_sources_are_https_links(self):
        for p in self.people:
            self.assertTrue(p["sources"], p["key"])
            for s in p["sources"]:
                self.assertRegex(s["url"], r"^https://[a-z0-9.-]+\.[a-z]{2,}/", p["key"])
                self.assertTrue(s["outlet"].strip(), p["key"])

    def test_journey_stops(self):
        for p in self.people:
            self.assertTrue(p["journey"], p["key"])
            for j in p["journey"]:
                self.assertIn(j["kind"], KINDS, p["key"])
                self.assertIn(j["cert"], CERTS, p["key"])
                self.assertTrue(j["org"] or j["org_ko"], p["key"])
                lat, lon = j["lat"], j["lon"]
                self.assertEqual(lat is None, lon is None, p["key"])
                if lat is not None:
                    self.assertTrue(-90 <= lat <= 90 and -180 <= lon <= 180, (p["key"], lat, lon))

    def test_meetings_and_districts_point_at_the_roster(self):
        off_roster = {"miran"}                                     # 반대표 기록에만 나오는 전 이사 — people.js의 OFFROSTER
        self.assertIn("miran: {", read("people.js"))
        by_key = {p["key"]: p for p in self.people}
        for m in self.data["meetings_2026"]:
            self.assertRegex(m["date"], DATE)
            for d in m.get("dissents", []):
                self.assertIn(d["key"], self.keys | off_roster)
                self.assertIn(d["side"], SIDES)
                if d["key"] in by_key:                                    # 회의 → 사람 방향도
                    self.assertIn({"date": m["date"], "side": d["side"]}, by_key[d["key"]]["dissents_2026"], d["key"])
        for e in self.data["events_2026"]:
            self.assertLessEqual(set(e.get("keys", [])), self.keys)
        ns = sorted(d["n"] for d in self.data["districts"])
        self.assertEqual(ns, list(range(1, 13)))
        for d in self.data["districts"]:
            self.assertIn(d["president_key"], self.keys, d["n"])
            self.assertTrue(isinstance(d.get("approx"), str) and d["approx"].strip(), d["n"])   # 주의 줄이 '지구마다 근사 설명'을 약속한다 — 화면은 표의 줄 · 지도 표지에
            pres = by_key[d["president_key"]]
            if d["n"] == 2:
                self.assertEqual(pres["seat"], "ny")
            else:
                self.assertEqual((pres["seat"], pres["district"]), ("bank", d["n"]), d["n"])

    def test_ledger_tallies_and_chairs(self):
        # 표결 장부의 '칸 합'(people.js)은 배포된 화면에서만 '?'를 띄우고, 의장 키가 틀리면 그 표시도 없다 — 회의 결과를 손으로
        # 옮길 때(12월 회의 등) 여기서 먼저 본다. 칸을 세는 규칙은 people.js와 같다: 2026 투표권자 가운데 지금 자리 시작일(memberSince —
        # 지금 자리 기록의 note에 적힌 날짜) 이후인 사람 + 명단 밖 위원(OFFROSTER)은 until까지
        off = re.search(r'const OFFROSTER = \{ miran: \{[^}]*until: "(\d{4}-\d{2}-\d{2})" \} \};', read("people.js"))
        self.assertIsNotNone(off, "people.js의 OFFROSTER 꼴이 다르다 — 이 검사도 같이 고친다")
        until = off.group(1)
        voters = [p for p in self.people if p["voter_2026"]]
        self.assertEqual(len(voters), 12)

        def since(p):
            j = next((x for x in p["journey"] if x.get("now") and x.get("from") == "2026"), None)
            m = re.search(r"(\d{4})-(\d{2})(?:-(\d{2}))?", (j or {}).get("note") or "")
            return f"{m.group(1)}-{m.group(2)}-{m.group(3) or '01'}" if j and m else None
        for m in self.data["meetings_2026"]:
            day = m["date"]
            self.assertIn(m["chair"], self.keys, f"{day}: 의장 {m['chair']!r}이 명단의 키가 아니다")
            dis = [x["key"] for x in m.get("dissents", [])]
            self.assertEqual(len(dis), len(set(dis)), day)
            self.assertEqual(m["vote"] is None, m["decision"] == "예정", f"{day}: 표가 없는 회의만 '예정'")
            if m["vote"] is None:
                self.assertEqual(dis, [], day)
                continue
            got = re.fullmatch(r"(\d{1,2})-(\d{1,2})", m["vote"])
            self.assertIsNotNone(got, f"{day}: 표 {m['vote']!r}")
            a, b = int(got.group(1)), int(got.group(2))
            seated = {p["key"] for p in voters if not since(p) or since(p) <= day} | ({"miran"} if day <= until else set())
            self.assertLessEqual(set(dis), seated, f"{day}: 반대표를 낸 사람이 그때 위원이 아니다")
            self.assertEqual((a, b), (len(seated) - len(dis), len(dis)),
                             f"{day}: 발표 {m['vote']} ≠ 칸 합 {len(seated) - len(dis)}-{len(dis)}")

    def test_every_2026_dissent_appears_in_a_meeting(self):
        held = {(m["date"], d["key"], d["side"]) for m in self.data["meetings_2026"] for d in m.get("dissents", [])}
        for p in self.people:
            for d in p["dissents_2026"]:
                self.assertIn((d["date"], p["key"], d["side"]), held, p["key"])

    def test_year_fields_follow_the_naming_rule(self):
        # 해마다 바뀌는 칸은 이름 끝에 연도(<이름>_<연도>)를 붙이고, people.js는 보는 날의 해로 그 이름을 지어 읽는다(2026-11-29 감사:
        # 해마다 코드 51곳 · 자료 429곳을 손으로 옮기던 일). 규칙은 자료 머리 주석에 적고, 칸 이름은 그 규칙 밖으로 나가지 않는다
        head = read("people-data.js").split("window.PEOPLE_DATA", 1)[0]
        for name in ("voter_<연도>", "dissents_<연도>", "stance_start_<연도>", "meetings_<연도>", "events_<연도>"):
            self.assertIn(name, head, "자료 머리 주석에 연도 칸 이름 규칙이 없다")
        yearly = re.compile(r"^(?P<name>[a-z_]+?)_(?P<y>\d{4})$")
        top = {k: yearly.match(k) for k in self.data if re.search(r"\d{4}", k)}
        for k, m in top.items():
            self.assertIsNotNone(m, f"{k}: 연도가 든 칸은 <이름>_<연도> 꼴")
            self.assertIn(m["name"], ("meetings", "events"), k)
            self.assertTrue(2020 <= int(m["y"]) <= 2099, k)
            self.assertIsInstance(self.data[k], list, k)
            for x in self.data[k]:                                        # 그 해의 칸에는 그 해의 날짜만
                self.assertTrue(x["date"].startswith(m["y"] + "-"), f"{k}: {x['date']}")
        meeting_years = {m["y"] for m in top.values() if m["name"] == "meetings"}
        self.assertTrue(meeting_years, "회의 칸(meetings_<연도>)이 하나도 없다")
        voter_years = set()
        for p in self.people:
            for k in p:
                if not re.search(r"\d{4}", k):
                    continue
                m = yearly.match(k)
                self.assertIsNotNone(m, f"{p['key']}.{k}: 연도가 든 칸은 <이름>_<연도> 꼴")
                self.assertIn(m["name"], ("voter", "dissents", "stance_start"), f"{p['key']}.{k}")
                self.assertTrue(2020 <= int(m["y"]) <= 2099, f"{p['key']}.{k}")
                if m["name"] == "voter":
                    voter_years.add(m["y"])
                    self.assertIsInstance(p[k], bool, f"{p['key']}.{k}")
                if m["name"] == "dissents":
                    self.assertTrue(all(d["date"].startswith(m["y"] + "-") for d in p[k]), f"{p['key']}.{k}")
        for y in voter_years | meeting_years:                             # 한 해의 명단은 모두에게 있거나 아무에게도 없다(일부만 넣으면
            have = [p["key"] for p in self.people if f"voter_{y}" in p]   # 나머지가 '명단 미반영'으로 섞인다). 회의가 있는 해는 명단도
            self.assertEqual(len(have), len(self.people), f"voter_{y}: 일부 사람에게만 있다 — {have}")

    def test_page_reads_the_year_fields_by_year(self):
        # people.js에 연도가 박힌 칸 이름이 없다 — 연도(Y = todayKST()의 해, 장부의 해 MY)로 이름을 지어 읽는다. 연도 숫자는
        # 명단 밖 위원(OFFROSTER — 그 장부의 해가 사실 자료)에만 남는다. 주석의 날짜(운영자 결정일 등)는 세지 않는다
        js = read("people.js")
        self.assertIsNone(re.search(r"[a-z_]+_20\d\d", js), "연도가 박힌 칸 이름(예: voter_2026)이 남았다")
        for code in ('const Y = +todayKST().slice(0, 4);', 'DATA["meetings_" + MY]', 'p["voter_" + y]', '"stance_start_" + MY',
                     'p["dissents_" + MY]', 'DATA["events_" + MY]', 'DATA["meetings_" + y]', '"올해 명단 미반영"', "다음 해 일정 미입력("):
            self.assertIn(code, js)
        bare = re.sub(r"/\*.*?\*/", "", js, flags=re.S)                     # 덩이 주석을 빼고
        bare = re.sub(r"(?m)(^|\s)//\s.*$", "", bare)                        # 줄 끝 주석도(주소의 //는 앞이 공백이 아니라 남는다)
        left = [ln.strip() for ln in bare.splitlines() if re.search(r"20[2-9]\d", ln)]
        self.assertEqual(len(left), 1, left)
        self.assertTrue(left[0].startswith("const OFFROSTER = "), left)
        self.assertIn('year: 2026, until: "2026-05-22"', left[0])          # 그 해 장부에서만 명단 밖 위원을 줄에 넣는다(o.year === MY)
        self.assertIn("if (o.year === MY)", js)

    def test_map_is_precomputed_paths(self):
        mp = self.data["map"]
        self.assertTrue(mp["w"] > 0 and mp["h"] > 0)
        self.assertGreaterEqual(len(mp["paths"]), 48)
        for st, d in mp["paths"].items():
            self.assertRegex(st, r"^[A-Z]{2}$")
            self.assertRegex(d if isinstance(d, str) else d.get("d", ""), r"^M[-0-9.,\sMLZz]+$", st)


def load_notes(text):
    """people-notes.js → dict. 꼴이 다르면 ValueError(머리 주석 + window.PEOPLE_NOTES = {JSON}; 한 문장만)."""
    m = re.fullmatch(r"\s*(?:/\*(?:(?!\*/).)*\*/\s*)?window\.PEOPLE_NOTES = (\{.*\});\s*", text, re.S)
    if not m:
        raise ValueError("people-notes.js는 머리 주석과 window.PEOPLE_NOTES = {...}; 한 문장이어야 한다")
    return json.loads(m.group(1))


NOTE_VENUES = {"연설", "인터뷰", "대담", "연설·대담", "연설·인터뷰", "기자회견", "의회 증언", "기고", "발언"}
NOTE_CERTS = {"원문 확인", "보도 확인", "출처 미확인"}
NOTE_TONES = {"up", "mid", "down"}
HANGUL = re.compile(r"[가-힣]")


class NotesTest(unittest.TestCase):
    """발언 정리(2026-11-16, people-notes.js) — 운영자가 받은 요약을 이 저장소가 다시 쓴 것. 꼴 · 범위 · 출처 · 인용의 길이."""
    @classmethod
    def setUpClass(cls):
        cls.notes = load_notes(read("people-notes.js"))
        cls.people = {p["key"]: p for p in load_data(read("people-data.js"))["people"]}

    def test_shape(self):
        n = self.notes
        self.assertRegex(n["asof"], DATE)
        self.assertIn("다시 쓴", n["about"])
        for name in ("topics", "issues"):
            keys = [k for k, _ in n[name]]
            self.assertEqual(len(keys), len(set(keys)), name)
            for k, label in n[name]:
                self.assertRegex(k, r"^[a-z]+$", name)
                self.assertTrue(label.strip(), name)
        for k, o in n["others"].items():
            self.assertNotIn(k, self.people, k)                          # 연준 밖 사람만
            for f in ("name_ko", "name_en", "org", "role", "region"):
                self.assertTrue(isinstance(o[f], str) and o[f].strip(), f"{k}.{f}")

    def test_each_note(self):
        n = self.notes
        topics, issues = {k for k, _ in n["topics"]}, {k for k, _ in n["issues"]}
        ids = [x["id"] for x in n["notes"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(n["notes"])
        for x in n["notes"]:
            i = x["id"]
            self.assertIn(x["who"], set(self.people) | set(n["others"]), i)
            self.assertRegex(x["date"], DATE, i)
            self.assertLessEqual(x["date"], n["asof"], i)
            self.assertEqual(i, f"{x['who']}-{x['date'].replace('-', '')}" + i[len(x['who']) + 9:], i)
            self.assertRegex(i[len(x["who"]) + 9:], r"^[a-z]?$", i)        # 같은 날 둘이면 끝에 b · c
            self.assertIn(x["venue"], NOTE_VENUES, i)
            self.assertIn(x["cert"], NOTE_CERTS, i)
            if x["cert"] == "출처 미확인":
                self.assertTrue(x.get("date_note"), f"{i}: 확인하지 못한 날짜는 date_note로 그렇다고 적는다")
            else:
                self.assertRegex(x["src"], r"^https://[^\s]+$", i)
            self.assertTrue(8 <= len(x["head"]) <= 70, i)
            for k, v in x["chips"].items():
                self.assertIn(k, issues, i)
                self.assertEqual(len(v), 2, i)
                self.assertTrue(v[0].strip() and len(v[0]) <= 22, f"{i}.{k}: 칩 글은 22자까지")
                self.assertIn(v[1], NOTE_TONES, i)
            if x["who"] in self.people:
                self.assertIn("next", x["chips"]) if x["who"] != "barr" else None
            self.assertTrue(x["points"], i)
            for pt in x["points"]:
                self.assertIn(pt["t"], topics, i)
                self.assertTrue(pt["s"].strip() and len(pt["s"]) <= 260, f"{i}: 문장은 260자까지")
                self.assertLessEqual(set(pt) - {"t", "s", "q"}, set(), i)
                if "q" in pt:
                    self.assertLessEqual(len(pt["q"].split()), 25, f"{i}: 인용은 짧게(25단어까지)")
                    self.assertIsNone(HANGUL.search(pt["q"]), f"{i}: 인용은 발언자 본인의 영어 원문")

    def test_page_wires_the_notes(self):
        page, js = read("people.html"), read("people.js")
        for id_ in ("sec-talks", "nt-tabs", "nt-board", "nt-topic", "nt-other", "nt-lede"):
            self.assertIn(f'id="{id_}"', page, id_)
        self.assertIn('["sec-talks", "발언 정리"]', js)
        self.assertIn("window.PEOPLE_NOTES", js)
        self.assertIn('"기타 — 세계 주요 인사"', js)


if __name__ == "__main__":
    unittest.main()
