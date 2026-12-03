#!/usr/bin/env python3
"""아침 실행 관문(ci_gate.py) 테스트 — 예약 · PC 실행 가르기(scheduled)와 '이번 슬롯의 판 있음' 건너뛰기(skip), 그리고 daily.yml의 배선
(2026-12-04, 감사 ci-7).

무엇을:
  1. scheduled = schedule 또는 workflow_dispatch + source=pc. 운영자가 누른 수동 실행(manual · 빈 값) · push는 아니다.
  2. skip = scheduled이고 status.json이 ok · last_success ≥ 슬롯 · data_date ≥ 슬롯 날짜(슬롯은 ref_health.slot_of).
     22:17~23:59 UTC 수동 실행이 낸 판(옛 셈은 자정 넘은 예약 실행이 다시 냈다) · 금요일 슬롯의 토요일 실행 · 월요일 슬롯 ·
     슬롯 정각 · 시간대 없는 last_success · 깨진 파일 · 칸 모자람.
  3. daily.yml: workflow_dispatch의 source 입력, check의 관문 단계와 출력, update의 잡 env(MRC_SCHEDULED · MRC_ALERT_EVENT)와 출력,
     한국 시장 korea 출력(state)과 일부 실패 경고, alert의 메일 규칙(scheduled · korea failure · 예약 지연 late).
실행:  python -X utf8 scripts/test_ci_gate.py   또는   python -m unittest discover -s scripts   (네트워크 불필요)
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
import ci_gate as G  # noqa: E402
import ref_health  # noqa: E402 — 슬롯 규칙이 같은 함수인지 본다

UTC = datetime.timezone.utc


def at(y, m, d, hh, mm=0):
    return datetime.datetime(y, m, d, hh, mm, tzinfo=UTC)


def status(last, day, ok=True):
    return {"schema": 1, "ok": ok, "stage": "ok", "data_date": day, "last_success": last}


class RuleTest(unittest.TestCase):
    def test_which_runs_count_as_scheduled(self):
        self.assertTrue(G.is_scheduled("schedule", ""))
        self.assertTrue(G.is_scheduled("workflow_dispatch", "pc"))
        for event, source in (("workflow_dispatch", "manual"), ("workflow_dispatch", ""), ("push", "pc"), ("push", ""),
                              ("workflow_dispatch", "PC"), ("schedulex", "")):
            self.assertFalse(G.is_scheduled(event, source), (event, source))

    def test_the_slot_is_the_one_ref_health_uses(self):
        self.assertIs(G.slot_of, ref_health.slot_of)

    def test_manual_run_after_the_slot_covers_the_late_scheduled_run(self):
        # 감사 ci-7 — 월요일 22:40 UTC 수동 실행이 낸 판(data_date = 월). 화요일 03:00 UTC에 돈 월요일 슬롯의 예약 실행은 다시 내지 않는다
        st = status("2026-11-30T22:45:10+00:00", "2026-11-30")
        self.assertTrue(G.have_edition(st, at(2026, 12, 1, 3)))
        self.assertTrue(G.have_edition(st, at(2026, 11, 30, 23, 59)))
        self.assertFalse(G.have_edition(st, at(2026, 12, 1, 22, 17)))           # 다음 슬롯(화) 정각부터는 새 판이 필요하다

    def test_friday_slot_runs_on_saturday_and_monday_needs_its_own(self):
        fri = status("2026-12-04T23:10:00+00:00", "2026-12-04")
        for now in (at(2026, 12, 5, 6), at(2026, 12, 6, 12), at(2026, 12, 7, 22, 16)):   # 토 · 일 · 월 슬롯 직전까지 금요일 슬롯
            self.assertTrue(G.have_edition(fri, now), now)
        self.assertFalse(G.have_edition(fri, at(2026, 12, 7, 23)))              # 월요일 슬롯
        late_sat = status("2026-12-05T17:00:00+00:00", "2026-12-05")             # 금요일 슬롯이 토요일에 낸 판
        self.assertTrue(G.have_edition(late_sat, at(2026, 12, 5, 20)))
        self.assertFalse(G.have_edition(late_sat, at(2026, 12, 8, 1)))           # 월요일 슬롯(화요일 UTC 01:00 실행)

    def test_before_the_slot_is_the_previous_edition(self):
        st = status("2026-12-03T20:00:00+00:00", "2026-12-03")                  # 목요일 슬롯(22:17) 전에 낸 판 = 수요일 슬롯의 것
        self.assertFalse(G.have_edition(st, at(2026, 12, 3, 22, 17)))           # 정각도 새 슬롯
        self.assertTrue(G.have_edition(st, at(2026, 12, 3, 22, 16)))

    def test_odd_or_broken_status_never_skips(self):
        now = at(2026, 12, 1, 3)
        good = status("2026-11-30T22:45:10+00:00", "2026-11-30")
        for bad in (dict(good, ok=False), dict(good, ok="true"), dict(good, last_success="2026-11-30T22:45:10"),
                    dict(good, last_success=None), dict(good, last_success="어제"), dict(good, data_date="2026-11-29"),
                    dict(good, data_date=20261130), dict(good, data_date="2026-11-30T00:00"), {"ok": True}, [], None, "x"):
            self.assertFalse(G.have_edition(bad, now), bad)
        offset = dict(good, last_success="2026-12-01T07:45:10+09:00")           # 다른 시간대로 적힌 같은 시각
        self.assertTrue(G.have_edition(offset, now))


class DailySkipTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.path = os.path.join(self.tmp, "status.json")
        self.gh = os.path.join(self.tmp, "gh")

    def put(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def run_main(self, event, source="", now="2026-12-01T03:00:00+00:00"):
        if os.path.exists(self.gh):
            os.remove(self.gh)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = G.main(["daily-skip", "--event", event, "--source", source, "--status", self.path, "--now", now,
                         "--github-output", self.gh], environ={})
        self.assertEqual(rc, 0)
        with open(self.gh, encoding="utf-8") as f:
            return dict(x.split("=", 1) for x in f.read().splitlines()), buf.getvalue()

    def test_scheduled_and_pc_runs_skip_manual_and_push_do_not(self):
        self.put(json.dumps(status("2026-11-30T22:45:10+00:00", "2026-11-30")))
        for event, source, want in (("schedule", "", ("true", "true")), ("workflow_dispatch", "pc", ("true", "true")),
                                    ("workflow_dispatch", "manual", ("false", "false")), ("workflow_dispatch", "", ("false", "false")),
                                    ("push", "", ("false", "false"))):
            out, text = self.run_main(event, source)
            self.assertEqual((out["scheduled"], out["skip"]), want, (event, source))
            self.assertEqual("::notice::" in text, want[1] == "true")
        self.assertEqual(list(out), ["scheduled", "skip"])

    def test_missing_or_broken_file_runs(self):
        out, _ = self.run_main("schedule")                                      # 파일 없음
        self.assertEqual(out, {"scheduled": "true", "skip": "false"})
        for text in ("{", "[]", "", '{"ok": true}'):
            self.put(text)
            self.assertEqual(self.run_main("schedule")[0]["skip"], "false", text)

    def test_notice_has_no_paths(self):
        self.put(json.dumps(status("2026-11-30T22:45:10+00:00", "2026-11-30")))
        _, text = self.run_main("schedule")
        self.assertNotIn(self.tmp, text)
        self.assertNotIn("status.json", text)

    def test_now_needs_a_time_zone(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as e:
            G.main(["daily-skip", "--event", "schedule", "--status", self.path, "--now", "2026-12-01T03:00:00"], environ={})
        self.assertEqual(e.exception.code, 2)


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_oil_fetch import workflow_jobs
        with open(os.path.join(REPO, ".github", "workflows", "daily.yml"), encoding="utf-8") as f:
            cls.wf = f.read()
        cls.jobs = workflow_jobs(cls.wf)

    def test_dispatch_has_a_source_input(self):
        on = self.wf[self.wf.index("\non:\n"):self.wf.index("\npermissions:")]
        block = on[on.index("  workflow_dispatch:\n"):]
        self.assertIn("      source:\n", block)
        self.assertIn("        type: choice\n", block)
        self.assertIn("        options: [manual, pc]\n", block)
        self.assertIn("        default: manual\n", block)
        self.assertEqual(G.SOURCES, ("manual", "pc"))

    def test_check_runs_the_gate_for_every_event(self):
        check = self.jobs["check"]
        step = check[check.index("        id: dup\n"):]
        step = step[:step.index("\n      - ")]
        self.assertNotIn("if:", step)                                           # push · 수동 실행에도 돈다(scheduled=false를 낸다)
        self.assertIn("MRC_SOURCE: ${{ inputs.source }}", step)
        self.assertIn('run: python scripts/ci_gate.py daily-skip --event "$GITHUB_EVENT_NAME" --source "$MRC_SOURCE"', step)
        self.assertNotIn("<<'PY'", check)                                       # 인라인 파이썬은 옮겼다
        self.assertNotIn("python - <<", check)
        for line in ("skip: ${{ steps.dup.outputs.skip }}", "scheduled: ${{ steps.dup.outputs.scheduled }}"):
            self.assertIn(line, check)
        self.assertLess(check.index("id: dup"), check.index("python scripts/check_blind.py"))

    def test_update_reuses_the_one_rule(self):
        u = self.jobs["update"]
        self.assertIn("      MRC_SCHEDULED: ${{ needs.check.outputs.scheduled }}\n", u)
        self.assertIn("      MRC_ALERT_EVENT: ${{ needs.check.outputs.scheduled == 'true' && 'schedule' || github.event_name }}\n", u)
        self.assertIn("scheduled: ${{ needs.check.outputs.scheduled }}", u)
        for line in ("delay_min: ${{ steps.status.outputs.delay_min }}", "late: ${{ steps.status.outputs.late }}"):
            self.assertIn(line, u)
        self.assertIn('--github-output "$GITHUB_OUTPUT"', u[u.index("        id: status\n"):])
        for job in ("update", "alert"):                                         # 알림 규칙의 예약 여부는 ci_gate의 scheduled 하나로만
            body = self.jobs[job].split("    steps:")[1] if job == "update" else self.jobs[job]
            self.assertNotIn("github.event_name == 'schedule'", body, job)

    def test_korea_output_is_the_state_and_partial_only_warns(self):
        u = self.jobs["update"]
        self.assertIn("korea: ${{ steps.korea_finish.outputs.state == 'success' && 'success' || "
                      "steps.korea_finish.outputs.state == 'partial' && 'partial' || 'failure' }}", u)
        step = u[u.index("        id: korea_finish\n"):]
        step = step[:step.index("\n      - ")]
        self.assertRegex(step, r"grep -qx 'state=partial' \"\$GITHUB_OUTPUT\"; then\n\s+echo \"::warning::한국 시장 묶음 일부 수신 실패")
        a = self.jobs["alert"]
        cond = " ".join(a[a.index("if: >-"):a.index("runs-on:")].split())
        self.assertIn("needs.update.outputs.korea == 'failure'", cond)
        self.assertNotIn("partial", cond)                                       # 일부 실패만으로는 메일이 없다
        self.assertRegex(a, r'if \[ "\$KOREA" = "failure" \]; then\n\s+echo "::error::한국 시장 자료 수신 실패')
        self.assertNotIn("한국 시장 자료 일부 수신 실패", self.wf)

    def test_delay_mail_only_on_scheduled_runs(self):
        a = self.jobs["alert"]
        cond = " ".join(a[a.index("if: >-"):a.index("runs-on:")].split())
        self.assertIn("(needs.update.outputs.scheduled == 'true' && needs.update.outputs.late == '1')", cond)
        self.assertNotIn("late == '1' ||", cond)
        for env in ("SCHEDULED: ${{ needs.update.outputs.scheduled }}", "LATE: ${{ needs.update.outputs.late }}",
                    "DELAY_MIN: ${{ needs.update.outputs.delay_min }}"):
            self.assertIn(env, a)
        self.assertRegex(a, r'if \[ "\$SCHEDULED" = "true" \] && \[ "\$LATE" = "1" \]; then\n\s+echo "::error::예약 실행이 18시간 넘게 늦었다')
        self.assertNotIn("$EVENT", a)


class ReadmeTest(unittest.TestCase):
    def test_readme_counts_and_command(self):
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertIn(f" · 아침 관문 {mine} · ", m.group(3))
        self.assertIn("python -X utf8 scripts/test_ci_gate.py", readme)


if __name__ == "__main__":
    unittest.main()
