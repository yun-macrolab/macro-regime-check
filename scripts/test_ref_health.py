#!/usr/bin/env python3
"""참고 카드 수신 상태 점검(ref_health) 테스트 — 문턱에 처음 닿은 예약 실행 · 슬롯 날짜 · 설정 사유 첫날 · 월요일 요약 · 빈도 · 깨진 파일 · 출력의 꼴,
PC 층 나이(연준 인물 발언 · 평가사 주간 보고서 · 저녁 AI 요약 — 2026-11-29), 그리고 daily.yml의 단계·잡 출력·alert 조건.

실행:  python -X utf8 scripts/test_ref_health.py   또는   python -m unittest discover -s scripts   (저장소 루트에서)
네트워크 불필요 — 지어낸 data/ 꼴을 임시 폴더에 만들어 읽는다(저장소의 data/는 읽지 않는다).
"""
import contextlib
import datetime
import io
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ref_health as H

NOW = datetime.datetime(2026, 11, 26, 23, 5, tzinfo=datetime.timezone.utc)      # 목요일 예약(UTC 22:17) 뒤
MONDAY = datetime.datetime(2026, 11, 30, 23, 5, tzinfo=datetime.timezone.utc)   # 월요일 예약 뒤
SECRET_TEXT = "수신 실패 원문 https://example.invalid/x C:\\Users\\someone"       # 칸에 들어 있어도 출력에 나가면 안 되는 글


def item(since=None, error=None, **extra):
    ok = since is None
    return {"ok": ok, "stale": not ok, "error": error, "failed_since": since, "date": "2026-11-20", "line": SECRET_TEXT, **extra}


