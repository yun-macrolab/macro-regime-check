#!/usr/bin/env python3
"""레짐 점검(fred_fetch · regime_rules · regime_check) 단위 테스트 — stdlib unittest.

실행:  python -m unittest discover -s scripts   (저장소 루트에서)
네트워크 불필요 — FRED는 합성 CSV 캐시로 대체하고 urlopen은 몽키패치한다.
"""
import os, re, sys, json, math, time, datetime, tempfile, threading, unittest, shutil, subprocess

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import fred_fetch as ff
import regime_rules as rr
import regime_check as rck

TODAY = datetime.date(2026, 9, 22)
MOD = rck                    # compute()·flat() 사본 — 비공개 사본의 테스트와 같은 블록이 쓴다
D = datetime.date


def monthly(start, values):
    """start 달부터 매월 1일 시계열."""
    out, y, m = [], start.year, start.month
    for v in values:
        out.append((D(y, m, 1), v))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def daily(end, values):
    """end에서 거꾸로 영업일(월~금) 시계열. values는 오래된 것부터."""
    days, d = [], end
    while len(days) < len(values):
        if d.weekday() < 5:
            days.append(d)
        d -= datetime.timedelta(days=1)
    days.reverse()
    return list(zip(days, values))


def weekly(end, values, step=7):
    n = len(values)
    return [(end - datetime.timedelta(days=step * (n - 1 - i)), v) for i, v in enumerate(values)]


class ParseAndLoadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_parse_drops_missing_and_parses_dates(self):
        # 결측은 '.'(일간)일 수도, 빈 값(CPILFESL 2025-10-01 실제 사례)일 수도 있다
        s = ff.parse_csv("observation_date,DGS10\n2026-01-02,4.5\n2026-01-05,.\n2026-01-06,4.6\n2026-01-07,\n")
        self.assertEqual(s, [(D(2026, 1, 2), 4.5), (D(2026, 1, 6), 4.6)])

    def _put(self, name, text):
        with open(os.path.join(self.tmp, name), "w", encoding="utf-8") as f:
            f.write(text)

    def test_offline_uses_cache_and_raises_without(self):
        self._put("X.csv", "observation_date,X\n2026-01-01,1\n")
        s, src = ff.load("X", self.tmp, offline=True)
        self.assertEqual((s, src), ([(D(2026, 1, 1), 1.0)], "cache"))
        with self.assertRaises(RuntimeError):
            ff.load("Y", self.tmp, offline=True)

    def test_network_failure_falls_back_to_cache(self):
        self._put("Z.csv", "observation_date,Z\n2026-01-01,2\n")
        orig = ff.urlopen_text
        ff.urlopen_text = lambda url, timeout: (_ for _ in ()).throw(OSError("down"))
        try:
            s, src = ff.load("Z", self.tmp)
        finally:
            ff.urlopen_text = orig
        self.assertEqual(src, "cache")
        self.assertEqual(s[0][1], 2.0)

    def test_network_success_writes_cache(self):
        orig = ff.urlopen_text
        ff.urlopen_text = lambda url, timeout: "observation_date,W\n2026-02-01,7\n"
        try:
            s, src = ff.load("W", self.tmp)
        finally:
            ff.urlopen_text = orig
        self.assertEqual(src, "net")
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "W.csv")))


class SeriesMathTest(unittest.TestCase):
    def test_yoy_monthly(self):
        s = monthly(D(2025, 1, 1), [100 + i for i in range(20)])   # 2025-01 .. 2026-08
        r = ff.yoy(s)
        self.assertEqual(r["asof"], D(2026, 8, 1))
        self.assertEqual(r["base_date"], D(2025, 8, 1))
        self.assertAlmostEqual(r["value"], (119 / 107 - 1) * 100)

    def test_yoy_none_when_short(self):
        self.assertIsNone(ff.yoy(monthly(D(2026, 1, 1), [1, 2, 3])))

    def test_yoy_same_month_rejects_missing_base_month(self):
        # 2025-08 결측: 느슨한 yoy는 2025-07을 기준으로 13개월 변화를 내지만, same_month는 None
        s = [r for r in monthly(D(2025, 1, 1), [100 + i for i in range(20)]) if r[0] != D(2025, 8, 1)]
        loose = ff.yoy(s)
        self.assertEqual(loose["base_date"], D(2025, 7, 1))
        self.assertIsNone(ff.yoy(s, same_month=True))
        full = monthly(D(2025, 1, 1), [100 + i for i in range(20)])
        self.assertAlmostEqual(ff.yoy(full, same_month=True)["value"], (119 / 107 - 1) * 100)

    def test_change_days_and_pct(self):
        s = daily(D(2026, 9, 18), [4.0 + 0.01 * i for i in range(120)])
        c = ff.change_days(s, 91)
        self.assertEqual(c["asof"], D(2026, 9, 18))
        self.assertLessEqual(c["base_date"], D(2026, 9, 18) - datetime.timedelta(days=91))
        self.assertGreater(c["delta"], 0)
        p = ff.pct_change_days(s, 91)
        self.assertGreater(p["value"], 0)

    def test_rolling_corr_signs(self):
        rets = [math.sin(i / 3.0) for i in range(100)]
        px, y_up, y_dn = [100.0], [4.0], [4.0]
        for r in rets:
            px.append(px[-1] * (1 + r / 100))
            y_up.append(y_up[-1] + r / 100)
            y_dn.append(y_dn[-1] - r / 100)
        sp = daily(D(2026, 9, 18), px)
        a = ff.corr_summary(sp, daily(D(2026, 9, 18), y_up), n=60)
        b = ff.corr_summary(sp, daily(D(2026, 9, 18), y_dn), n=60)
        self.assertAlmostEqual(a["value"], 1.0, places=6)
        self.assertAlmostEqual(b["value"], -1.0, places=6)
        self.assertEqual(a["asof"], D(2026, 9, 18))
        self.assertEqual(a["run_days"], 41)        # 수익률 100개 → 60일 창 41개 전부 같은 부호
        self.assertEqual(a["sign"], "+")

    def test_rolling_corr_none_when_short(self):
        sp = daily(D(2026, 9, 18), [100 + i for i in range(30)])
        y = daily(D(2026, 9, 18), [4 + 0.01 * i for i in range(30)])
        self.assertIsNone(ff.corr_summary(sp, y, n=60))

    def test_missing_months(self):
        s = monthly(D(2025, 6, 1), [1, 2, 3, 4]) + monthly(D(2025, 11, 1), [5, 6])   # 2025-10 결측
        self.assertEqual(ff.missing_months(s), ["2025-10"])
        self.assertEqual(ff.missing_months(monthly(D(2026, 1, 1), [1, 2, 3])), [])

    def test_step_excluded_yoy(self):
        vals = [1000 + 6 * i for i in range(60)]
        vals = [v + (236 if i >= 30 else 0) for i, v in enumerate(vals)]   # 30번째 주에 +236 계단
        s = weekly(D(2026, 9, 9), vals)
        r = ff.step_excluded_yoy(s, step=40)
        self.assertEqual(len(r["excluded"]), 1)
        self.assertEqual(r["excluded"][0][1], 236 + 6)
        base = r["base_value"]
        self.assertEqual(r["base_date"], D(2026, 9, 9) - datetime.timedelta(days=364))
        self.assertAlmostEqual(r["value"], (6 * 51) / base * 100)      # 52주 증분 중 계단 주 1개 제외
        self.assertGreater(r["raw_value"], r["value"])

    def test_percentile_since(self):
        s = monthly(D(1989, 1, 1), list(range(100)))
        self.assertAlmostEqual(ff.percentile(s, 10, since=D(1990, 1, 1)), 0.0, places=6)   # 1990-01은 값 12부터
        self.assertAlmostEqual(ff.percentile(s, 99, since=D(1990, 1, 1)), 1.0)

    def test_weekly_last_obs_per_week(self):
        s = daily(D(2026, 9, 18), list(range(10)))   # 2026-09-07(월)~09-18(금)
        w = ff.weekly_last(s)
        self.assertEqual([d for d, _ in w], [D(2026, 9, 11), D(2026, 9, 18)])
        self.assertEqual([v for _, v in w], [4, 9])

    def test_weekly_last_before_drops_incomplete_week(self):
        s = daily(D(2026, 9, 21), list(range(11)))   # 09-07(월)~09-21(월): 마지막 주는 월요일 하루
        w = ff.weekly_last(s, before=D(2026, 9, 21))
        self.assertEqual([d for d, _ in w], [D(2026, 9, 11), D(2026, 9, 18)])

    def test_freshness_days(self):
        s = monthly(D(2026, 1, 1), [1, 2, 3])
        self.assertEqual(ff.freshness_days(s, D(2026, 3, 31)), 30)


