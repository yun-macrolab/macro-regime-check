#!/usr/bin/env python3
"""일정표(data/calendar.json) 테스트 — 형태, 시각 순서, 항목마다 공식 출처에서 읽은 것인지.

실행:  python -m unittest discover -s scripts/evening   (저장소 루트에서)
네트워크 불필요. 일정표는 사람이 쓰는 파일이다. 계약의 calendar 형태에는 출처 칸이 없어서(공개본의 글자는 사전 낱말·날짜·시각뿐)
"어디서 읽었나"는 아래 LEDGER에 적는다. 일정을 고칠 때는 calendar.json과 LEDGER를 같이 고친다 — 어긋나면 여기서 떨어진다.
  - 공식 출처의 일정 쪽에서 직접 읽은 날짜만 넣는다. 읽지 못한 것은 넣지 않는다(기억으로 채우지 않는다).
  - 날짜·시각은 KST. 미국 발표는 현지 시각(미 동부)을 같이 적고, zoneinfo로 바꾼 값이 적어 둔 KST와 같은지 본다
    (서머타임이 2026-11-01에 끝나 그 뒤로는 한 시간 늦다). 시각이 없는 줄은 출처가 날짜만 밝힌 것이다.
  - 미 CPI · 미 고용(2027-01-02) — 2027년분 열두 건씩. bls.gov의 발표별 일정 쪽에서 읽고 연간 일정 쪽(schedule/2027/home.htm)과 맞춰 봤다.
    2026년분은 없다(2026-10-08에는 bls.gov가 자동 요청을 막아 읽지 못했다).
  - 한국 CPI 2027년분(2027-01-02) — 국가데이터처 연간 보도계획(엑셀)의 날짜와 시각(모두 08:00). 날짜는 「2027년 물가, 고용, 산업활동동향 보도계획」(PDF)과 맞춰 봤다.
  - 한국 GDP 2027년분(2026-12-14, SRC의 bok_stat_2027): 속보 넷 · 잠정 넷. 보도자료에는 시각이 01-21 · 03-10 둘만 있어,
    나머지 여섯은 2027-01-02에 한국은행 통계공표일정의 목록(SRC의 bok_stat_2027_list)에서 08:00을 읽어 채웠다.
"""
import datetime
import os
import sys
import unittest
import urllib.parse
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import digest_schema as S