def ago(days, now=NOW):
    return (now.date() - datetime.timedelta(days=days)).isoformat()


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.data = os.path.join(self.tmp, "data")
        os.makedirs(self.data)
        self.gh, self.summary = os.path.join(self.tmp, "gh"), os.path.join(self.tmp, "summary")

    def card(self, name, items=None, whole=None, top=None):
        doc = {"schema": 1, "generated_at": "2026-11-26T23:00:00+00:00", "notice": SECRET_TEXT}
        if items is not None:
            doc.update(order=list(items), items=items)
        if whole is not None:
            doc.update(whole)
        doc.update(top or {})
        with open(os.path.join(self.data, f"{name}.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False)

    def raw(self, name, text):
        with open(os.path.join(self.data, name), "w", encoding="utf-8") as f:
            f.write(text)

    def run_main(self, now=NOW, event="schedule"):
        for p in (self.gh, self.summary):
            if os.path.exists(p):
                os.remove(p)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = H.main(["--data", self.data, "--now", now.isoformat(), "--event", event,
                           "--github-output", self.gh, "--step-summary", self.summary], environ={})
        with open(self.gh, encoding="utf-8") as f:
            out = dict(line.rstrip("\n").split("=", 1) for line in f)
        with open(self.summary, encoding="utf-8") as f:
            table = f.read()
        self.assertEqual(code, 0)                                               # 늘 0 — 갱신을 막지 않는다
        return out, buf.getvalue(), table


class ThresholdTest(Case):
    def test_daily_item_is_raised_only_on_the_day_it_reaches_seven(self):
        fetch = "수신 실패"
        got = {}
        for days in (0, 1, 6, 7, 8, 13, 30):
            self.card("oil", {"crude": item(ago(days), fetch), "base": item()})
            out, _, _ = self.run_main()
            got[days] = (out["ref_alert"], out["ref_summary"])
        self.assertEqual(got[7], ("1", "oil.crude:fetch:7d"))
        for days in (0, 1, 6, 8, 13, 30):                                       # 짧은 실패도, 이미 알린 실패도 조용하다
            self.assertEqual(got[days], ("0", ""), days)

    def test_weekly_items_use_the_same_seven_days(self):
        self.card("supply", top={"dealer": item(ago(7), "수신 실패"), "custody": item(ago(6), "수신 실패")})
        out, _, _ = self.run_main()
        self.assertEqual(out["ref_summary"], "supply.dealer:fetch:7d")

    def test_monthly_items_wait_forty_days(self):
        self.assertEqual((H.LIMIT["m"], H.LIMIT["q"], H.LIMIT["d"], H.LIMIT["w"]), (40, 40, 7, 7))
        for days, want in ((7, ""), (39, ""), (40, "oil.cpi:format:40d"), (41, "")):
            self.card("oil", {"cpi": item(ago(days), "계산할 자료가 모자람")})
            out, _, _ = self.run_main()
            self.assertEqual(out["ref_summary"], want, days)

    def test_whole_file_card_is_one_monthly_item(self):
        self.card("tic", whole=item(ago(40), "수신 시간 상한"))
        out, _, table = self.run_main()
        self.assertEqual(out["ref_summary"], "tic.all:timeout:40d")
        self.assertIn("| tic | all | timeout | 40 | 40 | 문턱 첫날 |", table)

    def test_tic_history_table_is_a_monthly_item(self):
        # tic.json의 history(연도별 과거 표)는 표 5와 따로 실패한다 — 월간이라 7일째가 아니라 40일째에 올린다(2026-11-29 검토 반영)
        for days, want in ((7, ""), (39, ""), (40, "tic.history:fetch:40d"), (41, "")):
            self.card("tic", whole=item(), top={"history": item(ago(days), "수신 실패")})
            out, _, _ = self.run_main()
            self.assertEqual(out["ref_summary"], want, days)

    def test_unknown_item_and_unknown_card_use_the_daily_limit(self):
        self.card("oil", {"brand_new": item(ago(7), "수신 실패")})
        self.card("newcard", {"x": item(ago(7), "어떤 문구")})
        out, _, _ = self.run_main()
        self.assertEqual(out["ref_summary"], "newcard.x:other:7d oil.brand_new:fetch:7d")

    def test_future_or_bad_dates_are_not_raised(self):
        self.card("oil", {"crude": item("2026-12-31", "수신 실패"), "base": item("어제", "수신 실패"),
                          "cracks": item("2026-02-30", "수신 실패")})
        out, _, table = self.run_main(now=MONDAY)
        self.assertEqual(out["ref_alert"], "0")
        self.assertIn("| oil | crude | fetch | -", table)                     # 화면에는 남는다
        self.assertNotIn("base", table)


class ConfigTest(Case):
    def test_secret_missing_is_raised_on_its_first_day_only(self):
        self.assertEqual(H.CONFIG, {"sec": ("no_ua", "leak"), "korea": ("unreadable_notices", "regressed", "empty_or_duplicate")})
        for days, want in ((0, "1"), (1, "0"), (3, "0")):
            self.card("sec", {"funding": item(ago(days), "연락처 미설정(SEC_USER_AGENT)")})
            out, _, _ = self.run_main()
            self.assertEqual(out["ref_alert"], want, days)
        self.card("sec", {"funding": item(ago(0), "연락처 꼴 글이 섞여 쓰지 않음"), "flow": item(ago(0), "수신 실패")})
        out, _, _ = self.run_main()
        self.assertEqual(out["ref_summary"], "sec.funding:leak:0d")            # 스스로 풀리는 사유는 첫날 올리지 않는다

    def test_config_codes_are_real_reason_codes(self):
        import sec_fetch
        with open(os.path.join(HERE, "korea_market.py"), encoding="utf-8") as f:
            korea = set(re.findall(r'FeedError[(]"([a-z_]+)"[)]', f.read()))           # 한국 시장 묶음의 사유 코드(korea_market)
        for card, codes in H.CONFIG.items():
            self.assertLessEqual(set(codes), {"sec": set(sec_fetch.REASONS), "korea": korea}.get(card, set()), card)

    def test_reason_codes_come_from_each_collector(self):
        for card in H.FREQ:
            mod = __import__(f"{card}_fetch")
            want = {}
            for other in H.BORROWS.get(card, ()):
                want.update({t: c for c, t in __import__(f"{other}_fetch").REASONS.items()})
            want.update({t: c for c, t in mod.REASONS.items()})
            self.assertEqual(H.codes_of(card), want, card)
            for code in mod.REASONS:
                self.assertRegex(code, H.CODE_RE, card)                         # 출력에 실리는 코드는 낱말뿐
        self.assertEqual(H.codes_of("nocard"), {})

    def test_credit_sec_item_keeps_the_sec_reason_code(self):
        # credit.json의 sec 칸은 sec.json의 실패 문구를 그대로 옮긴다 — other로 가리지 않고 no_ua로 읽는다
        self.card("credit", {"sec": item(ago(40), "연락처 미설정(SEC_USER_AGENT)")})
        out, _, _ = self.run_main()
        self.assertEqual(out["ref_summary"], "credit.sec:no_ua:40d")


class MondayTest(Case):
    def test_monday_slot_follows_the_scheduled_time(self):
        utc = datetime.timezone.utc
        cases = {datetime.datetime(2026, 11, 30, 22, 17, tzinfo=utc): True,     # 월요일 예약 시각
                 datetime.datetime(2026, 12, 1, 3, 40, tzinfo=utc): True,       # 몇 시간 늦게 화요일에 돈 월요일 예약
                 datetime.datetime(2026, 11, 30, 10, 0, tzinfo=utc): False,     # 월요일 낮 — 아직 금요일 예약의 몫
                 datetime.datetime(2026, 12, 1, 22, 30, tzinfo=utc): False,     # 화요일 예약
                 datetime.datetime(2026, 11, 29, 12, 0, tzinfo=utc): False,     # 일요일 — 금요일 예약의 몫
                 datetime.datetime(2026, 12, 1, 7, 30, tzinfo=datetime.timezone(datetime.timedelta(hours=9))): True,   # KST로 준 시각
                 datetime.datetime(2026, 12, 1, 7, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=9))): False}
        for now, want in cases.items():
            self.assertEqual(H.monday_slot(now), want, now)

    def test_monday_lists_everything_past_its_limit(self):
        fetch = "수신 실패"
        self.card("oil", {"crude": item(ago(12, MONDAY), fetch), "base": item(ago(3, MONDAY), fetch),
                          "cpi": item(ago(20, MONDAY), fetch), "dubai": item(ago(55, MONDAY), fetch)})
        self.card("sec", {"funding": item(ago(9, MONDAY), "연락처 미설정(SEC_USER_AGENT)")})
        out, _, table = self.run_main(now=MONDAY)
        self.assertEqual(out["ref_alert"], "1")
        self.assertEqual(out["ref_summary"], "oil.crude:fetch:12d oil.dubai:fetch:55d sec.funding:no_ua:9d")
        self.assertIn("| oil | base | fetch | 3 | 7 | — |", table)               # 문턱 아래는 표에만
        self.assertIn("| oil | crude | fetch | 12 | 7 | 월요일 요약 |", table)
        out, _, _ = self.run_main(now=MONDAY + datetime.timedelta(days=1))      # 화요일에는 다시 조용하다
        self.assertEqual(out["ref_alert"], "0")

    def test_slot_date_not_run_date(self):
        # 예약은 2~5시간 늦게 돌아 UTC 자정을 넘는다. 늦게 돈 월요일 예약과 정시의 화요일 예약이 같은 날짜(11-10)여도 한 번만
        utc = datetime.timezone.utc
        self.card("oil", {"crude": item("2026-11-03", "수신 실패")})
        late_monday = datetime.datetime(2026, 11, 10, 1, 17, tzinfo=utc)
        tuesday = datetime.datetime(2026, 11, 10, 22, 17, tzinfo=utc)
        self.assertEqual(self.run_main(now=late_monday)[0]["ref_alert"], "0")    # 월요일 슬롯 — 슬롯 나이 6
        self.assertEqual(self.run_main(now=tuesday)[0]["ref_summary"], "oil.crude:fetch:7d")

    def test_each_limit_is_raised_on_exactly_one_scheduled_run(self):
        # 실패가 어느 날 시작하든, 예약이 정시든 늦든(섞여도), 문턱마다 정확히 한 예약 실행에서만 올린다 — 주말에 떨어진 문턱도
        utc = datetime.timezone.utc
        start = datetime.datetime(2026, 11, 2, 22, 17, tzinfo=utc)              # 월요일 예약
        slots = [start + datetime.timedelta(days=i) for i in range(90) if (start + datetime.timedelta(days=i)).weekday() < 5]
        for pattern in ((0,), (3,), (5,), (0, 4), (4, 0, 2)):
            runs = [s + datetime.timedelta(hours=pattern[i % len(pattern)]) for i, s in enumerate(slots)]
            for first in range(10):                                             # 처음 실패한 실행 — failed_since는 그 실행의 날짜
                since = runs[first].date().isoformat()
                for code, limit in (("fetch", 7), ("fetch", 40), ("no_ua", None)):
                    raised = []
                    for now in runs[first:]:
                        rows = [{"card": "sec", "item": "funding", "code": code, "since": datetime.date.fromisoformat(since),
                                 "limit": limit or 40}]
                        why = H.judge(rows, now)[0]["why"]
                        if ("config" if limit is None else "limit") in why:
                            raised.append(now)
                    self.assertEqual(len(raised), 1, (pattern, first, code, limit, raised))

    def test_monthly_limit_on_a_weekend_goes_to_monday(self):
        # 월요일(11-02)에 시작한 월간 실패의 40일째는 토요일(12-12) — 실행이 없는 날이라 다음 월요일 예약이 맡는다
        self.card("oil", {"cpi": item("2026-11-02", "수신 실패")})
        friday = datetime.datetime(2026, 12, 11, 22, 30, tzinfo=datetime.timezone.utc)
        monday = datetime.datetime(2026, 12, 14, 23, 0, tzinfo=datetime.timezone.utc)
        self.assertEqual(self.run_main(now=friday)[0]["ref_alert"], "0")
        out, _, table = self.run_main(now=monday)
        self.assertEqual(out["ref_summary"], "oil.cpi:fetch:42d")
        self.assertIn("문턱 첫날 · 월요일 요약", table)

    def test_first_day_and_monday_together(self):
        self.card("oil", {"crude": item(ago(7, MONDAY), "수신 실패")})
        out, _, table = self.run_main(now=MONDAY)
        self.assertEqual(out["ref_summary"], "oil.crude:fetch:7d")
        self.assertIn("문턱 첫날 · 월요일 요약", table)


