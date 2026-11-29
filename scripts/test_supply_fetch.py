#!/usr/bin/env python3
"""수급 참고 자료(supply_fetch) 테스트 — 너그러운 딜러 응답 읽기, 계산, 한쪽 실패·직전 값 이어 싣기, 원자적 쓰기, 종료코드,
딜러 이표채 7~11년 쪽(2026-11-15 — 숫자만, 맨 뒤 요청, 단계 상한).

실행:  python -m unittest discover -s scripts   (저장소 루트에서)
네트워크 불필요 — 뉴욕 연은 응답은 지어낸 JSON(2026-11-10 확인한 실제 꼴과, 꼴이 바뀌어도 버티는지 보는 여러 꼴), FRED는 가짜 loader 또는
합성 캐시(--offline). 숫자는 모두 지어낸 것이다.
"""
import os, sys, io, re, json, math, datetime, tempfile, unittest, shutil, contextlib
from unittest import mock

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import supply_fetch as sf
import test_ai_invest_fetch as tai
from test_render_public import FORBIDDEN_TEXT

REPO = os.path.dirname(SCRIPTS)
D = datetime.date
NOW = datetime.datetime(2026, 10, 14, 1, 30, tzinfo=datetime.timezone.utc)
SPEC_KEYS = {"key", "title", "unit", "years", "zero", "threshold", "note", "source_note", "notices", "lines"}
LINE_KEYS = {"key", "label", "role", "series", "derived", "points"}


def wednesdays(start=D(2015, 1, 7), end=D(2026, 9, 30)):
    out, d = [], start
    while d <= end:
        out.append(d)
        d += datetime.timedelta(days=7)
    return out


def dealer_series(end=D(2026, 9, 30)):
    """[(date, 백만 달러)] — 지어낸 주간 딜러 순포지션(약 100~500십억 달러)."""
    return [(w, 300000 + 150000 * math.sin(i / 23) + 40 * i) for i, w in enumerate(wednesdays(end=end))]


def custody_series(end=D(2026, 10, 7)):
    return [(w, 3000000 - 300 * i + 20000 * math.sin(i / 9)) for i, w in enumerate(wednesdays(end=end))]


def bucket_series(end=D(2026, 9, 30)):
    """[(date, 백만 달러)] — 지어낸 주간 딜러 이표채 7~11년 순포지션(약 −25~+35십억 달러, 0을 오간다)."""
    return [(w, 5000 + 30000 * math.sin(i / 17)) for i, w in enumerate(wednesdays(end=end))]


def pd_json(series, key=sf.PD_KEY, **extra):
    """실제 꼴 {"pd": {"timeseries": [{asofdate, keyid, value(백만 달러의 글자)}]}} — 2026-11-10 한 번 받아 확인했다
    (2013-04-03부터 주간 709개, 시리즈 구분 칸 없음). 값은 지어낸 것이다."""
    rows = [{"asofdate": d.isoformat(), "keyid": key, "value": f"{v:.0f}", **extra} for d, v in series]
    return json.dumps({"pd": {"timeseries": rows}})


class Resp(io.BytesIO):
    def __init__(self, body, final):
        super().__init__(body)
        self.final = final

    def geturl(self):
        return self.final

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeOpener:
    """urlopen 대역 — 정해 둔 본문을 돌려주고 부른 주소를 적는다. error를 주면 그 예외."""
    def __init__(self, body="", final=None, error=None):
        self.body, self.final, self.error, self.calls = body, final, error, []

    def __call__(self, url, timeout=None):
        self.calls.append((url, timeout))
        if self.error:
            raise self.error
        return Resp(self.body.encode("utf-8") if isinstance(self.body, str) else self.body, self.final or url)


class Route:
    """urlopen 대역 — 주소마다 다른 FakeOpener(딜러 합계 · 7~11년). 부른 주소를 차례대로 적는다(log를 주면 거기에도)."""
    def __init__(self, dealer=None, bucket=None, log=None):
        self.by = {sf.PD_URL: dealer or FakeOpener(pd_json(dealer_series())),
                   sf.BUCKET_URL: bucket or FakeOpener(pd_json(bucket_series(), key=sf.BUCKET_KEY))}
        self.calls, self.log = [], log

    def __call__(self, url, timeout=None):
        self.calls.append((url, timeout))
        if self.log is not None:
            self.log.append(url)
        return self.by[url](url, timeout)


class FakeFred:
    """fred_fetch.load 대역 — (시계열, 'net'|'cache') 또는 예외."""
    def __init__(self, series=None, src="net", error=None, log=None):
        self.series, self.src, self.error, self.calls, self.log = series, src, error, [], log

    def __call__(self, sid, cache_dir, offline=False, timeout=None):
        self.calls.append((sid, offline))
        if self.log is not None:
            self.log.append(sid)
        if self.error:
            raise self.error
        return list(self.series), self.src


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


# ---------- 딜러 응답 읽기 ----------