CHECKED = "2027-01-02"                           # 마지막으로 출처를 읽은 날 = calendar.json의 updated(미 CPI · 미 고용 · 한국 CPI 2027년분. 한국 GDP 2027년분은 12-14, 그 밖의 2027년분은 11-28, 2026년 줄은 10-08, 재무부 줄은 10-29)
OFFICIAL = ("federalreserve.gov", "bls.gov", "bea.gov", "treasury.gov", "bok.or.kr", "kostat.go.kr", "mods.go.kr")
SRC = {
    "fed": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",       # 회의 날짜. 성명 14:00(미 동부)은 같은 곳의 행사 달력
    "bea": "https://www.bea.gov/news/schedule",                                     # 개인소득·지출(PCE 물가가 여기 실린다)
    # 분기 리펀딩 — 다음 발표일은 직전(2026-08) 리펀딩 성명 끝에 적힌다. 08:30(미 동부)은 재무부의 정해진 발표 시각
    "treasury": "https://home.treasury.gov/policy-issues/financing-the-government/quarterly-refunding",
    "bok_mpc": "https://www.bok.or.kr/portal/singl/crncyPolicyDrcMtg/listYear.do?mtgSe=A&menuNo=200755",     # 통화정책방향 결정회의
    "bok_stat": "https://www.bok.or.kr/portal/stats/statsPublictSchdul/listCldr.do?menuNo=200775",           # 통계공표일정
    "mods": "https://mods.go.kr/newsPln.es?mid=a10305000000",                       # 국가데이터처 보도계획(kostat.go.kr이 이리로 넘어온다)
    # 미 CPI · 미 고용 · 한국 CPI 2027년분(2027-01-02)
    "bok_stat_2027_list": "https://www.bok.or.kr/portal/stats/statsPublictSchdul/listCldr.do?menuNo=200775&date=2027-04&year=2027",
    "bls_cpi_2027": "https://www.bls.gov/schedule/news_release/cpi.htm",
    "bls_jobs_2027": "https://www.bls.gov/schedule/news_release/empsit.htm",
    "mods_2027": "https://mods.go.kr/ansk/file/schedule_year_2027.xlsx",
    # 2027년분(2026-11-28 확인). FOMC는 잠정 일정(2026-11-12 개정 보도자료) — 10-26~27 전략 회의는 결정이 없어 넣지 않는다
    "fed_2027": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261112a.htm",
    "bea_2027": "https://www.bea.gov/news/schedule/next-year",
    "treasury_2027": "https://home.treasury.gov/policy-issues/financing-the-government/quarterly-refunding/most-recent-quarterly-refunding-documents",
    "bok_mpc_2027": "https://www.bok.or.kr/portal/bbs/B0000502/view.do?menuNo=200690&nttId=11066075",
    # 한국 GDP 2027년분(2026-12-14) — 보도자료 「2027년중 경제통계1·2국 작성 통계 공표 일정」(2026-12-11)
    "bok_stat_2027": "https://www.bok.or.kr/portal/bbs/B0000501/view.do?nttId=11067672&menuNo=201264",
}
US = ("fed", "bea", "treasury", "fed_2027", "bea_2027", "treasury_2027", "bls_cpi_2027", "bls_jobs_2027")        # 현지 시각이 미 동부인 출처
# (KST 날짜, KST 시각 또는 None, 사전 낱말, 출처, 미 동부 현지 시각 또는 None) — 시각순
LEDGER = (
    ("2026-10-22", None, "금통위", "bok_mpc", None),
    ("2026-10-27", "08:00", "한국 GDP", "bok_stat", None),                # 3분기 실질 국내총생산(속보)
    ("2026-10-29", "03:00", "FOMC", "fed", "2026-10-28 14:00"),          # 10월 27~28일 회의
    ("2026-10-29", "21:30", "미 PCE", "bea", "2026-10-29 08:30"),        # 9월분
    ("2026-11-03", "08:00", "한국 CPI", "mods", None),                    # 10월 소비자물가동향
    ("2026-11-04", "22:30", "미 국채 발행계획", "treasury", "2026-11-04 08:30"),   # 분기 리펀딩 — 서머타임이 11-01에 끝나 22:30
    ("2026-11-25", "22:30", "미 PCE", "bea", "2026-11-25 08:30"),        # 10월분
    ("2026-11-26", None, "금통위", "bok_mpc", None),
    ("2026-12-02", "08:00", "한국 CPI", "mods", None),                    # 11월 소비자물가동향
    ("2026-12-09", "08:00", "한국 GDP", "bok_stat", None),                # 3분기 국민소득(잠정)
    ("2026-12-10", "04:00", "FOMC", "fed", "2026-12-09 14:00"),          # 12월 8~9일 회의 — 직전 회의에서 확정되기 전까지는 잠정
    ("2026-12-23", "22:30", "미 PCE", "bea", "2026-12-23 08:30"),        # 11월분
    ("2026-12-31", "08:00", "한국 CPI", "mods", None),                    # 12월 및 연간 소비자물가동향
    ("2027-01-08", "22:30", "미 고용", "bls_jobs_2027", "2027-01-08 08:30"),  # 12월분
    ("2027-01-13", "22:30", "미 CPI", "bls_cpi_2027", "2027-01-13 08:30"),  # 12월분
    ("2027-01-14", None, "금통위", "bok_mpc_2027", None),
    ("2027-01-21", "08:00", "한국 GDP", "bok_stat_2027", None),            # 실질 국내총생산(속보)
    ("2027-01-28", "04:00", "FOMC", "fed_2027", "2027-01-27 14:00"),     # 1월 26~27일 회의
    ("2027-01-28", "22:30", "미 PCE", "bea_2027", "2027-01-28 08:30"),
    ("2027-02-02", "08:00", "한국 CPI", "mods_2027", None),                     # 1월 소비자물가동향
    ("2027-02-03", "22:30", "미 국채 발행계획", "treasury_2027", "2027-02-03 08:30"),   # 분기 리펀딩
    ("2027-02-05", "22:30", "미 고용", "bls_jobs_2027", "2027-02-05 08:30"),  # 1월분
    ("2027-02-11", "22:30", "미 CPI", "bls_cpi_2027", "2027-02-11 08:30"),  # 1월분
    ("2027-02-25", None, "금통위", "bok_mpc_2027", None),
    ("2027-02-25", "22:30", "미 PCE", "bea_2027", "2027-02-25 08:30"),
    ("2027-03-05", "08:00", "한국 CPI", "mods_2027", None),                     # 2월 소비자물가동향
    ("2027-03-05", "22:30", "미 고용", "bls_jobs_2027", "2027-03-05 08:30"),  # 2월분
    ("2027-03-10", "08:00", "한국 GDP", "bok_stat_2027", None),            # 국민소득(잠정)
    ("2027-03-10", "22:30", "미 CPI", "bls_cpi_2027", "2027-03-10 08:30"),  # 2월분
    ("2027-03-18", "03:00", "FOMC", "fed_2027", "2027-03-17 14:00"),     # 서머타임이 03-14에 시작해 03:00
    ("2027-03-31", "21:30", "미 PCE", "bea_2027", "2027-03-31 08:30"),
    ("2027-04-02", "08:00", "한국 CPI", "mods_2027", None),                     # 3월 소비자물가동향
    ("2027-04-02", "21:30", "미 고용", "bls_jobs_2027", "2027-04-02 08:30"),  # 3월분
    ("2027-04-09", None, "금통위", "bok_mpc_2027", None),
    ("2027-04-13", "21:30", "미 CPI", "bls_cpi_2027", "2027-04-13 08:30"),  # 3월분
    ("2027-04-22", "08:00", "한국 GDP", "bok_stat_2027_list", None),               # 실질 국내총생산(속보)
    ("2027-04-29", "03:00", "FOMC", "fed_2027", "2027-04-28 14:00"),
    ("2027-04-29", "21:30", "미 PCE", "bea_2027", "2027-04-29 08:30"),
    ("2027-05-04", "08:00", "한국 CPI", "mods_2027", None),                     # 4월 소비자물가동향
    ("2027-05-07", "21:30", "미 고용", "bls_jobs_2027", "2027-05-07 08:30"),  # 4월분
    ("2027-05-12", "21:30", "미 CPI", "bls_cpi_2027", "2027-05-12 08:30"),  # 4월분
    ("2027-05-27", None, "금통위", "bok_mpc_2027", None),
    ("2027-05-27", "21:30", "미 PCE", "bea_2027", "2027-05-27 08:30"),
    ("2027-06-02", "08:00", "한국 CPI", "mods_2027", None),                     # 5월 소비자물가동향
    ("2027-06-04", "21:30", "미 고용", "bls_jobs_2027", "2027-06-04 08:30"),  # 5월분
    ("2027-06-09", "08:00", "한국 GDP", "bok_stat_2027_list", None),               # 국민소득(잠정)
    ("2027-06-10", "03:00", "FOMC", "fed_2027", "2027-06-09 14:00"),
    ("2027-06-10", "21:30", "미 CPI", "bls_cpi_2027", "2027-06-10 08:30"),  # 5월분
    ("2027-06-25", "21:30", "미 PCE", "bea_2027", "2027-06-25 08:30"),
    ("2027-07-02", "08:00", "한국 CPI", "mods_2027", None),                     # 6월 소비자물가동향
    ("2027-07-02", "21:30", "미 고용", "bls_jobs_2027", "2027-07-02 08:30"),  # 6월분
    ("2027-07-14", "21:30", "미 CPI", "bls_cpi_2027", "2027-07-14 08:30"),  # 6월분
    ("2027-07-15", None, "금통위", "bok_mpc_2027", None),
    ("2027-07-22", "08:00", "한국 GDP", "bok_stat_2027_list", None),               # 실질 국내총생산(속보)
    ("2027-07-29", "03:00", "FOMC", "fed_2027", "2027-07-28 14:00"),
    ("2027-07-29", "21:30", "미 PCE", "bea_2027", "2027-07-29 08:30"),
    ("2027-08-03", "08:00", "한국 CPI", "mods_2027", None),                     # 7월 소비자물가동향
    ("2027-08-06", "21:30", "미 고용", "bls_jobs_2027", "2027-08-06 08:30"),  # 7월분
    ("2027-08-11", "21:30", "미 CPI", "bls_cpi_2027", "2027-08-11 08:30"),  # 7월분
    ("2027-08-25", "21:30", "미 PCE", "bea_2027", "2027-08-25 08:30"),
    ("2027-08-26", None, "금통위", "bok_mpc_2027", None),
    ("2027-09-02", "08:00", "한국 CPI", "mods_2027", None),                     # 8월 소비자물가동향
    ("2027-09-03", "21:30", "미 고용", "bls_jobs_2027", "2027-09-03 08:30"),  # 8월분
    ("2027-09-08", "08:00", "한국 GDP", "bok_stat_2027_list", None),               # 국민소득(잠정)
    ("2027-09-14", "21:30", "미 CPI", "bls_cpi_2027", "2027-09-14 08:30"),  # 8월분
    ("2027-09-16", "03:00", "FOMC", "fed_2027", "2027-09-15 14:00"),
    ("2027-09-30", "21:30", "미 PCE", "bea_2027", "2027-09-30 08:30"),
    ("2027-10-05", "08:00", "한국 CPI", "mods_2027", None),                     # 9월 소비자물가동향
    ("2027-10-08", "21:30", "미 고용", "bls_jobs_2027", "2027-10-08 08:30"),  # 9월분
    ("2027-10-14", "21:30", "미 CPI", "bls_cpi_2027", "2027-10-14 08:30"),  # 9월분
    ("2027-10-15", None, "금통위", "bok_mpc_2027", None),
    ("2027-10-26", "08:00", "한국 GDP", "bok_stat_2027_list", None),               # 실질 국내총생산(속보)
    ("2027-10-28", "21:30", "미 PCE", "bea_2027", "2027-10-28 08:30"),
    ("2027-11-02", "08:00", "한국 CPI", "mods_2027", None),                     # 10월 소비자물가동향
    ("2027-11-05", "21:30", "미 고용", "bls_jobs_2027", "2027-11-05 08:30"),  # 10월분
    ("2027-11-10", "22:30", "미 CPI", "bls_cpi_2027", "2027-11-10 08:30"),  # 10월분
    ("2027-11-18", "04:00", "FOMC", "fed_2027", "2027-11-17 14:00"),     # 서머타임이 11-07에 끝나 04:00
    ("2027-11-24", "22:30", "미 PCE", "bea_2027", "2027-11-24 08:30"),
    ("2027-11-25", None, "금통위", "bok_mpc_2027", None),
    ("2027-12-02", "08:00", "한국 CPI", "mods_2027", None),                     # 11월 소비자물가동향
    ("2027-12-03", "22:30", "미 고용", "bls_jobs_2027", "2027-12-03 08:30"),  # 11월분
    ("2027-12-08", "08:00", "한국 GDP", "bok_stat_2027_list", None),               # 국민소득(잠정)
    ("2027-12-10", "22:30", "미 CPI", "bls_cpi_2027", "2027-12-10 08:30"),  # 11월분
    ("2027-12-22", "22:30", "미 PCE", "bea_2027", "2027-12-22 08:30"),
    ("2027-12-31", "08:00", "한국 CPI", "mods_2027", None),                     # 12월 및 연간 소비자물가동향
)