class RulesTest(unittest.TestCase):
    def test_regime_quadrants(self):
        self.assertEqual(rr.classify_regime(5.0, 30.0, "B")[0], "A")
        self.assertEqual(rr.classify_regime(5.0, -30.0, "A")[0], "C")
        self.assertEqual(rr.classify_regime(-5.0, 30.0, "A")[0], "A′")
        self.assertEqual(rr.classify_regime(-5.0, -30.0, "A")[0], "B")

    def test_regime_buffer_keeps_previous(self):
        r, note = rr.classify_regime(1.5, 30.0, "A")
        self.assertEqual(r, "A")
        self.assertIn("완충", note)
        r, note = rr.classify_regime(5.0, 8.0, None)
        self.assertIsNone(r)
        self.assertIn("직전", note)
        self.assertEqual(rr.classify_regime(None, 30.0, "A")[0], None)

    def test_transition_t4_three_negative_weeks(self):
        sp = weekly(D(2026, 9, 18), [100, 101, 99, 98, 97])       # 마지막 3주 연속 하락
        y = weekly(D(2026, 9, 18), [4.0, 4.1, 4.05, 4.0, 3.9])   # 마지막 3주 연속 하락
        t = rr.transition_triggers(sp_weekly=sp, y10_weekly=y, ig_weekly=None)
        self.assertTrue(t["t4"])
        self.assertIsNone(t["t2"])
        self.assertEqual(t["auto_on"], 1)
        y2 = weekly(D(2026, 9, 18), [4.0, 4.1, 4.05, 4.2, 3.9])
        self.assertFalse(rr.transition_triggers(sp_weekly=sp, y10_weekly=y2, ig_weekly=None)["t4"])

    def test_transition_aligns_weeks_when_series_end_on_different_days(self):
        # SP500만 다음 주 월요일 관측이 하나 더 있는 경우(FRED 공표 시차): 같은 ISO 주끼리 비교해야 한다
        sp = weekly(D(2026, 9, 18), [100, 101, 99, 98, 97]) + [(D(2026, 9, 21), 99.5)]
        y = weekly(D(2026, 9, 18), [4.0, 4.1, 4.05, 4.0, 3.9])
        self.assertTrue(rr.transition_triggers(sp_weekly=sp, y10_weekly=y, ig_weekly=None)["t4"])

    def test_transition_t2_widening_or_13w_high(self):
        ig = weekly(D(2026, 9, 18), [0.8] * 10 + [0.81, 0.82, 0.83, 0.84])   # 4주 연속 확대
        t = rr.transition_triggers(sp_weekly=None, y10_weekly=None, ig_weekly=ig)
        self.assertTrue(t["t2"])
        ig2 = weekly(D(2026, 9, 18), [0.9] + [0.8] * 12 + [0.85])            # 13주 고점 아님, 연속도 아님
        self.assertFalse(rr.transition_triggers(sp_weekly=None, y10_weekly=None, ig_weekly=ig2)["t2"])
        ig3 = weekly(D(2026, 9, 18), [0.8] * 13 + [0.95])                    # 13주 고점 경신
        self.assertTrue(rr.transition_triggers(sp_weekly=None, y10_weekly=None, ig_weekly=ig3)["t2"])

    def _ind(self, **kw):
        base = {"ci_yoy": 9.8, "ci_valid": True, "ngdp_yoy": 6.6, "ndfi_yoy": 18.6, "ndfi_share": 14.5,
                "hy_oas": 2.68, "baa10y": 1.44, "baa10y_from_low": 0.05, "baa10y_pct": 0.015,
                "rho60": -0.43, "rho60_run": 40, "rho60_sign": "-", "t10y2y": 0.25, "dfii10": 2.61,
                "bei": 2.34, "bei_chg_3m": 0.0, "core_pce_yoy": 3.34, "core_cpi_yoy": 2.45,
                "tp": 0.96, "tp_chg_3m": 0.1, "sofr": 3.85, "sofr_chg_3m": 0.0,
                "reserves_gdp": 9.3, "reserves_gdp_chg_3m": 0.0, "mult": 4.20, "emp_yoy": 2.7}
        return {**base, **kw}

    def _sig(self, ind, key):
        return next(s for s in rr.evaluate(ind) if s["key"] == key)

    def test_ci_rule_fires_when_below_nominal_gdp(self):
        self.assertFalse(self._sig(self._ind(), "ci_vs_ngdp")["fired"])
        s = self._sig(self._ind(ci_yoy=5.0), "ci_vs_ngdp")
        self.assertTrue(s["fired"])
        self.assertIn("F-00-04", s["log_ids"])
        self.assertIn("F-01-A-02", s["log_ids"])

    def test_ci_rule_unusable_before_break(self):
        self.assertIsNone(self._sig(self._ind(ci_valid=False), "ci_vs_ngdp")["fired"])

    def test_spread_rule(self):
        self.assertFalse(self._sig(self._ind(), "credit_spread")["fired"])
        self.assertTrue(self._sig(self._ind(hy_oas=4.7), "credit_spread")["fired"])
        self.assertTrue(self._sig(self._ind(baa10y_from_low=0.45), "credit_spread")["fired"])

    def test_corr_rule_positive_run(self):
        self.assertFalse(self._sig(self._ind(), "stock_bond_corr")["fired"])
        s = self._sig(self._ind(rho60=0.3, rho60_sign="+", rho60_run=130), "stock_bond_corr")
        self.assertTrue(s["fired"])
        self.assertEqual(s["scenario"], "B")

    def test_core_rule_text_and_missing(self):
        s = self._sig(self._ind(), "core_inflation")
        self.assertIn("D2", s["text"])
        self.assertFalse(s["fired"])
        self.assertTrue(self._sig(self._ind(core_pce_yoy=2.4), "core_inflation")["fired"])
        self.assertIsNone(self._sig(self._ind(core_pce_yoy=None), "core_inflation")["fired"])

    def test_every_rule_has_log_ids_and_source(self):
        for s in rr.evaluate(self._ind()):
            if s["key"] in ("core_momentum", "unemployment_rise"):     # 2026-10-14 사용자 결정: ID·시나리오 글자는 비워 둔다
                self.assertEqual((s["log_ids"], s["scenario"]), ([], "—"), s["key"])
            else:
                self.assertTrue(s["log_ids"], s["key"])
            self.assertTrue(s["source"], s["key"])
            self.assertIn(s["fired"], (True, False, None))


