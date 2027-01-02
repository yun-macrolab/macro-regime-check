#!/usr/bin/env python3
"""잡무 달력 점검(maintenance_check) 테스트 — 기한 지남 · 14일 안 · 기한 + 14일 첫 예약 한 번 · 월요일 요약 · 수동 실행 경고 · 탐지기 ·
깨진 파일, 저장소의 docs/maintenance.json 꼴, daily.yml의 단계 · 잡 출력 · alert 조건 (2026-11-29).

실행:  python -X utf8 scripts/test_maintenance_check.py   또는   python -m unittest discover -s scripts   (저장소 루트에서)
네트워크 불필요 — 날짜는 --now로 주입하고, 탐지기가 읽는 파일은 임시 폴더에 지어 만든다(저장소의 data/는 읽지 않는다).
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
import maintenance_check as M  # noqa: E402
import ref_health as H  # noqa: E402

UTC = datetime.timezone.utc
D = datetime.date


def at(day, hour=23, minute=5):
    """그날 UTC 시각 — 기본은 예약(22:17) 뒤 23:05."""
    return datetime.datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


def task(tid="t-one", due="2026-12-01", every="once", **extra):
    return {"id": tid, "name": "이름 " + tid, "files": ["scripts/x.py"], "every": every, "due": due,
            "if_missed": "잊으면 생기는 일", "how": "하는 법", **extra}


def doc(*tasks):
    return {"schema": M.SCHEMA, "updated": "2026-11-29", "tasks": list(tasks)}


def people_js(data):
    return "/* 머리 주석 */\nwindow.PEOPLE_DATA = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n"


class Repo:
    """지어낸 저장소 — docs/maintenance.json과 탐지기 파일."""

    def __init__(self, test, calendar_doc=None, people=None, text=None):
        self.tmp = tempfile.TemporaryDirectory()
        test.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "docs"))
        if calendar_doc is not None:
            self.write(M.CALENDAR, json.dumps(calendar_doc, ensure_ascii=False))
        if people is not None:
            self.write(M.PEOPLE, people_js(people))
        if text is not None:
            self.write(M.FILE, text)

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def run(self, now, event="schedule"):
        """(출력 칸 dict, 표준 출력, 실행 요약, 종료코드)."""
        out = os.path.join(self.root, "out.txt")
        summ = os.path.join(self.root, "summary.md")
        for p in (out, summ):
            if os.path.exists(p):
                os.remove(p)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = M.main(["--now", now.isoformat(), "--event", event, "--github-output", out, "--step-summary", summ],
                        environ={}, repo=self.root)
        with open(out, encoding="utf-8") as f:
            fields = dict(line.split("=", 1) for line in f.read().splitlines())
        with open(summ, encoding="utf-8") as f:
            summary = f.read()
        return fields, buf.getvalue(), summary, rc


def calendar(*events):
    return {"schema": 1, "updated": "2026-11-28",
            "events": [{"date": d, "term": term, "tier": "A"} for d, term in events]}


class AlertTest(unittest.TestCase):
    def repo(self, *tasks):
        return Repo(self, text=json.dumps(doc(*tasks), ensure_ascii=False))

    def test_overdue_and_soon_tasks_are_in_the_table_only(self):
        r = self.repo(task("late-one", "2026-11-20"), task("soon-one", "2026-12-10"), task("far-one", "2027-03-01"),
                      task("react-one", None, "reactive"))
        out, stdout, summary, rc = r.run(at(D(2026, 11, 26)))                    # 목요일 — 6일 지남 · 14일 안 · 멀리
        self.assertEqual(rc, 0)
        self.assertEqual(out, {"maint_alert": "0", "maint_summary": ""})          # 14일 안 지난 것은 메일이 아니다
        rows = [ln for ln in summary.splitlines() if ln.startswith("| ") and not ln.startswith("| 작업")]
        self.assertEqual([ln.split(" — ")[0][2:] for ln in rows], ["late-one", "soon-one"])   # 오래 지난 것부터
        self.assertIn("| 6일 지남 |", rows[0])
        self.assertIn("| 14일 남음 |", rows[1])
        self.assertIn("그 뒤: far-one 2027-03-01", summary)
        self.assertIn("일이 생기면: react-one", summary)
        self.assertIn("기한 지남 1 · 14일 안 1 · 올릴 작업 0", stdout)
        self.assertNotIn("::", stdout)

    def test_first_slot_past_due_plus_14_alerts_once_then_only_mondays(self):
        """기한 2026-11-20(금) — +14일 = 12-04(금). 그 슬롯 한 번, 그 뒤로는 월요일 슬롯만(매일 같은 메일 금지)."""
        r = self.repo(task("late-one", "2026-11-20"))
        fired = []
        day = D(2026, 11, 23)
        while day <= D(2026, 12, 31):
            if day.weekday() < 5:
                out = r.run(at(day))[0]
                if out["maint_alert"] == "1":
                    fired.append(day)
                    self.assertEqual(out["maint_summary"], f"late-one:{(day - D(2026, 11, 20)).days}d")
            day += datetime.timedelta(days=1)
        mondays = [D(2026, 12, 7), D(2026, 12, 14), D(2026, 12, 21), D(2026, 12, 28)]
        self.assertEqual(fired, [D(2026, 12, 4)] + mondays)

    def test_threshold_on_a_weekend_goes_to_the_monday_slot_once(self):
        r = self.repo(task("late-one", "2026-11-22"))                             # +14 = 12-06(일)
        got = {day: r.run(at(day))[0]["maint_alert"] for day in (D(2026, 12, 4), D(2026, 12, 7), D(2026, 12, 8))}
        self.assertEqual(got, {D(2026, 12, 4): "0", D(2026, 12, 7): "1", D(2026, 12, 8): "0"})

    def test_late_run_after_midnight_counts_as_its_slot(self):
        """12-03(목) 예약이 몇 시간 늦어 UTC 12-04 02:00에 돌면 12-03 슬롯이다 — 12-04 슬롯에서 처음 올린다(두 번 · 건너뛰기 없음)."""
        r = self.repo(task("late-one", "2026-11-20"))
        self.assertEqual(r.run(at(D(2026, 12, 4), 2, 0))[0]["maint_alert"], "0")
        self.assertEqual(r.run(at(D(2026, 12, 5), 1, 0))[0]["maint_alert"], "1")   # 12-04(금) 슬롯이 늦게 돈 것
        self.assertEqual(r.run(at(D(2026, 12, 4), 23, 0))[0]["maint_alert"], "1")
        self.assertEqual(r.run(at(D(2026, 12, 5), 23, 0))[0]["maint_alert"], "1")  # 토요일 실행도 금요일 슬롯
        self.assertEqual(M.H.slot_of(at(D(2026, 12, 5), 1, 0)).date(), D(2026, 12, 4))

    def test_manual_run_warns_without_error_lines(self):
        r = self.repo(task("late-one", "2026-11-20"))
        out, stdout, _, _ = r.run(at(D(2026, 12, 4)), event="workflow_dispatch")
        self.assertEqual(out["maint_alert"], "1")                                 # 잡 출력은 같고, 메일은 alert 잡이 예약 실행에서만
        self.assertIn("::warning::잡무 달력의 작업이 기한을 14일 넘김(수동 실행 — 메일 없음): late-one:14d", stdout)
        self.assertNotIn("::error::", stdout)
        out, stdout, _, _ = r.run(at(D(2026, 12, 4)))
        self.assertNotIn("::warning::", stdout)                                   # 예약 실행은 경고 줄 없이(오류 줄은 alert 잡)

    def test_summary_is_ids_and_days_only_and_capped(self):
        many = [task(f"t-{i:02d}", "2026-11-01") for i in range(M.SUMMARY_MAX + 3)]
        out = self.repo(*many).run(at(D(2026, 11, 30)))[0]                       # 월요일
        toks = out["maint_summary"].split()
        self.assertEqual(len(toks), M.SUMMARY_MAX + 1)
        self.assertEqual(toks[-1], "+3")
        self.assertTrue(all(re.fullmatch(r"t-\d\d:29d", t) for t in toks[:-1]), toks)

    def test_judge_is_the_ref_health_rule(self):
        self.assertIs(M.H.judge, H.judge)
        self.assertEqual(M.GRACE_DAYS, 14)
        self.assertEqual(M.SOON_DAYS, 14)


class BrokenFileTest(unittest.TestCase):
    def check(self, text, why):
        r = Repo(self, text=text)
        out, stdout, summary, rc = r.run(at(D(2026, 11, 30)))
        self.assertEqual(rc, 0)                                                   # 점검은 갱신을 막지 않는다
        self.assertEqual(out, {"maint_alert": "0", "maint_summary": ""})
        self.assertIn("::warning::잡무 달력(docs/maintenance.json)을 읽지 못함 — ", stdout)
        self.assertIn(why, stdout)
        self.assertIn("달력 파일을 읽지 못함", summary)

    def test_missing_file(self):
        self.check(None, "파일이 없다")

    def test_not_json(self):
        self.check("{", "꼴이 어긋남")

    def test_shape_errors(self):
        cases = {
            "schema가 다르다": {**doc(task()), "schema": "maintenance/0"},
            "칸이 다르다": doc({k: v for k, v in task().items() if k != "how"}),
            "id 꼴이 아니거나 겹친다": doc(task("same"), task("same")),
            "every가 목록에 없다": doc(task(every="weekly")),
            "due는 reactive일 때만 null": doc(task(due=None)),
            "모르는 detector": doc(task(detector="guess")),
            "날짜 꼴이 아니다": doc(task(due="2026-1-2")),
        }
        for why, d in cases.items():
            with self.subTest(why=why):
                self.check(json.dumps(d, ensure_ascii=False), why)
        with self.subTest(why="reactive에 기한"):
            self.check(json.dumps(doc(task(every="reactive")), ensure_ascii=False), "due는 reactive일 때만 null")

    def test_validate_rejects_empty_and_bad_files_list(self):
        for d in (doc(), doc(task(files=[])), doc(task(files=[""])), doc(task(name=" "))):
            with self.assertRaises(ValueError):
                M.validate(d)


class DetectorTest(unittest.TestCase):
    TODAY = D(2026, 11, 29)

    def people(self, **extra):
        return {"meetings_2026": [{"date": "2026-10-28", "decision": "동결"}, {"date": "2026-12-09", "decision": "예정"}],
                "people": [{"key": "a", "voter_2026": True, "voter_2027": True, "review": "approved"},
                           {"key": "b", "voter_2026": False, "voter_2027": True, "review": "draft"},
                           {"key": "c", "voter_2026": False, "voter_2027": False, "review": "draft"}], **extra}

    def test_meetings_next_year_missing_is_due_a_week_after_the_last_meeting(self):
        self.assertEqual(M.people_meetings(self.people(), self.TODAY)[:2], ("due", D(2026, 12, 16)))

    def test_meetings_result_still_pending_after_the_meeting(self):
        state, due, note = M.people_meetings(self.people(meetings_2027=[]), D(2026, 12, 12))
        self.assertEqual((state, due), ("due", D(2026, 12, 16)))
        self.assertIn("2026-12-09", note)

    def test_meetings_done_when_next_year_is_in_and_nothing_pending(self):
        p = self.people(meetings_2027=[{"date": "2027-01-27", "decision": "예정"}])
        self.assertEqual(M.people_meetings(p, self.TODAY)[0], "done")

    def test_meetings_new_year_without_its_own_ledger(self):
        self.assertEqual(M.people_meetings(self.people(), D(2027, 1, 5))[:2], ("due", D(2026, 12, 16)))

    def test_voters_draft_next_year(self):
        state, due, note = M.people_voters(self.people(), self.TODAY)
        self.assertEqual((state, due), ("due", D(2027, 1, 15)))
        self.assertIn("b", note)
        self.assertNotIn("c", note.split(":")[-1])                              # 투표권 없는 초안은 세지 않는다

    def test_voters_done_and_missing_year(self):
        p = self.people()
        p["people"][1]["review"] = "approved"
        self.assertEqual(M.people_voters(p, self.TODAY)[0], "done")
        self.assertEqual(M.people_voters(p, D(2027, 6, 1))[:2], ("due", D(2028, 1, 1)))   # voter_2028 칸이 아무에게도 없다

    def test_annual_limits(self):
        self.assertEqual(M.annual_limits({2026: {}}, self.TODAY)[:2], ("due", D(2027, 1, 15)))
        self.assertEqual(M.annual_limits({2026: {}, 2027: {}}, self.TODAY)[0], "done")
        self.assertEqual(M.annual_limits({2026: {}}, D(2027, 2, 1))[:2], ("due", D(2027, 1, 15)))   # 올해 키가 없으면 지난 기한

    def test_calendar_term_end_and_the_evening_warning(self):
        r = Repo(self, calendar_doc=calendar(("2026-11-03", "한국 CPI"), ("2026-12-31", "한국 CPI"), ("2027-11-25", "금통위")))
        state, due, note = M.calendar_end("한국 CPI", r.root, self.TODAY)
        self.assertEqual((state, due), ("due", D(2026, 12, 31)))
        self.assertIn("저녁 경고 중", note)                                       # 32일 남음 < 주기 45일
        state, due, note = M.calendar_end("금통위", r.root, self.TODAY)
        self.assertEqual((state, due), ("due", D(2027, 11, 25)))
        self.assertNotIn("저녁 경고", note)
        self.assertEqual(M.calendar_end("미 PCE", r.root, self.TODAY)[:2], ("due", self.TODAY))   # 낱말이 없으면 오늘

    def test_detector_due_overrides_the_written_due_and_done_drops_the_task(self):
        r = Repo(self, people=self.people(),
                 text=json.dumps(doc(task("meet", "2026-12-20", "per_meeting", detector="people_meetings"),
                                     task("vote", "2027-01-15", "yearly", detector="people_voters")), ensure_ascii=False))
        _, _, summary, _ = r.run(at(D(2026, 12, 7)))
        self.assertIn("| meet — 이름 meet | 2026-12-16 | 9일 남음 |", summary)
        self.assertIn("적어 둔 기한 2026-12-20과 다름 — 탐지기를 따른다", summary)
        self.assertNotIn("| vote", summary)                                       # 39일 남음 — 표 밖
        people = self.people(meetings_2027=[])
        people["people"][1]["review"] = "approved"
        r.write(M.PEOPLE, people_js(people))
        _, _, summary, _ = r.run(at(D(2026, 12, 7)))
        self.assertIn("탐지기가 끝났다고 본 작업: meet(meetings_2027 있음) · vote(2027 투표권자 모두 approved)", summary)

    def test_broken_detector_falls_back_to_the_written_due(self):
        r = Repo(self, text=json.dumps(doc(task("meet", "2026-12-01", "per_meeting", detector="people_meetings")),
                                       ensure_ascii=False))                     # people-data.js가 없다
        out, _, summary, rc = r.run(at(D(2026, 12, 15)))
        self.assertEqual(rc, 0)
        self.assertEqual(out["maint_alert"], "1")                                 # 적어 둔 기한 + 14 = 12-15
        self.assertIn("탐지기 오류(FileNotFoundError) — 적어 둔 기한", summary)


class RepoFileTest(unittest.TestCase):
    """저장소의 docs/maintenance.json — 꼴 · 고칠 파일이 저장소에 있는지 · 감사가 정한 첫 작업들."""

    @classmethod
    def setUpClass(cls):
        cls.tasks = M.load(os.path.join(REPO, M.FILE))
        cls.by_id = {t["id"]: t for t in cls.tasks}

    def test_files_exist(self):
        roots = ("scripts/", "site/", "docs/", ".github/", "README.md", "requirements.txt", "data/calendar.json", "data/sources.json")
        for t in self.tasks:
            for f in t["files"]:
                if f.startswith(roots):
                    with self.subTest(task=t["id"], file=f):
                        self.assertTrue(os.path.exists(os.path.join(REPO, *f.rstrip("/").split("/"))), f)

    def test_first_tasks_and_detectors(self):
        want = {"fomc-people-data": ("2026-12-16", "people_meetings"), "claude-login-end": ("2026-12-23", None),
                "calendar-us-cpi": ("2027-12-10", "calendar:미 CPI"), "calendar-us-jobs": ("2027-12-03", "calendar:미 고용"),
                "calendar-kr-cpi": ("2027-12-31", "calendar:한국 CPI"), "calendar-kr-gdp": ("2027-12-08", "calendar:한국 GDP"),
                "calendar-ust-refunding": ("2027-02-03", "calendar:미 국채 발행계획"),
                "voters-2027-baseline": ("2027-01-15", "people_voters"), "ktb-annual-limit": ("2027-01-15", "annual_limits")}
        for tid, (due, det) in want.items():
            with self.subTest(task=tid):
                self.assertEqual((self.by_id[tid]["due"].isoformat(), self.by_id[tid].get("detector")), (due, det))
        self.assertEqual({t["id"] for t in self.tasks if t["every"] == "reactive"}, {"sources-title-sha", "prepush-guard-120s"})
        self.assertIn("monthly", {t["every"] for t in self.tasks})

    def test_calendar_detector_terms_are_dictionary_terms(self):
        sys.path.insert(0, os.path.join(HERE, "evening"))
        import evening_run as ER
        for t in self.tasks:
            det = t.get("detector") or ""
            if det.startswith("calendar:"):
                self.assertIn(det[len("calendar:"):], ER.CAL_CYCLE, t["id"])

    def test_photo_task_keeps_the_photos(self):
        t = self.by_id["photo-permission-review"]
        self.assertIn("유지", t["how"])
        self.assertNotIn("삭제한다", t["how"])

    def test_no_user_paths(self):
        with open(os.path.join(REPO, M.FILE), encoding="utf-8") as f:
            text = f.read()
        self.assertNotRegex(text, r"(?i)[a-z]:[\\/]+users[\\/]")                 # 개인 경로는 %USERPROFILE% 꼴로만
        self.assertTrue(text.endswith("\n") and "\r" not in text)


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(REPO, ".github", "workflows", "daily.yml"), encoding="utf-8") as f:
            cls.wf = f.read()
        cls.update = cls.wf[cls.wf.index("\n  update:"):cls.wf.index("\n  pages_build:")]
        cls.alert = cls.wf[cls.wf.index("\n  alert:"):]

    def test_step_runs_after_the_ref_check_and_before_the_commit(self):
        u = self.update
        step = u[u.index("- name: 잡무 달력 점검"):]
        step = step[:step.index("\n      - name:")]
        self.assertIn("id: maint\n", step)
        self.assertRegex(step, r"continue-on-error: true\n\s+timeout-minutes: 1\n")
        self.assertIn('python scripts/maintenance_check.py --event "$MRC_ALERT_EVENT"', step)      # 예약 · PC 실행이면 schedule(잡 env — ci_gate의 scheduled)
        self.assertNotIn("${{", step[step.index("run:"):])
        self.assertLess(u.index("- name: 참고 카드 수신 상태 점검"), u.index("- name: 잡무 달력 점검"))
        self.assertLess(u.index("- name: 잡무 달력 점검"), u.index("- name: 공개 전 검사(새 산출물 포함)"))
        self.assertLess(u.index("- name: 잡무 달력 점검"), u.index("git add data"))

    def test_outputs_and_alert_only_on_scheduled_runs(self):
        for line in ("maint_alert: ${{ steps.maint.outputs.maint_alert }}", "maint_summary: ${{ steps.maint.outputs.maint_summary }}"):
            self.assertIn(line, self.update)
        cond = " ".join(self.alert[self.alert.index("if: >-"):self.alert.index("runs-on:")].split())
        self.assertIn("(needs.update.outputs.scheduled == 'true' && needs.update.outputs.maint_alert == '1')", cond)
        self.assertNotIn("github.event_name == 'schedule'", cond)                 # 예약 · PC 실행은 check의 scheduled 하나로 가른다
        self.assertNotIn("maint_alert == '1' ||", cond)
        for env in ("MAINT_ALERT: ${{ needs.update.outputs.maint_alert }}", "MAINT_SUMMARY: ${{ needs.update.outputs.maint_summary }}"):
            self.assertIn(env, self.alert)
        self.assertRegex(self.alert, r'if \[ "\$SCHEDULED" = "true" \] && \[ "\$MAINT_ALERT" = "1" \]; then\n\s+echo "::error::잡무 달력')

    def test_readme_counts_and_command(self):
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertIn(f" · 잡무 달력 {mine} · ", m.group(3))
        self.assertIn("python -X utf8 scripts/test_maintenance_check.py", readme)
        self.assertIn("python -X utf8 scripts/maintenance_check.py", readme)


if __name__ == "__main__":
    unittest.main()