try:
    NEW_YORK = zoneinfo.ZoneInfo("America/New_York")
except zoneinfo.ZoneInfoNotFoundError:           # 윈도우에는 tz 자료가 없다 — PYTHONTZPATH로 주면 돈다. CI(리눅스)에는 있다
    NEW_YORK = None


def to_kst(local):
    """미 동부 현지 시각 "YYYY-MM-DD HH:MM" → (KST 날짜, KST 시각)."""
    at = datetime.datetime.strptime(local, "%Y-%m-%d %H:%M").replace(tzinfo=NEW_YORK).astimezone(S.KST)
    return at.strftime("%Y-%m-%d"), at.strftime("%H:%M")


class CalendarTest(unittest.TestCase):
    def setUp(self):
        self.cal = S.read_json(os.path.join(S.DATA, "calendar.json"))
        self.events = self.cal["events"]

    def test_shape_is_the_contract(self):
        S.validate_calendar(self.cal)
        self.assertEqual(S.closed_violations(self.cal), [])                  # 낱말은 사전에 있는 것만
        self.assertTrue(self.events)
        self.assertEqual(self.cal["updated"], CHECKED)

    def test_events_are_in_time_order(self):
        keys = [(e["date"], e.get("time") or "") for e in self.events]      # 시각 없는 줄은 그날의 맨 앞
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len({(e["date"], e["term"]) for e in self.events}), len(self.events))

    def test_every_event_was_read_from_an_official_page(self):
        self.assertEqual([(e["date"], e.get("time"), e["term"]) for e in self.events], [row[:3] for row in LEDGER])
        self.assertEqual({row[3] for row in LEDGER}, set(SRC))               # 안 쓰는 출처를 남기지 않는다
        for name, url in SRC.items():
            u = urllib.parse.urlsplit(url)
            self.assertEqual((u.scheme, u.port, u.username), ("https", None, None), name)
            self.assertTrue(any(u.hostname == d or u.hostname.endswith("." + d) for d in OFFICIAL), name)
        self.assertTrue(all((row[4] is not None) == (row[3] in US) for row in LEDGER))    # 미국 것은 현지 시각을 같이 적는다

    @unittest.skipIf(NEW_YORK is None, "tz 자료 없음 — PYTHONTZPATH를 주고 돌린다")
    def test_us_times_are_converted_by_zoneinfo(self):
        us = [row for row in LEDGER if row[4]]
        self.assertTrue(us)
        for date, time, term, _, local in us:
            self.assertEqual(to_kst(local), (date, time), term)