class ParsePdTest(unittest.TestCase):
    def test_reads_the_documented_shape_in_billions(self):
        s = sf.parse_pd(pd_json([(D(2026, 9, 23), 455000), (D(2026, 9, 30), 432100)]))
        self.assertEqual(s, [(D(2026, 9, 23), 455.0), (D(2026, 9, 30), 432.1)])

    def test_other_keys_are_dropped_and_key_case_does_not_matter(self):
        rows = [{"asofdate": "2026-09-30", "keyid": "PDPOSGS-B", "value": "999999"},          # 단기채만 — 합계가 아니다
                {"asofdate": "2026-09-30", "keyid": "pdposgst-tot", "value": "432100"},
                {"asofdate": "2026-09-23", "keyid": "PDPOSTIPS-TOT", "value": "1"}]
        self.assertEqual(sf.parse_pd(json.dumps({"pd": {"timeseries": rows}})), [(D(2026, 9, 30), 432.1)])

    def test_confidential_and_non_numeric_values_are_skipped(self):
        rows = [{"asofdate": f"2026-09-{d:02d}", "keyid": sf.PD_KEY, "value": v}
                for d, v in ((2, "*"), (9, ""), (16, "N/A"), (23, None), (24, True), (25, "1e9"), (30, "432,100"))]
        rows.append({"asofdate": "2026-09-01", "keyid": sf.PD_KEY, "value": -12000})          # 숫자 그대로도
        self.assertEqual(sf.parse_pd(json.dumps(rows)), [(D(2026, 9, 1), -12.0), (D(2026, 9, 30), 432.1)])

    def test_the_newest_series_break_wins_on_the_same_day(self):
        rows = [{"asofdate": "2026-09-30", "keyid": sf.PD_KEY, "seriesbreak": "SBN2024", "value": "432100"},
                {"asofdate": "2026-09-30", "keyid": sf.PD_KEY, "seriesbreak": "SBN2013", "value": "100000"},
                {"asofdate": "2022-12-28", "keyid": sf.PD_KEY, "seriesbreak": "SBN2013", "value": "150000"},
                {"asofdate": "2022-12-28", "keyid": sf.PD_KEY, "value": "1"}]                   # 구분 없는 기록은 가장 낮다
        self.assertEqual(sf.parse_pd(json.dumps(rows)), [(D(2022, 12, 28), 150.0), (D(2026, 9, 30), 432.1)])

    def test_key_and_break_are_inherited_from_an_outer_record(self):
        body = {"data": [
            {"keyId": sf.PD_KEY, "seriesBreak": "SBN2022",
             "observations": [{"asOfDate": "2026-09-30", "value": "432100"}, {"asOfDate": "2026-09-23", "value": "*"}]},
            {"keyId": sf.PD_KEY, "seriesBreak": "SBN2015", "observations": [{"asOfDate": "2026-09-30", "value": "5"}]},
            {"keyId": "PDPOSGSC-L2", "observations": [{"asOfDate": "2026-09-16", "value": "7"}]}]}
        self.assertEqual(sf.parse_pd(json.dumps(body)), [(D(2026, 9, 30), 432.1)])

    def test_records_without_a_key_field_belong_to_the_requested_series(self):
        body = {"timeseries": [{"date": "09/30/2026", "value": 432100}, {"date": "2026-09-23T00:00:00", "value": "455000"}]}
        self.assertEqual(sf.parse_pd(json.dumps(body)), [(D(2026, 9, 23), 455.0), (D(2026, 9, 30), 432.1)])

    def test_future_dates_are_dropped(self):
        s = sf.parse_pd(pd_json([(D(2026, 9, 30), 1000), (D(2026, 10, 21), 2000)]), today=D(2026, 10, 14))
        self.assertEqual(s, [(D(2026, 9, 30), 1.0)])

    def test_the_bucket_key_reads_only_its_own_records(self):
        rows = [{"asofdate": "2026-11-04", "keyid": sf.BUCKET_KEY, "value": "37315"},
                {"asofdate": "2026-11-04", "keyid": sf.BUCKET_KEY + "C", "value": "-4100"},         # 전주 대비 변화 — 아니다
                {"asofdate": "2026-11-04", "keyid": sf.PD_KEY, "value": "432100"},
                {"asofdate": "2026-10-28", "keyid": "pdposgsc-g7l11", "value": "-1250"}]          # 음수·소문자 키도
        body = json.dumps({"pd": {"timeseries": rows}})
        self.assertEqual(sf.parse_pd(body, key=sf.BUCKET_KEY), [(D(2026, 10, 28), -1.25), (D(2026, 11, 4), 37.315)])
        self.assertEqual(sf.parse_pd(body), [(D(2026, 11, 4), 432.1)])                       # 기본은 합계 그대로
        bare = json.dumps({"timeseries": [{"date": "2026-11-04", "value": "37315"}]})          # 키 필드가 없으면 요청한 키
        self.assertEqual(sf.parse_pd(bare, key=sf.BUCKET_KEY), [(D(2026, 11, 4), 37.315)])

    def test_anything_but_json_reads_as_nothing(self):
        for text in ("", "<html>잠시 후 다시</html>", "asofdate,keyid,value\n2026-09-30,PDPOSGST-TOT,1", "{깨진",
                     json.dumps({"pd": {"timeseries": []}}), json.dumps({"error": "no data"})):
            self.assertEqual(sf.parse_pd(text), [], text)


class FetchTest(unittest.TestCase):
    def test_a_redirect_away_from_the_api_host_is_a_failure(self):
        op = FakeOpener("{}", final="https://example.org/login")
        with self.assertRaises(sf.SideError):
            sf.fetch_text(sf.PD_URL, op)

    def test_an_https_to_http_downgrade_is_a_failure(self):
        op = FakeOpener("{}", final="http://markets.newyorkfed.org/api/pd/get/PDPOSGST-TOT.json")   # 같은 호스트·경로라도
        with self.assertRaises(sf.SideError) as e:
            sf.fetch_text(sf.PD_URL, op)
        self.assertEqual(e.exception.code, "fetch")

    def test_a_body_cut_short_of_content_length_is_a_failure(self):
        body = pd_json(dealer_series()[-3:]).encode("utf-8")
        def opener(cut):
            def call(url, timeout=None):
                r = tai.FetchTest.http_response(body[:-cut] if cut else body, len(body))   # 진짜 http.client.HTTPResponse
                r.url = url
                return r
            return call
        self.assertEqual(sf.fetch_text(sf.PD_URL, opener(0)), body.decode())
        with self.assertRaises(sf.SideError) as e:                              # 마지막 값 안에서 끊김
            sf.fetch_text(sf.PD_URL, opener(len(body) - body.rindex(b'"value": "') - 12))
        self.assertEqual(e.exception.code, "fetch")

    def test_an_oversized_response_is_a_failure(self):
        with mock.patch.object(sf, "MAX_BYTES", 10), self.assertRaises(sf.SideError):
            sf.fetch_text(sf.PD_URL, FakeOpener("x" * 100))

    def test_a_trickling_response_hits_the_overall_budget(self):
        ticks = iter(range(0, 1000, 20))
        with self.assertRaises(sf.SideError):
            sf.fetch_text(sf.PD_URL, FakeOpener("x" * 400000), clock=lambda: next(ticks))

    def test_timeout_is_passed_to_each_request(self):
        op = FakeOpener("{}")
        sf.fetch_text(sf.PD_URL, op)
        self.assertEqual(op.calls, [(sf.PD_URL, sf.TIMEOUT)])


# ---------- 계산 ----------

def bn(series):
    return [(d, v / 1000) for d, v in series]