class OutputTest(Case):
    def test_outputs_carry_keys_codes_and_days_only(self):
        self.card("oil", {"crude": item(ago(7), "수신 실패")})
        self.card("sec", {"funding": item(ago(0), "연락처 미설정(SEC_USER_AGENT)")})
        out, text, table = self.run_main()
        dump = json.dumps(out, ensure_ascii=False) + text + table
        for bad in ("https://", "example.invalid", "Users", self.tmp, "수신 실패", "SEC_USER_AGENT", "연락처", "\\"):
            self.assertNotIn(bad, dump, bad)
        self.assertEqual(set(out), {"ref_alert", "ref_summary"})
        for tok in out["ref_summary"].split():
            self.assertRegex(tok, r"^[a-z0-9_]+\.[A-Za-z0-9_?]+:[a-z_]+:-?\d+d$")

    def test_odd_item_keys_are_masked(self):
        self.card("oil", {"a/b c": item(ago(7), "수신 실패")})
        out, _, _ = self.run_main()
        self.assertEqual(out["ref_summary"], "oil.?:fetch:7d")

    def test_manual_run_only_warns(self):
        self.card("oil", {"crude": item(ago(7), "수신 실패")})
        out, text, _ = self.run_main(event="workflow_dispatch")
        self.assertEqual(out["ref_alert"], "1")                                 # 잡 출력은 같고, 메일은 alert가 예약 실행에서만
        self.assertIn("::warning::참고 카드가 오래 받지 못함(수동 실행 — 메일 없음): oil.crude:fetch:7d", text)
        out, text, _ = self.run_main(event="schedule")
        self.assertNotIn("::warning::", text)
        self.assertNotIn("::error::", text)                                     # 오류 줄은 alert 잡만 낸다

    def test_long_lists_are_cut(self):
        self.card("oil", {f"k{i:02d}": item(ago(7), "수신 실패") for i in range(H.SUMMARY_MAX + 5)})
        out, _, table = self.run_main()
        toks = out["ref_summary"].split()
        self.assertEqual((len(toks), toks[-1]), (H.SUMMARY_MAX + 1, "+5"))
        self.assertEqual(table.count("| oil | k"), H.SUMMARY_MAX + 5)              # 표에는 모두

    def test_healthy_folder(self):
        self.card("oil", {"crude": item()})
        out, text, table = self.run_main(now=MONDAY)
        self.assertEqual(out, {"ref_alert": "0", "ref_summary": ""})
        self.assertIn("받지 못한 칸 없음", table)
        self.assertIn("[ref_health] 받지 못한 칸 0 · 올릴 칸 0", text)

    def test_no_output_files_without_actions(self):
        self.card("oil", {"crude": item(ago(7), "수신 실패")})
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(H.main(["--data", self.data, "--now", NOW.isoformat()], environ={}), 0)
        self.assertEqual(sorted(os.listdir(self.tmp)), ["data"])                 # 아무 데도 쓰지 않는다
        self.assertEqual(sorted(os.listdir(self.data)), ["oil.json"])