class CalendarEndTest(unittest.TestCase):
    """낱말별 끝 경고(evening_run.calendar_warnings, 2026-11-29 감사 cal-1) — 날짜를 넣어 센다(실제 오늘에 기대지 않는다).
    전엔 일정표 전체의 마지막 날짜 하나만 봐서, 다른 낱말보다 먼저 끝나는 낱말(한국 CPI · GDP)을 알리지 못했다."""

    @staticmethod
    def cal(*rows):
        return {"schema": 1, "updated": CHECKED, "events": [{"date": d, "time": None, "term": t, "tier": "A"} for d, t in rows]}

    @staticmethod
    def day(iso, plus=0):
        return datetime.date.fromisoformat(iso) + datetime.timedelta(days=plus)

    def setUp(self):
        import evening_run as E
        self.E = E

    def test_every_term_in_the_calendar_has_a_cycle(self):
        terms = {e["term"] for e in S.read_json(os.path.join(S.DATA, "calendar.json"))["events"]}
        self.assertTrue(terms)
        self.assertEqual(sorted(terms - set(self.E.CAL_CYCLE)), [], "주기 표(evening_run.CAL_CYCLE)에 없는 낱말 — 발표 주기를 적는다")
        import digest_rules as R
        self.assertEqual(sorted(set(self.E.CAL_CYCLE) - set(R.TERMS)), [])          # 표의 낱말은 모두 사전 낱말
        self.assertEqual(sorted(set(self.E.CAL_CYCLE.values())), [45, 60, 100])     # 월간 · 연 8회 회의 · 분기
        self.assertEqual(self.E.CAL_DEFAULT, 45)

    def test_each_term_is_judged_on_its_own_end(self):
        today = self.day("2026-11-29")
        cal = self.cal(("2026-12-31", "한국 CPI"), ("2027-11-25", "금통위"), ("2027-12-22", "미 PCE"))
        msgs = self.E.calendar_warnings(cal, today)                                 # 전체의 끝(2027-12-22)은 멀어도
        self.assertEqual(len(msgs), 1)
        self.assertTrue(msgs[0].startswith("::warning::일정표(data/calendar.json)의 한국 CPI 일정이 2026-12-31에서 끝난다(32일 남음)"
                                           " — 주기 45일 안."), msgs[0])
        self.assertIn("그 뒤로는 한국 CPI의 '발표일 일치'", msgs[0])
        self.assertIn("LEDGER·CHECKED", msgs[0])

    def test_the_cycle_is_the_boundary(self):
        for term, cycle in self.E.CAL_CYCLE.items():
            with self.subTest(term=term):
                today = self.day("2027-03-01")
                quiet = self.cal(("2027-01-01", term), (self.day("2027-03-01", cycle).isoformat(), term))
                self.assertEqual(self.E.calendar_warnings(quiet, today), [])         # 마지막 일정까지 주기만큼 남으면 조용하다
                near = self.cal((self.day("2027-03-01", cycle - 1).isoformat(), term))
                (msg,) = self.E.calendar_warnings(near, today)
                self.assertIn(f"의 {term} 일정이 ", msg)
                self.assertIn(f"({cycle - 1}일 남음) — 주기 {cycle}일 안", msg)

    def test_several_terms_warn_separately_soonest_first(self):
        today = self.day("2026-11-29")
        cal = self.cal(("2026-12-09", "한국 GDP"), ("2026-12-31", "한국 CPI"), ("2027-02-03", "미 국채 발행계획"),
                       ("2027-11-18", "FOMC"), ("2026-11-20", "미 고용"))
        msgs = self.E.calendar_warnings(cal, today)
        self.assertEqual([m.split("의 ", 1)[1].split(" 일정이 ")[0] for m in msgs], ["미 고용", "한국 GDP", "한국 CPI", "미 국채 발행계획"])
        self.assertIn("미 고용 일정이 2026-11-20에서 끝났다(9일 지남)", msgs[0])
        self.assertNotIn("남음", msgs[0])
        self.assertIn("한국 GDP 일정이 2026-12-09에서 끝난다(10일 남음) — 주기 100일 안", msgs[1])
        self.assertIn("미 국채 발행계획 일정이 2027-02-03에서 끝난다(66일 남음) — 주기 100일 안", msgs[3])

    def test_unknown_term_and_empty_calendar(self):
        today = self.day("2026-11-29")
        (msg,) = self.E.calendar_warnings(self.cal(("2027-01-05", "새 낱말")), today)    # 표에 없는 낱말은 CAL_DEFAULT
        self.assertIn("(37일 남음) — 주기 45일 안", msg)
        self.assertEqual(self.E.calendar_warnings(self.cal(("2027-01-13", "새 낱말")), today), [])
        (msg,) = self.E.calendar_warnings(self.cal(), today)
        self.assertTrue(msg.startswith("::warning::일정표(data/calendar.json)가 비어 있다"))

    def test_the_real_calendar_warns_for_each_term_before_its_own_end(self):
        """실제 일정표 — 낱말마다 그 마지막 일정 전날에는 반드시 그 낱말이 경고에 나온다(다른 낱말이 더 늦게 끝나도)."""
        cal = S.read_json(os.path.join(S.DATA, "calendar.json"))
        last = {}
        for e in cal["events"]:
            last[e["term"]] = max(last.get(e["term"], ""), e["date"])
        for term, end in last.items():
            with self.subTest(term=term):
                msgs = self.E.calendar_warnings(cal, self.day(end, -1))
                self.assertTrue(any(f"의 {term} 일정이 {end}에서 끝난다(1일 남음)" in m for m in msgs), msgs)
                cycle = self.E.CAL_CYCLE[term]
                self.assertFalse(any(f"의 {term} 일정이 " in m for m in self.E.calendar_warnings(cal, self.day(end, -cycle))))


if __name__ == "__main__":
    unittest.main()