class StatsTest(unittest.TestCase):
    def test_level_and_changes_follow_change_days(self):
        s = bn(dealer_series())
        core = sf.stats("dealer", s)
        d1, v1 = s[-1]
        base4 = [x for x in s if x[0] <= d1 - datetime.timedelta(days=28)][-1]
        base52 = [x for x in s if x[0] <= d1 - datetime.timedelta(days=364)][-1]
        self.assertEqual(core["date"], "2026-09-30")
        self.assertEqual(core["level_bn"], round(v1, 3))
        self.assertEqual((core["chg_4w_bn"], core["chg_4w_base"]), (round(v1 - base4[1], 3), base4[0].isoformat()))
        self.assertEqual((core["chg_52w_bn"], core["chg_52w_base"]), (round(v1 - base52[1], 3), base52[0].isoformat()))

    def test_quantiles_use_changes_since_2019_and_skip_gaps(self):
        s = bn(dealer_series())
        gap = {D(2021, 3, 3), D(2021, 3, 10), D(2021, 3, 17)}            # 3주 빈 곳 — 그 뒤 몇 주는 28일 전 관측이 멀다
        holed = [x for x in s if x[0] not in gap]
        ch = sf.changes_over(holed)
        expect = []
        for d, v in holed:
            if d < sf.SINCE:
                continue
            base = [x for x in holed if x[0] <= d - datetime.timedelta(days=28)][-1]
            if (d - datetime.timedelta(days=28) - base[0]).days <= 6:
                expect.append(v - base[1])
        self.assertEqual(ch, expect)
        self.assertEqual(len([d for d, _ in holed if d >= sf.SINCE]) - len(ch), 3)   # 빈 곳 뒤 세 주가 빠진다
        q = sf.stats("dealer", holed)["q4w"]
        self.assertEqual(q["n"], len(ch))
        self.assertEqual((q["p5"], q["p50"], q["p95"]),
                         tuple(round(sf.quantile(ch, p), 3) for p in (0.05, 0.5, 0.95)))
        self.assertEqual(q["from"], "2019-01-01")

    def test_quantile_is_linear_interpolation(self):
        self.assertEqual(sf.quantile([4, 1, 3, 2], 0.5), 2.5)
        self.assertAlmostEqual(sf.quantile(list(range(101)), 0.05), 5.0)
        self.assertEqual(sf.quantile([7], 0.95), 7)

    def test_flag_marks_a_4_week_change_beyond_p5_or_p95(self):
        base = [(w, 200.0 + 10 * math.sin(i * 1.7)) for i, w in enumerate(wednesdays(D(2018, 1, 3), D(2026, 9, 2)))]
        for jump, want in ((80.0, "high"), (-80.0, "low"), (0.5, None)):
            s = base + [(D(2026, 9, 30), base[-1][1] + jump)]
            core = sf.stats("dealer", s)
            self.assertEqual(core["flag"], want, jump)
            text = sf.present("dealer", core, "2026-10-14")["flag_text"]
            self.assertEqual(text is None, want is None)
            if text:
                self.assertIn("2019년 이후", text)
                self.assertRegex(text, r"p95\([+-][\d,.]+\) 위" if want == "high" else r"p5\([+-][\d,.]+\) 아래")

    def test_flag_thresholds_are_p95_and_p5_not_p90_or_p10(self):
        base = [(w, 200.0 + 10 * math.sin(i * 1.7)) for i, w in enumerate(wednesdays(D(2018, 1, 3), D(2026, 9, 2)))]
        ch0, q = sf.changes_over(base), sf.quantile
        cases = (((q(ch0, 0.90) + q(ch0, 0.95)) / 2, (0.90, 0.95), None),      # p90과 p95 사이 — 표시 없음
                 (q(ch0, 0.95) + 0.01, (0.95, 0.99), "high"),                   # p95 바로 위
                 ((q(ch0, 0.05) + q(ch0, 0.10)) / 2, (0.05, 0.10), None),       # p5와 p10 사이 — 표시 없음
                 (q(ch0, 0.05) - 0.01, (0.01, 0.05), "low"))                    # p5 바로 아래
        for c, (lo, hi), want in cases:
            s = base + [(D(2026, 9, 30), base[-1][1] + c)]
            ch = sf.changes_over(s)                                             # 마지막 변화까지 든 표본 — stats()와 같다
            last = ch[-1]
            self.assertTrue(q(ch, lo) < last < q(ch, hi), (c, lo, hi))           # 전제: 마지막 4주 변화가 그 두 분위 사이
            self.assertEqual(sf.stats("dealer", s)["flag"], want, (c, lo, hi))

    def test_flag_line_shows_decimals_when_the_two_numbers_round_alike(self):
        # 판정은 반올림 전 값 — 경계 바로 밖의 4주 변화는 경계와 같은 정수가 되므로, ⚠ 줄은 두 숫자가 달라지는 자리까지 적는다
        base = [(w, 200.0 + 10 * math.sin(i * 1.7)) for i, w in enumerate(wednesdays(D(2018, 1, 3), D(2026, 9, 2)))]
        ch0, q = sf.changes_over(base), sf.quantile
        for c, want, words in ((q(ch0, 0.05) - 0.01, "low", "4주 변화 -5.042bn이 2019년 이후 p5(-5.041) 아래(하위 5%)"),
                               (q(ch0, 0.95) + 0.01, "high", "4주 변화 +5.06bn이 2019년 이후 p95(+5.05) 위(상위 5%)")):
            core = sf.stats("dealer", base + [(D(2026, 9, 30), base[-1][1] + c)])
            bound = core["q4w"]["p5" if want == "low" else "p95"]
            self.assertEqual(core["flag"], want)
            self.assertEqual(sf._signed(core["chg_4w_bn"]), sf._signed(bound))       # 전제: 정수로는 같은 글자
            side = sf.present("dealer", core, "2026-10-14")
            self.assertIn(words, side["flag_text"])
            self.assertNotIn(".", side["line"].split(" · 52주")[0])                   # 수준·4주 줄은 정수 그대로

    def test_a_4_week_change_without_a_near_base_is_left_blank(self):
        base = [(w, 200.0 + 10 * math.sin(i * 1.7)) for i, w in enumerate(wednesdays(D(2018, 1, 3), D(2026, 9, 2)))]
        s = [x for x in base if x[0] not in (D(2026, 8, 26), D(2026, 9, 2))] + [(D(2026, 9, 30), base[-1][1] + 80.0)]
        self.assertEqual(sf.ff.change_days(s, 28)["base_date"], D(2026, 8, 19))   # 그대로 두면 6주 변화가 '4주'로(표시까지)
        core = sf.stats("dealer", s)
        self.assertEqual((core["chg_4w_bn"], core["chg_4w_base"], core["flag"]), (None, None, None))
        self.assertIsNotNone(core["chg_52w_bn"])
        self.assertIn("4주 —", sf.present("dealer", core, "2026-10-14")["line"])
        for base_day, want in ((D(2026, 8, 27), (23.0, "2026-08-27")), (D(2026, 8, 26), (None, None))):   # 6일까지만
            core = sf.stats("dealer", [(D(2026, 8, 19), 100.0), (base_day, 110.0), (D(2026, 9, 30), 133.0)])
            self.assertEqual((core["chg_4w_bn"], core["chg_4w_base"]), want, base_day)

    def test_text_rounds_once_from_the_raw_values(self):
        core = sf.stats("dealer", [(D(2026, 8, 26), 400.0), (D(2026, 9, 2), 410.0), (D(2026, 9, 30), 433.46)])
        self.assertEqual((core["level_bn"], core["chg_4w_bn"]), (433.46, 23.46))
        # 소수 첫째 자리로 저장하면 433.5·23.5가 되어 문구가 434bn·+24로 — 원값에서 한 번만 반올림하면 433bn·+23
        self.assertEqual(sf.present("dealer", core, "2026-10-14")["line"], "433bn · 4주 +23 · 52주 —")
        # 그래프 점도 소수 셋째 자리 — 433.5로 두면 그래프 끝 값이 정수로 다시 반올림되어 434bn(문구는 433bn)
        self.assertEqual(core["points"][-1], ["2026-09-30", 433.46])

    def test_no_flag_while_the_sample_is_short(self):
        s = [(w, 200.0) for w in wednesdays(D(2026, 6, 3), D(2026, 9, 2))] + [(D(2026, 9, 30), 300.0)]
        core = sf.stats("dealer", s)
        self.assertLess(core["q4w"]["n"], sf.MIN_Q)
        self.assertIsNone(core["flag"])
        self.assertEqual(core["q4w"]["from"], "2026-07-01")                           # 첫 관측 + 28일
        self.assertNotIn("p95", sf.present("dealer", core, "2026-10-14")["line"])     # 표본이 짧으면 분위수를 적지 않는다

    def test_dealer_change_since_end_2022_and_the_paper_figure(self):
        s = [(D(2022, 12, 21), 140.0), (D(2022, 12, 28), 150.0), (D(2023, 1, 4), 160.0), (D(2026, 9, 30), 432.0)]
        core = sf.stats("dealer", s)
        self.assertEqual(core["since_2022"], {"base_date": "2022-12-28", "base_bn": 150.0, "delta_bn": 282.0,
                                              "paper_tfp_bp": round(282 * 0.038, 1)})
        self.assertIsNone(sf.stats("custody", [(d, v * 10) for d, v in s])["since_2022"])   # 수탁에는 없다
        late = [(D(2023, 1, 4), 160.0), (D(2026, 9, 30), 432.0)]                       # 2022년 말 이전 관측이 없으면 비운다
        self.assertIsNone(sf.stats("dealer", late)["since_2022"])

    def test_a_unit_slip_fails_closed(self):
        s = bn(dealer_series())
        with self.assertRaises(sf.SideError) as e:
            sf.stats("dealer", [(d, v / 1000) for d, v in s])                         # 십억 달러 값을 백만 달러로 읽은 경우
        self.assertEqual(e.exception.code, "unit")
        with self.assertRaises(sf.SideError):
            sf.stats("custody", [(d, v * 1000) for d, v in bn(custody_series())])

    def test_the_bucket_side_has_numbers_only(self):
        base = [(w, 10.0 * math.sin(i * 1.7)) for i, w in enumerate(wednesdays(D(2018, 1, 3), D(2026, 9, 2)))]
        for jump in (80.0, -80.0):                                                  # p95 위·p5 아래여도
            core = sf.stats("dealer_7_11", base + [(D(2026, 9, 30), base[-1][1] + jump)])
            self.assertIsNone(core["flag"], jump)
            self.assertEqual(sf.stats("dealer", base + [(D(2026, 9, 30), base[-1][1] + jump)])["flag"],
                             "high" if jump > 0 else "low")                         # 전제: 합계 쪽이라면 표시가 붙는 크기
            side = sf.present("dealer_7_11", core, "2026-11-15")
            self.assertIsNone(side["flag_text"])
        s = [(D(2022, 12, 21), -14.0), (D(2022, 12, 28), -15.0), (D(2026, 9, 30), 37.0)]
        self.assertIsNone(sf.stats("dealer_7_11", s)["since_2022"])                 # 2022년 말 이후·논문 계수는 합계에만
        with self.assertRaises(sf.SideError) as e:                                   # 백만 달러를 그대로 읽은 경우
            sf.stats("dealer_7_11", [(d, v * 1000) for d, v in bn(bucket_series())])
        self.assertEqual(e.exception.code, "unit")
        with self.assertRaises(sf.SideError):                                        # 십억 달러로 한 번 더 나눈 경우
            sf.stats("dealer_7_11", [(d, v / 1000) for d, v in bn(bucket_series())])
        core = sf.stats("dealer_7_11", bn(bucket_series()))                          # 0을 오가는 수준도 범위 안
        self.assertEqual(core["level_bn"], round(bucket_series()[-1][1] / 1000, 3))
        self.assertEqual(core["q4w"]["from"], "2019-01-01")

    def test_chart_points_are_weekly_for_the_last_five_years(self):
        s = bn(custody_series())
        core = sf.stats("custody", s)
        pts = core["points"]
        self.assertEqual(pts[-1], [core["date"], round(s[-1][1], sf.NUM_ND)])        # 그래프 점도 문구 숫자와 같은 소수 셋째 자리
        self.assertGreaterEqual(pts[0][0], "2021-10-07")
        self.assertLessEqual(pts[0][0], "2021-10-14")
        weeks = [D.fromisoformat(p[0]).isocalendar()[:2] for p in pts]
        self.assertEqual(len(weeks), len(set(weeks)))
        self.assertTrue(250 <= len(pts) <= 262)