class BrokenFileTest(Case):
    def test_broken_card_file_warns_and_the_rest_still_runs(self):
        self.raw("oil.json", "{broken")
        self.raw("digest.json", "[1, 2")                                        # 카드가 아닌 파일 — 이 점검의 일이 아니다
        self.raw("sec.json", json.dumps([1, 2]))                                 # 꼴이 다른 카드 파일
        self.card("cds", {"quotes": item(ago(7), "수신 실패")})
        out, text, table = self.run_main()
        self.assertEqual(out["ref_summary"], "cds.quotes:fetch:7d")
        self.assertIn("::warning::참고 카드 파일을 읽지 못함: oil", text)
        self.assertIn("::warning::참고 카드 파일을 읽지 못함: sec", text)
        self.assertNotIn("digest", text + table)
        self.assertIn("| oil | — | 파일을 읽지 못함 |", table)

    def test_missing_folder_and_odd_names(self):
        os.rmdir(self.data)
        out, text, _ = self.run_main()
        self.assertEqual(out["ref_alert"], "0")
        os.makedirs(self.data)
        self.raw("Bad Name.json", json.dumps({"items": {"x": item(ago(7), "수신 실패")}}))
        out, text, table = self.run_main()
        self.assertEqual(out["ref_alert"], "0")                                 # 카드 키 꼴이 아닌 파일 이름은 싣지 않는다
        self.assertNotIn("Bad", text + table)


class FreqTableTest(unittest.TestCase):
    def test_table_lists_every_item_of_every_collector(self):
        def keys(card):
            mod = __import__(f"{card}_fetch")
            if card == "supply":
                return set(mod.SIDES)
            if card == "tic":                                                  # 파일 전체(all)와 과거 표(history — build()가 싣는다)
                with open(mod.__file__, encoding="utf-8") as f:
                    return {H.WHOLE} | ({"history"} if '"history": hist_meta' in f.read() else set())
            if hasattr(mod, "ORDER"):
                return set(mod.ORDER)
            return {s["key"] for s in mod.ITEMS}
        for card, table in H.FREQ.items():
            self.assertEqual(set(table), keys(card), card)
            self.assertLessEqual(set(table.values()), set(H.LIMIT), card)

    def test_every_card_with_failed_since_is_in_the_table(self):
        found = set()
        for name in os.listdir(HERE):
            if name.endswith("_fetch.py") and not name.startswith("test_"):
                with open(os.path.join(HERE, name), encoding="utf-8") as f:
                    if '"failed_since"' in f.read():
                        found.add(name[:-len("_fetch.py")])
        self.assertEqual(found, set(H.FREQ))


