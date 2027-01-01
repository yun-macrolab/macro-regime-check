"""연준 입체 지도(site/fed-map.html · fed-map.css · fed-map.js · fed-map-buildings.js · vendor-three.js)의 정적 검사 — 글자만 본다.
표준 라이브러리만, 네트워크 불필요.

  껍데기   머리 · CSP가 인물 페이지와 글자까지 같다 · 싣는 것은 글꼴뿐 · 자료 → three.js → 그리기 순 · 인물 페이지와 서로 잇는다
  표시     '참고 — 예측 아님 · 초안 · 단순화한 모형'이 보인다 · 비공개 쪽 낱말과 견본의 검사용 코드가 없다 · 그림 파일이 없다
  건물     걸어온 길의 종류마다 작은 건물이 있다 · 13곳의 번호가 이사회(0)와 지구 번호에 하나씩 · 윤곽이 그 도시에 있고 높이가 말이 되는 범위 · 모형과 설명이 곳마다 있다
  발언     파일 검사(RM · rm* · checkRemarks)가 people.js와 글자까지 같다 — 한쪽만 고치면 여기서 떨어진다
  고지     THIRD_PARTY_NOTICES.md의 three.js(MIT) · OpenStreetMap(ODbL) · 화면의 출처 줄 · README의 테스트 수
화면이 도는지는 scripts/test_fed_map_render.cjs가, 건물 모양과 속도는 브라우저로 본다.

실행:  python -X utf8 scripts/test_fed_map_site.py
"""
import json
import os
import re
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(REPO, "site")
FILES = ("fed-map.html", "fed-map.css", "fed-map.js", "fed-map-buildings.js")      # vendor-three.js는 남의 코드라 낱말 검사 밖


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


def site(name):
    return read("site", name)


def assigned(text, name):
    """window.<name> = <JSON>; 꼴의 자료 파일 → 값(앞에 머리 주석 하나)."""
    m = re.fullmatch(r"\s*(?:/\*(?:(?!\*/).)*\*/\s*)?window\.%s = (.*?);?\s*" % name, text, re.S)
    if not m:
        raise ValueError(f"머리 주석과 window.{name} = …; 한 문장이어야 한다")
    return json.loads(m.group(1))


def remark_rules(js):
    """발언 파일 검사의 조각 → {이름: 글자}. const는 한 줄이거나 '};'로 끝나는 여러 줄, function은 첫 칸의 '}'까지."""
    out = {m.group(1): m.group(0) for m in re.finditer(r"^function (rm(?:Day|Text|Keys|Quote|Item|Stamp|Sources)|checkRemarks)\(.*?^\}", js, re.M | re.S)}
    out["RM"] = re.search(r"^const RM = \{.*?^\};", js, re.M | re.S).group(0)
    for name in ("RM_INVISIBLE", "RM_PATH"):
        out[name] = re.search(rf"^const {name} = .*?;", js, re.M).group(0)
    return out


class ShellTest(unittest.TestCase):
    def setUp(self):
        self.page = site("fed-map.html")

    def test_document_head(self):
        self.assertTrue(self.page.startswith('<!doctype html>\n<html lang="ko">'))
        self.assertIn("<title>매크로 관측실 · 연준 입체 지도</title>", self.page)
        self.assertIn('<meta name="description"', self.page)
        self.assertNotIn("noindex", self.page)
        self.assertNotIn("<style", self.page)

    def test_policy_is_the_same_as_the_people_page(self):
        csp = [re.search(r'<meta http-equiv="Content-Security-Policy" content="[^"]+">', p).group(0) for p in (self.page, site("people.html"))]
        self.assertEqual(csp[0], csp[1])

    def test_only_fonts_come_from_outside(self):
        hosts = set(re.findall(r'<(?:link|script)\b[^>]*?(?:href|src)="https?://([^/"]+)', self.page))
        self.assertEqual(hosts, {"fonts.googleapis.com", "fonts.gstatic.com"})

    def test_data_then_library_then_drawing(self):
        srcs = re.findall(r'<script src="([\w.-]+\.js)"></script>', self.page)
        self.assertEqual(srcs, ["people-data.js", "fed-map-buildings.js", "vendor-three.js", "fed-map.js"])
        for s in srcs:
            self.assertTrue(os.path.isfile(os.path.join(SITE, s)), s)

    def test_pages_link_each_other(self):
        self.assertIn('<a class="back" href="people.html">', self.page)
        self.assertEqual(site("people.html").count('<a href="fed-map.html">'), 2)          # 머리말 · 지구 지도 아래
        js = site("fed-map.js")
        self.assertIn('PEOPLE_PAGE = "people.html"', js)
        self.assertIn('PEOPLE_PAGE + "#sec-dmap"', js)
        self.assertIn('id="sec-dmap"', site("people.html"))

    def test_marks_are_visible(self):
        head = self.page[self.page.index("<header>"):self.page.index("</header>")]
        for word in ("참고 — 예측 아님", "초안", "단순화한 모형"):
            self.assertIn(word, head)
        self.assertIn("크기를 서로 견줄 수 없고", self.page)

    def test_no_private_wording_no_sample_leftovers_no_pictures(self):
        for name in FILES:
            text = site(name)
            for word in ("비공개", "분석실", "fed_people", "page_data", "평가 로그", "agree", "견본", "__hero", "192.168", "localhost",
                         'query.has("test")', "userAgent"):
                self.assertNotIn(word, text, f"{name}: {word}")
            self.assertIsNone(re.search(r"<img\b|data:image/|\.(?:png|jpe?g|webp|glb|gltf)\b", text, re.I), name)
            self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}", text), name)