class PresentTest(unittest.TestCase):
    """2026-10-14 실측(사용자 PC) 숫자로 만든 숫자 묶음 — 문구의 꼴을 본다."""
    DEALER = {"date": "2026-09-30", "level_bn": 432.0, "chg_4w_bn": -23.0, "chg_4w_base": "2026-09-02",
              "chg_52w_bn": 54.0, "chg_52w_base": "2025-10-01",
              "q4w": {"from": "2019-01-01", "n": 400, "p5": -45.0, "p50": 1.0, "p95": 52.0}, "flag": None,
              "since_2022": {"base_date": "2022-12-28", "base_bn": 150.0, "delta_bn": 282.0, "paper_tfp_bp": 10.7},
              "points": [["2026-09-23", 455.0], ["2026-09-30", 432.0]]}
    CUSTODY = {"date": "2026-10-07", "level_bn": 2565.0, "chg_4w_bn": -25.0, "chg_4w_base": "2026-09-09",
               "chg_52w_bn": -212.0, "chg_52w_base": "2025-10-08",
               "q4w": {"from": "2019-01-01", "n": 400, "p5": -53.0, "p50": -6.0, "p95": 43.0}, "flag": None,
               "since_2022": None, "points": [["2026-10-07", 2565.0]]}

    def test_compact_lines(self):
        d = sf.present("dealer", self.DEALER, "2026-10-14")
        c = sf.present("custody", self.CUSTODY, "2026-10-14")
        self.assertEqual(d["line"], "432bn · 4주 -23 (2019년 이후 p5 -45 / p95 +52) · 52주 +54")
        self.assertEqual(c["line"], "2,565bn · 4주 -25 (2019년 이후 p5 -53 / p95 +43) · 52주 -212")
        self.assertEqual(d["extra"][0], "2022년 말 이후 +282bn (기준 2022-12-28 150bn)")
        self.assertTrue(d["extra"][1].startswith("논문 계수 대입 참고값: +282bn × 0.038bp = 약 +10.7bp"))
        self.assertIn("판정에 쓰지 않음", d["extra"][1])
        self.assertEqual(c["extra"], [])

    def test_flag_lines_carry_the_private_monthly_wording(self):
        # 2026-10-30 사용자 결정: 비공개 월간 점검 [수급 구조]의 ⚠ 줄(tp_drivers._flag_line)과 같은 구절 — 숫자는 이 카드의 꼴(쉼표)
        cases = (("dealer", "high", 80.4, "⚠ 딜러 4주 변화 +80bn이 2019년 이후 p95(+52) 위(상위 5%) — 재고 급증(조달 압박·TFP 상승 쪽)"),
                 ("dealer", "low", -61.0, "⚠ 딜러 4주 변화 -61bn이 2019년 이후 p5(-45) 아래(하위 5%) — 재고 급감"),
                 ("custody", "high", 1250.0, "⚠ 해외 공적 수탁 4주 변화 +1,250bn이 2019년 이후 p95(+43) 위(상위 5%) — 수탁 급증"),
                 ("custody", "low", -70.0, "⚠ 해외 공적 수탁 4주 변화 -70bn이 2019년 이후 p5(-53) 아래(하위 5%) — "
                                           "수탁 급감(매도 또는 민간 수탁 이전 — 단정하지 않음)"))
        for kind, flag, c4, want in cases:
            core = {**(self.DEALER if kind == "dealer" else self.CUSTODY), "flag": flag, "chg_4w_bn": c4}
            self.assertEqual(sf.present(kind, core, "2026-10-14")["flag_text"], want)
        # 두 숫자가 같은 정수(또는 같은 소수 첫째 자리)로 보이면 달라지는 자리까지 — '-45bn이 p5(-45) 아래'가 되지 않게
        ties = (("dealer", "low", -45.43, {"p5": -45.28}, "4주 변화 -45.4bn이 2019년 이후 p5(-45.3) 아래(하위 5%)"),
                ("dealer", "low", -45.3, {"p5": -45.273}, "4주 변화 -45.30bn이 2019년 이후 p5(-45.27) 아래(하위 5%)"),
                ("dealer", "high", 52.3, {"p95": 52.102}, "4주 변화 +52.3bn이 2019년 이후 p95(+52.1) 위(상위 5%)"),
                ("custody", "high", 1250.4, {"p95": 1249.6}, "4주 변화 +1,250.4bn이 2019년 이후 p95(+1,249.6) 위(상위 5%)"))
        for kind, flag, c4, bound, words in ties:
            side = self.DEALER if kind == "dealer" else self.CUSTODY
            core = {**side, "flag": flag, "chg_4w_bn": c4, "q4w": {**side["q4w"], **bound}}
            out = sf.present(kind, core, "2026-10-14")
            self.assertIn(words, out["flag_text"])
            self.assertNotIn(".", out["line"])                                         # 줄의 숫자는 정수 그대로
        late = {**self.DEALER, "flag": "high", "chg_4w_bn": 80.0, "q4w": {**self.DEALER["q4w"], "from": "2021-03-03"}}
        self.assertIn("2021년 이후 p95(+52) 위", sf.present("dealer", late, "2026-10-14")["flag_text"])   # 표본 시작 해
        self.assertIsNone(sf.present("dealer", self.DEALER, "2026-10-14")["flag_text"])
        self.assertIn("예측이 아니다", sf.NOTICE)

    BUCKET = {"date": "2026-11-04", "level_bn": 37.315, "chg_4w_bn": -4.2, "chg_4w_base": "2026-10-07",
              "chg_52w_bn": 17.4, "chg_52w_base": "2025-11-05",
              "q4w": {"from": "2019-01-01", "n": 400, "p5": -12.6, "p50": 0.1, "p95": 11.8}, "flag": None,
              "since_2022": None, "points": [["2026-10-28", 41.0], ["2026-11-04", 37.315]]}

    def test_bucket_line_is_signed_and_numbers_only(self):
        b = sf.present("dealer_7_11", self.BUCKET, "2026-11-15")
        self.assertEqual(b["line"], "+37bn · 4주 -4 (2019년 이후 p5 -13 / p95 +12) · 52주 +17")
        neg = sf.present("dealer_7_11", {**self.BUCKET, "level_bn": -12.4}, "2026-11-15")
        self.assertTrue(neg["line"].startswith("-12bn · 4주 -4"), neg["line"])
        zero = sf.present("dealer_7_11", {**self.BUCKET, "level_bn": -0.4}, "2026-11-15")
        self.assertTrue(zero["line"].startswith("0bn · "), zero["line"])               # 0은 부호 없이
        self.assertEqual(b["extra"], [sf.BUCKET_NOTE])
        self.assertIn("만기마다 다를 수 있어 합계(위 딜러 줄)로는 가려진다", b["extra"][0])
        self.assertIsNone(sf.present("dealer_7_11", {**self.BUCKET, "flag": "high"}, "2026-11-15")["flag_text"])
        self.assertEqual(sf.present("dealer", self.DEALER, "2026-10-14")["line"][:5], "432bn")   # 합계는 부호 없이 그대로
        self.assertEqual((b["name"], b["series"]), ("딜러 이표채 7~11년 순포지션(TIPS 제외)", sf.BUCKET_KEY))
        self.assertTrue(b["chart"]["zero"])
        self.assertEqual(b["chart"]["lines"][0]["series"], [sf.BUCKET_KEY])

    def test_bucket_sources_and_notices(self):
        b = sf.present("dealer_7_11", self.BUCKET, "2026-11-15")
        self.assertEqual(b["notices"], [sf.BUCKET_DERIVED, sf.BUCKET_DERIVED_EN, sf.rp.nyfed_attribution(2026),
                                        sf.rp.NOT_AFFILIATED])
        self.assertIn(sf.BUCKET_KEY, sf.BUCKET_DERIVED)
        self.assertEqual(b["source"]["citation"],
                         "Federal Reserve Bank of New York, Primary Dealer Statistics, U.S. Treasury coupon securities "
                         "(excluding TIPS) due in more than 7 years but less than or equal to 11 years, net positions "
                         "[PDPOSGSC-G7L11], retrieved from https://markets.newyorkfed.org/api/pd/get/PDPOSGSC-G7L11.json, "
                         "November 15, 2026.")
        self.assertEqual((b["source"]["url"], b["source"]["api"]), (sf.PD_PAGE, sf.BUCKET_URL))
        self.assertIn(sf.BUCKET_KEY, b["chart"]["source_note"])

    def test_a_bucket_side_with_a_flag_or_paper_figure_is_not_carried(self):
        good = {**sf.present("dealer_7_11", self.BUCKET, "2026-11-15"), "ok": True, "stale": False}
        self.assertIsNotNone(sf.core_of(good, "dealer_7_11"))
        self.assertIsNone(sf.core_of({**good, "flag": "high"}, "dealer_7_11"))
        s22 = {"base_date": "2022-12-28", "base_bn": -15.0, "delta_bn": 52.0, "paper_tfp_bp": 2.0}
        self.assertIsNone(sf.core_of({**good, "since_2022": s22}, "dealer_7_11"))
        self.assertIsNotNone(sf.core_of({**good, "since_2022": s22}, "dealer"))     # 합계 쪽이라면 받는 꼴

    def test_sign_rounding_has_no_negative_zero(self):
        self.assertEqual([sf._signed(v) for v in (-0.4, 0.4, 0, None, 1234.6, -1234.6)],
                         ["0", "0", "0", "—", "+1,235", "-1,235"])

    def test_chart_follows_the_page_contract(self):
        for kind, core in (("dealer", self.DEALER), ("custody", self.CUSTODY), ("dealer_7_11", self.BUCKET)):
            ch = sf.present(kind, core, "2026-10-14")["chart"]
            self.assertEqual(set(ch), SPEC_KEYS)
            self.assertEqual(set(ch["lines"][0]), LINE_KEYS)
            self.assertEqual((ch["unit"], ch["years"], ch["threshold"], ch["notices"]), ("bn", 5, None, []))
            self.assertEqual(ch["lines"][0]["points"], core["points"])
            self.assertIn(sf.SIDES[kind]["series"], ch["source_note"])
        self.assertIn("via FRED", sf.present("custody", self.CUSTODY, "2026-10-14")["chart"]["source_note"])

    def test_sources_and_notices(self):
        d = sf.present("dealer", self.DEALER, "2026-10-14")
        c = sf.present("custody", self.CUSTODY, "2026-10-14")
        # 뉴욕 연은 기본 출처 형식(© 연도)과 관계없음 고지 — SOFR과 같은 문구
        self.assertIn(sf.rp.nyfed_attribution(2026), d["notices"])
        self.assertIn(sf.rp.NOT_AFFILIATED, d["notices"])
        self.assertTrue(any("not published by the New York Fed" in n for n in d["notices"]))
        self.assertEqual(c["source"]["citation"],
                         "Board of Governors of the Federal Reserve System (US), Memorandum Items: Custody Holdings: "
                         "Marketable U.S. Treasury Securities: Wednesday Level [WMTSECL1], retrieved from FRED, Federal "
                         "Reserve Bank of St. Louis; https://fred.stlouisfed.org/series/WMTSECL1, October 14, 2026.")
        self.assertIn("[PDPOSGST-TOT]", d["source"]["citation"])
        self.assertEqual(d["source"]["api"], sf.PD_URL)