class LayerTest(Case):
    """PC 층 — 파일의 날짜 나이를 참고 카드와 같은 규칙(문턱 첫 예약 · 월요일 요약)으로. 토큰은 층:코드:일수d."""

    def put(self, name, doc):
        self.raw(name, json.dumps(doc, ensure_ascii=False))

    def test_remarks_stop_after_ten_days(self):
        self.assertEqual(H.LAYERS["remarks"], ("people_remarks.json", 10))
        got = {}
        for days in (0, 7, 9, 10, 11, 30):
            self.put("people_remarks.json", {"schema": "people-remarks/1", "asof": ago(days), "window_from": "2025-11-26",
                                             "remarks": [], "held": 0})
            out, text, table = self.run_main()
            got[days] = out["ref_summary"]
        self.assertEqual(got, {0: "", 7: "", 9: "", 10: "remarks:stale:10d", 11: "", 30: ""})
        self.assertIn("| remarks | (PC 층) | stale | 30 | 10 | — |", table)               # 이미 알린 멈춤은 표에만
        self.assertIn("PC 층 나이: remarks 30일(문턱 10일)", table)

    def remarks2(self, sources, asof=0):
        self.put("people_remarks.json", {"schema": "people-remarks/2", "asof": ago(asof), "window_from": "2025-11-26",
                                         "remarks": [], "held": 0, "sources": sources})

    @staticmethod
    def src(code, since_days, hour=4):
        day = ago(since_days)
        return {"code": code, "at": f"{ago(0)}T{hour:02d}:00:02+00:00", "since": f"{day}T{hour:02d}:00:11+00:00"}

    def test_remarks_blind_when_every_collector_is_down(self):
        # 2026-12-05 — 수집기가 모두 ok가 아니면(돌지만 빈손) asof가 새로워도 remarks:blind. 마지막으로 끊긴 수집기의 since부터,
        # 문턱 0(끊긴 뒤 첫 예약에 한 번) + 월요일 요약. 표에는 늘, 나이 줄에는 넣지 않는다
        self.assertEqual(H.BLIND, "blind")
        got = {}
        for days in (0, 1, 3):
            self.remarks2({"wb": self.src("no_preview", days + 5), "rss": self.src("fetch", days)})
            got[days] = self.run_main()[0]["ref_summary"]
        self.assertEqual(got, {0: "remarks:blind:0d", 1: "", 3: ""})
        out, text, table = self.run_main()
        self.assertIn("| remarks | (PC 층) | blind | 3 | 0 | — |", table)
        self.assertIn("PC 층 나이: remarks 0일(문턱 10일)", table)
        self.assertNotIn("remarks 3일", table)
        self.remarks2({"wb": self.src("no_preview", 12), "rss": self.src("empty", 9)}, asof=0)
        self.assertEqual(self.run_main(now=MONDAY)[0]["ref_summary"], "remarks:blind:13d")        # 월요일 요약(나이는 실행 날짜로)
        self.remarks2({"wb": self.src("no_preview", 3), "rss": self.src("fetch", 0)})
        out, text, _ = self.run_main(event="workflow_dispatch")
        self.assertIn("::warning::연준 인물 수집 출처가 모두 끊김(수동 실행 — 메일 없음): remarks:blind:0d", text)

    def test_remarks_not_blind_when_one_collector_runs_or_no_sources(self):
        for sources in ({"wb": self.src("no_preview", 5), "rss": self.src("ok", 0)}, {}, None, "x",
                        {"wb": dict(self.src("no_preview", 0), since="어제")}, {"wb": dict(self.src("no_preview", 0), code="다운")}):
            self.remarks2(sources)
            out, _, table = self.run_main()
            self.assertEqual(out, {"ref_alert": "0", "ref_summary": ""}, sources)
            self.assertNotIn("blind", table)
        self.put("people_remarks.json", {"schema": "people-remarks/1", "asof": ago(0), "window_from": "2025-11-26",
                                         "remarks": [], "held": 0})                            # 전환기의 1 — sources 없음
        self.assertEqual(self.run_main()[0]["ref_alert"], "0")
        self.remarks2({"wb": self.src("no_preview", 0), "rss": self.src("fetch", 0)}, asof=10)   # 멈춤과 끊김이 함께
        self.assertEqual(self.run_main()[0]["ref_summary"], "remarks:stale:10d remarks:blind:0d")

    def test_a_healthy_layer_is_only_a_line_of_ages(self):
        self.put("people_remarks.json", {"asof": ago(2)})
        out, text, table = self.run_main()
        self.assertEqual(out, {"ref_alert": "0", "ref_summary": ""})
        self.assertIn("[ref_health] 받지 못한 칸 0 · 올릴 칸 0", text)
        self.assertIn("PC 층 나이: remarks 2일(문턱 10일)", table)
        self.assertIn("받지 못한 칸 없음", table)

    def test_fi_weekly_waits_three_weeks_and_ignores_a_taken_down_file(self):
        self.assertEqual(H.LAYERS["fiweekly"], ("fi_weekly.json", 21))
        rep = {"src": "kis", "issue": "1213", "date": ago(25), "posted": ago(22)}
        for days, want in ((14, ""), (20, ""), (21, "fiweekly:stale:21d"), (22, "")):
            self.put("fi_weekly.json", {"schema": "fi-weekly/1", "asof": ago(days), "reports": [rep]})
            self.assertEqual(self.run_main()[0]["ref_summary"], want, days)
        self.put("fi_weekly.json", {"schema": "fi-weekly/1", "asof": ago(21), "reports": []})    # 두 출처 모두 내림
        out, _, table = self.run_main()
        self.assertEqual(out["ref_alert"], "0")
        self.assertNotIn("fiweekly", table)

    def test_foreign_flows_stop_after_seven_days(self):
        # 외국인 순매수(2026-12-04 PC 층으로 옮김) — 게시기가 KRX에서 받아 올린 날(asof). 7일째 예약에 한 번, 그 뒤는 표와 월요일 요약
        self.assertEqual(H.LAYERS["foreign"], ("foreign_flows.json", 7))
        got = {}
        for days in (0, 3, 6, 7, 8, 30):
            self.put("foreign_flows.json", {"schema": 1, "asof": ago(days), "foreign3": [[ago(days), 1]], "foreign10": [[ago(days), 2]]})
            got[days] = self.run_main()[0]["ref_summary"]
        self.assertEqual(got, {0: "", 3: "", 6: "", 7: "foreign:stale:7d", 8: "", 30: ""})
        self.assertEqual(self.run_main(now=MONDAY)[0]["ref_summary"].split()[-1].split(":")[:2], ["foreign", "stale"])
        self.raw("foreign_flows.json", "{broken")
        out, text, _ = self.run_main()
        self.assertEqual(out["ref_alert"], "0")
        self.assertIn("::warning::PC 층 파일을 읽지 못함: foreign", text)
        os.remove(os.path.join(self.data, "foreign_flows.json"))                   # 파일이 없으면(첫 PC 실행 전 · 칸을 내림) 보지 않는다
        self.assertNotIn("foreign", self.run_main()[2])

    def test_ai_layer_behind_by_more_than_two_weekday_editions(self):
        # NOW = 목 11-26 예약. 규칙판은 그날 판, AI 판이 월 11-23이면 화 · 수 · 목 셋째 판에서 처음 닿는다(그 예약에 한 번)
        self.put("digest.json", {"schema": 1, "date": "2026-11-26"})
        got = {}
        for ai in ("2026-11-26", "2026-11-24", "2026-11-23", "2026-11-20", "2026-11-19"):
            self.put("digest_picks.json", {"schema": 1, "date": ai, "mode": "ai"})
            got[ai] = self.run_main()[0]["ref_summary"]
        self.assertEqual(got, {"2026-11-26": "", "2026-11-24": "", "2026-11-23": "picks:behind:3d",
                               "2026-11-20": "", "2026-11-19": ""})               # 금 11-20부터면 셋째 판은 수 11-25 — 그 예약이 맡았다
        self.assertEqual(H.weekdays_between(datetime.date(2026, 11, 20), datetime.date(2026, 11, 25)), 3)
        self.assertEqual(H.weekdays_after(datetime.date(2026, 11, 20), 3), datetime.date(2026, 11, 25))
        out, _, table = self.run_main(now=MONDAY)                                  # 월요일 요약 — 뒤처진 동안 늘
        self.assertEqual(out["ref_summary"], "picks:behind:11d")
        self.assertIn("picks 11일(평일 2판 넘게 뒤)", table)
        os.remove(os.path.join(self.data, "digest.json"))                          # 규칙판이 없으면 견주지 않는다
        self.assertEqual(self.run_main(now=MONDAY)[0]["ref_alert"], "0")

    def test_each_ai_lag_is_raised_on_exactly_one_scheduled_run(self):
        # AI 층이 어느 평일에 멈추든(규칙판은 매일 저녁 나온다) — 문턱에 닿은 예약 실행 한 번에만 'limit'
        utc = datetime.timezone.utc
        start = datetime.datetime(2026, 11, 2, 22, 17, tzinfo=utc)
        slots = [start + datetime.timedelta(days=i) for i in range(40) if (start + datetime.timedelta(days=i)).weekday() < 5]
        for last in range(5):
            ai = slots[last].date()
            raised = []
            for now in slots[last + 1:]:
                self.put("digest.json", {"date": now.date().isoformat()})
                self.put("digest_picks.json", {"date": ai.isoformat()})
                rows, _ = H.layer_rows(self.data)
                if rows and "limit" in H.judge(rows, now + datetime.timedelta(hours=3))[0]["why"]:
                    raised.append(now.date())
            self.assertEqual(raised, [H.weekdays_after(ai, H.PICKS_LAG + 1)], ai)

    def test_broken_layer_files_warn_and_are_not_raised(self):
        self.raw("people_remarks.json", "{broken")
        self.put("fi_weekly.json", {"asof": "어제", "reports": [{}]})
        self.put("digest_picks.json", {"date": None})
        self.put("digest.json", {"date": "2026-11-26"})
        out, text, table = self.run_main(now=MONDAY)
        self.assertEqual(out["ref_alert"], "0")
        for name in ("remarks", "fiweekly", "picks"):
            self.assertIn(f"::warning::PC 층 파일을 읽지 못함: {name}", text)
            self.assertIn(f"| {name} | — | 파일을 읽지 못함 |", table)

    def test_layers_and_cards_share_the_outputs_and_say_no_file_names(self):
        self.card("oil", {"crude": item(ago(7), "수신 실패")})
        self.put("people_remarks.json", {"asof": ago(10)})
        self.put("digest.json", {"date": "2026-11-26"})
        self.put("digest_picks.json", {"date": "2026-11-23"})
        out, text, table = self.run_main(event="workflow_dispatch")
        self.assertEqual(set(out), {"ref_alert", "ref_summary"})                   # 새 출력 칸 없이 합친다
        self.assertEqual(out["ref_summary"], "oil.crude:fetch:7d picks:behind:3d remarks:stale:10d")
        self.assertIn("::warning::PC 층이 멈춤(수동 실행 — 메일 없음): remarks:stale:10d", text)
        for tok in out["ref_summary"].split():
            self.assertRegex(tok, r"^([a-z0-9_]+\.[A-Za-z0-9_?]+|remarks|fiweekly|picks):[a-z_]+:-?\d+d$")
        dump = json.dumps(out, ensure_ascii=False) + text + table
        for bad in ("people_remarks", "fi_weekly", "digest_picks", "digest.json", ".json", "\\", "/", self.tmp):
            self.assertNotIn(bad, dump, bad)

    def test_the_limits_agree_with_the_publisher_and_the_page(self):
        with open(os.path.join(REPO, "site", "people.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertEqual(int(re.search(r"\bstaleDays: (\d+)", js).group(1)), H.LAYERS["remarks"][1])   # 띠의 '확인 없음'도 같은 날수
        with open(os.path.join(HERE, "people_push.py"), encoding="utf-8") as f:
            touch = int(re.search(r"^TOUCH_DAYS = (\d+)", f.read(), re.M).group(1))
        self.assertLess(touch, H.LAYERS["remarks"][1] - 1)                        # 5~7일마다 새로 적으니 10일이면 멈춘 것

    def test_a_weekday_publisher_reaches_the_limit_only_when_it_has_stopped(self):
        # 검토(2026-11-29) — 원본(결론 런)도 PC 실행도 평일뿐이다. TOUCH_DAYS 7이면 금요일 기준일이 10일 뒤 월요일에야 새로 적혀,
        # 그날 PC 실행이 한 번만 빠져도 월요일 슬롯이 remarks:stale:10d를 메일로 냈다. 평일 달력으로 모든 요일의 기준일 · 빠진 실행
        # 0~2번(이어서)을 돌려, 생존 신호가 닿기 전 슬롯의 나이가 문턱보다 (한 번 빠짐까지) 2일 · (두 번) 1일 넘게 짧은지 본다.
        # PC의 저녁 실행(17:45 KST = 08:45Z)은 그날 슬롯(22:17Z)보다 앞이라 생존 신호가 닿은 날의 슬롯은 새 asof를 본다
        with open(os.path.join(HERE, "people_push.py"), encoding="utf-8") as f:
            touch = int(re.search(r"^TOUCH_DAYS = (\d+)", f.read(), re.M).group(1))
        limit, one = H.LAYERS["remarks"][1], datetime.timedelta(days=1)
        worst = {}
        for a in (datetime.date(2026, 11, 30) + i * one for i in range(5)):              # 월~금 기준일
            days = [a + k * one for k in range(1, 40) if (a + k * one).weekday() < 5]
            runs = [()] + [(d,) for d in days[:10]] + [(d, e) for d, e in zip(days[:10], days[1:11])]
            for missed in runs:
                due = next(d for d in days if d not in missed and (d - a).days > touch)
                for s in [a] + [d for d in days if d < due]:
                    now = datetime.datetime(s.year, s.month, s.day, 22, 17, tzinfo=datetime.timezone.utc)
                    row = H.judge([{"card": "remarks", "item": None, "code": "stale", "since": a, "limit": limit}], now)[0]
                    self.assertEqual(row["why"], [], (a, missed, s))                  # 멈추지 않았으면 메일 없음
                    worst[len(missed)] = max(worst.get(len(missed), 0), (s - a).days)
        self.assertLessEqual(worst[0], limit - 3)
        self.assertLessEqual(worst[1], limit - 2)
        self.assertLessEqual(worst[2], limit - 1)
        stopped = datetime.date(2026, 12, 4)                                                  # 정말 멈추면(금요일 기준일) 10일째 슬롯이 한 번 올린다
        now = datetime.datetime(2026, 12, 14, 22, 17, tzinfo=datetime.timezone.utc)
        row = H.judge([{"card": "remarks", "item": None, "code": "stale", "since": stopped, "limit": limit}], now)[0]
        self.assertEqual(row["why"], ["limit", "monday"])


class KoreaTest(Case):
    """한국 시장 묶음(2026-12-04) — korea.json feeds의 reason · last_success. 나이는 실패한 예약 수, 문턱 3번 · 형식 사유는 첫 실패."""
    def korea(self, **feeds):
        doc = {"schema": 1, "checked_at": "2026-12-02T17:34:40+00:00", "feeds": {
            "credit": {"ok": True, "checked_at": "x", "last_success": "2026-12-02T17:33:33+00:00", "data": SECRET_TEXT}, **feeds}}
        with open(os.path.join(self.data, "korea.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False)

    @staticmethod
    def feed(reason, last="2026-11-26T23:30:00+00:00"):
        return {"ok": False, "reason": reason, "checked_at": "x", "last_success": last, "data": SECRET_TEXT}

    @staticmethod
    def slots(start, n):
        """start(날짜)부터 n개의 평일 예약 시각(UTC 22:17)과 그 몇 시간 뒤 실행."""
        out, day = [], start
        while len(out) < n:
            if day.weekday() < 5:
                out.append(datetime.datetime(day.year, day.month, day.day, 23, 40, tzinfo=datetime.timezone.utc))
            day += datetime.timedelta(days=1)
        return out

    def test_network_failure_is_raised_once_on_the_third_failed_slot(self):
        self.korea(foreign3=self.feed("unavailable"))                              # 11-26(목) 슬롯에서 마지막 성공
        got = [(now.date().isoformat(), self.run_main(now=now)[0]["ref_summary"])
               for now in self.slots(datetime.date(2026, 11, 27), 8)]
        self.assertEqual(got, [("2026-11-27", ""), ("2026-11-30", ""),              # 금 · 월(아직 2번 — 월요일 요약도 문턱 전이면 없음)
                               ("2026-12-01", "korea.foreign3:unavailable:5d"),    # 세 번째 실패
                               ("2026-12-02", ""), ("2026-12-03", ""), ("2026-12-04", ""),
                               ("2026-12-07", "korea.foreign3:unavailable:11d"),   # 그다음 월요일 요약
                               ("2026-12-08", "")])

    def test_a_weekend_does_not_count_as_failed_runs(self):
        # 금요일에 성공하고 월요일에 처음 실패 — 달력 날수(3일)로는 첫 실패에 문턱이지만 예약은 한 번 실패했을 뿐이다
        self.korea(foreign10=self.feed("timeout", "2026-11-27T23:10:00+00:00"))
        got = {now.date().isoformat(): self.run_main(now=now)[0]["ref_alert"] for now in self.slots(datetime.date(2026, 11, 30), 4)}
        self.assertEqual(got, {"2026-11-30": "0", "2026-12-01": "0", "2026-12-02": "1", "2026-12-03": "0"})

    def test_late_runs_count_by_the_slot_of_the_last_success(self):
        # 12-01 슬롯이 23시간 늦게(12-02 17:30) 성공 — 기준은 12-01 슬롯. 12-02 슬롯이 다음 날 늦게 돌아도 첫 실패 하나
        self.korea(foreign3=self.feed("unavailable", "2026-12-02T17:33:33+00:00"))
        late = datetime.datetime(2026, 12, 3, 21, 0, tzinfo=datetime.timezone.utc)   # 12-02 슬롯의 늦은 실행
        self.assertEqual(self.run_main(now=late)[0]["ref_alert"], "0")
        third = datetime.datetime(2026, 12, 5, 3, 0, tzinfo=datetime.timezone.utc)   # 토요일 실행 = 12-04(금) 슬롯 = 세 번째
        self.assertEqual(self.run_main(now=third)[0]["ref_summary"], "korea.foreign3:unavailable:3d")

    def test_format_reasons_are_raised_on_the_first_failed_slot(self):
        for code in H.KOREA_FORMAT:
            with self.subTest(code=code):
                self.korea(offerings=self.feed(code))
                got = [self.run_main(now=now)[0]["ref_alert"] for now in self.slots(datetime.date(2026, 11, 27), 6)]
                self.assertEqual(got, ["1", "1", "1", "0", "0", "0"])           # 첫 실패(금) · 월요일 요약 · 세 번째(화)
                out, _, table = self.run_main(now=self.slots(datetime.date(2026, 11, 27), 1)[0])
                self.assertEqual(out["ref_summary"], f"korea.offerings:{code}:1d")
                self.assertIn(f"| korea | offerings | {code} | 1 | 3 | 설정 사유 첫날 |", table)

    def test_reason_sets_cover_every_code_of_the_collector(self):
        with open(os.path.join(HERE, "korea_market.py"), encoding="utf-8") as f:
            src = f.read()
        codes = set(re.findall(r'FeedError\("([a-z_]+)"\)', src)) | set(re.findall(r'else "([a-z_]+)"\n', src))
        self.assertIn("unavailable", codes)                                        # FeedError가 아닌 예외의 코드(build)
        self.assertEqual(set(H.KOREA_FORMAT) | set(H.KOREA_WAIT), codes)          # 새 코드는 어느 쪽인지 정하고 더한다
        self.assertFalse(set(H.KOREA_FORMAT) & set(H.KOREA_WAIT))
        self.assertEqual(H.CONFIG[H.KOREA], H.KOREA_FORMAT)

    def test_healthy_never_succeeded_odd_and_missing(self):
        self.korea(money={"ok": False, "reason": "timeout", "last_success": None},       # 한 번도 받지 못함 — 보지 않는다
                   rates={"ok": False, "reason": "Bad Reason!", "last_success": "2026-11-20T00:00:00+00:00"},
                   **{"x-y": self.feed("unavailable", "2026-11-20T00:00:00+00:00")},
                   msb={"ok": False, "reason": "timeout", "last_success": "2026-11-20T00:00:00"})   # 시간대 없음 — 보지 않는다
        out, text, table = self.run_main()
        self.assertEqual(out["ref_summary"], "")                                   # 11-26(목) 슬롯 — 나이 4 · 문턱 첫날 아님
        self.assertIn("| korea | rates | other | 6 | 3 | — |", table)
        self.assertIn("| korea | ? | unavailable | 6 | 3 | — |", table)
        self.assertNotIn("money", table)
        self.assertNotIn("msb", table)
        for bad in (SECRET_TEXT, "Bad Reason", "x-y", "korea.json"):
            self.assertNotIn(bad, json.dumps(out, ensure_ascii=False) + text + table, bad)
        os.remove(os.path.join(self.data, "korea.json"))
        self.assertEqual(self.run_main()[0], {"ref_alert": "0", "ref_summary": ""})

    def test_broken_file_warns_and_manual_runs_only_warn(self):
        self.raw("korea.json", '{"schema": 1, "feeds": [1, 2]}')
        out, text, table = self.run_main()
        self.assertEqual(out["ref_alert"], "0")
        self.assertIn("::warning::한국 시장 파일을 읽지 못함: korea", text)
        self.assertIn("| korea | — | 파일을 읽지 못함 |", table)
        self.korea(foreign3=self.feed("unavailable"))
        third = self.slots(datetime.date(2026, 12, 1), 1)[0]
        out, text, _ = self.run_main(now=third, event="workflow_dispatch")
        self.assertEqual(out["ref_alert"], "1")                                   # 잡 출력은 같고, 메일은 alert가 예약 · PC 실행에서만
        self.assertIn("::warning::한국 시장 묶음이 오래 받지 못함(수동 실행 — 메일 없음): korea.foreign3:unavailable:5d", text)
        self.assertNotIn("::warning::", self.run_main(now=third)[1])


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(REPO, ".github", "workflows", "daily.yml"), encoding="utf-8") as f:
            cls.wf = f.read()
        cls.update = cls.wf[cls.wf.index("\n  update:"):cls.wf.index("\n  pages_build:")]
        cls.alert = cls.wf[cls.wf.index("\n  alert:"):]

    def test_step_runs_after_the_status_and_before_the_commit(self):
        u = self.update
        step = u[u.index("- name: 참고 카드 수신 상태 점검"):]
        step = step[:step.index("\n      - name:")]
        self.assertIn("id: ref\n", step)
        self.assertRegex(step, r"continue-on-error: true\n\s+timeout-minutes: 1\n")
        self.assertIn('python scripts/ref_health.py --event "$MRC_ALERT_EVENT"', step)      # 예약 · PC 실행이면 schedule(잡 env — ci_gate의 scheduled)
        self.assertNotIn("${{", step[step.index("run:"):])
        self.assertLess(u.index("- name: 상태 기록"), u.index("- name: 참고 카드 수신 상태 점검"))
        self.assertLess(u.index("- name: 참고 카드 수신 상태 점검"), u.index("- name: 공개 전 검사(새 산출물 포함)"))
        self.assertLess(u.index("- name: 참고 카드 수신 상태 점검"), u.index("git add data"))

    def test_job_outputs_and_alert_condition(self):
        for line in ("ref_alert: ${{ steps.ref.outputs.ref_alert }}", "ref_summary: ${{ steps.ref.outputs.ref_summary }}",
                     "realdata: ${{ steps.realdata.outcome }}"):
            self.assertIn(line, self.update)
        cond = " ".join(self.alert[self.alert.index("if: >-"):self.alert.index("runs-on:")].split())
        self.assertIn("needs.update.outputs.realdata == 'failure'", cond)
        self.assertIn("(needs.update.outputs.scheduled == 'true' && needs.update.outputs.ref_alert == '1')", cond)
        self.assertNotIn("github.event_name == 'schedule'", cond)                 # 예약 · PC 실행은 check의 scheduled 하나로 가른다
        self.assertNotIn("ref_alert == '1' ||", cond)                           # 수동 실행의 ref_alert만으로는 메일이 없다

    def test_alert_raises_only_on_scheduled_runs(self):
        a = self.alert
        for env in ("SCHEDULED: ${{ needs.update.outputs.scheduled }}", "REF_ALERT: ${{ needs.update.outputs.ref_alert }}",
                    "REF_SUMMARY: ${{ needs.update.outputs.ref_summary }}", "REALDATA: ${{ needs.update.outputs.realdata }}"):
            self.assertIn(env, a)
        self.assertRegex(a, r'if \[ "\$SCHEDULED" = "true" \] && \[ "\$REF_ALERT" = "1" \]; then\n\s+echo "::error::참고 카드')
        self.assertRegex(a, r'if \[ "\$REALDATA" = "failure" \]; then\n\s+echo "::error::[^"]*테스트의 기대가 낡았는지 먼저 확인')
        self.assertRegex(a, r"exit 1\s*$")


if __name__ == "__main__":
    unittest.main()