def make_cache(cache_dir, end=D(2026, 9, 18)):
    """모든 SERIES에 대해 그럴듯한 합성 CSV를 만든다(네트워크 대체)."""
    os.makedirs(cache_dir, exist_ok=True)
    n_d, n_m, n_w, n_q = 450, 40, 130, 14

    def wig(i, k=0.3):
        return k * math.sin(i / 5.0)

    quarters = [D(2023 + i // 4, 1 + 3 * (i % 4), 1) for i in range(n_q)]     # 2023-01-01 … 2026-04-01
    spec = {
        # SP500은 다음 주 월요일(end+3일) 관측이 하나 더 있다 — FRED 공표 시차 재현
        "SP500": daily(end + datetime.timedelta(days=3), [5000 + 4 * i + 20 * wig(i) for i in range(n_d + 1)]),
        "DGS10": daily(end, [4.0 + 0.002 * i + 0.05 * wig(i) for i in range(n_d)]),
        "THREEFYTP10": daily(end - datetime.timedelta(days=14), [0.5 + 0.001 * i for i in range(n_d)]),   # 신선도 경고 재현
        "BAA10Y": daily(end, [1.6 - 0.0004 * i for i in range(n_d)]),
        "BAMLH0A0HYM2": daily(end, [3.0 - 0.001 * i for i in range(n_d)]),
        "BAMLC0A0CM": daily(end, [0.9 - 0.0003 * i for i in range(n_d)]),
        "T10Y2Y": daily(end, [0.1 + 0.0004 * i for i in range(n_d)]),
        "DFII10": daily(end, [2.0 + 0.0014 * i for i in range(n_d)]),
        "T10YIE": daily(end, [2.3 + 0.0001 * i for i in range(n_d)]),
        "SOFR": daily(end, [4.3 - 0.001 * i for i in range(n_d)]),
        "DEXKOUS": daily(end, [1350 + 0.1 * i for i in range(n_d)]),
        "WRESBAL": weekly(end - datetime.timedelta(days=2), [3300000 - 2000 * i for i in range(n_w)]),
        "LNFACBW027SBOG": weekly(end - datetime.timedelta(days=9), [1600 + 3.5 * i + (236 if i >= 100 else 0) for i in range(n_w)]),
        "TOTLL": weekly(end - datetime.timedelta(days=9), [12500 + 12 * i for i in range(n_w)]),
        "M2SL": monthly(D(2023, 5, 1), [20800 + 60 * i for i in range(n_m)]),
        "BOGMBASE": monthly(D(2023, 5, 1), [5600 - 3 * i for i in range(n_m)]),
        "BUSLOANS": monthly(D(2023, 5, 1), [2700 + 20 * i for i in range(n_m)]),
        "PCEPILFE": monthly(D(2023, 5, 1), [120 * (1.0027 ** i) for i in range(n_m)]),
        "CPILFESL": [r for r in monthly(D(2023, 5, 1), [310 * (1.002 ** i) for i in range(n_m)]) if r[0] != D(2025, 10, 1)],
        "CES5552300001": monthly(D(2023, 5, 1), [1100 + 2 * i for i in range(n_m)]),
        "UNRATE": [r for r in monthly(D(2023, 5, 1), [4.0 + 0.02 * i for i in range(n_m)]) if r[0] != D(2025, 10, 1)],
        "GDP": [(q, 27000 * (1.013 ** i)) for i, q in enumerate(quarters)],
        "M2V": [(q, 1.35 + 0.005 * i) for i, q in enumerate(quarters)],
    }
    for sid, series in spec.items():
        with open(os.path.join(cache_dir, sid + ".csv"), "w", encoding="utf-8") as f:
            f.write(f"observation_date,{sid}\n")
            for d, v in series:
                f.write(f"{d.isoformat()},{v}\n")
    return spec


BASE_IND = {"ci_yoy": 9.8, "ci_valid": True, "ngdp_yoy": 6.6, "ndfi_yoy": 18.6, "ndfi_share": 14.5,
            "hy_oas": 2.68, "baa10y": 1.44, "baa10y_from_low": 0.05, "baa10y_pct": 0.015,
            "rho60": -0.43, "rho60_run": 40, "rho60_sign": "-", "t10y2y": 0.25, "dfii10": 2.61,
            "bei": 2.34, "bei_chg_3m": 0.0, "core_pce_yoy": 3.34, "core_cpi_yoy": 2.45, "core_gap": -0.9,
            "tp": 0.96, "tp_chg_3m": 0.1, "sofr": 3.85, "sofr_chg_3m": 0.0,
            "reserves_gdp": 9.3, "reserves_gdp_chg_3m": 0.0, "mult": 4.20, "emp_yoy": 2.7,
            "core_pce_a6": 3.08, "core_mom": 3.08 - 3.34, "unrate": 4.3, "unrate_rise": 0.2, "unrate_u3": 4.27,
            "unrate_low": 4.07, "unrate_low_month": "2025-06-01", "unrate_n_used": 3}


def fired(key, **kw):
    return next(s for s in rr.evaluate({**BASE_IND, **kw}) if s["key"] == key)["fired"]


class RuleBoundaryTest(unittest.TestCase):
    """공개 규칙 문장의 '이상·이하·미만·초과'가 코드와 같아야 한다. 경계값은 실제 자료처럼 뺄셈으로 만든다
    (소수 둘째 자리 값끼리 빼면 0.3999999…가 되어 '이상' 경계를 놓치던 문제)."""

    def test_inclusive_boundaries_from_subtraction(self):
        self.assertTrue(fired("credit_spread", baa10y_from_low=1.40 - 1.00))     # 0.4%p 이상
        self.assertTrue(fired("sofr", sofr_chg_3m=4.10 - 3.85))                  # 0.25%p 이상 상승
        self.assertTrue(fired("term_premium", tp_chg_3m=0.04 - 0.29))            # 0.25%p 이상 하락
        self.assertTrue(fired("core_inflation", core_pce_yoy=3.0))               # 3% 이하
        self.assertTrue(fired("stock_bond_corr", rho60=0.2, rho60_sign="+", rho60_run=126))
        self.assertFalse(fired("stock_bond_corr", rho60=0.2, rho60_sign="+", rho60_run=125))
        self.assertTrue(fired("reserves_multiplier", reserves_gdp_chg_3m=9.6 - 9.3))  # 0.3%p 이상 증가 + PCE>2

    def test_exclusive_boundaries(self):
        self.assertFalse(fired("credit_spread", hy_oas=4.61))                    # 4.61%p 초과
        self.assertFalse(fired("real_rate_bei", dfii10=2.0, bei_chg_3m=0.1))     # 2% 미만
        self.assertFalse(fired("ndfi_credit", ndfi_yoy=10.0))                    # 10% 미만
        self.assertFalse(fired("curve_inversion", t10y2y=0.0))                   # 0보다 작으면
        self.assertFalse(fired("employment", emp_yoy=0.0))
        self.assertFalse(fired("reserves_multiplier", reserves_gdp=9.0))        # 9% 미만

    def test_missing_leg_is_unknown_not_unmet(self):
        # 한쪽 자료가 없으면 결론을 낼 수 없다 — 미충족으로 공개하면 틀린 말이 된다
        self.assertIsNone(fired("credit_spread", baa10y_from_low=None))          # OR: 다른 쪽 거짓 → 판정 불가
        self.assertTrue(fired("credit_spread", baa10y_from_low=None, hy_oas=5.0))  # OR: 다른 쪽 참 → 충족
        self.assertIsNone(fired("real_rate_bei", dfii10=1.5, bei_chg_3m=None))   # AND: 다른 쪽 참 → 판정 불가
        self.assertFalse(fired("real_rate_bei", dfii10=2.5, bei_chg_3m=None))    # AND: 다른 쪽 거짓 → 미충족
        self.assertIsNone(fired("term_premium", tp_chg_3m=None))
        self.assertIsNone(fired("sofr", sofr_chg_3m=None))
        self.assertIsNone(fired("reserves_multiplier", reserves_gdp_chg_3m=None))
        self.assertTrue(fired("reserves_multiplier", reserves_gdp=8.5, reserves_gdp_chg_3m=None))

    def test_unknown_text_does_not_claim_a_verdict(self):
        s = next(x for x in rr.evaluate({**BASE_IND, "sofr_chg_3m": None}) if x["key"] == "sofr")
        self.assertIn("판정 불가", s["text"])
        self.assertNotIn("재상승 없음", s["text"])

    def test_reserves_pce_floor_is_a_threshold(self):
        self.assertIn("reserves_pce_floor", rr.TH)
        self.assertFalse(fired("reserves_multiplier", reserves_gdp_chg_3m=0.5, core_pce_yoy=rr.TH["reserves_pce_floor"]))


class StepAndStaleTest(unittest.TestCase):
    def test_step_excluded_only_for_increases(self):
        vals = [1000 + 6 * i for i in range(60)]
        vals = [v - (80 if i >= 30 else 0) for i, v in enumerate(vals)]   # 30번째 주에 −80 실제 급감
        r = ff.step_excluded_yoy(weekly(D(2026, 9, 9), vals), step=40)
        self.assertEqual(r["excluded"], [])                                # 감소는 계단으로 빼지 않는다
        self.assertAlmostEqual(r["value"], r["raw_value"])

    def test_quarterly_stale_allows_advance_release_lag(self):
        # 분기 관측일은 분기 시작일 — 다음 속보 직전 나이가 ~212일이라 그 전엔 신선하다
        self.assertGreaterEqual(rr.STALE_DAYS["Q"], 212)


class MonthMathTest(unittest.TestCase):
    """결측월 인식 달 산술(ann_rate_months·mavg_months·sahm_stats) — 빠진 달을 그 전 달로 대신하지 않는다."""

    def test_ann_rate_months_uses_exact_base_month(self):
        s = monthly(D(2025, 1, 1), [100 * 1.01 ** i for i in range(13)])          # 2025-01 … 2026-01, 매달 +1%
        r = ff.ann_rate_months(s, 6)
        self.assertAlmostEqual(r["value"], (1.01 ** 12 - 1) * 100, places=9)
        self.assertEqual((r["asof"], r["base_date"]), (D(2026, 1, 1), D(2025, 7, 1)))
        self.assertAlmostEqual(ff.ann_rate_months(s, 12)["value"], ff.yoy(s, same_month=True)["value"], places=9)

    def test_ann_rate_months_none_without_exact_base_month(self):
        s = [r for r in monthly(D(2025, 1, 1), [100 + i for i in range(13)]) if r[0] != D(2025, 7, 1)]
        self.assertIsNone(ff.ann_rate_months(s, 6))                  # 2025-07이 빠졌다 — 2025-06으로 대신하지 않는다
        self.assertEqual(ff.ann_rate_months(s, 5)["base_date"], D(2025, 8, 1))
        self.assertIsNone(ff.ann_rate_months(monthly(D(2026, 1, 1), [1, 2, 3]), 6))          # 짧다
        self.assertIsNone(ff.ann_rate_months(monthly(D(2025, 1, 1), [0] + [1] * 6), 6))      # 기준 0
        self.assertIsNone(ff.ann_rate_months([], 6))

    def test_mavg_months_two_month_average_over_hole(self):
        # 2025-06 … 2026-01, 2025-10 결측(9.9는 지운 값 — 평균에 섞이면 틀린 것)
        s = [r for r in monthly(D(2025, 6, 1), [4.0, 4.1, 4.2, 4.3, 9.9, 4.5, 4.6, 4.7]) if r[0] != D(2025, 10, 1)]
        r = ff.mavg_months(s, D(2025, 9, 1))
        self.assertAlmostEqual(r["value"], (4.1 + 4.2 + 4.3) / 3)
        self.assertEqual((r["n_used"], r["end"]), (3, D(2025, 9, 1)))
        for end, used in ((D(2025, 10, 15), (4.2, 4.3)), (D(2025, 11, 1), (4.3, 4.5)), (D(2025, 12, 1), (4.5, 4.6))):
            r = ff.mavg_months(s, end)                                 # 빠진 달이 낀 창 — 남은 두 달(끝 달 자체가 빠져도)
            self.assertAlmostEqual(r["value"], sum(used) / 2, msg=end)
            self.assertEqual(r["n_used"], 2, end)
        self.assertEqual(ff.mavg_months(s, D(2026, 1, 1))["n_used"], 3)
        self.assertIsNone(ff.mavg_months(s, D(2025, 6, 1)))           # 한 달뿐 — 2개월 미만
        self.assertEqual(ff.mavg_months(s, D(2025, 6, 1), min_n=1)["value"], 4.0)
        self.assertIsNone(ff.mavg_months([], D(2025, 6, 1)))

    def test_sahm_stats_hand_computed(self):
        s = monthly(D(2025, 1, 1), [4.0] * 12 + [4.2, 4.4, 4.6])                 # 2025-01 … 2026-03
        st = ff.sahm_stats(s)
        self.assertAlmostEqual(st["u3"], 4.4)
        self.assertEqual(st["low"], 4.0)
        self.assertAlmostEqual(st["value"], 0.4)
        self.assertEqual((st["asof"], st["n_used"], st["windows"]), (D(2026, 3, 1), 3, 12))
        self.assertEqual(st["low_month"], D(2025, 12, 1))              # 같은 최저가 여럿이면 가장 늦은 창

    def test_sahm_stats_two_month_average_at_hole(self):
        # UNRATE 2025-10 셧다운 결측 재현: 최근 평균(10·11·12)은 11·12 두 달, 직전 창도 빠진 달은 두 달로
        s = [r for r in monthly(D(2024, 8, 1), [4.0] * 15 + [4.5, 4.7]) if r[0] != D(2025, 10, 1)]
        st = ff.sahm_stats(s)
        self.assertAlmostEqual(st["u3"], 4.6)
        self.assertEqual((st["n_used"], st["windows"], st["low"]), (2, 12, 4.0))
        self.assertEqual(st["low_month"], D(2025, 10, 1))              # 2025-10 창(08·09 두 달 평균 4.0)이 가장 늦은 최저
        self.assertAlmostEqual(st["value"], 0.6)

    def test_sahm_stats_needs_nine_windows(self):
        self.assertIsNone(ff.sahm_stats(monthly(D(2025, 1, 1), [4.0] * 10)))   # 직전 창 8개(앞 둘은 한 달 이하)
        self.assertEqual(ff.sahm_stats(monthly(D(2025, 1, 1), [4.0] * 11))["windows"], 9)
        base = monthly(D(2025, 1, 1), [4.0] * 15)                                # 2025-01 … 2026-03
        three = [r for r in base if r[0] not in (D(2025, 5, 1), D(2025, 6, 1), D(2025, 7, 1))]
        self.assertEqual(ff.sahm_stats(three)["windows"], 9)          # 06·07·08 창이 한 달 이하 → 12 − 3
        four = [r for r in base if r[0] not in (D(2025, 5, 1), D(2025, 6, 1), D(2025, 7, 1), D(2025, 8, 1))]
        self.assertIsNone(ff.sahm_stats(four))                         # 12 − 4 = 8개
        lone = [r for r in base if r[0] not in (D(2026, 1, 1), D(2026, 2, 1))]
        self.assertIsNone(ff.sahm_stats(lone))                         # 마지막 달 평균이 한 달뿐
        self.assertIsNone(ff.sahm_stats([]))


def _new_sig(key, **kw):
    return next(s for s in rr.evaluate({**BASE_IND, **kw}) if s["key"] == key)


class NewNeutralRulesTest(unittest.TestCase):
    """2026-10-14 사용자 결정으로 넣은 중립 규칙 둘 — 근원 PCE 모멘텀(6개월 연율 − 전년비 ≥ 0.5%p, 수준 조건 없음)과
    실업률 3개월 평균 상승 폭(Sahm형 ≥ 0.5%p). 판단로그 ID·시나리오 글자는 비워 둔다."""

    def test_thresholds_fixed(self):
        self.assertEqual((rr.TH["core_mom_gap"], rr.TH["unrate_rise"]), (0.5, 0.5))
        self.assertNotIn("core_mom_level", rr.TH)                    # 수준 조건은 두지 않는다(보정은 차이만 쟀다)
        self.assertEqual(list(rr.SERIES)[-1], "UNRATE")
        self.assertEqual(rr.SERIES["UNRATE"][1], "M")

    def test_order_and_empty_log_ids(self):
        keys = [s["key"] for s in rr.evaluate(BASE_IND)]
        self.assertEqual(keys[-3:], ["employment", "core_momentum", "unemployment_rise"])
        for key in ("core_momentum", "unemployment_rise"):
            s = _new_sig(key)
            self.assertEqual((s["log_ids"], s["scenario"]), ([], "—"))
            self.assertIn("2026-10-14", s["source"])

    def test_core_momentum_fired_values(self):
        self.assertTrue(_new_sig("core_momentum", core_pce_a6=3.9, core_mom=0.6)["fired"])
        self.assertFalse(_new_sig("core_momentum", core_pce_a6=3.7, core_mom=0.4)["fired"])
        self.assertTrue(_new_sig("core_momentum", core_pce_a6=1.2, core_pce_yoy=0.6, core_mom=0.6)["fired"])   # 수준 무관
        s = _new_sig("core_momentum", core_pce_a6=3.0, core_mom=None)
        self.assertIsNone(s["fired"])
        self.assertIn("산출 불가", s["text"])

    def test_core_momentum_boundary_after_rounding(self):
        self.assertTrue(_new_sig("core_momentum", core_mom=4.1 - 3.6)["fired"])        # 0.49999999999999956 → 0.5 이상
        self.assertFalse(_new_sig("core_momentum", core_mom=0.4999)["fired"])
        s = _new_sig("core_momentum", core_pce_a6=3.84, core_pce_yoy=3.34, core_mom=3.84 - 3.34)
        self.assertIn("6개월 연율 3.84% − 전년비 3.34% = +0.50%p", s["text"])

    def test_unemployment_rise_fired_values(self):
        kw = dict(unrate_u3=4.6, unrate_low=4.0, unrate_low_month="2025-10-01", unrate_n_used=2)
        s = _new_sig("unemployment_rise", unrate_rise=0.6, **kw)
        self.assertTrue(s["fired"])
        self.assertIn("(2개월 평균)", s["text"])
        self.assertIn("(2025-10)", s["text"])
        s = _new_sig("unemployment_rise", unrate_rise=0.3, **{**kw, "unrate_n_used": 3})
        self.assertFalse(s["fired"])
        self.assertNotIn("개월 평균)", s["text"])
        s = _new_sig("unemployment_rise", unrate_rise=None)
        self.assertIsNone(s["fired"])
        self.assertIn("산출 불가", s["text"])

    def test_unemployment_rise_boundary_after_rounding(self):
        # 15개월: 2025-03 창(3.8·3.9·4.0)이 최저, 마지막 창 4.3·4.4·4.5 — 뺄셈이 0.49999999999999956
        s = monthly(D(2025, 1, 1), [3.8, 3.9, 4.0] + [4.1] * 9 + [4.3, 4.4, 4.5])
        st = ff.sahm_stats(s)
        self.assertLess(st["value"], 0.5)
        self.assertAlmostEqual(st["value"], 0.5)
        self.assertEqual((st["low_month"], st["windows"]), (D(2025, 3, 1), 12))
        self.assertTrue(_new_sig("unemployment_rise", unrate_rise=st["value"])["fired"])
        self.assertFalse(_new_sig("unemployment_rise", unrate_rise=0.4999)["fired"])


def _compute(**series):
    """compute()를 주어진 시리즈만으로 — 나머지 지표는 None."""
    return MOD.compute(series, TODAY)


class NewIndicatorComputeTest(unittest.TestCase):
    """compute()·flat()이 새 규칙 재료를 같은 규칙으로 만든다(두 저장소의 사본이 같아야 한다)."""

    def test_core_momentum_from_series(self):
        vals = [100 * 1.002 ** i for i in range(13)]                  # 2025-02 … 2026-02 매달 +0.2%
        vals += [vals[-1] * 1.004 ** k for k in range(1, 7)]           # 2026-03 … 2026-08 매달 +0.4%
        pce = monthly(D(2025, 2, 1), vals)
        ind, _, _ = _compute(PCEPILFE=pce)
        a6 = (1.004 ** 12 - 1) * 100
        y12 = (1.002 ** 6 * 1.004 ** 6 - 1) * 100
        self.assertAlmostEqual(ind["core_pce_a6"]["value"], a6, places=9)
        self.assertEqual((ind["core_pce_a6"]["asof"], ind["core_pce_a6"]["base_date"]), ("2026-08-01", "2026-02-01"))
        self.assertAlmostEqual(ind["core_mom"]["value"], a6 - y12, places=9)
        self.assertEqual(ind["core_mom"]["asof"], "2026-08-01")
        fl = MOD.flat(ind)
        self.assertAlmostEqual(fl["core_mom"], a6 - y12, places=9)
        self.assertTrue(next(s for s in rr.evaluate(fl) if s["key"] == "core_momentum")["fired"])    # 1.24%p

    def test_core_momentum_requires_exact_six_month_base(self):
        pce = [r for r in monthly(D(2025, 2, 1), [100 + i for i in range(19)]) if r[0] != D(2026, 2, 1)]
        ind, _, _ = _compute(PCEPILFE=pce)
        self.assertIsNotNone(ind["core_pce_yoy"]["value"])
        self.assertIsNone(ind["core_pce_a6"]["value"])                 # 2026-02가 빠졌다 — 2026-01로 대신하지 않는다
        self.assertIsNone(ind["core_mom"]["value"])
        self.assertIsNone(next(s for s in rr.evaluate(MOD.flat(ind)) if s["key"] == "core_momentum")["fired"])

    def test_core_momentum_gap_only_for_same_month(self):
        pce = [r for r in monthly(D(2025, 2, 1), [100 + i for i in range(19)]) if r[0] != D(2025, 8, 1)]
        ind, _, _ = _compute(PCEPILFE=pce)                             # 1년 전 같은 달(2025-08) 없음 → 전년비 없음
        self.assertIsNotNone(ind["core_pce_a6"]["value"])
        self.assertIsNone(ind["core_pce_yoy"]["value"])
        self.assertIsNone(ind["core_mom"]["value"])
        orig = ff.yoy                                                  # 두 값의 기준 달이 다르면(가정) 차이를 내지 않는다

        def shifted(series, same_month=False):
            r = orig(series, same_month)
            return r and {**r, "asof": D(2026, 7, 1)}
        ff.yoy = shifted
        try:
            ind, _, _ = _compute(PCEPILFE=monthly(D(2025, 2, 1), [100 + i for i in range(19)]))
        finally:
            ff.yoy = orig
        self.assertIsNotNone(ind["core_pce_a6"]["value"])
        self.assertIsNone(ind["core_mom"]["value"])

    def test_unemployment_rise_from_series_with_hole(self):
        un = [r for r in monthly(D(2024, 8, 1), [4.0] * 15 + [4.5, 4.7]) if r[0] != D(2025, 10, 1)]
        ind, _, warns = _compute(UNRATE=un)
        u = ind["unrate_rise"]
        self.assertAlmostEqual(u["value"], 0.6)
        self.assertEqual((u["asof"], u["low_month"], u["n_used"], u["windows"], u["gaps"]),
                         ("2025-12-01", "2025-10-01", 2, 12, ["2025-10"]))
        self.assertAlmostEqual(u["u3"], 4.6)
        self.assertEqual((ind["unrate"]["value"], ind["unrate"]["asof"]), (4.7, "2025-12-01"))
        self.assertTrue(any(w.startswith("실업률 결측월 2025-10") for w in warns))
        fl = MOD.flat(ind)
        self.assertEqual((fl["unrate_n_used"], fl["unrate_low_month"], fl["unrate_low"]), (2, "2025-10-01", 4.0))
        s = next(s for s in rr.evaluate(fl) if s["key"] == "unemployment_rise")
        self.assertTrue(s["fired"])
        self.assertIn("(2개월 평균)", s["text"])

    def test_unemployment_old_hole_not_warned_and_short_history_unknown(self):
        un = [r for r in monthly(D(2021, 1, 1), [4.0] * 60) if r[0] != D(2022, 5, 1)]   # 2년보다 앞의 결측
        ind, _, warns = _compute(UNRATE=un)
        self.assertFalse(any(w.startswith("실업률 결측월") for w in warns))
        self.assertEqual(ind["unrate_rise"]["value"], 0.0)
        ind, _, _ = _compute(UNRATE=monthly(D(2025, 11, 1), [4.0] * 10))              # 직전 창 8개
        self.assertIsNone(ind["unrate_rise"]["value"])
        self.assertIsNone(next(s for s in rr.evaluate(MOD.flat(ind)) if s["key"] == "unemployment_rise")["fired"])
        ind, _, _ = _compute()
        self.assertIsNone(ind["unrate"]["value"])
        self.assertIsNone(ind["unrate_rise"]["value"])
        self.assertIsNone(ind["core_mom"]["value"])

    def test_baa_low_and_percentile_hand_computed(self):
        # Baa−10년(2026-10-30부터 공개본에 값이 실린다 — 비공개 월간 점검과 같은 계산): 저점은 마지막 관측 365일 전(그 날 포함)
        # 이후의 최저, 분위는 1990-01-01 이후 관측 가운데 지금 값 이하인 비율. 숫자는 지어낸 것이다
        baa = [(D(1989, 6, 1), 0.50),                  # 1990년 앞 — 분위에서 빠진다
               (D(2024, 1, 2), 3.10),
               (D(2025, 9, 17), 1.90),                 # 365일 하루 전 — 저점 창 밖
               (D(2025, 9, 18), 2.10),                 # 정확히 365일 전 — 저점 창 안
               (D(2026, 3, 2), 2.40),
               (D(2026, 9, 18), 2.62)]
        ind, _, _ = _compute(BAA10Y=baa)
        b = ind["baa10y"]
        self.assertEqual((b["value"], b["asof"]), (2.62, "2026-09-18"))
        self.assertAlmostEqual(b["from_low_12m"], 2.62 - 2.10, places=12)
        self.assertEqual(b["pct_since_1990"], 4 / 5)                  # 3.10·1.90·2.10·2.40·2.62 가운데 2.62 이하 넷
        fl = MOD.flat(ind)
        self.assertEqual((fl["baa10y"], fl["baa10y_pct"]), (2.62, 0.8))
        sig = next(s for s in rr.evaluate(fl) if s["key"] == "credit_spread")
        self.assertTrue(sig["fired"])                                  # +0.52 ≥ 0.4, HY 없음 → OR 참
        self.assertTrue(sig["text"].startswith("Baa−10Y 2.62%p(바닥 대비 +0.52, 1990년 이후 하위 80.0%) · HY OAS —%p"))
        ind, _, _ = _compute()
        self.assertEqual((ind["baa10y"]["value"], ind["baa10y"]["from_low_12m"], ind["baa10y"]["pct_since_1990"]),
                         (None, None, None))


def _weekly_flat(first_monday, week_values, last_day):
    """first_monday부터 last_day까지 영업일마다 그 주의 값(week_values[k]) — 주 종가를 손으로 정한 일간 시계열."""
    out, d = [], first_monday
    while d <= last_day:
        k = (d - first_monday).days // 7
        if d.weekday() < 5 and k < len(week_values):
            out.append((d, week_values[k]))
        d += datetime.timedelta(days=1)
    return out


class TransitionWeekTest(unittest.TestCase):
    """전환 경계(t2·t4)는 완성된 주만 — 시리즈의 마지막 관측이 그 주 금요일에 못 미치면 그 주를 세지 않는다
    (토·월 실행이나 월요일 휴장 뒤 화요일 실행에서 DGS10·IG OAS는 목요일까지만 나와 있다). 숫자는 지어낸 것이다."""
    SP = [100.0] * 11 + [99.0, 98.0, 97.0]          # 마지막 세 주만 잇달아 내림 — 마지막 주를 세야 t4 ON
    Y10 = [4.0] * 11 + [3.9, 3.8, 3.7]
    IG = [1.0] * 13 + [1.2]                         # 마지막 주에만 13주 고점 — 마지막 주를 세야 t2 ON

    def trig(self, today, first_monday, last, extra=None):
        """last: 시리즈마다 마지막 관측일. extra: 시리즈마다 덧붙일 (날짜, 값)."""
        series = {sid: _weekly_flat(first_monday, vals, last[sid])
                  for sid, vals in (("SP500", self.SP), ("DGS10", self.Y10), ("BAMLC0A0CM", self.IG))}
        for sid, rows in (extra or {}).items():
            series[sid] = series[sid] + rows
        _, inputs, _ = MOD.compute(series, today)
        return inputs["transition"]["t2"], inputs["transition"]["t4"]

    def test_weekend_and_monday_runs_with_data_to_thursday_skip_that_week(self):
        thu = D(2026, 11, 5)                                           # 11-02 주의 목요일까지만 나온 상태
        last = {"SP500": thu, "DGS10": thu, "BAMLC0A0CM": thu}
        for today in (D(2026, 11, 7), D(2026, 11, 8), D(2026, 11, 9)):   # 토·일·월 실행
            self.assertEqual(self.trig(today, D(2026, 8, 3), last), (False, False), today)

    def test_run_with_the_friday_observation_counts_the_week(self):
        fri = D(2026, 11, 6)
        last = {"SP500": fri, "DGS10": fri, "BAMLC0A0CM": fri}
        for today in (D(2026, 11, 7), D(2026, 11, 10)):                 # 토요일이라도 금요일까지 나와 있으면 센다
            self.assertEqual(self.trig(today, D(2026, 8, 3), last), (True, True), today)
        mon = {"SP500": [(D(2026, 11, 9), 90.0)]}                        # 이번 주(미완성) 관측은 여전히 버린다
        self.assertEqual(self.trig(D(2026, 11, 10), D(2026, 8, 3), last, mon), (True, True))

    def test_tuesday_after_a_monday_holiday_skips_a_week_without_its_friday(self):
        # 2026-10-12(월) 휴장 뒤 화요일 실행 — S&P는 금요일까지, DGS10·IG OAS는 목요일(10-08)까지
        last = {"SP500": D(2026, 10, 9), "DGS10": D(2026, 10, 8), "BAMLC0A0CM": D(2026, 10, 8)}
        self.assertEqual(self.trig(D(2026, 10, 13), D(2026, 7, 6), last), (False, False))

    def test_a_friday_holiday_week_counts_once_the_next_week_is_observed(self):
        # 2026-04-03(금) 휴장 — 03-30 주의 마지막 관측은 목요일. 다음 주 관측이 생기기 전엔 세지 않고, 생기면 목요일 값으로 센다
        thu = D(2026, 4, 2)
        last = {"SP500": thu, "DGS10": thu, "BAMLC0A0CM": thu}
        self.assertEqual(self.trig(D(2026, 4, 4), D(2025, 12, 29), last), (False, False))
        nxt = {"SP500": [(D(2026, 4, 6), 97.0)], "DGS10": [(D(2026, 4, 6), 3.7)], "BAMLC0A0CM": [(D(2026, 4, 6), 1.2)]}
        self.assertEqual(self.trig(D(2026, 4, 8), D(2025, 12, 29), last, nxt), (True, True))


class CoreGapTest(unittest.TestCase):
    """근원 CPI − 근원 PCE 괴리는 두 전년비가 같은 달일 때만(CPI가 PCE보다 2주쯤 먼저 나온다). 숫자는 지어낸 것이다."""

    def test_gap_only_when_both_yoy_are_the_same_month(self):
        pce = monthly(D(2025, 1, 1), [100 + i for i in range(20)])        # 2025-01 … 2026-08
        cpi = monthly(D(2025, 1, 1), [200 + 3 * i for i in range(21)])    # 2025-01 … 2026-09 — CPI가 한 달 앞선다
        ind, _, _ = _compute(PCEPILFE=pce, CPILFESL=cpi)
        self.assertEqual((ind["core_pce_yoy"]["asof"], ind["core_cpi_yoy"]["asof"]), ("2026-08-01", "2026-09-01"))
        self.assertEqual((ind["core_gap"]["value"], ind["core_gap"]["asof"]), (None, None))
        sig = next(s for s in rr.evaluate(MOD.flat(ind)) if s["key"] == "core_inflation")
        self.assertIn("괴리 —%p", sig["text"])
        ind, _, _ = _compute(PCEPILFE=pce, CPILFESL=cpi[:-1])           # 같은 달(2026-08)
        self.assertAlmostEqual(ind["core_gap"]["value"],
                               ind["core_cpi_yoy"]["value"] - ind["core_pce_yoy"]["value"], places=12)
        self.assertEqual(ind["core_gap"]["asof"], "2026-08-01")


class RegimeBufferTest(unittest.TestCase):
    """국면 완충 구간(±2% · ±10bp)의 경계 — 13주 변화가 정확히 문턱이면 값의 수준과 무관하게 완충이다. 소수 둘째 자리 금리끼리 뺀
    정확히 +0.10%p는 10.000000000000053bp나 9.999999999999964bp가 된다(audit 2026-11-10 regime-02). 숫자는 지어낸 것이다."""
    END = D(2026, 9, 18)

    def inputs(self, y10, sp=(1.0, 1.1)):
        base = self.END - datetime.timedelta(days=91)
        series = {"DGS10": [(base, y10[0]), (self.END, y10[1])], "SP500": [(base, sp[0]), (self.END, sp[1])]}
        _, inputs, _ = MOD.compute(series, TODAY)
        return inputs

    def test_exact_ten_bp_is_buffer_at_every_yield_level(self):
        for y10 in ((4.84, 4.94), (4.69, 4.79), (4.94, 4.84), (4.79, 4.69)):
            i = self.inputs(y10)
            self.assertEqual(abs(i["y10_13w_bp"]), 10.0, y10)
            self.assertIsNone(i["regime_candidate"], y10)
            self.assertTrue(i["regime_note"].startswith("완충 구간"), (y10, i["regime_note"]))

    def test_just_outside_the_buffer_is_a_quadrant(self):
        i = self.inputs((4.84, 4.95))
        self.assertEqual((i["regime_candidate"], i["regime_note"]), ("A", "사분면 판정"))
        i = self.inputs((4.95, 4.84))
        self.assertEqual((i["regime_candidate"], i["regime_note"]), ("C", "사분면 판정"))

    def test_exact_two_percent_stock_change_is_buffer_either_side_of_float_noise(self):
        for sp in ((1.0, 1.02), (1.6, 1.632)):                 # 2.0000000000000018% · 1.999999999999988%
            i = self.inputs((4.0, 4.5), sp)
            self.assertEqual(i["sp_13w_pct"], 2.0, sp)
            self.assertIsNone(i["regime_candidate"], sp)
            self.assertTrue(i["regime_note"].startswith("완충 구간"), sp)


class ReadingNumberTest(unittest.TestCase):
    """해석 줄의 숫자(audit 2026-11-10 regime-04 · liq-02) — 임계값은 TH에서 만들고(TH만 고치면 규칙 문장과 해석 줄이 같은
    문턱을 말한다), 앞부분 값은 임계값 바로 옆이면 비교가 뒤집히지 않는 자리까지 싣는다('9.0% → 8%대'가 없게). 숫자는 지어낸 것이다."""

    def text(self, key, **kw):
        return next(s for s in rr.evaluate({**BASE_IND, **kw}) if s["key"] == key)["text"]

    def test_reserves_ratio_has_two_decimals_and_never_crosses_the_floor_in_print(self):
        below, above = "9% 미만 = 대차대조표 임대료 상승(A)", "9% 이상 유지(B 산술)"
        for v, shown, clause in ((8.95, "8.95", below), (8.996, "8.996", below), (8.999, "8.999", below),
                                 (8.9996, "8.9996", below), (7.96, "7.96", below),
                                 (9.0, "9.00", above), (9.004, "9.00", above), (10.4, "10.40", above),
                                 (8.9999999, "9.00", above)):    # 소수 6자리 반올림이 9.0 — 규칙(_cmp)도 미만이 아니라고 본다
            t = self.text("reserves_multiplier", reserves_gdp=v)
            self.assertIn(f"지준/명목GDP {shown}% (3개월 ", t, v)
            self.assertTrue(t.endswith(" → " + clause), (v, t))
            self.assertNotIn("8%대", t)
            self.assertNotIn("9%대", t)

    def test_core_pce_and_ndfi_heads_agree_with_their_clause(self):
        for v, shown, clause in ((3.004, "3.004", "3% 초과 = D2 쪽(붕괴 시 채권 방어 불완전)"),
                                 (2.996, "3.00", "3% 이하 = D1 쪽, SEP 경로 추종이면 B"),
                                 (3.0, "3.00", "3% 이하 = D1 쪽, SEP 경로 추종이면 B"),
                                 (3.34, "3.34", "3% 초과 = D2 쪽(붕괴 시 채권 방어 불완전)")):
            t = self.text("core_inflation", core_pce_yoy=v)
            self.assertTrue(t.startswith(f"근원 PCE {shown}% (근원 CPI "), (v, t))
            self.assertTrue(t.endswith(" → " + clause), (v, t))
        for v, shown, clause in ((9.96, "+9.96", "두 자릿수 붕괴 = A→D 방아쇠 주의"),
                                 (9.94, "+9.9", "두 자릿수 붕괴 = A→D 방아쇠 주의"),
                                 (10.04, "+10.0", "두 자릿수 유지 = A 진행")):
            t = self.text("ndfi_credit", ndfi_yoy=v)
            self.assertTrue(t.startswith(f"NDFI 대출 YoY {shown}%(계단 제외)"), (v, t))
            self.assertTrue(t.endswith(" → " + clause), (v, t))

    def test_reading_numbers_follow_the_threshold_table(self):
        new = {"corr_run_days": 100, "real_rate_c": 1.5, "core_pce_split": 2.5, "reserves_gdp_low": 8.0}
        old = {k: rr.TH[k] for k in new}
        rr.TH.update(new)
        try:
            hi = {s["key"]: s["text"] for s in rr.evaluate({**BASE_IND, "rho60_sign": "+", "rho60_run": 110, "rho60": 0.3,
                                                            "dfii10": 1.4, "bei_chg_3m": 0.1, "core_pce_yoy": 2.7,
                                                            "reserves_gdp": 7.995})}
            lo = {s["key"]: s["text"] for s in rr.evaluate({**BASE_IND, "rho60_sign": "+", "rho60_run": 90, "rho60": 0.3,
                                                            "dfii10": 1.6, "core_pce_yoy": 2.4, "reserves_gdp": 8.5})}
        finally:
            rr.TH.update(old)
        self.assertTrue(hi["stock_bond_corr"].endswith("양(+) 110영업일 = 100일 복귀 → B 신호"), hi["stock_bond_corr"])
        self.assertTrue(lo["stock_bond_corr"].endswith("양(+) 90영업일째(100일 미만)"), lo["stock_bond_corr"])
        self.assertTrue(hi["real_rate_bei"].endswith("→ 실질 1.5% 하회 + BEI 상승 = C 신호"), hi["real_rate_bei"])
        self.assertTrue(lo["real_rate_bei"].endswith("→ 실질 1.5% 위 = C 반증(F-01-C-01)"), lo["real_rate_bei"])
        self.assertTrue(hi["core_inflation"].endswith("→ 2.5% 초과 = D2 쪽(붕괴 시 채권 방어 불완전)"), hi["core_inflation"])
        self.assertTrue(lo["core_inflation"].endswith("→ 2.5% 이하 = D1 쪽, SEP 경로 추종이면 B"), lo["core_inflation"])
        self.assertIn("지준/명목GDP 7.995% (", hi["reserves_multiplier"])
        self.assertTrue(hi["reserves_multiplier"].endswith("→ 8% 미만 = 대차대조표 임대료 상승(A)"), hi["reserves_multiplier"])
        self.assertTrue(lo["reserves_multiplier"].endswith("→ 8% 이상 유지(B 산술)"), lo["reserves_multiplier"])
        for t in list(hi.values()) + list(lo.values()):
            for old_number in ("126일", "실질 2%", "3% 이하", "3% 초과", "9% 미만", "9% 이상"):
                self.assertNotIn(old_number, t)

    def test_neutral_rules_and_three_month_changes_beside_the_threshold(self):
        # 검토 반영: 중립 규칙 둘(구절에 0.5%p)과 문턱이 규칙 문장에만 있는 3개월 변화(TP·SOFR)도 같은 자리 규칙 —
        # '+0.50%p → 0.5%p 미만'·'(3개월 -0.25) → 하락 없음'이 없게
        mom = {"core_pce_a6": 3.896, "core_pce_yoy": 3.4}
        for key, kw, tail in (
                ("core_momentum", {**mom, "core_mom": 0.496}, "= +0.496%p → 0.5%p 미만"),
                ("core_momentum", {**mom, "core_mom": 0.4999}, "= +0.4999%p → 0.5%p 미만"),
                ("core_momentum", {**mom, "core_mom": 0.5}, "= +0.50%p → 0.5%p 이상(6개월 연율이 전년비보다 높음)"),
                ("core_momentum", {**mom, "core_mom": 0.504}, "= +0.50%p → 0.5%p 이상(6개월 연율이 전년비보다 높음)"),
                ("unemployment_rise", {"unrate_rise": 0.4996}, "= +0.4996%p → 0.5%p 미만"),
                ("unemployment_rise", {"unrate_rise": 0.5}, "= +0.50%p → 0.5%p 이상(현재 개정치 기준)"),
                ("term_premium", {"tp_chg_3m": -0.2496}, "(3개월 -0.2496) → 하락 없음(A 진행)"),
                ("term_premium", {"tp_chg_3m": -0.25}, "(3개월 -0.25) → 하락 = 듀레이션 수요 충분 후보(A 반증, 발행 지속 여부 수동 확인)"),
                ("term_premium", {"tp_chg_3m": None}, "(3개월 —) → 일부 자료 없음(판정 불가)"),
                ("sofr", {"sofr_chg_3m": 0.2496}, "(3개월 +0.2496) → 재상승 없음"),
                ("sofr", {"sofr_chg_3m": 0.25}, "(3개월 +0.25) → 재상승 = 2021 빈티지 이자보상 재악화·PIK 증가"),
                ("reserves_multiplier", {"reserves_gdp_chg_3m": 0.2996}, "(3개월 +0.2996%p) → 9% 이상 유지(B 산술)")):
            t = self.text(key, **kw)
            self.assertTrue(t.endswith(tail), (key, kw, t))

    def test_every_value_compared_in_the_head_agrees_with_the_comparison_in_print(self):
        # 앞부분에서 임계값과 견주는 값은 모두 — 실린 숫자를 다시 읽어 같은 비교를 하면 규칙의 비교와 같다(문턱 ±0.01 안을 훑는다).
        # C&I 대 명목GDP처럼 두 값을 견주는 것은 반올림해도 순서가 뒤집히지 않아(같아 보일 뿐) 여기 없다
        th = rr.TH
        spec = (("ndfi_credit", "ndfi_yoy", "<", th["ndfi_two_digit"], r"YoY ([+-][\d.]+)%", {}),
                ("credit_spread", "baa10y_from_low", ">=", th["spread_widen_pp"], r"바닥 대비 ([+-][\d.]+),", {}),
                ("credit_spread", "hy_oas", ">", th["hy_oas_break"], r"HY OAS ([\d.]+)%p", {}),
                ("curve_inversion", "t10y2y", "<", 0, r"2s10s ([+-][\d.]+)%p", {}),
                ("real_rate_bei", "dfii10", "<", th["real_rate_c"], r"10년 실질 ([\d.]+)%", {}),
                ("real_rate_bei", "bei_chg_3m", ">", 0, r"%\(3개월 ([+-][\d.]+)\)", {"dfii10": 1.5}),
                ("core_inflation", "core_pce_yoy", "<=", th["core_pce_split"], r"근원 PCE ([\d.]+)% \(", {}),
                ("term_premium", "tp_chg_3m", "<=", -th["tp_drop_3m"], r"\(3개월 ([+-][\d.]+)\)", {}),
                ("sofr", "sofr_chg_3m", ">=", th["sofr_rise_3m"], r"\(3개월 ([+-][\d.]+)\)", {}),
                ("reserves_multiplier", "reserves_gdp", "<", th["reserves_gdp_low"], r"지준/명목GDP ([\d.]+)%", {}),
                ("reserves_multiplier", "reserves_gdp_chg_3m", ">=", th["reserves_gdp_rise_3m"], r"\(3개월 ([+-][\d.]+)%p\)",
                 {"core_pce_yoy": 3.4}),
                ("employment", "emp_yoy", "<", 0, r"YoY ([+-][\d.]+)%", {}),
                ("core_momentum", "core_mom", ">=", th["core_mom_gap"], r"= ([+-][\d.]+)%p", {}),
                ("unemployment_rise", "unrate_rise", ">=", th["unrate_rise"], r"= ([+-][\d.]+)%p", {}))
        for key, field, op, x, pat, extra in spec:
            for i in range(-100, 101):
                v = x + i / 10000
                t = self.text(key, **{**extra, field: v})
                shown = float(re.search(pat, t).group(1))
                self.assertEqual(rr._cmp(shown, op, x), rr._cmp(v, op, x), (key, field, v, t))


class BuildTest(unittest.TestCase):
    """regime_check.build: 매일 원본 결과를 <work>/raw/에 기록한다. 수신 실패면 아무것도 쓰지 않는다.
    원본과 캐시는 사이트 폴더(data/) 밖의 작업 폴더에 둔다 — 배포 산출물에 섞이지 않게."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.work = os.path.join(self.tmp, ".work")
        make_cache(os.path.join(self.work, "fred"))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _raw(self, name="latest.json"):
        with open(os.path.join(self.work, "raw", name), encoding="utf-8") as f:
            return json.load(f)

    def test_build_writes_raw_latest_and_history(self):
        res = rck.build(self.work, TODAY, offline=True, prev_regime="A")
        self.assertEqual(res["status"], "ok")
        js = self._raw()
        self.assertEqual((js["date"], js["schema"]), ("2026-09-22", rck.SCHEMA))
        for k in ("indicators", "signals", "regime_inputs", "manual", "sources", "warnings"):
            self.assertIn(k, js)
        self.assertEqual(js, self._raw(os.path.join("history", "2026-09-22.json")))
        # 합성값에서 손으로 계산한 기대치 (구현 공식을 되풀이하지 않는다)
        self.assertAlmostEqual(js["indicators"]["mult"]["value"], (20800 + 60 * 39) / (5600 - 3 * 39), places=6)
        self.assertEqual(js["indicators"]["mult"]["asof"], "2026-08-01")
        self.assertAlmostEqual(js["indicators"]["core_cpi_yoy"]["value"], (1.002 ** 12 - 1) * 100, places=6)
        self.assertAlmostEqual(js["indicators"]["ngdp_yoy"]["value"], (1.013 ** 4 - 1) * 100, places=6)
        self.assertTrue(all(s["fired"] in (True, False, None) for s in js["signals"]))
        si = js["regime_inputs"]
        self.assertEqual(si["regime_candidate"], "A")          # 주가 +5%·금리 +13bp 사분면
        self.assertEqual((si["sp_asof"], si["y10_asof"]), ("2026-09-21", "2026-09-18"))
        self.assertIn("2025-10", js["indicators"]["core_cpi_yoy"]["gaps"])
        self.assertTrue(any("계단" in w for w in js["warnings"]))
        self.assertTrue(any("결측" in w for w in js["warnings"]))
        self.assertTrue(any("THREEFYTP10" in w and "경과" in w for w in js["warnings"]))
        self.assertTrue(all(v["age_days"] >= 0 for v in js["sources"].values() if v.get("source")))

    def test_new_neutral_rules_in_raw(self):
        # make_cache: UNRATE 4.0 + 0.02i(i=0 2023-05 … 39 2026-08, 2025-10 결측), 근원 PCE는 매달 같은 상승률 → 차이 0
        res = rck.build(self.work, TODAY, offline=True)
        self.assertEqual((res["status"], res["missing"], res["series"]), ("ok", 0, len(rr.SERIES)))
        js = self._raw()
        u = js["indicators"]["unrate_rise"]
        self.assertAlmostEqual(u["value"], (4.0 + 0.02 * 38) - (4.0 + 0.02 * 26), places=9)   # 2026-06…08 − 2025-06…08
        self.assertEqual((u["asof"], u["low_month"], u["n_used"], u["windows"], u["gaps"]),
                         ("2026-08-01", "2025-08-01", 3, 12, ["2025-10"]))
        self.assertAlmostEqual(js["indicators"]["core_pce_a6"]["value"], (1.0027 ** 12 - 1) * 100, places=6)
        self.assertAlmostEqual(js["indicators"]["core_mom"]["value"], 0.0, places=9)
        self.assertTrue(any(w.startswith("실업률 결측월 2025-10") for w in js["warnings"]))
        sig = {s["key"]: s for s in js["signals"]}
        self.assertEqual((sig["core_momentum"]["fired"], sig["unemployment_rise"]["fired"]), (False, False))
        self.assertEqual(res["total"], len(js["signals"]))

    def test_gdp_level_for_the_public_more_values(self):
        # 2026-10-30: 공개본 '그 밖의 관측값'의 명목GDP 수준 — 마지막 분기 값과 그 분기(make_cache: 27000 × 1.013^13, 2026-04-01)
        rck.build(self.work, TODAY, offline=True)
        g = self._raw()["indicators"]["gdp"]
        self.assertAlmostEqual(g["value"], 27000 * 1.013 ** 13, places=6)
        self.assertEqual(g["asof"], "2026-04-01")
        os.remove(os.path.join(self.work, "fred", "GDP.csv"))
        rck.build(self.work, TODAY, offline=True)
        self.assertEqual(self._raw()["indicators"]["gdp"], {"value": None, "asof": None})

    def test_unrate_counts_toward_max_missing(self):
        # 23개가 되어도 미수신 셈은 같다 — UNRATE만 없으면 그 규칙만 판정 불가, 셋이 없으면 그날을 기록하지 않는다
        os.remove(os.path.join(self.work, "fred", "UNRATE.csv"))
        res = rck.build(self.work, TODAY, offline=True)
        self.assertEqual((res["status"], res["missing"]), ("ok", 1))
        sig = {s["key"]: s["fired"] for s in self._raw()["signals"]}
        self.assertIsNone(sig["unemployment_rise"])
        self.assertFalse(sig["core_momentum"])
        before = self._raw()
        for sid in ("SOFR", "DEXKOUS"):
            os.remove(os.path.join(self.work, "fred", sid + ".csv"))
        with self.assertRaises(RuntimeError) as cm:
            rck.build(self.work, TODAY + datetime.timedelta(days=1), offline=True)
        self.assertIn("미수신 3개", str(cm.exception))
        self.assertEqual(self._raw(), before)

    def test_no_prev_regime_by_default(self):
        # 직전 국면은 사람이 넣는 값(비공개 견해)이라 자동으로 채우지 않는다
        rck.build(self.work, TODAY, offline=True)
        self.assertIsNone(self._raw()["regime_inputs"]["regime_prev"])

    def test_runs_every_day_and_keeps_one_history_file_per_date(self):
        rck.build(self.work, TODAY, offline=True)
        latest = os.path.join(self.work, "raw", "latest.json")
        os.utime(latest, (0, 0))
        self.assertEqual(rck.build(self.work, TODAY, offline=True)["status"], "ok")   # 같은 날 다시 돌아도 덮어쓴다
        self.assertGreater(os.path.getmtime(latest), 0)
        rck.build(self.work, TODAY + datetime.timedelta(days=1), offline=True)
        self.assertEqual(sorted(os.listdir(os.path.join(self.work, "raw", "history"))),
                         ["2026-09-22.json", "2026-09-23.json"])
        self.assertEqual(self._raw()["date"], "2026-09-23")

    def test_past_date_writes_history_only(self):
        # 과거 날짜 재계산은 지금 시점의 개정치로 만든 값이다 — 최신 결과(latest)를 되돌리지 않는다
        rck.build(self.work, TODAY, offline=True)
        res = rck.build(self.work, D(2026, 6, 15), offline=True)
        self.assertFalse(res["latest_updated"])
        self.assertEqual(self._raw()["date"], "2026-09-22")
        js = self._raw(os.path.join("history", "2026-06-15.json"))
        self.assertLessEqual(js["regime_inputs"]["sp_asof"], "2026-06-15")
        self.assertLessEqual(js["indicators"]["rho60"]["asof"], "2026-06-15")
        self.assertTrue(all(v["age_days"] >= 0 for v in js["sources"].values() if v.get("source")))

    def test_missing_series_is_warning_not_fatal(self):
        os.remove(os.path.join(self.work, "fred", "SOFR.csv"))
        self.assertEqual(rck.build(self.work, TODAY, offline=True)["status"], "ok")
        js = self._raw()
        self.assertIsNone(js["indicators"]["sofr"]["value"])
        self.assertTrue(any("SOFR" in w for w in js["warnings"]))
        self.assertIsNone(next(s for s in js["signals"] if s["key"] == "sofr")["fired"])

    def test_too_many_missing_series_keeps_previous_result(self):
        rck.build(self.work, TODAY, offline=True)
        before = self._raw()
        for sid in ("SOFR", "DGS10", "SP500", "M2SL", "GDP"):
            os.remove(os.path.join(self.work, "fred", sid + ".csv"))
        with self.assertRaises(RuntimeError):
            rck.build(self.work, TODAY + datetime.timedelta(days=1), offline=True)
        self.assertEqual(self._raw(), before)                  # 직전 결과가 그대로 남는다
        self.assertFalse(os.path.exists(os.path.join(self.work, "raw", "history", "2026-09-23.json")))

    def _with_network(self, fail_ids):
        """fail_ids에 든 시리즈는 FRED 요청이 즉시 실패(캐시는 있음), 나머지는 캐시 파일 내용을 '수신'한 것처럼."""
        orig = ff.urlopen_text

        def fake(url, timeout=None):
            sid = url.rsplit("=", 1)[-1]
            if sid in fail_ids:
                raise OSError("HTTP Error 503")
            with open(os.path.join(self.work, "fred", sid + ".csv"), encoding="utf-8") as f:
                return f.read()
        ff.urlopen_text = fake
        return orig

    def test_cache_fallback_counts_as_not_received(self):
        # FRED가 즉시 실패하고 캐시만 있으면 '수신 23/23'이 아니다 — 새 날짜로 기록하지 않는다
        rck.build(self.work, TODAY, offline=True)
        before = self._raw()
        orig = self._with_network(set(rr.SERIES))
        try:
            with self.assertRaises(RuntimeError):
                rck.build(self.work, TODAY + datetime.timedelta(days=1), offline=False)
        finally:
            ff.urlopen_text = orig
        self.assertEqual(self._raw(), before)
        self.assertFalse(os.path.exists(os.path.join(self.work, "raw", "history", "2026-09-23.json")))

    def test_few_cache_fallbacks_are_allowed_and_reported(self):
        orig = self._with_network({"SOFR", "DEXKOUS"})
        try:
            res = rck.build(self.work, TODAY, offline=False)
        finally:
            ff.urlopen_text = orig
        self.assertEqual((res["net"], res["cache"], res["missing"]), (len(rr.SERIES) - 2, 2, 0))
        self.assertEqual(self._raw()["sources"]["SOFR"]["source"], "cache")

    def test_load_all_stops_after_max_missing(self):
        calls = []
        orig = ff.load

        def boom(sid, cache_dir, offline=False, timeout=None):
            calls.append(sid)
            raise RuntimeError("hang")
        ff.load = boom
        try:
            series, sources, _ = rck.load_all(os.path.join(self.work, "fred"), False, TODAY)
        finally:
            ff.load = orig
        # 초과 확정 뒤엔 새 요청을 시작하지 않는다. 2026-12-14 동시 수신: 초과가 확정되는 순간 이미 보낸 요청이
        # 많아야 FETCH_WORKERS − 1개 더 있을 수 있어, 기대값을 '정확히 MAX_MISSING + 1'에서 이 범위로 바꿨다
        self.assertGreaterEqual(len(calls), rck.MAX_MISSING + 1)
        self.assertLessEqual(len(calls), rck.MAX_MISSING + rck.FETCH_WORKERS)
        self.assertLess(len(calls), len(rr.SERIES))
        self.assertTrue(all(s is None for s in series.values()))
        self.assertTrue(any("중단" in v.get("error", "") for v in sources.values()))
        # 문턱을 정확히: 하나씩 받으면(FETCH_WORKERS 1) 호출은 앞 MAX_MISSING + 1개에서 멈춘다
        del calls[:]
        orig_workers = rck.FETCH_WORKERS
        ff.load, rck.FETCH_WORKERS = boom, 1
        try:
            rck.load_all(os.path.join(self.work, "fred"), False, TODAY)
        finally:
            ff.load, rck.FETCH_WORKERS = orig, orig_workers
        self.assertEqual(calls, list(rr.SERIES)[:rck.MAX_MISSING + 1])

    def _load_all_with(self, fake, budget):
        orig, orig_budget = ff.load, rck.BUDGET_SEC
        ff.load, rck.BUDGET_SEC = fake, budget
        try:
            return rck.load_all(os.path.join(self.work, "fred"), False, TODAY)
        finally:
            ff.load, rck.BUDGET_SEC = orig, orig_budget

    def test_load_all_stops_when_time_budget_spent(self):
        calls = []
        series, sources, _ = self._load_all_with(lambda sid, *a, **k: calls.append(sid), budget=0)
        self.assertEqual(calls, [])
        self.assertTrue(all(s is None for s in series.values()))
        self.assertTrue(all("시간 상한" in v["error"] for v in sources.values()))

    def test_load_all_caps_each_timeout_by_remaining_budget(self):
        timeouts = []
        real = ff.load

        def spy(sid, cache_dir, offline=False, timeout=None):
            timeouts.append(timeout)
            s, _ = real(sid, cache_dir, offline=True)
            return s, "net"                  # 정상 수신처럼 — 캐시 대체로 세면 3개에서 멈춘다
        self._load_all_with(spy, budget=10)
        self.assertEqual(len(timeouts), len(rr.SERIES))
        self.assertTrue(all(0 < t <= 10 for t in timeouts))

    # ----- 동시 수신(2026-12-14) — 건당 지연을 주는 가짜 수신. 네트워크 없음 -----

    def _slow_net(self, delay, calls=None, fail=(), cache=()):
        """ff.load 대역: delay초(숫자, 또는 sid → 초 함수) 뒤에 캐시 파일 내용을 '수신'한 것처럼 돌려준다.
        fail에 든 시리즈는 실패, cache에 든 시리즈는 캐시 대체로."""
        real = ff.load

        def fake(sid, cache_dir, offline=False, timeout=None):
            if calls is not None:
                calls.append((sid, threading.get_ident()))
            time.sleep(delay(sid) if callable(delay) else delay)
            if sid in fail:
                raise RuntimeError(f"{sid}: 수신 실패(TimeoutError: timed out), 캐시 없음")
            s, _ = real(sid, cache_dir, offline=True)
            return s, ("cache" if sid in cache else "net")
        return fake

    def _patched(self, fake, budget, workers=None):
        """ff.load · BUDGET_SEC · FETCH_WORKERS를 바꿔 끼우고, 되돌리는 함수를 돌려준다."""
        orig = (ff.load, rck.BUDGET_SEC, rck.FETCH_WORKERS)
        ff.load, rck.BUDGET_SEC = fake, budget
        if workers is not None:
            rck.FETCH_WORKERS = workers

        def restore():
            ff.load, rck.BUDGET_SEC, rck.FETCH_WORKERS = orig
        return restore

    def _load_all_net(self, fake, budget, workers=None, offline=False):
        restore = self._patched(fake, budget, workers)
        try:
            return rck.load_all(os.path.join(self.work, "fred"), offline, TODAY)
        finally:
            restore()

    @staticmethod
    def _sequential_reference(cache_dir, offline, today):
        """2026-12-14 이전의 load_all(하나씩 차례로) 그대로 — 동시 수신 결과의 꼴·차례·문구를 이것과 견준다."""
        series, sources, warns, missing = {}, {}, [], 0
        deadline = time.monotonic() + rck.BUDGET_SEC
        for sid, (label, freq, _) in rr.SERIES.items():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                missing += 1
                series[sid], sources[sid] = None, {"source": None, "error": f"중단(시간 상한 {rck.BUDGET_SEC}초 초과)"}
                warns.append(f"{sid}({label}) 미수신: 시간 상한 {rck.BUDGET_SEC}초 초과")
                continue
            if missing > rck.MAX_MISSING:
                series[sid], sources[sid] = None, {"source": None, "error": "중단(미수신 초과)"}
                continue
            try:
                s, src = ff.load(sid, cache_dir, offline=offline, timeout=min(ff.TIMEOUT, remaining))
                s = [x for x in s if x[0] <= today]
                if not s:
                    raise RuntimeError(f"{today} 이전 관측치 없음")
            except Exception as e:
                missing += 1
                series[sid], sources[sid] = None, {"source": None, "error": str(e)}
                warns.append(f"{sid}({label}) 미수신: {e}")
                continue
            series[sid] = s
            if src == "cache" and not offline:
                missing += 1
                warns.append(f"{sid}({label}) FRED 수신 실패 → 캐시 사용")
            age = ff.freshness_days(s, today)
            sources[sid] = {"source": src, "last": rck._iso(s[-1][0]), "n": len(s), "age_days": age}
            if age is not None and age > rr.STALE_DAYS[freq]:
                warns.append(f"{sid}({label}) 마지막 관측 {rck._iso(s[-1][0])} — {age}일 경과")
        return series, sources, warns

    def test_parallel_fetch_fits_budget_that_sequential_cannot(self):
        # 건당 0.2초 × 23개 = 4.6초 > 예산 4초. 하나씩이면 예산이 끝나 그날을 기록하지 못하고, 6개씩이면 네 번(약 0.8초)에 다 받는다.
        # 경과 시간은 단정하지 않는다(느린 실행기에서 흔들린다) — 결과(전부 수신 · 여러 스레드)로만 본다
        n = len(rr.SERIES)
        self.assertGreater(0.2 * n, 4)
        restore = self._patched(self._slow_net(0.2), budget=4, workers=1)
        try:
            with self.assertRaises(RuntimeError) as cm:
                rck.build(self.work, TODAY, offline=False)
        finally:
            restore()
        self.assertRegex(str(cm.exception), r"^미수신 \d+개·캐시 대체 0개")
        self.assertFalse(os.path.exists(os.path.join(self.work, "raw", "latest.json")))
        calls = []
        restore = self._patched(self._slow_net(0.2, calls), budget=4)
        try:
            res = rck.build(self.work, TODAY, offline=False)
        finally:
            restore()
        self.assertEqual((res["status"], res["net"], res["cache"], res["missing"]), ("ok", n, 0, 0))
        self.assertEqual(sorted(sid for sid, _ in calls), sorted(rr.SERIES))      # 시리즈마다 한 번씩
        self.assertGreater(len({t for _, t in calls}), 1)                          # 여러 스레드에서
        self.assertLessEqual(len({t for _, t in calls}), rck.FETCH_WORKERS)
        self.assertEqual(self._raw()["date"], "2026-09-22")

    def test_parallel_fetch_too_many_missing_writes_nothing(self):
        # 동시에 받아도 약속은 같다: 미수신 + 캐시 대체가 MAX_MISSING을 넘으면 그날을 기록하지 않는다
        rck.build(self.work, TODAY, offline=True)
        before = self._raw()
        ids = list(rr.SERIES)
        nxt = TODAY + datetime.timedelta(days=1)
        # 캐시 대체는 마지막 시리즈에 둔다 — 세 번째가 세어진 뒤 시작할 요청이 없어 '중단'이 섞이지 않는다(문구가 정해진다)
        restore = self._patched(self._slow_net(0.02, fail={ids[1], ids[9]}, cache={ids[-1]}), budget=10)
        try:
            with self.assertRaises(RuntimeError) as cm:
                rck.build(self.work, nxt, offline=False)
        finally:
            restore()
        self.assertIn("미수신 2개·캐시 대체 1개", str(cm.exception))
        self.assertIn("결과를 기록하지 않음(직전 결과 유지)", str(cm.exception))
        self.assertEqual(self._raw(), before)
        self.assertFalse(os.path.exists(os.path.join(self.work, "raw", "history", nxt.isoformat() + ".json")))
        # 둘까지는 기록한다(경계)
        restore = self._patched(self._slow_net(0.02, fail={ids[1]}, cache={ids[20]}), budget=10)
        try:
            res = rck.build(self.work, nxt, offline=False)
        finally:
            restore()
        self.assertEqual((res["status"], res["net"], res["cache"], res["missing"]), ("ok", len(ids) - 2, 1, 1))

    def test_parallel_fetch_stops_starting_requests_after_max_missing(self):
        # 전부 실패하는 장애: 초과가 확정된 뒤에는 새 요청을 시작하지 않는다(많아야 MAX_MISSING + FETCH_WORKERS개) — 23개를 다 기다리지 않는다
        calls, ids = [], list(rr.SERIES)
        series, sources, warns = self._load_all_net(self._slow_net(0.05, calls, fail=set(ids)), budget=10)
        self.assertGreaterEqual(len(calls), rck.MAX_MISSING + 1)
        self.assertLessEqual(len(calls), rck.MAX_MISSING + rck.FETCH_WORKERS)
        self.assertTrue(all(s is None for s in series.values()))
        called = {sid for sid, _ in calls}
        for sid in ids:
            label = rr.SERIES[sid][0]
            if sid in called:
                self.assertEqual(sources[sid], {"source": None, "error": f"{sid}: 수신 실패(TimeoutError: timed out), 캐시 없음"})
                self.assertIn(f"{sid}({label}) 미수신: {sid}: 수신 실패(TimeoutError: timed out), 캐시 없음", warns)
            else:
                self.assertEqual(sources[sid], {"source": None, "error": "중단(미수신 초과)"})
                self.assertFalse(any(w.startswith(sid + "(") for w in warns))     # 시도하지 않은 것은 경고 줄이 없다(예전과 같다)

    def test_parallel_fetch_budget_spent_wording(self):
        # 예산이 끝난 뒤 차례가 온 시리즈: sources의 error와 warns 문구는 예전과 같다. 이미 보낸 요청은 받는다.
        # 어느 시리즈부터 늦는지는 스레드가 엇갈리면 달라질 수 있어, 첫 시리즈(받음)와 마지막 시리즈(늦음)만 못 박는다
        ids = list(rr.SERIES)
        series, sources, warns = self._load_all_net(self._slow_net(0.5), budget=2, workers=2)
        late = [sid for sid in ids if series[sid] is None]
        self.assertGreater(len(late), rck.MAX_MISSING)
        self.assertLess(len(late), len(ids))
        self.assertNotIn(ids[0], late)
        self.assertIn(ids[-1], late)
        for sid in late:
            self.assertEqual(sources[sid], {"source": None, "error": "중단(시간 상한 2초 초과)"})
            self.assertIn(f"{sid}({rr.SERIES[sid][0]}) 미수신: 시간 상한 2초 초과", warns)
        for sid in ids:
            if sid not in late:
                self.assertEqual(sources[sid]["source"], "net")
        restore = self._patched(self._slow_net(0.5), budget=2, workers=2)
        try:
            with self.assertRaises(RuntimeError) as cm:
                rck.build(self.work, TODAY, offline=False)
        finally:
            restore()
        self.assertRegex(str(cm.exception), r"^미수신 \d+개·캐시 대체 0개\(")

    def test_parallel_fetch_keeps_key_order_and_shape(self):
        # 뒤 차례 시리즈가 먼저 끝나도 결과는 rr.SERIES 차례 — 이전 구현(하나씩)과 series · sources · warns가 글자까지 같다
        ids = list(rr.SERIES)
        fail, cache = {ids[5]}, {ids[12]}
        delay = lambda sid: 0.004 * (len(ids) - ids.index(sid))        # 앞 차례일수록 늦게 끝난다
        fake = self._slow_net(delay, fail=fail, cache=cache)
        got = self._load_all_net(fake, budget=10)
        restore = self._patched(fake, budget=10)
        try:
            want = self._sequential_reference(os.path.join(self.work, "fred"), False, TODAY)
        finally:
            restore()
        self.assertEqual(got, want)
        series, sources, warns = got
        self.assertEqual((list(series), list(sources)), (ids, ids))
        self.assertEqual([list(v) for v in sources.values() if v["source"]],
                         [["source", "last", "n", "age_days"]] * (len(ids) - 1))
        self.assertEqual(list(sources[ids[5]]), ["source", "error"])
        self.assertEqual(warns, want[2])                               # 경고 줄 차례도
        self.assertIn(f"{ids[12]}({rr.SERIES[ids[12]][0]}) FRED 수신 실패 → 캐시 사용", warns)

    def test_offline_reads_cache_one_by_one(self):
        # --offline은 예전 그대로: 한 스레드에서 rr.SERIES 차례로, 결과도 이전 구현과 같다
        calls, real = [], ff.load

        def spy(sid, cache_dir, offline=False, timeout=None):
            calls.append((sid, threading.get_ident(), offline))
            return real(sid, cache_dir, offline=offline, timeout=timeout)
        os.remove(os.path.join(self.work, "fred", "SOFR.csv"))
        got = self._load_all_net(spy, budget=10, offline=True)
        self.assertEqual([c[0] for c in calls], list(rr.SERIES))
        self.assertEqual(len({c[1] for c in calls}), 1)
        self.assertTrue(all(c[2] for c in calls))
        self.assertEqual(got, self._sequential_reference(os.path.join(self.work, "fred"), True, TODAY))
        self.assertEqual(got[1]["SOFR"], {"source": None, "error": "SOFR: 수신 실패(offline), 캐시 없음"})

    def test_parallel_fetch_writes_each_cache_file_whole(self):
        # 캐시 파일은 시리즈마다 따로다 — 동시에 써도 서로 덮지 않고 임시 파일이 남지 않는다(ff.load 진짜 경로)
        cache_dir = os.path.join(self.work, "fred")
        texts = {}
        for sid in rr.SERIES:
            with open(os.path.join(cache_dir, sid + ".csv"), encoding="utf-8") as f:
                texts[sid] = f.read()
        fresh = os.path.join(self.tmp, "fresh")
        orig = ff.urlopen_text

        def fake(url, timeout=None):
            time.sleep(0.01)
            return texts[url.rsplit("=", 1)[-1]]
        ff.urlopen_text = fake
        try:
            series, sources, _ = rck.load_all(fresh, False, TODAY)
        finally:
            ff.urlopen_text = orig
        self.assertTrue(all(v["source"] == "net" for v in sources.values()))
        self.assertEqual(sorted(os.listdir(fresh)), sorted(sid + ".csv" for sid in rr.SERIES))
        for sid in rr.SERIES:
            with open(os.path.join(fresh, sid + ".csv"), encoding="utf-8") as f:
                self.assertEqual(f.read(), texts[sid])


def run_cli(script, *args):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, env=env, text=True, encoding="utf-8")


class CliTest(unittest.TestCase):
    """CLI 출력은 공개 저장소의 Actions 로그에 남는다 — 요약 한 줄만, 지표 값·해석 문구는 찍지 않는다."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.work = os.path.join(self.tmp, ".work")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_success_prints_one_summary_line_only(self):
        make_cache(os.path.join(self.work, "fred"))
        p = run_cli("regime_check.py", "--work", self.work, "--offline", "--date", TODAY.isoformat())
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stderr, "")
        lines = p.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("2026-09-22", lines[0])
        for leak in ("HY OAS", "Baa", "S&P", "%p", "→", "진행", "선행"):
            self.assertNotIn(leak, p.stdout)

    def test_failure_is_one_line_and_exit_1(self):
        p = run_cli("regime_check.py", "--work", self.work, "--offline", "--date", TODAY.isoformat())
        self.assertEqual(p.returncode, 1)                      # 캐시 없는 빈 폴더 + offline → 23개 미수신
        err = p.stderr.strip().splitlines()
        self.assertEqual(len(err), 1)
        self.assertNotIn("Traceback", err[0])
        self.assertIn("미수신", err[0])
        self.assertFalse(os.path.exists(os.path.join(self.work, "raw", "latest.json")))

    def test_future_date_rejected(self):
        make_cache(os.path.join(self.work, "fred"))
        future = (datetime.date.today() + datetime.timedelta(days=3)).isoformat()
        p = run_cli("regime_check.py", "--work", self.work, "--offline", "--date", future)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(len(p.stderr.strip().splitlines()), 1)
        self.assertFalse(os.path.exists(os.path.join(self.work, "raw")))


if __name__ == "__main__":
    unittest.main(verbosity=1)


