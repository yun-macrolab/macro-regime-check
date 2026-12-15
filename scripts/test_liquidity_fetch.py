#!/usr/bin/env python3
"""지준·재정 참고 자료(liquidity_fetch) 테스트 — 산식(손으로 셀 수 있는 합성 자료), 13주 나눔의 합·91일 근처, 규칙 카드와
같은 지준/GDP 값, 재정(정확히 12개 달·같은 분기·네 분기 앞), 칸마다 실패·직전 값 이어 싣기, 이용 조건 목록, 문구 원칙
(판정 낱말 없음), 화면·워크플로 연결. 2026-11-15 더한 두 칸 — 연준 보유 국채의 잔존만기 구간(13주 변화·91일 근처)과 국채
잔존만기별 민간 보유(미 재무부 MSPD 종목별 잔액 − 뉴욕 연은 SOMA: 종목별 합·연준 보유는 잔액까지·달력 구간·듀레이션·10년물
환산·1년 전, 요청 차례·예산·실패·캐시·옛 기록일).

실행:  python -m unittest discover -s scripts   (저장소 루트에서)
네트워크 불필요 — FRED는 가짜 loader 또는 합성 캐시(--offline), 미 재무부·뉴욕 연은은 가짜 수신기(FakeHold — 종목은 CUSIP 꼴만
맞춘 가짜). 숫자는 모두 지어낸 것이다.
"""
import os, sys, io, re, json, random, datetime, tempfile, threading, unittest, shutil, contextlib, http.client
from unittest import mock

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import liquidity_fetch as liq
import ai_invest_fetch as ai
import regime_check as rc
import regime_rules as rr
import render_public as rp
from test_render_public import FORBIDDEN_TEXT
from test_oil_fetch import SLOW_REQUEST, GateFred, SlowFred, later_first, ticking, one_by_one

REPO = os.path.dirname(SCRIPTS)
D = datetime.date
NOW = datetime.datetime(2026, 10, 30, 1, 30, tzinfo=datetime.timezone.utc)
# 판정·방향 낱말 — 공개 카드 어디에도 없어야 한다(FORBIDDEN_TEXT에 더해)
VERDICT = ("판정", "충족", "신호", "경보", "전망", "매수", "매도", "⚠", "강세", "약세", "호재", "악재", "우려", "부담",
           "상승", "하락", "→", "긴축", "완화", "위험")
# 카드 주제 낱말 — FORBIDDEN_TEXT의 '재정'은 이 꼴로만 허용한다(재정 우위 같은 해석 낱말은 여전히 막는다)
TOPIC = ("지준·재정", "재정수지")


def wednesdays(start, end):
    out, d = [], start
    while d <= end:
        out.append(d)
        d += datetime.timedelta(days=7)
    return out