class BuildingTest(unittest.TestCase):
    def setUp(self):
        self.b = assigned(site("fed-map-buildings.js"), "FED_BUILDINGS")
        self.people = assigned(site("people-data.js"), "PEOPLE_DATA")
        self.js = site("fed-map.js")

    def test_thirteen_sites_match_the_districts(self):
        want = [0] + sorted(d["n"] for d in self.people["districts"])
        self.assertEqual(want, list(range(13)))
        self.assertEqual(sorted(x["n"] for x in self.b), want)

    def test_every_site_has_its_model_place_and_words(self):
        for name, pattern in (("AT", r"const AT = \{(.*?)\};"), ("FACE", r"FACE = \{(.*?)\}"), ("NEW", r"const NEW = \{(.*?)\};")):
            body = re.search(pattern, self.js, re.S).group(1)
            self.assertEqual(sorted(int(n) for n in re.findall(r"(?:^|[ ,])(\d+): ", body)), list(range(13)), name)
        look = self.js[self.js.index("const LOOK = {"):]
        for n in range(13):
            self.assertRegex(look, rf"(?m)(?:^\s*|[{{,]\s*){n}(?:\(|: )", f"모형 {n}")

    def test_every_kind_of_step_has_its_small_building(self):
        kinds = set(re.findall(r"(\w+): \[", re.search(r"const KIND = \{(.*?)\};", self.js).group(1)))
        used = {j["kind"] for p in self.people["people"] for j in p["journey"]}
        self.assertLessEqual(used, kinds, "새 종류가 생기면 fed-map.js의 KIND와 SMALL에 더한다")
        body = self.js[self.js.index("const SMALL = {"):self.js.index("const smallOf = ")]
        small = set(re.findall(r"^    (\w+)\(k\) \{", body, re.M))
        self.assertEqual(small, (kinds - {"fed"}) | {"home"})          # 연준 자리는 그 건물을 줄여 쓴다
        self.assertIn("작은 건물은 실제 모습이 아니라 종류를 나타낸다", self.js)

    def test_outlines_lie_in_their_city_and_heights_are_sane(self):
        place = {d["n"]: (d["lat"], d["lon"]) for d in self.people["districts"]}
        place[0] = (self.people["board"]["lat"], self.people["board"]["lon"])
        for x in self.b:
            ring = x["ring"]
            self.assertGreaterEqual(len(ring), 4, x["n"])
            lat, lon = place[x["n"]]
            for la, lo in ring:
                self.assertLess(abs(la - lat) + abs(lo - lon), 0.2, x["n"])           # 도시 표지에서 20km 안쪽
            size = [max(c) - min(c) for c in zip(*ring)]
            self.assertTrue(all(0.0002 < s < 0.004 for s in size), (x["n"], size))      # 20m ~ 400m
            self.assertTrue(15 < x["h"] < 200, (x["n"], x["h"]))
            self.assertRegex(x["osm"], r"^(way|relation)/\d+$")
            self.assertTrue(x["hnote"] and x["look"], x["n"])


class RemarkRuleTest(unittest.TestCase):
    def test_the_rules_are_the_people_page_rules_letter_by_letter(self):
        mine, theirs = remark_rules(site("fed-map.js")), remark_rules(site("people.js"))
        self.assertEqual(len(mine), 11)
        self.assertEqual(set(mine), set(theirs))
        for name in mine:
            self.assertEqual(mine[name], theirs[name], f"{name} — people.js와 fed-map.js를 함께 고친다")

    def test_only_the_shared_remark_file_is_read(self):
        self.assertEqual(re.findall(r'fetch\("([^"]+)"', site("fed-map.js")), ["data/people_remarks.json"])


class NoticeTest(unittest.TestCase):
    def test_notices_and_credits(self):
        notes, page = read("THIRD_PARTY_NOTICES.md"), site("fed-map.html")
        for word in ("## three.js `site/vendor-three.js`", "Copyright © 2010-2026 three.js authors",
                     "## OpenStreetMap 건물 윤곽 `site/fed-map-buildings.js`", "opendatacommons.org/licenses/odbl"):
            self.assertIn(word, notes)
        self.assertIn("MIT License", site("vendor-three.js")[:300])
        self.assertIn("ODbL", site("fed-map-buildings.js")[:200])
        shown = page[page.index("<footer>"):page.index('<div id="about"')]              # 접힌 설명 밖 — 늘 보이는 줄
        self.assertIn('<a class="osm" href="https://www.openstreetmap.org/copyright">© OpenStreetMap</a>', shown)

    def test_library_version_is_told_once_everywhere(self):
        v = re.search(r"three\.js (\d+\.\d+\.\d+)", site("vendor-three.js")[:300]).group(1)
        for name in ("THIRD_PARTY_NOTICES.md", os.path.join("docs", "fed-map.md")):
            self.assertIn(v, read(name), name)

    def test_readme_tells_the_page_and_counts(self):
        readme = read("README.md")
        self.assertIn("### 연준 인물 — 입체 지도", readme)
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        py_part, node_part = m.group(3).split(" / node: ")
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertRegex(py_part, rf"(^|· )연준 입체 지도 {mine}( ·|$)")
        cjs = len(re.findall(r"^test\(", read("scripts", "test_fed_map_render.cjs"), flags=re.M))
        self.assertRegex(node_part, rf"(^| · )연준 입체 지도 그리기 {cjs}( · |$)")


if __name__ == "__main__":
    unittest.main()