# ---------- 실행 전체 ----------

class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.out = os.path.join(self.tmp, "data")
        self.work = os.path.join(self.tmp, ".work")
        self.path = os.path.join(self.out, "supply.json")

    def run_main(self, opener=None, fred=None, now=NOW, extra=(), clock=None):
        opener = opener or Route()
        fred = fred or FakeFred(custody_series())
        buf = io.StringIO()
        kw = {"clock": clock} if clock else {}
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = sf.main(["--out", self.out, "--work", self.work, *extra], opener=opener, fred_load=fred, now=now, **kw)
        return code, buf.getvalue()

    def saved(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def raw(self):
        with open(self.path, "rb") as f:
            return f.read()

    def test_first_run_writes_every_side(self):
        code, log = self.run_main()
        self.assertEqual(code, 0, log)
        js = self.saved()
        self.assertEqual(list(js), ["schema", "generated_at", "notice", "dealer", "custody", "dealer_7_11"])
        self.assertEqual((js["dealer"]["date"], js["custody"]["date"], js["dealer_7_11"]["date"]),
                         ("2026-09-30", "2026-10-07", "2026-09-30"))
        self.assertTrue(js["dealer_7_11"]["line"].startswith(f"{sf._signed(bucket_series()[-1][1] / 1000)}bn · 4주 "))
        self.assertIsNone(js["dealer_7_11"]["flag_text"])
        for k in ("dealer", "custody", "dealer_7_11"):
            self.assertEqual((js[k]["ok"], js[k]["stale"], js[k]["error"], js[k]["failed_since"]), (True, False, None, None))
            self.assertEqual(js[k]["retrieved"], "2026-10-14")
        self.assertNotIn(b"\n", self.raw())                                              # 압축 JSON
        self.assertFalse(re.search(r"\d+\.\d+|bn", log))                               # 공개 로그에 값은 찍지 않는다
        self.assertIn("2026-09-30", log)

    def test_one_side_failing_keeps_the_other(self):
        code, log = self.run_main(opener=Route(dealer=FakeOpener(error=OSError("timed out"))))
        self.assertEqual(code, 0, log)                                                 # 한쪽이라도 받았으면 0
        js = self.saved()
        self.assertEqual((js["dealer"]["ok"], js["dealer"]["stale"], js["dealer"]["error"]), (False, False, "수신 실패"))
        self.assertNotIn("line", js["dealer"])                                         # 직전 값이 없으면 숫자도 없다
        self.assertEqual(js["dealer"]["failed_since"], "2026-10-14")
        self.assertTrue(js["custody"]["ok"] and js["dealer_7_11"]["ok"])               # 같은 호스트의 다른 요청은 그대로
        code, log = self.run_main(opener=Route(bucket=FakeOpener(error=OSError("timed out"))),
                                  now=NOW + datetime.timedelta(days=1))
        js = self.saved()
        self.assertEqual((js["dealer_7_11"]["ok"], js["dealer_7_11"]["stale"]), (False, True))   # 직전 값을 '받지 못함'으로
        self.assertTrue(js["dealer"]["ok"] and js["custody"]["ok"])
        self.assertNotIn("timed out", json.dumps(js, ensure_ascii=False) + log)        # 예외 원문은 싣지 않는다

    def test_a_failed_side_carries_its_previous_values_as_stale(self):
        self.run_main()
        first = self.saved()["dealer"]
        later = NOW + datetime.timedelta(days=1)
        code, _ = self.run_main(opener=FakeOpener("<html>점검 중</html>"), now=later)
        self.assertEqual(code, 0)
        d = self.saved()["dealer"]
        self.assertEqual((d["ok"], d["stale"], d["error"], d["failed_since"]),
                         (False, True, sf.REASONS["format"], "2026-10-15"))
        for k in ("date", "level_bn", "line", "chart", "retrieved", "notices", "extra"):
            self.assertEqual(d[k], first[k], k)
        code, _ = self.run_main(opener=FakeOpener(error=OSError()), now=later + datetime.timedelta(days=1))
        self.assertEqual(self.saved()["dealer"]["failed_since"], "2026-10-15")       # 못 받기 시작한 날을 지킨다
        self.run_main(now=later + datetime.timedelta(days=2))
        d = self.saved()["dealer"]
        self.assertEqual((d["ok"], d["stale"], d["error"], d["failed_since"]), (True, False, None, None))
        self.assertEqual(d["retrieved"], "2026-10-14")                                  # 같은 숫자 — 받은 날은 그대로

    def test_both_failing_is_exit_1_and_keeps_the_previous_values(self):
        self.run_main()
        code, log = self.run_main(opener=FakeOpener(error=OSError()), fred=FakeFred(error=RuntimeError("x")),
                                  now=NOW + datetime.timedelta(days=1))
        self.assertEqual(code, 1, log)
        js = self.saved()
        self.assertTrue(all(js[k]["stale"] and not js[k]["ok"] for k in ("dealer", "custody")))
        self.assertEqual(js["custody"]["date"], "2026-10-07")
        self.assertIn("직전 값(2026-09-30 관측) 유지", log)

    def test_both_failing_without_a_previous_file(self):
        code, _ = self.run_main(opener=FakeOpener(error=OSError()), fred=FakeFred(error=RuntimeError("x")))
        self.assertEqual(code, 1)
        js = self.saved()                                                              # 실패 표시만 있는 파일 — 페이지는 '자료 없음'
        for k in ("dealer", "custody", "dealer_7_11"):
            self.assertEqual(set(js[k]), {"ok", "stale", "error", "failed_since", "name", "series", "source"})

    def test_an_online_fred_cache_fallback_counts_as_a_failure(self):
        code, _ = self.run_main(fred=FakeFred(custody_series(), src="cache"))
        self.assertEqual(code, 0)
        c = self.saved()["custody"]
        self.assertEqual((c["ok"], c["error"]), (False, sf.REASONS["cache"]))

    def test_offline_reads_the_caches_only(self):
        os.makedirs(os.path.join(self.work, "supply"))
        with open(os.path.join(self.work, "supply", sf.PD_CACHE), "w", encoding="utf-8") as f:
            f.write(pd_json(dealer_series()))
        with open(os.path.join(self.work, "supply", sf.BUCKET_CACHE), "w", encoding="utf-8") as f:
            f.write(pd_json(bucket_series(), key=sf.BUCKET_KEY))
        with open(os.path.join(self.work, "supply", "WMTSECL1.csv"), "w", encoding="utf-8") as f:   # 합성 FRED 캐시
            f.write("observation_date,WMTSECL1\n" + "".join(f"{d},{v:.0f}\n" for d, v in custody_series()))
        op = FakeOpener(error=AssertionError("요청하면 안 된다"))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = sf.main(["--out", self.out, "--work", self.work, "--offline"], opener=op, now=NOW)   # 진짜 fred_fetch.load
        self.assertEqual(code, 0, buf.getvalue())
        self.assertEqual(op.calls, [])
        js = self.saved()
        self.assertEqual((js["dealer"]["date"], js["custody"]["date"]), ("2026-09-30", "2026-10-07"))
        self.assertEqual(js["custody"]["level_bn"], round(round(custody_series()[-1][1]) / 1000, 3))
        self.assertTrue(js["dealer_7_11"]["ok"])                                       # 7~11년도 캐시만으로

    def test_offline_without_caches_fails_both(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = sf.main(["--out", self.out, "--work", self.work, "--offline"], now=NOW)    # 진짜 fred_fetch.load, 캐시 없음
        self.assertEqual(code, 1)
        js = self.saved()
        self.assertEqual({js[k]["error"] for k in ("dealer", "custody", "dealer_7_11")}, {sf.REASONS["fetch"]})

    def test_an_online_success_leaves_the_dealer_cache(self):
        self.run_main()
        with open(os.path.join(self.work, "supply", sf.PD_CACHE), encoding="utf-8") as f:
            self.assertEqual(sf.parse_pd(f.read())[-1][0], D(2026, 9, 30))
        with open(os.path.join(self.work, "supply", sf.BUCKET_CACHE), encoding="utf-8") as f:
            self.assertEqual(sf.parse_pd(f.read(), key=sf.BUCKET_KEY)[-1][0], D(2026, 9, 30))

    def test_the_bucket_is_requested_last_within_the_step_budget(self):
        log = []
        self.run_main(opener=Route(log=log), fred=FakeFred(custody_series(), log=log))
        self.assertEqual(log, [sf.PD_URL, sf.FRED_ID, sf.BUCKET_URL])                  # 맨 뒤
        def after(spent):                                                            # main 시작은 0초, 그 뒤는 늘 spent초
            ticks = iter([0.0])
            return lambda: next(ticks, spent)
        op = Route()
        code, log2 = self.run_main(opener=op, clock=after(sf.STEP_BUDGET + 5), now=NOW + datetime.timedelta(days=1))
        js = self.saved()
        self.assertEqual([u for u, _ in op.calls], [sf.PD_URL])                          # 단계 상한을 넘겨 7~11년은 요청 없이
        self.assertTrue(js["dealer"]["ok"])
        self.assertEqual((js["dealer_7_11"]["ok"], js["dealer_7_11"]["stale"], js["dealer_7_11"]["error"]),
                         (False, True, sf.REASONS["fetch"]))
        self.assertIn("::warning::수급 참고 딜러 7~11년 받지 못함: 수신 실패", log2)
        op = Route()
        self.run_main(opener=op, clock=after(60.0), now=NOW + datetime.timedelta(days=2))   # 앞의 두 쪽이 60초를 썼다
        self.assertEqual(op.calls, [(sf.PD_URL, sf.TIMEOUT), (sf.BUCKET_URL, sf.STEP_BUDGET - 60.0)])   # 남은 15초만
        self.assertTrue(self.saved()["dealer_7_11"]["ok"])

    def test_older_data_does_not_replace_newer(self):
        self.run_main()
        code, _ = self.run_main(opener=FakeOpener(pd_json(dealer_series(end=D(2026, 9, 16)))),
                                now=NOW + datetime.timedelta(days=1))
        d = self.saved()["dealer"]
        self.assertEqual((code, d["ok"], d["stale"], d["error"], d["date"]),
                         (0, False, True, sf.REASONS["older"], "2026-09-30"))

    def test_unchanged_content_is_not_rewritten(self):
        self.run_main()
        before = self.raw()
        code, _ = self.run_main(now=NOW + datetime.timedelta(days=1))
        self.assertEqual(code, 0)
        self.assertEqual(self.raw(), before)                                            # 같은 자료로 매일 커밋을 만들지 않는다

    def test_new_values_move_the_retrieved_date(self):
        self.run_main()
        later = NOW + datetime.timedelta(days=8)
        self.run_main(opener=Route(dealer=FakeOpener(pd_json(dealer_series(end=D(2026, 10, 7))))), now=later)
        js = self.saved()
        self.assertEqual((js["dealer"]["date"], js["dealer"]["retrieved"]), ("2026-10-07", "2026-10-22"))
        self.assertEqual(js["custody"]["retrieved"], "2026-10-14")
        self.assertEqual((js["dealer_7_11"]["ok"], js["dealer_7_11"]["retrieved"]), (True, "2026-10-14"))
        self.assertIn("October 22, 2026", js["dealer"]["source"]["citation"])

    def test_a_broken_previous_file_has_nothing_to_carry(self):
        os.makedirs(self.out)
        for broken in ("<<<<<<< HEAD\n{}", "[]", json.dumps({"schema": 1, "dealer": {"date": "어제", "line": "x"}}),
                       json.dumps({"schema": 99, "dealer": {}})):
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(broken)
            code, _ = self.run_main(opener=FakeOpener(error=OSError()))
            self.assertEqual(code, 0, broken)
            d = self.saved()["dealer"]
            self.assertEqual((d["stale"], "line" in d), (False, False), broken)

    def test_a_previous_side_with_wrong_types_is_not_carried(self):
        self.run_main()
        good = self.saved()

        def spoil(name, js):
            d = js["dealer"]
            if name == "level_bn 글자":
                d["level_bn"] = "432"
            elif name == "그래프 점":
                d["chart"]["lines"][0]["points"][0] = ["x", 1]
            elif name == "flag":
                d["flag"] = "up"
            elif name == "q4w.n 실수":
                d["q4w"]["n"] = float(d["q4w"]["n"])
            elif name == "ISO 주 날짜":                                                   # fromisoformat은 받는 꼴
                d["date"] = "2026-W40-3"
            return js

        for name in (None, "level_bn 글자", "그래프 점", "flag", "q4w.n 실수", "ISO 주 날짜"):
            js = json.loads(json.dumps(good))
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(spoil(name, js) if name else js, f, ensure_ascii=False)
            code, log = self.run_main(opener=FakeOpener(error=OSError()), now=NOW + datetime.timedelta(days=1))
            self.assertEqual(code, 0, (name, log))
            self.assertNotIn("Traceback", log, name)
            js = self.saved()
            d = js["dealer"]
            carried = name is None                                                        # 멀쩡한 직전 값만 이어 싣는다
            self.assertEqual((d["ok"], d["stale"], "line" in d), (False, carried, carried), name)
            self.assertTrue(js["custody"]["ok"], name)

    def test_a_failed_side_leaves_a_warning_annotation(self):
        def run(**kw):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = sf.main(["--out", self.out, "--work", self.work],
                               opener=kw.get("opener") or Route(),
                               fred_load=kw.get("fred") or FakeFred(custody_series()), now=kw.get("now", NOW))
            notes = [l for l in out.getvalue().splitlines() if l.startswith("::")]
            self.assertFalse(re.search(r"\d+\.\d+|bn", out.getvalue()))                  # 주석에도 값은 찍지 않는다
            return code, notes

        code, notes = run(opener=Route(dealer=FakeOpener(error=OSError("timed out"))))
        self.assertEqual(code, 0)                                                      # 한쪽만 — 단계는 성공으로 끝난다
        self.assertEqual(notes, ["::warning::수급 참고 딜러 받지 못함: 수신 실패"])       # 받은 쪽(수탁)은 주석이 없다
        self.assertEqual(run(now=NOW + datetime.timedelta(days=1)), (0, []))           # 둘 다 받으면 주석 없음
        code, notes = run(fred=FakeFred(error=RuntimeError("x")), now=NOW + datetime.timedelta(days=2))
        self.assertEqual((code, notes), (0, ["::warning::수급 참고 수탁 받지 못함: 수신 실패 — 직전 값(2026-10-07 관측) 유지"]))
        code, notes = run(opener=FakeOpener(error=OSError()), fred=FakeFred(error=RuntimeError("x")),
                          now=NOW + datetime.timedelta(days=3))
        self.assertEqual((code, len(notes)), (1, 3))
        self.assertTrue(all(n.startswith("::warning::수급 참고 ") for n in notes))

    def test_changed_fixed_text_reaches_a_carried_side(self):
        self.run_main()
        js = self.saved()
        line, js["dealer"]["line"], js["dealer"]["notices"] = js["dealer"]["line"], "옛 문구", ["옛 고지"]
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(js, f, ensure_ascii=False)
        self.run_main(opener=FakeOpener(error=OSError()), now=NOW + datetime.timedelta(days=1))
        d = self.saved()["dealer"]
        self.assertTrue(d["stale"])
        self.assertEqual(d["line"], line)                                               # 문구는 숫자로 다시 만든다
        self.assertEqual(d["notices"], sf.notices("dealer", 2026))

    def test_the_write_is_atomic(self):
        self.run_main()
        before = self.raw()
        with mock.patch.object(sf.os, "replace", side_effect=OSError("disk full")):
            code, log = self.run_main(opener=FakeOpener(pd_json(dealer_series(end=D(2026, 10, 7)))),
                                      now=NOW + datetime.timedelta(days=8))
        self.assertEqual(code, 1, log)
        self.assertEqual(self.raw(), before)                                            # 반쯤 쓴 파일이 남지 않는다
        self.assertEqual(os.listdir(self.out), ["supply.json"])                         # 임시 파일도(봇 커밋에 실리지 않게)
        self.assertIn("쓰지 못함", log)

    def test_every_string_is_fixed_text_without_banned_words(self):
        self.run_main(opener=FakeOpener(error=OSError("원문 사유 xyz-77")))
        self.run_main(now=NOW + datetime.timedelta(days=1))
        self.run_main(fred=FakeFred(error=RuntimeError("https://bad.invalid/")), now=NOW + datetime.timedelta(days=2))
        dump = json.dumps(self.saved(), ensure_ascii=False)
        for word in FORBIDDEN_TEXT:                                                     # 공개 문구 원칙(시장 견해·내부 낱말 없음)
            self.assertNotIn(word, dump, word)
        urls = set(re.findall(r"https?://[^\s,;)\"]+", dump))
        self.assertEqual({u.rstrip(".") for u in urls},
                         {sf.PD_URL, sf.BUCKET_URL, sf.PD_PAGE, "https://fred.stlouisfed.org/series/WMTSECL1"})
        self.assertNotIn("bad.invalid", dump)
        self.assertNotIn("xyz-77", dump)
        errors = {self.saved()[k]["error"] for k in sf.SIDES} - {None}
        self.assertLessEqual(errors, set(sf.REASONS.values()))

    def test_static_text_avoids_banned_words(self):
        texts = [sf.NOTICE, sf.PD_DERIVED, sf.PD_DERIVED_EN, sf.CUSTODY_DERIVED, sf.BUCKET_DERIVED, sf.BUCKET_DERIVED_EN,
                 sf.BUCKET_NOTE, sf.CHART_NOTE, *sf.REASONS.values()]
        texts += [v for spec in sf.SIDES.values() for v in spec.values() if isinstance(v, str)]
        texts += sf.present("dealer", PresentTest.DEALER, "2026-10-14")["extra"]
        texts += [*sf.FLAG_NAME.values(), *sf.FLAG_READING.values()]                    # ⚠ 줄 구절(2026-10-30)
        for t in texts:
            for word in FORBIDDEN_TEXT:
                self.assertNotIn(word, t, (word, t))


class StaticTest(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
            return f.read()

    def test_workflow_fetches_without_failing_the_run(self):
        wf = self.read(".github", "workflows", "daily.yml")
        step = wf[wf.index("id: supply"):]
        self.assertIn("continue-on-error: true", step[:200])
        self.assertIn("timeout-minutes: 2", step[:200])
        self.assertIn("python scripts/supply_fetch.py", step[:300])
        self.assertLess(wf.index("id: supply"), wf.index("공개 전 검사(새 산출물 포함)"))   # 새 파일도 검사를 거쳐
        self.assertLess(wf.index("id: supply"), wf.index("git add data"))                 # 봇 커밋에 실린다
        alert = wf[wf.index("\n  alert:"):]
        self.assertNotIn("supply", alert)                                                # 실패해도 알림을 띄우지 않는다(머리말)
        # 실패 알림이 없는 칸이라 페이지 표시가 곧 실패 신호 — 그 그리기 테스트가 배포 앞 검사에서 돈다
        import test_page_parse
        self.assertEqual(test_page_parse.missing_in_node_job(wf, ["test_supply_ktb_render.cjs"]), [])   # 배포 앞의 검사 — tests 잡의 node 단계(2026-11-29 check 잡에서 옮겼다)

    def test_readme_counts(self):
        readme = self.read("README.md")
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        py_part, node_part = m.group(3).split(" / node: ")
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertRegex(py_part, rf"(^| · )수급 참고 {mine}( · |$)")
        cjs = len(re.findall(r"^test\(", self.read("scripts", "test_supply_ktb_render.cjs"), flags=re.M))
        self.assertRegex(node_part, rf"(^| · )수급 참고·국고채 절 그리기 {cjs}( · |$)")
        self.assertIn("node --test scripts/test_supply_ktb_render.cjs", readme)

    def test_page_reads_the_file_and_draws_it_in_the_supply_card(self):
        # 2026-11-19 운영자 결정 '1번 카드로 꺼내고 TIC도 추가해' — 기간 프리미엄 읽는 법 안의 칸에서 금리·커브 묶음의 '미 국채 수급'
        # 카드(site/supply.js, 주간 부분)로 꺼냈다. 읽는 법에는 그 카드를 가리키는 한 줄만(숫자는 카드에만)
        page = self.read("site", "index.html")
        self.assertIn('getJson("data/supply.json")', page)
        guide = page[page.index("const GUIDE = {"):page.index("function tpFlowFigure()")]
        self.assertIn("panel: () => supplyPointer()", guide)
        self.assertNotIn("supplyPanel", page)
        card = self.read("site", "supply.js")
        self.assertIn('const WEEKLY = "주간 — 뉴욕 연은 · 연준 H.4.1";', card)        # 숫자를 낸 곳 — 수탁은 연준 H.4.1(2차 검토)
        self.assertIn("판정에 쓰지 않음", card)
        self.assertIn('<a href="data/supply.json">', page)                                # 꼬리말의 원자료 목록

    def test_page_text_avoids_banned_words_and_wraps_on_narrow_screens(self):
        block = self.read("site", "supply.js")
        self.assertIn("function weekly(", block)
        for word in FORBIDDEN_TEXT:                                                     # 공개 문구 원칙 — 화면 쪽 글도
            self.assertNotIn(word, block, word)
        css = self.read("site", "dashboard.css")
        self.assertRegex(css, r"\.oil-card p, \.korea-oil p \{[^}]*overflow-wrap: anywhere")   # 390px에서 숫자 줄이 넘치지 않게
        self.assertIn('class: "oil-card supply-card"', block)


if __name__ == "__main__":
    unittest.main(verbosity=1)