def months(start, end):
    out, (y, m) = [], (start.year, start.month)
    while D(y, m, 1) <= end:
        out.append(D(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def quarters(start, end):
    return [d for d in months(start, end) if d.month in (1, 4, 7, 10)]


def step(before, after, at=D(2026, 8, 1)):
    return lambda d: before if d < at else after


def world(end=D(2026, 10, 28)):
    """13주(2026-07-29 → 2026-10-28): 지준 −95 = TGA +110(지준 쪽 −110) · 역레포 −19(+19) · 단기채 +57 · 이표채 −3 · 그 밖 −58.
    지준/GDP = 2,904 / 33,000 = 8.8%(하한 9.0 대비 −0.2%p ≈ −66bn). 재정 12개월 −1,920 · 1년 전 −1,800. 단위는 FRED 그대로."""
    wk = wednesdays(D(2025, 1, 1), end)
    lv = {"WRBWFRBL": step(3_100_000, 3_005_000), "WDTGAL": step(800_000, 910_000), "WLRRAL": step(50_000, 31_000),
          "WSHOBL": step(200_000, 257_000), "WSHONBNL": step(4_000_000, 3_997_000)}
    S = {sid: [(d, float(f(d))) for d in wk] for sid, f in lv.items()}
    S["WRESBAL"] = [(d, 2_904_000.0) for d in wk]
    qs = quarters(D(2025, 1, 1), D(2026, 7, 1))
    S["GDP"] = [(q, 30_000.0 + 500 * i) for i, q in enumerate(qs)]                       # 2026-07-01 = 33,000
    S["A091RC1Q027SBEA"] = [(q, 1_200.0 + 10 * i) for i, q in enumerate(qs)]             # 2026-07-01 = 1,260
    S["MTSDS133FMS"] = [(m, -160_000.0 if m >= D(2025, 10, 1) else -150_000.0) for m in months(D(2024, 1, 1), D(2026, 9, 1))]
    zq = quarters(D(2024, 1, 1), D(2026, 4, 1))
    S["BOGZ1FL313161110Q"] = [(q, 6_000.0 + 100 * i) for i, q in enumerate(zq)]          # 2026-04-01 = 6,900 · 1년 전 6,500
    S["BOGZ1FL313161275Q"] = [(q, 22_000.0) for q in zq]
    S["TREAS10Y"] = [(d, float(step(1_620_000, 1_626_000)(d))) for d in wk]          # 연준 보유 만기 구간(2026-11-15)
    S["TREAS5T10"] = [(d, float(step(490_000, 487_000)(d))) for d in wk]
    S["TREAS1T5"] = [(d, float(step(1_430_000, 1_440_000)(d))) for d in wk]
    S["DGS10"] = [(D(2025, 9, 30), 4.1), (D(2026, 9, 30), 4.0), (D(2026, 10, 28), 4.3)]   # 월말 이하 마지막 값만 쓴다
    return S


# ---------- 민간 보유(미 재무부 MSPD · 뉴욕 연은 SOMA) — 지어낸 종목 ----------
HREC, HYAGO = D(2026, 9, 30), D(2025, 9, 30)                                          # NOW(2026-10-30) 앞의 월말
SOMA_DATES = ["2026-10-28", "2026-09-23", "2026-09-16", "2025-09-24"]                  # 뉴욕 연은처럼 새것부터


def mspd_rows(record, scale=1.0):
    """지어낸 MSPD 표 3 행 — 한 종목이 여러 행(재발행)이고 잔액은 한 행에만, 백만 달러 글자(비공개 tsy_holdings 테스트와 같은 꼴).
    구간 합(십억 달러): 1년 이하 100(연준 100) · 1~5년 280(10) · 5~10년 150(45) · 10년 초과 120(60) — scale은 잔액에만."""
    y = record.year
    md = f"{record.month:02d}-{record.day:02d}"
    rows = [("Bills Maturity Value", "FAKEBIL01", "null", f"{y + 1}-01-29", "null"),
            ("Bills Maturity Value", "FAKEBIL01", "null", f"{y + 1}-01-29", f"{100000 * scale}"),
            ("Notes", "FAKENOT03", "4", f"{y + 3}-{md}", f"{200000 * scale}"),
            ("Notes", "FAKENOT03", "4", f"{y + 3}-{md}", "null"),
            ("Notes", "FAKENOT07", "4.5", f"{y + 7}-{md}", f"{150000 * scale}"),
            ("Bonds", "FAKEBND30", "5", f"{y + 30}-11-15", f"{120000 * scale}"),
            ("Inflation-Protected Securities", "FAKETIP05", "1.25", f"{y + 5}-{md}", f"{50000 * scale}"),   # 정확히 5년 = 1~5년
            ("Floating Rate Notes", "FAKEFRN02", "null", f"{y + 2}-{md}", f"{30000 * scale}"),
            ("Notes", "FAKEOLD01", "2", record.isoformat(), "5000"),                    # 기록일에 만기 — 빠진다
            ("Notes", "Total Unmatured Treasury Notes", "null", "null", "999999"),       # 합계 줄(9자리 아님) — 빠진다
            ("Federal Financing Bank", "FAKEFFB01", "null", f"{y + 3}-01-01", "3000")]   # 다른 종류 — 빠진다
    return [{"record_date": record.isoformat(), "security_class1_desc": c, "security_class2_desc": cu,
             "interest_rate_pct": r, "maturity_date": m, "outstanding_amt": o} for c, cu, r, m, o in rows]


def soma_items(scale=1.0):
    """지어낸 SOMA 행 — 달러 글자. 7년물 30%, 30년물 50%, 물가연동은 액면 + 보상분, 단기채는 잔액보다 많고(잔액까지만),
    기록일 전에 만기된 종목 하나."""
    return [{"cusip": "FAKENOT07", "parValue": f"{45_000e6 * scale:.0f}", "inflationCompensation": ""},
            {"cusip": "FAKEBND30", "parValue": f"{60_000e6 * scale:.0f}", "inflationCompensation": ""},
            {"cusip": "FAKETIP05", "parValue": f"{8_000e6 * scale:.0f}", "inflationCompensation": f"{2_000e6 * scale:.0f}"},
            {"cusip": "FAKEBIL01", "parValue": f"{500_000e6:.0f}", "inflationCompensation": ""},
            {"cusip": "FAKEGONE1", "parValue": "1000000000", "inflationCompensation": ""}]


class FakeHold:
    """미 재무부·뉴욕 연은 수신 대역(url, host, deadline) → bytes. 부른 주소를 적고, fail에 든 조각이 주소에 있으면 실패."""
    def __init__(self, latest=HREC, fail=(), bodies=None, clock=None, cost=0.0):
        self.latest, self.fail, self.bodies, self.calls = latest, set(fail), dict(bodies or {}), []
        self.clock, self.cost = clock, cost

    def __call__(self, url, host, deadline):
        self.calls.append((url, host))
        if self.clock:
            self.clock.t += self.cost
        if any(f in url for f in self.fail):
            raise OSError("원문 사유 https://bad.invalid/xyz-77")
        if url in self.bodies:
            return self.bodies[url]
        if url == liq.MSPD_URL + liq.MSPD_LATEST_Q:
            js = {"data": [{"record_date": self.latest.isoformat()}], "meta": {"total-pages": 400}}
        elif url.startswith(liq.MSPD_URL + "?filter=record_date:eq:"):
            d = D.fromisoformat(url.split("eq:")[1][:10])
            js = {"data": mspd_rows(d, 1.0 if d.year == HREC.year else 0.9), "meta": {"total-pages": 1}}
        elif url == liq.SOMA_DATES_URL:
            js = {"soma": {"asOfDates": SOMA_DATES}}
        elif url == liq.SOMA_URL.format("2026-09-23"):
            js = {"soma": {"holdings": soma_items()}}
        elif url == liq.SOMA_URL.format("2025-09-24"):
            js = {"soma": {"holdings": soma_items(0.8)}}
        else:
            raise OSError(f"모르는 주소 {url}")
        return json.dumps(js).encode("utf-8")


HOLD_URLS = [liq.MSPD_URL + liq.MSPD_LATEST_Q, liq.SOMA_DATES_URL, liq.MSPD_URL + liq.MSPD_MONTH_Q.format("2026-09-30"),
             liq.SOMA_URL.format("2026-09-23"), liq.MSPD_URL + liq.MSPD_MONTH_Q.format("2025-09-30"),
             liq.SOMA_URL.format("2025-09-24")]


class FakeFred:
    def __init__(self, data, fail=(), cache=()):
        self.data, self.fail, self.cache, self.calls = data, set(fail), set(cache), []

    def __call__(self, sid, cache_dir, offline=False, timeout=None):
        self.calls.append((sid, timeout))
        if sid in self.fail:
            raise RuntimeError(f"{sid}: 원문 사유 https://bad.invalid/xyz-77")
        return list(self.data[sid]), ("cache" if sid in self.cache else "net")


def run_both(mod, tmp, name, make_fred, now, clock=None, **fakes):
    """test_oil_fetch.run_both와 같되 main에 FRED 밖 가짜 수신을 넘긴다(fakes: main의 인자 이름 → 부를 때마다 새 가짜를 주는 함수).
    같은 가짜 수신으로 지금 방식(<tmp>/par)과 예전 방식(<tmp>/seq — 하나씩 차례로)의 main을 돌린다 → (두 결과 파일의 바이트, 두 로그).
    fedbs_fetch 테스트도 이것을 쓴다."""
    files, logs = [], []
    for kind in ("par", "seq"):
        out = os.path.join(tmp, kind, "data")
        buf = io.StringIO()
        kw = {"clock": clock()} if clock else {}
        kw.update({k: make() for k, make in fakes.items()})
        args = ["--out", out, "--work", os.path.join(tmp, kind, ".work")]
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            if kind == "seq":
                with mock.patch.object(mod, "load_all", one_by_one(mod)):
                    mod.main(args, fred_load=make_fred(), now=now, **kw)
            else:
                mod.main(args, fred_load=make_fred(), now=now, **kw)
        with open(os.path.join(out, name), "rb") as f:
            files.append(f.read())
        logs.append(buf.getvalue())
    return files, logs


def line_numbers(line):
    """지준 줄의 보이는 정수 — [지준 변화, TGA, 역레포, 단기채, 이표채, 그 밖]. 줄 끝의 부호 안내는 떼고 읽는다."""
    assert line.endswith(" " + liq.SIGN_NOTE), line
    head, rest = line[:-len(liq.SIGN_NOTE) - 1].split(" = ", 1)
    nums = [int(x.replace(",", "")) for x in re.findall(r"(?<![\d-])([+-]?[\d,]+)(?=bn \()", head)]
    nums += [int(x.replace(",", "")) for x in re.findall(r" ([+-]?[\d,]+)(?= ·|$)", rest)]
    return nums


class ArithmeticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.S = world()

    def setUp(self):
        self.tmp = tempfile.mkdtemp()                                               # 민간 보유의 원문 캐시는 여기에만
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_reserves_decomposition_adds_up(self):
        c = liq.calc_reserves(self.S)
        v = c["values"]
        self.assertEqual((c["date"], v["from"]), ("2026-10-28", "2026-07-29"))
        want = {"res": -95, "tga": -110, "rrp": 19, "bills": 57, "coupons": -3, "other": -58}
        for k, w in want.items():
            self.assertAlmostEqual(v[k], w, msg=k)
        self.assertAlmostEqual(v["tga"] + v["rrp"] + v["bills"] + v["coupons"] + v["other"], v["res"])
        self.assertEqual((v["res_level"], v["tga_level"]), (3005.0, 910.0))
        line, extra = liq.texts("reserves", v, c["date"])
        self.assertEqual(line, "지준 13주 변화 -95bn (2026-07-29~2026-10-28, 수요일) = 재무부 현금(TGA) -110 · "
                               "역레포(해외 공적 포함) +19 · 연준 단기채 +57 · 연준 이표채 -3 · 그 밖 -58 (부호는 지준 쪽)")
        self.assertEqual(line_numbers(line), [-95, -110, 19, 57, -3, -58])
        self.assertEqual(line.count("(부호는 지준 쪽)"), 1)                      # 숫자 사이가 아니라 줄 끝에 한 번
        self.assertTrue(extra[0].startswith("2026-10-28 지준 3,005bn · 재무부 현금(TGA) 910bn."), extra[0])

    def test_reserves_uses_the_last_common_wednesday(self):
        S = dict(self.S, WSHOBL=self.S["WSHOBL"][:-1])                         # 단기채가 한 주 늦다
        c = liq.calc_reserves(S)
        self.assertEqual((c["date"], c["values"]["from"]), ("2026-10-21", "2026-07-22"))

    def test_reserves_needs_an_observation_near_91_days_before(self):
        d1 = D(2026, 10, 28)
        for gap, ok in ((6, True), (7, False)):
            old = d1 - datetime.timedelta(days=91 + gap)
            S = {sid: [(old, 1000.0), (d1, 2000.0)] for sid in liq.BS.values()}
            if ok:
                self.assertEqual(liq.calc_reserves(S)["values"]["from"], old.isoformat())
            else:
                with self.assertRaises(liq.ItemError) as e:
                    liq.calc_reserves(S)
                self.assertEqual(e.exception.code, "format")
        S = {sid: [(d1 - datetime.timedelta(days=90), 1.0), (d1, 2.0)] for sid in liq.BS.values()}   # 91일이 안 된다
        with self.assertRaises(liq.ItemError):
            liq.calc_reserves(S)
        S = dict(self.S, WDTGAL=[(d + datetime.timedelta(days=1), v) for d, v in self.S["WDTGAL"]])   # 공통 날짜가 없다
        with self.assertRaises(liq.ItemError):
            liq.calc_reserves(S)

    def test_shown_numbers_add_up_even_when_each_rounds_away(self):
        base = liq.calc_reserves(self.S)["values"]
        cases = [dict(res=-0.6, tga=0.4, rrp=0.4, bills=0.4, coupons=0.4, other=-2.2),      # 각자 반올림하면 0+0+0+0−2 ≠ −1
                 dict(res=10.5, tga=2.5, rrp=3.5, bills=-0.5, coupons=1.5, other=3.5),     # 반올림이 짝수 쪽으로
                 dict(res=1234.4, tga=-1100.6, rrp=0.49, bills=2000.51, coupons=-0.5, other=334.44)]
        for case in cases:
            v = dict(base, **case)
            nums = line_numbers(liq.texts("reserves", v, "2026-10-28")[0])
            self.assertEqual(len(nums), 6, nums)
            self.assertEqual(sum(nums[1:]), nums[0], (case, nums))
            self.assertEqual(nums[0], round(case["res"]))
        line = liq.texts("reserves", dict(base, **cases[0]), "2026-10-28")[0]
        self.assertIn("그 밖 -1", line)
        self.assertIn("지준 13주 변화 -1bn", line)
        # 주 평균(규칙 카드)과 수요일 수준(이 나눔)의 13주 변화 차는 '조금'이 아니다(2026-11-10 점검: 실자료 중앙값 약 22bn, 최대
        # 176bn) — 그 크기를 적는다. 화면 읽는 법도 같은 뜻
        extra = liq.texts("reserves", base, "2026-10-28")[1]
        self.assertIn("13주 변화는 주에 따라 수십bn, 월말·분기말 수요일이 끼면 100bn 넘게 다를 수 있어", extra[-1])
        self.assertNotIn("조금 다르", " ".join(extra))
        guide = open(os.path.join(REPO, "site", "liquidity.js"), encoding="utf-8").read()
        self.assertIn("100bn 넘게", "".join(re.findall(r'"([^"]*)"', guide)))
        self.assertNotIn("조금 다릅니다", guide)
        line = liq.texts("reserves", dict(base, **cases[2]), "2026-10-28")[0]
        self.assertIn("지준 13주 변화 +1,234bn", line)

    def test_rule_matches_the_regime_check(self):
        for wres, gdp in ((self.S["WRESBAL"], self.S["GDP"]),
                          ([(d, 2_950_000.0 + 7 * i) for i, d in enumerate(wednesdays(D(2026, 1, 7), D(2026, 10, 21)))],
                           [(D(2026, 1, 1), 31_234.5), (D(2026, 4, 1), 32_100.25)])):
            S = {"WRESBAL": wres, "GDP": gdp}
            ind, _, _ = rc.compute(S, D(2026, 10, 30))
            c = liq.calc_rule(S)
            want = ind["reserves_gdp"]
            self.assertEqual(c["date"], want["asof"])
            self.assertEqual(c["values"]["gdp_quarter"], want["gdp_quarter"])
            self.assertAlmostEqual(c["values"]["value"], want["value"], places=4)
            self.assertEqual(c["values"]["low"], rr.TH["reserves_gdp_low"])
            self.assertAlmostEqual(c["values"]["gap_pp"], want["value"] - rr.TH["reserves_gdp_low"], places=4)
            self.assertAlmostEqual(c["values"]["gap_bn"], (want["value"] - rr.TH["reserves_gdp_low"]) / 100 * gdp[-1][1],
                                   places=3)
            self.assertEqual(c["values"]["gdp_bn"], gdp[-1][1])

    def test_rule_line(self):
        c = liq.calc_rule(self.S)
        v = c["values"]
        self.assertAlmostEqual(v["value"], 8.8)
        self.assertAlmostEqual(v["gap_bn"], -66.0)
        line, extra = liq.texts("rule", v, c["date"])
        self.assertEqual(line, "지준/명목GDP 8.80% (2026-10-28, GDP 2026Q3) · 규칙 하한 9.0% 대비 -0.20%p ≈ -66bn")
        self.assertIn("2026Q3 33,000bn", extra[0])
        line, _ = liq.texts("rule", dict(v, value=9.004, gap_pp=0.004, gap_bn=1.3), c["date"])
        self.assertIn("대비 0.00%p ≈ +1bn", line)                                   # 반올림해 0이면 부호 없이

    def test_rule_gap_is_the_visible_ratio_minus_the_floor(self):
        # 2026-11-10 점검: 비율을 4자리로 저장한 뒤 다시 반올림하고 차도 따로 반올림해, x.xx5 경계 바로 아래 주(약 0.5%)에는
        # 보이는 비율 − 하한 ≠ 보이는 차였다(9.434994 → '9.44%'·'+0.43%p') — 비율은 6자리로 한 번만, 차는 보이는 비율에서 뺀다
        S = {"WRESBAL": [(D(2026, 11, 4), 3_188_028.0)], "GDP": [(D(2026, 7, 1), 32_349.279)]}
        line = liq.texts("rule", liq.calc_rule(S)["values"], "2026-11-04")[0]
        self.assertIn("지준/명목GDP 9.86% (2026-11-04, GDP 2026Q3) · 규칙 하한 9.0% 대비 +0.86%p", line)
        rng = random.Random(11)
        for _ in range(3000):
            S = {"WRESBAL": [(D(2026, 11, 4), float(rng.randrange(2_700_000, 3_300_000)))],
                 "GDP": [(D(2026, 7, 1), rng.randrange(32_000_000, 34_000_000) / 1000)]}
            line = liq.texts("rule", liq.calc_rule(S)["values"], "2026-11-04")[0]
            ratio, gap = re.search(r"지준/명목GDP ([\d.]+)% .* 대비 ([+-]?[\d.]+)%p", line).groups()
            self.assertAlmostEqual(float(ratio) - 9.0, float(gap), places=9, msg=line)

    def test_fiscal(self):
        c = liq.calc_fiscal(self.S)
        v = c["values"]
        self.assertEqual(c["date"], "2026-09-01")
        self.assertAlmostEqual(v["sum12"], -1920)
        self.assertAlmostEqual(v["sum12_1y"], -1800)
        self.assertAlmostEqual(v["sum12_gdp"], -1920 / 33_000 * 100, places=4)
        self.assertAlmostEqual(v["interest_gdp"], 1260 / 33_000 * 100, places=4)
        self.assertAlmostEqual(v["bills_share"], 6900 / 28_900 * 100, places=4)
        self.assertAlmostEqual(v["bills_share_1y"], 6500 / 28_500 * 100, places=4)
        self.assertEqual((v["deficit_to"], v["interest_q"], v["bills_q"], v["gdp_quarter"]),
                         ("2026-09-01", "2026-07-01", "2026-04-01", "2026-07-01"))
        line, _ = liq.texts("fiscal", v, c["date"])
        self.assertEqual(line, "재정수지 12개월 합 -1,920bn (~2026-09, GDP의 5.8%) (1년 전 -1,800bn) · 연방 이자 지출 "
                               "1,260bn 연율(2026Q3, GDP의 3.8%) · 시장성 국채 중 단기채 23.9% (2026Q2, 1년 전 22.8%)")

    def test_fiscal_sum_needs_exactly_twelve_months(self):
        m = self.S["MTSDS133FMS"]
        S = dict(self.S, MTSDS133FMS=[p for p in m if p[0] != D(2025, 10, 1)])        # 이번 12개월의 첫 달이 빠졌다
        v = liq.calc_fiscal(S)["values"]
        self.assertIsNone(v["sum12"])
        self.assertIsNone(v["sum12_gdp"])
        self.assertAlmostEqual(v["sum12_1y"], -1800)
        line, _ = liq.texts("fiscal", v, "2026-09-01")
        self.assertTrue(line.startswith("재정수지 12개월 합: 12개 달이 다 있지 않음(~2026-09) · 연방 이자 지출"), line)
        S = dict(self.S, MTSDS133FMS=[p for p in m if p[0] != D(2025, 9, 1)])         # 1년 전 12개월의 마지막 달
        v = liq.calc_fiscal(S)["values"]
        self.assertAlmostEqual(v["sum12"], -1920)
        self.assertIsNone(v["sum12_1y"])
        self.assertNotIn("1년 전 —bn", liq.texts("fiscal", v, "2026-09-01")[0])
        self.assertNotIn("(1년 전", liq.texts("fiscal", v, "2026-09-01")[0])

    def test_interest_needs_gdp_of_the_same_quarter(self):
        S = dict(self.S, GDP=self.S["GDP"][:-1])                                    # GDP는 2026Q2까지, 이자는 2026Q3
        v = liq.calc_fiscal(S)["values"]
        self.assertIsNone(v["interest_gdp"])
        self.assertEqual(v["gdp_quarter"], "2026-04-01")
        self.assertAlmostEqual(v["sum12_gdp"], -1920 / 32_500 * 100, places=4)     # 12개월 합은 마지막 분기 GDP로
        line, _ = liq.texts("fiscal", v, "2026-09-01")
        self.assertIn("연방 이자 지출 1,260bn 연율(2026Q3) · ", line)

    def test_bills_share_uses_the_last_common_quarter(self):
        S = dict(self.S, BOGZ1FL313161275Q=self.S["BOGZ1FL313161275Q"][:-1])        # 그 밖 국채가 한 분기 늦다
        v = liq.calc_fiscal(S)["values"]
        self.assertEqual(v["bills_q"], "2026-01-01")
        self.assertAlmostEqual(v["bills_share"], 6800 / 28_800 * 100, places=4)
        self.assertAlmostEqual(v["bills_share_1y"], 6400 / 28_400 * 100, places=4)
        S = dict(self.S, BOGZ1FL313161110Q=[p for p in self.S["BOGZ1FL313161110Q"] if p[0] != D(2025, 4, 1)])
        v = liq.calc_fiscal(S)["values"]
        self.assertIsNone(v["bills_share_1y"])                                      # 네 분기 앞이 없으면 비운다(다른 분기로 대신하지 않는다)
        self.assertIn("(2026Q2, 1년 전 —)", liq.texts("fiscal", v, "2026-09-01")[0])
        S = dict(self.S, BOGZ1FL313161275Q=[(D(2020, 1, 1), 1.0)])                   # 겹치는 분기가 없다
        v = liq.calc_fiscal(S)["values"]
        self.assertEqual((v["bills_share"], v["bills_q"]), (None, None))
        self.assertNotIn("단기채", liq.texts("fiscal", v, "2026-09-01")[0])

    def test_observations_after_today_are_dropped(self):
        S = dict(self.S, WDTGAL=self.S["WDTGAL"] + [(D(2026, 11, 4), 999_999.0)],
                 MTSDS133FMS=self.S["MTSDS133FMS"] + [(D(2026, 11, 1), -1.0)])
        out = liq.compute({k: v for k, v in S.items()}, {}, NOW.date())
        self.assertEqual(out["reserves"]["date"], "2026-10-28")
        self.assertEqual(out["fiscal"]["values"]["deficit_to"], "2026-09-01")

    def test_wording(self):
        self.assertFalse([r for r in liq.REASONS.values() if "(" in r or ")" in r])   # '미수신(까닭)'이 겹 괄호가 되지 않게
        self.assertEqual(liq._s(-0.4), "0")
        self.assertEqual(liq._s(0.004, 2), "0.00")
        self.assertEqual(liq._s(-1234.5), "-1,234")
        self.assertEqual(liq._q("2026-10-01"), "2026Q4")

    def test_every_item_computes_and_texts_have_no_verdict_words(self):
        core = liq.compute(self.S, {}, NOW.date())
        self.assertNotIn("holdings", core)                                         # FRED 밖 칸은 load_holdings가 만든다
        core["holdings"] = liq.load_holdings(self.tmp, NOW.date(), dgs10=self.S["DGS10"], fetch=FakeHold())
        for spec in liq.ITEMS:
            c = core[spec["key"]]
            self.assertNotIsInstance(c, liq.ItemError, spec["key"])
            self.assertEqual(set(c["values"]), set(spec["values"]), spec["key"])
            line, extra = liq.texts(spec["key"], c["values"], c["date"])
            for t in [line, *extra, spec["title"], liq.NOTICE, liq.COMPUTED_NOTICE]:
                self.assertNotIn("None", t)
                body = t
                for ok in TOPIC:
                    body = body.replace(ok, "")
                for word in list(FORBIDDEN_TEXT) + list(VERDICT):
                    self.assertNotIn(word, body, (spec["key"], word))


    def test_maturity_levels_and_13_week_changes(self):
        c = liq.calc_maturity(self.S)
        v = c["values"]
        self.assertEqual((c["date"], v["from"]), ("2026-10-28", "2026-07-29"))
        self.assertEqual((v["y10p"], v["y10p_chg13"], v["y5_10"], v["y5_10_chg13"], v["y1_5"], v["y1_5_chg13"]),
                         (1626.0, 6.0, 487.0, -3.0, 1440.0, 10.0))
        line, extra = liq.texts("maturity", v, c["date"])
        self.assertEqual(line, "10년 초과 1,626bn(13주 +6) · 5~10년 487bn(13주 -3) · 1~5년 1,440bn(13주 +10) — 잔존만기 구간이라 "
                               "변화 ≠ 매입")                                             # 비공개 [지준·재정] 줄과 같은 숫자 꼴
        self.assertIn("13주 변화는 2026-07-29~2026-10-28 수요일 수준의 차다", extra[0])
        self.assertIn("'샀다'고 읽지 않는다", extra[1])
        S = dict(self.S, TREAS1T5=self.S["TREAS1T5"][:-1])                           # 한 줄이 한 주 늦으면 공통 마지막 수요일
        self.assertEqual(liq.calc_maturity(S)["date"], "2026-10-21")

    def test_maturity_without_a_near_base_keeps_levels_and_blanks_changes(self):
        d1 = D(2026, 10, 28)
        for gap, ok in ((6, True), (7, False)):
            old = d1 - datetime.timedelta(days=91 + gap)
            S = {sid: [(old, 1_000_000.0), (d1, 1_002_400.0)] for sid in liq.MATURITY.values()}
            v = liq.calc_maturity(S)["values"]
            self.assertEqual(v["y10p"], 1002.4)
            self.assertEqual((v["from"], v["y10p_chg13"]), (old.isoformat(), 2.4) if ok else (None, None), gap)
        line, extra = liq.texts("maturity", v, "2026-10-28")
        self.assertEqual(line, "10년 초과 1,002bn(13주 —) · 5~10년 1,002bn(13주 —) · 1~5년 1,002bn(13주 —) — 잔존만기 구간이라 변화 ≠ 매입")
        self.assertIn("13주 변화는 비운다", extra[0])
        S = {"TREAS10Y": [(d1, 1.0)], "TREAS5T10": [(d1 + datetime.timedelta(days=1), 1.0)], "TREAS1T5": [(d1, 1.0)]}
        with self.assertRaises(liq.ItemError):                                       # 공통 날짜가 없다
            liq.calc_maturity(S)

    def test_holdings_outstanding_sums_rows_per_security(self):
        out = liq.mspd_outstanding(mspd_rows(HREC), HREC)
        self.assertEqual(sorted(out), ["FAKEBIL01", "FAKEBND30", "FAKEFRN02", "FAKENOT03", "FAKENOT07", "FAKETIP05"])
        self.assertEqual((out["FAKEBIL01"]["out"], out["FAKENOT03"]["out"]), (100000.0, 200000.0))   # 잔액이 한 행에만
        self.assertEqual((out["FAKEBND30"]["cpn"], out["FAKEBIL01"]["cpn"]), (5.0, None))
        self.assertEqual(liq.mspd_outstanding(None, HREC), {})
        self.assertEqual(liq.mspd_outstanding([{"security_class2_desc": "FAKEX0001", "security_class1_desc": "Notes",
                                                "maturity_date": "아님", "outstanding_amt": "1"}, "행 아님"], HREC), {})
        fed = liq.soma_holdings(soma_items() + [{"cusip": "SHORT", "parValue": "1"}, {"cusip": "FAKEX0001", "parValue": "x"}, 7])
        self.assertEqual((fed["FAKENOT07"], fed["FAKETIP05"]), (45_000.0, 10_000.0))   # 백만 달러, 액면 + 물가 보상분
        self.assertNotIn("FAKEX0001", fed)

    def test_holdings_durations(self):
        self.assertAlmostEqual(liq.mod_duration(5, 10, 5), (1 / 0.05) * (1 - 1.025 ** -20), places=9)   # par 채권 닫힌 식
        self.assertAlmostEqual(liq.mod_duration(0, 3, 4), 3 / 1.02, places=9)                          # 무이표 = T ÷ (1 + y/2)
        self.assertEqual(liq.mod_duration(4, 0, 4), 0.0)
        self.assertAlmostEqual(liq.duration_of({"cls": "Floating Rate Notes", "cpn": None}, 2.0, 4),
                               liq.mod_duration(0, liq.FRN_YEARS, 4), places=12)

    def test_holdings_buckets_shares_and_ten_year_equivalents(self):
        out, fed = liq.mspd_outstanding(mspd_rows(HREC), HREC), liq.soma_holdings(soma_items())
        b = liq.holdings_buckets(out, fed, HREC, 4.0)
        k = b["buckets"]
        self.assertEqual((k["le1"]["out"], k["le1"]["fed"], k["le1"]["private"]), (100.0, 100.0, 0.0))   # 잔액까지만
        self.assertEqual((k["y1_5"]["out"], k["y1_5"]["fed"], k["y1_5"]["private"]), (280.0, 10.0, 270.0))
        self.assertEqual((k["y5_10"]["out"], k["y5_10"]["private"], k["y5_10"]["share"]), (150.0, 105.0, 30.0))
        self.assertEqual((k["y10p"]["out"], k["y10p"]["private"], k["y10p"]["share"]), (120.0, 60.0, 50.0))
        self.assertEqual((b["total"]["out"], b["total"]["fed"], b["total"]["private"]), (650.0, 215.0, 435.0))
        self.assertEqual((b["n"], b["fed_missing"]), (6, 1))                                         # FAKEGONE1
        d10 = liq.mod_duration(4.0, 10, 4.0)
        yrs = lambda m: (m - HREC).days / 365.25
        dd = (200 * liq.mod_duration(4, yrs(D(2029, 9, 30)), 4.0) + 40 * liq.mod_duration(1.25, yrs(D(2031, 9, 30)), 4.0)
              + 30 * liq.mod_duration(0, liq.FRN_YEARS, 4.0) + 105 * liq.mod_duration(4.5, yrs(D(2033, 9, 30)), 4.0)
              + 60 * liq.mod_duration(5, yrs(D(2056, 11, 15)), 4.0))
        self.assertAlmostEqual(b["total"]["eq10"], round(dd / d10, 4), places=3)
        self.assertIsNone(liq.holdings_buckets(out, fed, HREC, None)["total"]["eq10"])               # 금리가 없으면 환산을 뺀다

    def test_holdings_bucket_edges_are_calendar_years(self):
        rec = D(2026, 10, 31)

        def one(mat):
            rows = [{"security_class1_desc": "Notes", "security_class2_desc": "FAKEEDG01", "interest_rate_pct": "4",
                     "maturity_date": mat.isoformat(), "outstanding_amt": "1000"}]
            res = liq.holdings_buckets(liq.mspd_outstanding(rows, rec), {}, rec, None)["buckets"]
            return next(k for k, v in res.items() if v["out"])
        self.assertEqual(one(rec + datetime.timedelta(days=365)), "le1")
        self.assertEqual(one(rec + datetime.timedelta(days=366)), "y1_5")
        self.assertEqual(one(D(2036, 10, 31)), "y5_10")                              # 달력으로 정확히 10년 — 윤일이 끼어도
        self.assertEqual(one(D(2036, 11, 2)), "y10p")
        self.assertEqual(liq.year_before(D(2024, 2, 29)), D(2023, 2, 28))
        self.assertEqual(liq.add_years(D(2024, 2, 29), 1), D(2025, 2, 28))

    def test_holdings_line_and_explanations(self):
        c = liq.load_holdings(self.tmp, NOW.date(), dgs10=self.S["DGS10"], fetch=FakeHold())
        self.assertNotIsInstance(c, liq.ItemError)
        v = c["values"]
        self.assertEqual((c["date"], v["soma"], v["y"], v["ya_record"], v["ya_soma"], v["ya_y"]),
                         ("2026-09-30", "2026-09-23", 4.0, "2025-09-30", "2025-09-24", 4.1))
        line, extra = liq.texts("holdings", v, c["date"])
        self.assertTrue(line.startswith("국채 민간 보유(재무부 월말 잔액 − 연준, 2026-09-30 · SOMA 2026-09-23, 잔존만기): "
                                        "10년 초과 60bn(연준 50%) · 5~10년 105bn(연준 30%) · 1~5년 270bn(연준 4%) · "
                                        "1년 이하 0bn(연준 100%) · 합계 435bn = 10년물 환산 "), line)
        self.assertTrue(line.endswith(f"(1년 전 대비 {liq._s(v['total_eq10'] - v['ya_total_eq10'])})"), line)
        self.assertIn("종목 6개 · SOMA 기준일과 월말 사이에 만기돼 빠진 연준 종목 1개", extra[0])
        self.assertIn("DGS10 4.00% 하나로 평평하다고 본 근사", extra[1])
        self.assertTrue(extra[2].startswith("1년 전 2025-09-30 월말(SOMA 2025-09-24) 대비 민간 보유 변화(bn): 10년 초과 "), extra[2])
        ya = {k: v[f"{k}_private"] - v[f"ya_{k}_private"] for k in ("y10p", "y5_10", "y1_5", "le1")}
        self.assertEqual(extra[2].split(": ", 1)[1], " · ".join(f"{lab} {liq._s(ya[k])}" for k, lab in
                                                                (("y10p", "10년 초과"), ("y5_10", "5~10년"),
                                                                 ("y1_5", "1~5년"), ("le1", "1년 이하"))))
        self.assertIn("금리를 예측하지 않는다", extra[3])
        bare = {**v, "y": None, "ya_total_eq10": None, **{f"{k}_eq10": None for k in liq.HOLD_KEYS}}   # DGS10 없음
        line, extra = liq.texts("holdings", bare, c["date"])
        self.assertTrue(line.endswith(f" · 합계 435bn(1년 전 대비 {liq._s(435 - v['ya_total_private'])})"), line)
        self.assertEqual(extra[1], "미 10년 금리 DGS10을 받지 못해 10년물 환산은 싣지 않는다.")
        alone = {**v, "ya_record": None, "ya_soma": None, "ya_y": None, "ya_total_eq10": None,
                 **{f"ya_{k}_private": None for k in liq.HOLD_KEYS}}                  # 1년 전을 받지 못함
        line, extra = liq.texts("holdings", alone, c["date"])
        self.assertRegex(line, r"10년물 환산 [\d,]+bn$")
        self.assertEqual(extra[2], "1년 전 같은 달 말의 자료를 받지 못해 1년 전 대비는 싣지 않는다.")

    def test_holdings_requests_in_order_and_once_per_month(self):
        f = FakeHold()
        c = liq.load_holdings(self.tmp, NOW.date(), dgs10=self.S["DGS10"], fetch=f)
        self.assertNotIsInstance(c, liq.ItemError)
        self.assertEqual([u for u, _ in f.calls], HOLD_URLS)                         # 최대 6번 — 날짜 목록은 한 번만
        self.assertEqual(sorted(os.listdir(os.path.join(self.tmp, liq.CACHE))),      # 받은 원문은 작업 폴더 아래에만
                         ["mspd_2025-09-30.json", "mspd_2026-09-30.json", "mspd_latest.json", "soma_2025-09-24.json",
                          "soma_2026-09-23.json", "soma_dates.json"])
        self.assertEqual({h for _, h in f.calls}, {liq.MSPD_HOST, liq.SOMA_HOST})
        f = FakeHold(fail={"2025-09-24"})                                            # 1년 전 SOMA만 못 받음
        c = liq.load_holdings(self.tmp, NOW.date(), dgs10=self.S["DGS10"], fetch=f)
        self.assertEqual((c["date"], c["values"]["ya_record"], c["values"]["ya_total_eq10"]), ("2026-09-30", None, None))
        for fail in ({"sort=-record_date"}, {"asofdates"}, {"eq:2026-09-30"}, {"2026-09-23"}):
            e = liq.load_holdings(self.tmp, NOW.date(), dgs10=self.S["DGS10"], fetch=FakeHold(fail=fail))
            self.assertIsInstance(e, liq.ItemError, fail)
            self.assertEqual(e.code, "fetch", fail)

    def test_holdings_checks_the_shapes(self):
        latest = liq.MSPD_URL + liq.MSPD_LATEST_Q
        month = liq.MSPD_URL + liq.MSPD_MONTH_Q.format("2026-09-30")
        cases = [({latest: b"<html>moved</html>"}, NOW.date()),                                  # JSON이 아님
                 ({latest: json.dumps({"data": []}).encode()}, NOW.date()),                      # 기록일 없음
                 ({latest: json.dumps({"data": [{"record_date": "2026-09-29"}]}).encode()}, NOW.date()),   # 말일이 아님
                 ({}, D(2026, 9, 29)),                                                            # 오늘 뒤의 기록일
                 ({month: json.dumps({"data": mspd_rows(HREC), "meta": {"total-pages": 2}}).encode()}, NOW.date()),
                 ({month: json.dumps({"data": [r for r in mspd_rows(HREC) if r["security_class2_desc"] == "FAKEOLD01"]})
                   .encode()}, NOW.date()),                                                       # 쓸 종목이 없다
                 ({liq.SOMA_URL.format("2026-09-23"): json.dumps({"soma": {"holdings": []}}).encode()}, NOW.date()),
                 ({liq.SOMA_DATES_URL: json.dumps({"soma": {"asOfDates": ["2026-10-28"]}}).encode()}, NOW.date())]
        for bodies, today in cases:
            e = liq.load_holdings(self.tmp, today, dgs10=self.S["DGS10"], fetch=FakeHold(bodies=bodies))
            self.assertIsInstance(e, liq.ItemError, (bodies, today))
            self.assertEqual(e.code, "format", (bodies, today))
        boom = lambda url, host, deadline: (_ for _ in ()).throw(RuntimeError("뜻밖"))
        self.assertEqual(liq.load_holdings(self.tmp, NOW.date(), fetch=boom).code, "fetch")
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            e = liq.load_holdings(self.tmp, NOW.date(), dgs10=5, fetch=FakeHold())          # 계산 쪽 뜻밖의 오류도 그 칸만
        self.assertEqual(e.code, "format")
        self.assertIn("holdings 계산 오류: TypeError", buf.getvalue())

    def test_holdings_budget(self):
        class Clock:
            t = 0.0

            def __call__(self):
                return self.t
        clock = Clock()
        f = FakeHold(clock=clock, cost=12.0)
        e = liq.load_holdings(self.tmp, NOW.date(), dgs10=self.S["DGS10"], fetch=f, clock=clock, budget=30)
        self.assertEqual(len(f.calls), 3)                                            # 0·12·24초 — 30초의 남은 1초 이하에서 멈춘다
        self.assertEqual(e.code, "fetch")
        f = FakeHold()
        self.assertEqual(liq.load_holdings(self.tmp, NOW.date(), fetch=f, budget=0).code, "fetch")
        self.assertEqual(f.calls, [])
        seen = []

        def opener(req, timeout=None):                                               # 기본 수신기 = credit_fetch.fetch_bytes
            seen.append((req.full_url, req.get_header("User-agent"), timeout))
            raise OSError("연결 없음")
        self.assertEqual(liq.load_holdings(self.tmp, NOW.date(), opener=opener).code, "fetch")
        self.assertEqual(seen, [(liq.MSPD_URL + liq.MSPD_LATEST_Q, liq.cf.UA, liq.cf.REQ_TIMEOUT)])


class LicenceTest(unittest.TestCase):
    def test_series_list_is_fixed_and_public(self):
        self.assertEqual(set(liq.SERIES), {"WRBWFRBL", "WDTGAL", "WLRRAL", "WSHOBL", "WSHONBNL", "WRESBAL", "GDP",
                                           "MTSDS133FMS", "A091RC1Q027SBEA", "BOGZ1FL313161110Q", "BOGZ1FL313161275Q",
                                           "TREAS10Y", "TREAS5T10", "TREAS1T5", "DGS10"})
        self.assertEqual(liq.SERIES[-4:], ["TREAS10Y", "TREAS5T10", "TREAS1T5", "DGS10"])   # 더한 것은 맨 뒤
        self.assertEqual(liq.SOURCES["DGS10"], (rp.FRED_SOURCE["DGS10"], rp.FRED_TITLE["DGS10"]))
        self.assertEqual({k: v[3] for k, v in liq.EXT.items()}, {"MSPD": "public-domain", "SOMA": "nyfed-terms"})
        self.assertEqual(set(liq.LICENCE), set(liq.SERIES))
        self.assertEqual(set(liq.LICENCE.values()), {"public-domain"})
        self.assertFalse(set(liq.SERIES) & (set(rp.RESTRICTED) | set(ai.RESTRICTED)))
        for spec in liq.ITEMS:
            self.assertLessEqual(set(spec["series"]), set(liq.SERIES))
        self.assertEqual(liq.SOURCES["WRESBAL"], (rp.FRED_SOURCE["WRESBAL"], rp.FRED_TITLE["WRESBAL"]))   # 규칙 카드와 같은 인용

    def test_direct_sources_and_notices(self):
        spec = liq.BY_KEY["holdings"]
        src = liq.sources_of(spec, "2026-11-15", {"soma": "2026-10-28"})
        self.assertEqual([s["series"] for s in src], ["DGS10", "MSPD", "SOMA"])
        self.assertEqual(src[1]["citation"],
                         "U.S. Department of the Treasury, Bureau of the Fiscal Service, Monthly Statement of the Public Debt, "
                         "Detail of Marketable Treasury Securities Outstanding, retrieved from "
                         "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/debt/mspd/mspd_table_3_market, "
                         "November 15, 2026.")
        self.assertEqual(src[2]["citation"],
                         "Federal Reserve Bank of New York, System Open Market Account Holdings of Domestic Securities, "
                         "retrieved from https://markets.newyorkfed.org/api/soma/tsy/get/all/asof/2026-10-28.json, "
                         "November 15, 2026.")
        self.assertEqual((src[1]["url"], src[2]["url"]), (liq.MSPD_PAGE, liq.SOMA_PAGE))
        self.assertEqual(liq.notices(spec, "2026-11-15"), [liq.HOLD_NOTICE, liq.HOLD_NOTICE_EN, rp.nyfed_attribution("2026"),
                                                           rp.NOT_AFFILIATED])
        self.assertEqual(liq.notices(liq.BY_KEY["maturity"], "2026-11-15"), [liq.COMPUTED_NOTICE])
        self.assertIn("not published by the U.S. Treasury or the New York Fed", liq.HOLD_NOTICE_EN)

    def test_citation_form(self):
        c = liq.citation("MTSDS133FMS", "2026-10-30")
        self.assertEqual(c, "U.S. Department of the Treasury. Fiscal Service, Federal Surplus or Deficit [-] [MTSDS133FMS], "
                            "retrieved from FRED, Federal Reserve Bank of St. Louis; "
                            "https://fred.stlouisfed.org/series/MTSDS133FMS, October 30, 2026.")


class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.out = os.path.join(self.tmp, "data")
        self.work = os.path.join(self.tmp, ".work")
        self.path = os.path.join(self.out, liq.FILE)
        self.S = world()

    def run_main(self, fred=None, now=NOW, extra=(), clock=None, hold=None):
        fred = fred or FakeFred(self.S)
        buf = io.StringIO()
        kw = {"clock": clock} if clock else {}
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = liq.main(["--out", self.out, "--work", self.work, *extra], fred_load=fred, now=now,
                            hold_fetch=hold or FakeHold(), **kw)
        return code, buf.getvalue()

    def saved(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def save(self, js):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(js, f, ensure_ascii=False)

    def test_first_run_writes_every_item(self):
        code, log = self.run_main()
        self.assertEqual(code, 0, log)
        js = self.saved()
        self.assertEqual(set(js), {"schema", "generated_at", "notice", "order", "items"})
        self.assertEqual(js["order"], [s["key"] for s in liq.ITEMS])
        for key, it in js["items"].items():
            self.assertTrue(it["ok"], key)
            self.assertEqual(set(it), {"ok", "stale", "error", "failed_since", "key", "name", "date", "values", "retrieved",
                                       "line", "extra", "notices", "sources"})
            self.assertEqual(it["retrieved"], "2026-10-30")
            self.assertEqual(it["notices"], liq.notices(liq.BY_KEY[key], "2026-10-30"))
            self.assertEqual([s["series"] for s in it["sources"]],
                             liq.BY_KEY[key]["series"] + liq.BY_KEY[key].get("ext", []))
            for src in it["sources"]:
                name, _, _, licence = liq.EXT.get(src["series"], (liq.SOURCES.get(src["series"], ("",))[0], 0, 0,
                                                                  "public-domain"))
                self.assertEqual(src["licence"], licence)
                self.assertTrue(src["citation"].startswith(name + ", "))
                self.assertTrue(src["citation"].endswith("October 30, 2026."))
        self.assertEqual(js["items"]["holdings"]["date"], "2026-09-30")
        self.assertNotIn("FAKE", json.dumps(js))                                     # 종목 행은 싣지 않는다 — 구간 합만
        self.assertNotIn("-95", log)                                               # 로그에는 날짜와 사유만
        self.assertEqual(sorted(os.listdir(os.path.join(self.work, liq.CACHE)))[-6:],   # 받은 원문은 작업 폴더에만
                         ["mspd_2025-09-30.json", "mspd_2026-09-30.json", "mspd_latest.json", "soma_2025-09-24.json",
                          "soma_2026-09-23.json", "soma_dates.json"])

    def test_one_missing_series_only_stales_its_items(self):
        self.run_main()
        code, log = self.run_main(fred=FakeFred(self.S, fail={"WDTGAL"}), now=NOW + datetime.timedelta(days=1))
        self.assertEqual(code, 0, log)
        items = self.saved()["items"]
        r = items["reserves"]
        self.assertEqual((r["ok"], r["stale"], r["error"], r["failed_since"]), (False, True, liq.REASONS["fetch"], "2026-10-31"))
        self.assertEqual(r["retrieved"], "2026-10-30")
        self.assertIn("재무부 현금(TGA) -110", r["line"])                            # 직전 숫자에서 다시 만든 문구
        self.assertTrue(items["rule"]["ok"] and items["fiscal"]["ok"])
        self.assertIn("::warning::지준·재정 참고 reserves 받지 못함", log)
        self.assertNotIn("xyz-77", log)
        self.run_main(fred=FakeFred(self.S, fail={"GDP"}), now=NOW + datetime.timedelta(days=2))
        items = self.saved()["items"]
        self.assertEqual({k for k, it in items.items() if not it["ok"]}, {"rule", "fiscal"})   # 민간 보유는 GDP와 무관
        self.assertEqual(items["reserves"]["failed_since"], None)                   # 다시 받으면 실패 날짜가 지워진다
        self.run_main(fred=FakeFred(self.S, fail={"GDP"}), now=NOW + datetime.timedelta(days=3))
        self.assertEqual(self.saved()["items"]["rule"]["failed_since"], "2026-11-01")   # 못 받기 시작한 날을 지킨다

    def test_first_failure_without_previous_has_no_numbers(self):
        self.run_main(fred=FakeFred(self.S, cache={"MTSDS133FMS"}))
        it = self.saved()["items"]["fiscal"]
        self.assertEqual((it["ok"], it["stale"], it["error"]), (False, False, liq.REASONS["cache"]))
        self.assertNotIn("line", it)
        self.assertNotIn("values", it)
        self.assertEqual([s["series"] for s in it["sources"]], liq.BY_KEY["fiscal"]["series"])

    def test_offline_reads_the_cache(self):
        cache = os.path.join(self.work, liq.CACHE)
        os.makedirs(cache)
        for sid, s in self.S.items():
            with open(os.path.join(cache, f"{sid}.csv"), "w", encoding="utf-8") as f:
                f.write("observation_date," + sid + "\n" + "".join(f"{d.isoformat()},{v}\n" for d, v in s))
        hold = FakeHold()                                                          # 민간 보유의 원문 캐시(온라인 실행이 남기는 꼴)
        for url, name in zip(HOLD_URLS, ("mspd_latest", "soma_dates", "mspd_2026-09-30", "soma_2026-09-23",
                                         "mspd_2025-09-30", "soma_2025-09-24")):
            with open(os.path.join(cache, name + ".json"), "wb") as f:
                f.write(hold(url, None, None))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch.object(ai.urllib.request, "urlopen", side_effect=AssertionError("요청")), \
                mock.patch.object(liq.cf.urllib.request, "urlopen", side_effect=AssertionError("요청")):
            code = liq.main(["--out", self.out, "--work", self.work, "--offline"], now=NOW)
        self.assertEqual(code, 0, buf.getvalue())
        items = self.saved()["items"]
        self.assertTrue(all(it["ok"] for it in items.values()))
        self.assertAlmostEqual(items["reserves"]["values"]["other"], -58)
        self.assertEqual(items["holdings"]["values"]["total_private"], 435.0)
        os.remove(os.path.join(cache, "soma_2025-09-24.json"))                     # 1년 전 원문이 없으면 그 비교만 뺀다
        with contextlib.redirect_stdout(buf):
            liq.main(["--out", self.out, "--work", self.work, "--offline"], now=NOW + datetime.timedelta(days=1))
        self.assertIsNone(self.saved()["items"]["holdings"]["values"]["ya_record"])

    def test_online_fetch_goes_through_the_bounded_reader(self):
        bodies = {sid: ("observation_date," + sid + "\n" + "".join(f"{d.isoformat()},{v}\n" for d, v in s)).encode()
                  for sid, s in self.S.items()}

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read1(self, n=-1):
                return self.read(n)
        seen = []

        def opener(url, timeout=None):
            sid = url.split("id=")[1]
            seen.append((sid, timeout))
            return Resp(bodies[sid])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = liq.main(["--out", self.out, "--work", self.work], now=NOW, opener=opener)
        self.assertEqual(code, 0, buf.getvalue())
        self.assertEqual([s for s, _ in seen], liq.SERIES)
        self.assertTrue(all(0 < t <= ai.TIMEOUT for _, t in seen))
        self.assertTrue(os.path.exists(os.path.join(self.work, liq.CACHE, "WRBWFRBL.csv")))

    def test_a_body_cut_short_keeps_the_previous_numbers(self):
        """Content-Length보다 일찍 끊긴 응답(마지막 숫자 안에서)은 새 값으로 싣지 않는다 — 수신 실패, 직전 숫자 그대로."""
        bodies = {sid: ("observation_date," + sid + "\n" + "".join(f"{d.isoformat()},{v}\n" for d, v in s)).encode()
                  for sid, s in self.S.items()}

        def response(body, length):
            class Sock:
                def makefile(self, mode):
                    return io.BytesIO(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % length + body)
            r = http.client.HTTPResponse(Sock())
            r.begin()
            return r

        def opener(cut=()):
            def open_(url, timeout=None):
                sid = url.split("id=")[1]
                body = bodies[sid]
                return response(body[:-5] if sid in cut else body, len(body))   # '-160000.0' → '-1600'
            return open_
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            self.assertEqual(liq.main(["--out", self.out, "--work", self.work], now=NOW, opener=opener()), 0)
            before = self.saved()["items"]["fiscal"]
            liq.main(["--out", self.out, "--work", self.work], now=NOW + datetime.timedelta(days=1),
                     opener=opener({"MTSDS133FMS"}))
        it = self.saved()["items"]["fiscal"]
        self.assertTrue(bodies["MTSDS133FMS"][:-5].endswith(b",-1600"))
        self.assertEqual((it["ok"], it["stale"], it["error"]), (False, True, liq.REASONS["fetch"]))
        self.assertEqual((it["line"], it["values"], it["retrieved"]), (before["line"], before["values"], "2026-10-30"))
        self.assertTrue(self.saved()["items"]["reserves"]["ok"])

    def test_holdings_fail_alone_and_carry_their_numbers(self):
        self.run_main()
        before = self.saved()["items"]["holdings"]
        code, log = self.run_main(hold=FakeHold(fail={"sort=-record_date"}), now=NOW + datetime.timedelta(days=1))
        self.assertEqual(code, 0, log)
        items = self.saved()["items"]
        h = items["holdings"]
        self.assertEqual((h["ok"], h["stale"], h["error"], h["failed_since"]), (False, True, liq.REASONS["fetch"], "2026-10-31"))
        self.assertEqual((h["line"], h["values"], h["retrieved"]), (before["line"], before["values"], "2026-10-30"))
        self.assertTrue(all(items[k]["ok"] for k in ("reserves", "rule", "fiscal", "maturity")))
        self.assertIn("::warning::지준·재정 참고 holdings 받지 못함: 수신 실패 — 직전 값(2026-09-30 기준) 유지", log)
        self.assertNotIn("xyz-77", log + json.dumps(self.saved(), ensure_ascii=False))
        self.run_main(hold=FakeHold(latest=D(2026, 8, 31)), now=NOW + datetime.timedelta(days=2))   # 더 이른 기록일
        h = self.saved()["items"]["holdings"]
        self.assertEqual((h["ok"], h["stale"], h["error"], h["date"]), (False, True, liq.REASONS["older"], "2026-09-30"))
        code, _ = self.run_main(hold=FakeHold(fail={"2025-09-24"}), now=NOW + datetime.timedelta(days=3))
        h = self.saved()["items"]["holdings"]
        self.assertEqual((h["ok"], h["values"]["ya_record"], h["retrieved"]), (True, None, "2026-11-02"))   # 1년 전만 빠짐
        self.run_main(hold=FakeHold(), now=NOW + datetime.timedelta(days=4))
        self.assertEqual(self.saved()["items"]["holdings"]["values"], before["values"])

    def test_maturity_series_failing_only_stale_that_item(self):
        self.run_main()
        self.run_main(fred=FakeFred(self.S, fail={"TREAS5T10"}), now=NOW + datetime.timedelta(days=1))
        items = self.saved()["items"]
        self.assertEqual({k for k, it in items.items() if not it["ok"]}, {"maturity"})
        self.assertTrue(items["maturity"]["stale"])
        self.run_main(fred=FakeFred(self.S, fail={"DGS10"}), now=NOW + datetime.timedelta(days=2))
        h = self.saved()["items"]["holdings"]
        self.assertTrue(h["ok"])                                                   # DGS10이 없으면 10년물 환산만 뺀다
        self.assertEqual((h["values"]["y"], h["values"]["total_eq10"]), (None, None))
        self.assertIn("DGS10을 받지 못해", " ".join(h["extra"]))

    def test_older_data_is_not_taken(self):
        self.run_main()
        short = dict(self.S, MTSDS133FMS=self.S["MTSDS133FMS"][:-1])
        self.run_main(fred=FakeFred(short), now=NOW + datetime.timedelta(days=1))
        it = self.saved()["items"]["fiscal"]
        self.assertEqual((it["ok"], it["stale"], it["error"]), (False, True, liq.REASONS["older"]))
        self.assertEqual(it["values"]["deficit_to"], "2026-09-01")
        short = dict(self.S, BOGZ1FL313161110Q=self.S["BOGZ1FL313161110Q"][:-1])  # 칸 날짜는 그대로, 단기채 분기만 이르다
        self.run_main(fred=FakeFred(short), now=NOW + datetime.timedelta(days=2))
        self.assertEqual(self.saved()["items"]["fiscal"]["error"], liq.REASONS["older"])
        short = dict(self.S, GDP=self.S["GDP"][:-1])
        self.run_main(fred=FakeFred(short), now=NOW + datetime.timedelta(days=3))
        self.assertEqual(self.saved()["items"]["rule"]["error"], liq.REASONS["older"])

    def test_same_numbers_keep_the_file(self):
        self.run_main()
        with open(self.path, "rb") as f:
            first = f.read()
        self.run_main(now=NOW + datetime.timedelta(days=1))
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), first)

    def test_new_numbers_get_a_new_retrieved_date(self):
        self.run_main()
        S = dict(self.S, WDTGAL=self.S["WDTGAL"] + [(D(2026, 11, 4), 905_000.0)])
        for sid in ("WRBWFRBL", "WLRRAL", "WSHOBL", "WSHONBNL"):
            S[sid] = self.S[sid] + [(D(2026, 11, 4), self.S[sid][-1][1])]
        self.run_main(fred=FakeFred(S), now=datetime.datetime(2026, 11, 6, 1, 30, tzinfo=datetime.timezone.utc))
        items = self.saved()["items"]
        self.assertEqual((items["reserves"]["date"], items["reserves"]["retrieved"]), ("2026-11-04", "2026-11-06"))
        self.assertEqual(items["fiscal"]["retrieved"], "2026-10-30")                # 같은 숫자는 처음 받은 날 그대로

    def test_a_broken_previous_file_is_not_carried(self):
        self.run_main()
        js = self.saved()
        js["items"]["fiscal"]["values"]["bills_q"] = "어제"                         # 날짜 꼴이 아니다
        js["items"]["rule"]["values"]["extra"] = 1.0                               # 모르는 값
        js["items"]["reserves"]["values"]["res"] = "9"                             # 숫자가 아니다
        js["items"]["maturity"]["values"]["y10p"] = None                           # 있어야 하는 수준이 비었다
        js["items"]["holdings"]["values"]["n"] = 6.5                               # 종목 수는 정수
        self.save(js)
        self.run_main(fred=FakeFred(self.S, fail=set(self.S)), now=NOW + datetime.timedelta(days=1),
                      hold=FakeHold(fail={"https://"}))
        items = self.saved()["items"]
        for key in ("fiscal", "rule", "reserves", "maturity", "holdings"):
            self.assertEqual((items[key]["ok"], items[key]["stale"]), (False, False), key)
            self.assertNotIn("line", items[key])
        self.assertNotIn("어제", json.dumps(self.saved(), ensure_ascii=False))

    def test_carried_text_is_rebuilt_from_numbers(self):
        self.run_main()
        js = self.saved()
        for it in js["items"].values():
            it["line"] = "<b>원문 오류 https://bad.invalid</b>"
            it["extra"] = ["매수"]
            it["notices"] = ["바깥 글"]
            it["name"] = "바뀐 이름"
        self.save(js)
        self.run_main(fred=FakeFred(self.S, fail=set(self.S)), now=NOW + datetime.timedelta(days=1),
                      hold=FakeHold(fail={"https://"}))
        dump = json.dumps(self.saved(), ensure_ascii=False)
        for bad in ("bad.invalid", "매수", "바깥 글", "바뀐 이름"):
            self.assertNotIn(bad, dump)
        self.assertTrue(all(it["stale"] for it in self.saved()["items"].values()))

    def test_previous_checks_the_schema(self):
        good = {"reserves": {"key": "reserves"}, "rule": {"key": "rule"}}
        os.makedirs(self.out)
        for js, want in (({"schema": liq.SCHEMA, "items": good}, good),
                         ({"schema": liq.SCHEMA + 1, "items": good}, {}),
                         ({"items": good}, {}),
                         ({"schema": liq.SCHEMA, "items": [good]}, {}),
                         ([good], {}),
                         ({"schema": liq.SCHEMA, "items": dict(good, zzz={"key": "zzz"}, fiscal="x")}, good)):
            self.save(js)
            self.assertEqual(liq.previous(self.out), want, js)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{깨진")
        self.assertEqual(liq.previous(self.out), {})

    def test_budget_runs_out_without_waiting(self):
        t = [0.0]

        def clock():
            t[0] += 30.0
            return t[0]
        fred = FakeFred(self.S)
        code, log = self.run_main(fred=fred, clock=clock)
        self.assertLess(len(fred.calls), len(liq.SERIES))
        self.assertTrue(all(1 <= tmo <= ai.TIMEOUT for _, tmo in fred.calls))
        self.assertIn("::warning::", log)

    # ----- 동시 수신(2026-12-15) — 도구는 test_oil_fetch. 실제 시간 여유 1초 미만이나 스레드 차례에 기대지 않는다 -----

    def test_parallel_fetch_gets_all_where_one_by_one_runs_out(self):
        # 요청 하나 10초 × 15개 = 150초 > 상한 60초. 하나씩이면 여섯 개뿐이고(2026-12-15 아침 rule · fiscal · maturity 칸이
        # 그랬다), 6개씩이면 세 번(30초)에 다 받는다. 시계는 가짜(GateFred)라 실제 시간에 기대지 않는다
        n = len(liq.SERIES)
        self.assertGreater(SLOW_REQUEST * n, liq.BUDGET)
        self.assertLessEqual(SLOW_REQUEST * -(-n // ai.FETCH_WORKERS), liq.BUDGET / 2)
        fred = GateFred(self.S, SLOW_REQUEST, 1, n)
        data, errors = one_by_one(liq)(self.tmp, fred_load=fred, clock=fred.clock)
        self.assertEqual(list(data), liq.SERIES[:6])                               # 하나씩: 60초에 여섯 개
        self.assertEqual(errors, {sid: "fetch" for sid in liq.SERIES[6:]})
        self.assertEqual(len(set(fred.threads)), 1)
        fred = GateFred(self.S, SLOW_REQUEST, ai.FETCH_WORKERS, n)
        code, log = self.run_main(fred=fred, clock=fred.clock)
        self.assertEqual(code, 0, log)
        self.assertFalse(fred.stuck)
        self.assertEqual(fred.now, SLOW_REQUEST * -(-n // ai.FETCH_WORKERS))       # 세 묶음 = 시계 30초
        self.assertNotIn("::warning::", log)
        items = self.saved()["items"]
        self.assertTrue(all(it["ok"] and it["failed_since"] is None for it in items.values()))
        self.assertEqual(sorted(sid for sid, _ in fred.calls), sorted(liq.SERIES)) # 시리즈마다 한 번씩
        self.assertGreater(len(set(fred.threads)), 1)                              # 여러 스레드에서
        self.assertLessEqual(len(set(fred.threads)), ai.FETCH_WORKERS)

    def test_parallel_fetch_writes_the_same_file_as_one_by_one(self):
        # 뒤 차례 시리즈가 먼저 끝나도 결과 파일은 예전 방식(하나씩)과 바이트까지 같다 — 키 차례 · 꼴 · 실패 문구 · failed_since · 직전 값
        day = lambda k: NOW + datetime.timedelta(days=k)
        slow = lambda **kw: (lambda: SlowFred(self.S, later_first(liq.SERIES), **kw))
        steps = [(0, slow()),
                 (1, slow(fail={"MTSDS133FMS", "WRESBAL"}, cache={"TREAS10Y"})),   # 일부 실패 + 캐시로 대신한 것
                 (2, slow(fail={"MTSDS133FMS"}))]                                  # 하나는 돌아오고 하나는 이틀째 실패
        for k, make in steps:
            (par, seq), (log_par, log_seq) = run_both(liq, self.tmp, liq.FILE, make, day(k), hold_fetch=FakeHold)
            self.assertEqual(par, seq, k)
            self.assertEqual(log_par, log_seq, k)
            if k == 0:
                first = json.loads(par)
                self.assertTrue(all(it["ok"] for it in first["items"].values()))
            if k == 1:
                one = json.loads(par)["items"]
                self.assertEqual(one["maturity"]["error"], liq.REASONS["cache"])
                self.assertEqual((one["rule"]["stale"], one["rule"]["failed_since"]), (True, day(1).date().isoformat()))
        js = json.loads(par)
        self.assertEqual(list(js), list(first))
        self.assertEqual(list(js["items"]), [s["key"] for s in liq.ITEMS])
        it = js["items"]["fiscal"]                                                 # 이틀째 실패 — 첫 실패 날과 직전 값을 지킨다
        self.assertEqual((it["ok"], it["stale"], it["error"], it["failed_since"]),
                         (False, True, liq.REASONS["fetch"], day(1).date().isoformat()))
        self.assertEqual((it["values"], it["date"], it["retrieved"]),
                         tuple(first["items"]["fiscal"][k] for k in ("values", "date", "retrieved")))
        self.assertEqual(list(it), list(first["items"]["fiscal"]))
        for key in ("rule", "maturity"):                                           # 돌아온 칸
            self.assertEqual((js["items"][key]["ok"], js["items"][key]["failed_since"]), (True, None), key)
        self.assertIn("지준·재정 참고 fiscal 받지 못함: 수신 실패 — 직전 값(", log_par)

    def test_parallel_fetch_budget_runs_out_from_the_end_like_one_by_one(self):
        # 시간이 모자라면 목록 끝(만기 구간 · DGS10)부터 빠진다 — 요청은 SERIES 차례로 시작한다(부를 때마다 8초: 일곱 개 받는다)
        fred = SlowFred(self.S, later_first(liq.SERIES))
        got = liq.load_all(self.tmp, fred_load=fred, clock=ticking(8.0))
        want = one_by_one(liq)(self.tmp, fred_load=FakeFred(self.S), clock=ticking(8.0))
        self.assertEqual(got, want)
        self.assertEqual((list(got[0]), list(got[1])), (liq.SERIES[:7], liq.SERIES[7:]))   # 받은 차례가 아니라 SERIES 차례
        self.assertEqual(set(got[1].values()), {"fetch"})
        self.assertTrue(set(liq.MATURITY.values()) | {"DGS10"} <= set(got[1]))
        run_both(liq, self.tmp, liq.FILE, lambda: FakeFred(self.S), NOW, hold_fetch=FakeHold)
        nxt = NOW + datetime.timedelta(days=1)
        (par, seq), (log_par, log_seq) = run_both(liq, self.tmp, liq.FILE, lambda: SlowFred(self.S, later_first(liq.SERIES)),
                                                 nxt, clock=lambda: ticking(8.0), hold_fetch=FakeHold)
        self.assertEqual(par, seq)
        self.assertEqual(log_par, log_seq)
        it = json.loads(par)["items"]["maturity"]
        self.assertEqual((it["stale"], it["error"], it["failed_since"]), (True, liq.REASONS["fetch"], nxt.date().isoformat()))

    def test_offline_reads_the_cache_one_by_one(self):
        # --offline은 예전 그대로: 한 스레드에서 SERIES 차례로
        fred = SlowFred(self.S)
        code, log = self.run_main(fred=fred, extra=("--offline",))
        self.assertEqual([sid for sid, _ in fred.calls], liq.SERIES)
        self.assertEqual(len(set(fred.threads)), 1)
        self.assertTrue(all(fred.offline))

    def test_requests_outside_fred_keep_their_order_and_their_own_budget(self):
        # 민간 보유 칸의 FRED 밖 요청 — FRED가 다 끝난 뒤에, 부른 스레드에서, 예전 차례로 하나씩. 예산은 FRED와 따로
        # (HOLD_BUDGET — FRED에 30초를 썼어도 그때부터 30초)
        n = len(liq.SERIES)
        fred = GateFred(self.S, SLOW_REQUEST, ai.FETCH_WORKERS, n)
        seen = []

        class Hold(FakeHold):
            def __call__(self, url, host, deadline):
                seen.append((threading.get_ident(), len(fred.calls), fred.clock(), deadline))
                return super().__call__(url, host, deadline)
        hold = Hold()
        code, log = self.run_main(fred=fred, clock=fred.clock, hold=hold)
        self.assertEqual(code, 0, log)
        self.assertEqual([u for u, _ in hold.calls], HOLD_URLS)
        spent = SLOW_REQUEST * -(-n // ai.FETCH_WORKERS)
        self.assertEqual(set(seen), {(threading.get_ident(), n, spent, spent + liq.HOLD_BUDGET)})
        self.assertNotIn(threading.get_ident(), fred.threads)                      # FRED는 일꾼 스레드에서만
        self.assertEqual((liq.BUDGET, liq.HOLD_BUDGET), (60, 30))

    def test_nothing_fetched_exits_1(self):
        code, log = self.run_main(fred=FakeFred(self.S, fail=set(self.S)), hold=FakeHold(fail={"https://"}))
        self.assertEqual(code, 1, log)
        self.assertTrue(all(not it["ok"] for it in self.saved()["items"].values()))

    def test_the_write_is_atomic(self):
        self.run_main()
        with open(self.path, "rb") as f:
            before = f.read()
        with mock.patch.object(ai.os, "replace", side_effect=OSError("disk full")):
            S = dict(self.S, WRESBAL=[(d, v + 1000) for d, v in self.S["WRESBAL"]])
            code, log = self.run_main(fred=FakeFred(S), now=NOW + datetime.timedelta(days=1))
        self.assertEqual(code, 1, log)
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(os.listdir(self.out), [liq.FILE])

    def test_every_string_is_fixed_text_without_verdict_words(self):
        runs = [(FakeFred(self.S, fail={"A091RC1Q027SBEA", "TREAS10Y"}), NOW),       # 직전 값 없는 첫 실패
                (FakeFred(self.S), NOW + datetime.timedelta(days=1)),
                (FakeFred(self.S, fail={"WRESBAL", "WSHOBL"}), NOW + datetime.timedelta(days=2)),   # 직전 값을 이어 싣는 실패
                (FakeFred(self.S, cache={"GDP"}), NOW + datetime.timedelta(days=3))]
        urls, errors = set(), set()
        for fred, now in runs:                                                     # 실행마다 파일 전체를 본다
            self.run_main(fred=fred, now=now)
            dump = json.dumps(self.saved(), ensure_ascii=False)
            body = dump
            for ok in TOPIC:
                body = body.replace(ok, "")
            for word in list(FORBIDDEN_TEXT) + list(VERDICT):
                self.assertNotIn(word, body, word)
            urls |= {u.rstrip(".") for u in re.findall(r"https?://[^\s,;)\"]+", dump)}
            self.assertNotIn("bad.invalid", dump)
            self.assertNotIn("@", dump)
            errors |= {it["error"] for it in self.saved()["items"].values()} - {None}
            nested = re.compile(r"\([^()]*\(")
            for t in re.findall(r'"((?:[^"\\]|\\.)*)"', dump):
                self.assertIsNone(nested.search(t), t)
        self.assertEqual(urls, {f"https://fred.stlouisfed.org/series/{sid}" for sid in liq.SERIES} |
                         {liq.MSPD_PAGE, liq.MSPD_URL, liq.SOMA_PAGE, liq.SOMA_URL.format("2026-09-23")})
        self.assertEqual(errors, {liq.REASONS["fetch"], liq.REASONS["cache"]})        # 정해 둔 문구만


class StaticTest(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
            return f.read()

    def test_workflow_fetches_without_failing_the_run(self):
        wf = self.read(".github", "workflows", "daily.yml")
        self.assertTrue("id: liquidity" in wf, "daily.yml에 지준·재정 단계(id: liquidity) 없음")
        step = wf[wf.index("id: liquidity"):]
        self.assertIn("continue-on-error: true", step[:200])
        self.assertIn("timeout-minutes: 2", step[:200])
        self.assertIn("python scripts/liquidity_fetch.py", step[:300])
        self.assertLess(wf.index("id: liquidity"), wf.index("공개 전 검사(새 산출물 포함)"))
        self.assertLess(wf.index("id: liquidity"), wf.index("git add data"))
        self.assertNotIn("liquidity", wf[wf.index("\n  alert:"):])               # 실패해도 알림을 띄우지 않는다
        import test_page_parse
        self.assertEqual(test_page_parse.missing_in_node_job(wf, ["test_liquidity_render.cjs"]), [])   # 배포 앞의 검사 — tests 잡의 node 단계(2026-11-29 check 잡에서 옮겼다)

    def test_readme_counts(self):
        readme = self.read("README.md")
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        py_part, node_part = m.group(3).split(" / node: ")
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertRegex(py_part, rf"(^| · )지준·재정 참고 {mine}( · |$)")
        cjs = len(re.findall(r"^test\(", self.read("scripts", "test_liquidity_render.cjs"), flags=re.M))
        self.assertRegex(node_part, rf"(^| · )지준·재정 카드 그리기 {cjs}( · |$)")

    def test_page_wires_the_card(self):
        page = self.read("site", "index.html")
        for snippet in ('getJson("data/liquidity.json")', '<script src="liquidity.js"></script>',
                        '<a href="data/liquidity.json">', 'id:"liquidity-slot"', "window.LiquidityCard.render("):
            self.assertTrue(snippet in page, f"index.html에 {snippet} 없음")
        group = page[page.index('g.id === "liquidity"'):][:200]                    # 유동성 묶음 안
        self.assertIn('id:"liquidity-slot"', group)

    def test_card_intro_is_one_register_and_covers_the_notice(self):
        # 머리 안내는 합니다체 ABOUT 하나 — 자료 파일의 notice(한다체)를 겹쳐 싣지 않고, notice의 뜻은 ABOUT이 모두 담는다
        js = self.read("site", "liquidity.js")
        code = re.sub(r"/\*.*?\*/|//[^\n]*", "", js, flags=re.S)
        self.assertNotIn("d.notice", code)
        self.assertIn('el("p", { class: "muted" }, ABOUT)', code)
        about = "".join(re.findall(r'"([^"]*)"', code[code.index("const ABOUT = "):].split(";\n", 1)[0]))
        for sent in filter(None, re.split(r"(?<=\.)\s+", about)):
            self.assertTrue(sent.endswith("니다."), sent)
        for mine, theirs in (("규칙 수에 들지 않습니다", "규칙 점검에 쓰지 않는"),
                             ("'지준과 통화승수'의 지준/GDP가 왜 움직였는지 읽는 재료", "'지준과 통화승수'의 지준/GDP가 왜 움직였는지 읽는"),
                             ("공개 통계와 그 산술", "공개 통계로 계산한 산술"),
                             ("금리나 자금 여건을 예측하지 않습니다", "금리나 자금 여건을 예측하지 않는다")):
            self.assertIn(mine, about)
            self.assertIn(theirs, liq.NOTICE)

    def test_screen_script_matches_the_file_and_avoids_verdict_words(self):
        js = self.read("site", "liquidity.js")
        card = re.findall(r'"(\w+)"', js[js.index("const CARD = ["):].split("]")[0])
        self.assertEqual(card, [s["key"] for s in liq.ITEMS])
        optional = re.findall(r'"(\w+)"', js[js.index("const OPTIONAL = ["):].split("]")[0])
        self.assertEqual(optional, ["maturity", "holdings"])                         # 2026-11-15 더한 칸 — 옛 자료 파일엔 없다
        direct = re.findall(r'(\w+): "', js[js.index("const DIRECT = {"):].split("};")[0])
        self.assertEqual(direct, list(liq.EXT))                                      # 직접 받은 출처의 이름(sources[].series)
        reasons = re.findall(r'"([^"]+)"', js[js.index("const REASONS = ["):].split("];")[0])
        self.assertEqual(reasons, list(liq.REASONS.values()))
        self.assertIn('const LABEL = "참고 — 판정 없음";', js)
        for tok in ("innerHTML", "outerHTML", "insertAdjacentHTML", "createElement", "fetch(", "eval(", "location.",
                    "localStorage"):
            self.assertNotIn(tok, js)
        body = re.sub(r"/\*.*?\*/|//[^\n]*", "", js, flags=re.S).replace("참고 — 판정 없음", "")
        for ok in TOPIC:
            body = body.replace(ok, "")
        for word in list(FORBIDDEN_TEXT) + list(VERDICT):
            self.assertNotIn(word, body, word)
        self.assertIn('getElementById("liquidity-slot")', js)
        self.assertIn("window.LiquidityCard = ", js)


if __name__ == "__main__":
    unittest.main(verbosity=1)
