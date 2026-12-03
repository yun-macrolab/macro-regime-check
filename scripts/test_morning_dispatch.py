#!/usr/bin/env python3
"""아침 판 PC 1차 실행(morning_dispatch.py) 테스트 — 가짜 실행기로 gh 출력을 주입한다(진짜 gh · 네트워크 없음, 2026-12-04).

무엇을:  have(이번 슬롯의 판이 main에 있음 — 걸지 않는다) · dispatched(source=pc로 건다, 실행 번호는 gh가 찍은 주소 또는 전후 목록) ·
         gh(부르지 못함 · 실패) · shape(꼴이 아님), 슬롯 경계(정각 · 금요일 슬롯의 토요일 · 월요일), 로그 한 줄의 꼴(코드 · 날짜 · 번호만).
실행:  python -X utf8 scripts/test_morning_dispatch.py   또는   python -m unittest discover -s scripts
"""
import contextlib
import datetime
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import morning_dispatch as M  # noqa: E402

KST = datetime.timezone(datetime.timedelta(hours=9))
TUE_0725 = datetime.datetime(2026, 12, 8, 7, 25, tzinfo=KST)      # = 월 22:25Z — 월요일 슬롯(12-07)
SECRET = "C:/Users/someone/private https://example.invalid/token"


class Proc:
    def __init__(self, rc=0, out=""):
        self.returncode, self.stdout = rc, out.encode("utf-8")


class FakeGh:
    """명령의 앞부분(api · run list · workflow run)마다 낼 답의 목록. 답이 예외면 그것을 던진다. 부른 명령을 모두 적어 둔다."""
    def __init__(self, status=None, runs=(), dispatch=None):
        self.answers = {"api": list(status or []), "list": list(runs), "dispatch": list(dispatch or [Proc(0, "")])}
        self.calls = []

    def __call__(self, cmd, cwd=None, capture_output=None, timeout=None):
        self.calls.append(tuple(cmd))
        assert capture_output and timeout == M.GH_S and cwd
        kind = "api" if cmd[1] == "api" else "list" if cmd[1:3] == ["run", "list"] else "dispatch"
        ans = self.answers[kind].pop(0) if len(self.answers[kind]) > 1 else self.answers[kind][0]
        if isinstance(ans, BaseException):
            raise ans
        return ans

    def kinds(self):
        return [("api" if c[1] == "api" else "list" if c[1:3] == ("run", "list") else "dispatch") for c in self.calls]


def status(last, day, ok=True):
    return Proc(0, json.dumps({"schema": 1, "ok": ok, "data_date": day, "last_success": last, "message": SECRET}))


def runs(*ids):
    return Proc(0, json.dumps([{"databaseId": n, "status": "queued", "conclusion": None} for n in ids]))


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.log = os.path.join(self.tmp, "notes", "morning-dispatch.log")
        self.sleeps = []

    def main(self, gh, now=TUE_0725):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = M.main(["--repo-dir", self.tmp, "--log", self.log, "--now", now.isoformat()], run=gh, sleep=self.sleeps.append)
        with open(self.log, encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertEqual(buf.getvalue().strip(), lines[-1])                   # 표준 출력과 로그가 같은 한 줄
        return rc, lines[-1]


class HaveTest(Case):
    def test_have_when_the_slot_edition_is_on_main(self):
        gh = FakeGh(status=[status("2026-12-07T22:24:00+00:00", "2026-12-07")])
        rc, line = self.main(gh)
        self.assertEqual(rc, 0)
        self.assertTrue(line.endswith(" [morning_dispatch] run code=have slot=2026-12-07"), line)
        self.assertEqual(gh.kinds(), ["api"])                                  # 걸지 않는다
        self.assertEqual(gh.calls[0], M.STATUS)
        self.assertIn("repos/{owner}/{repo}/contents/data/status.json?ref=main", gh.calls[0])

    def test_previous_slot_edition_is_not_enough(self):
        # 금요일 슬롯(12-04)의 판이 토요일에 나왔어도 월요일 슬롯에는 새 판이 필요하다
        gh = FakeGh(status=[status("2026-12-05T17:00:00+00:00", "2026-12-05")], runs=[runs(10, 9), runs(11, 10, 9)])
        rc, line = self.main(gh)
        self.assertEqual(rc, 0)
        self.assertIn("code=dispatched slot=2026-12-07 run=11", line)

    def test_slot_boundaries(self):
        fri = status("2026-12-04T23:00:00+00:00", "2026-12-04")
        sat = datetime.datetime(2026, 12, 5, 7, 25, tzinfo=KST)               # 금 22:25Z — 금요일 슬롯
        self.assertIn("code=have slot=2026-12-04", self.main(FakeGh(status=[fri]), now=sat)[1])
        late_sat = datetime.datetime(2026, 12, 6, 2, 0, tzinfo=KST)            # PC가 늦게 켜진 토요일 — 여전히 금요일 슬롯
        self.assertIn("code=have slot=2026-12-04", self.main(FakeGh(status=[fri]), now=late_sat)[1])
        before = datetime.datetime(2026, 12, 8, 7, 16, tzinfo=KST)             # 월 22:16Z — 아직 금요일 슬롯
        self.assertIn("code=have slot=2026-12-04", self.main(FakeGh(status=[fri]), now=before)[1])
        sharp = datetime.datetime(2026, 12, 8, 7, 17, tzinfo=KST)              # 정각 — 월요일 슬롯
        line = self.main(FakeGh(status=[fri], runs=[runs(5), runs(6, 5)]), now=sharp)[1]
        self.assertIn("code=dispatched slot=2026-12-07 run=6", line)

    def test_not_ok_or_odd_fields_dispatch(self):
        for doc in (status("2026-12-07T22:24:00+00:00", "2026-12-07", ok=False),
                    status("2026-12-07T22:24:00", "2026-12-07"),               # 시간대 없음 — 판이 있다고 보지 않는다
                    Proc(0, json.dumps({"ok": True}))):
            gh = FakeGh(status=[doc], runs=[runs(), runs(1)])
            self.assertIn("code=dispatched", self.main(gh)[1])
            self.assertEqual(gh.kinds()[-1], "list")


class DispatchTest(Case):
    def test_dispatch_command_and_run_number_from_the_url(self):
        url = Proc(0, "https://github.com/someone/macro-regime-check/actions/runs/47300000001\n")
        gh = FakeGh(status=[status("2026-12-04T23:00:00+00:00", "2026-12-04")], runs=[runs(3)], dispatch=[url])
        rc, line = self.main(gh)
        self.assertEqual(rc, 0)
        self.assertIn("code=dispatched slot=2026-12-07 run=47300000001", line)
        self.assertIn(("gh", "workflow", "run", "daily.yml", "--ref", "main", "-f", "source=pc"), gh.calls)
        self.assertEqual(self.sleeps, [])                                      # 주소에 번호가 있으면 목록을 다시 보지 않는다

    def test_run_number_from_the_lists_or_unknown(self):
        gh = FakeGh(status=[status("2026-12-04T23:00:00+00:00", "2026-12-04")], runs=[runs(8, 7), runs(8, 7), runs(9, 8, 7)])
        self.assertIn("run=9", self.main(gh)[1])
        self.assertEqual(self.sleeps, [M.RUN_POLL_S, M.RUN_POLL_S])
        self.sleeps.clear()
        gh = FakeGh(status=[status("2026-12-04T23:00:00+00:00", "2026-12-04")], runs=[runs(8)])
        rc, line = self.main(gh)
        self.assertEqual(rc, 0)
        self.assertTrue(line.endswith("code=dispatched slot=2026-12-07 run=?"), line)   # 걸었지만 번호를 못 찾음
        self.assertEqual(self.sleeps, [M.RUN_POLL_S] * M.RUN_TRIES)

    def test_a_list_failure_before_dispatch_still_dispatches(self):
        gh = FakeGh(status=[status("2026-12-04T23:00:00+00:00", "2026-12-04")], runs=[Proc(1, "")])
        rc, line = self.main(gh)
        self.assertEqual(rc, 0)
        self.assertTrue(line.endswith("code=dispatched slot=2026-12-07 run=?"), line)
        self.assertIn("dispatch", gh.kinds())


class FailureTest(Case):
    def test_gh_failures(self):
        for ans in (Proc(1, ""), FileNotFoundError("gh"), subprocess.TimeoutExpired("gh", 60)):
            gh = FakeGh(status=[ans])
            rc, line = self.main(gh)
            self.assertEqual(rc, 2, ans)
            self.assertTrue(line.endswith("code=gh slot=2026-12-07"), line)
            self.assertEqual(gh.kinds(), ["api"])                              # 읽지 못하면 걸지 않는다
        gh = FakeGh(status=[status("2026-12-04T23:00:00+00:00", "2026-12-04")], runs=[runs(1)], dispatch=[Proc(1, SECRET)])
        rc, line = self.main(gh)
        self.assertEqual(rc, 2)
        self.assertTrue(line.endswith("code=gh slot=2026-12-07"), line)

    def test_shape_failures(self):
        for out in ("<html>", "[]", '"ok"', "", "null"):
            rc, line = self.main(FakeGh(status=[Proc(0, out)]))
            self.assertEqual(rc, 2, out)
            self.assertTrue(line.endswith("code=shape slot=2026-12-07"), (out, line))
        gh = FakeGh(status=[status("2026-12-04T23:00:00+00:00", "2026-12-04")], runs=[runs(1), Proc(0, '[{"databaseId": "x"}]')])
        self.assertTrue(self.main(gh)[1].endswith("run=?"))                    # 걸고 난 뒤의 꼴 오류는 번호만 모른다

    def test_unexpected_failure_is_one_line_with_the_kind(self):
        def boom(*a, **k):
            raise RuntimeError(SECRET)
        rc, line = self.main(boom)
        self.assertEqual(rc, 1)
        self.assertTrue(line.endswith("code=error slot=2026-12-07 kind=RuntimeError"), line)


class LogTest(Case):
    def test_log_has_codes_dates_and_numbers_only(self):
        gh = FakeGh(status=[status("2026-12-04T23:00:00+00:00", "2026-12-04")], runs=[runs(1)], dispatch=[Proc(0, SECRET)])
        self.main(gh)
        with open(self.log, encoding="utf-8") as f:
            text = f.read()
        for bad in (SECRET, "someone", "example", self.tmp, "Users", "\\"):
            self.assertNotIn(bad, text, bad)
        self.assertRegex(text.strip(), r"^2026-12-08T07:25:00\+09:00 \[morning_dispatch\] run code=dispatched slot=2026-12-07 run=\?$")
        with contextlib.redirect_stdout(io.StringIO()):
            M.note(self.log, "t", code="have", slot="C:/x", run="12 3")
        with open(self.log, encoding="utf-8") as f:
            self.assertTrue(f.read().splitlines()[-1].endswith("code=have slot=(hidden) run=(hidden)"))

    def test_default_log_is_in_the_notes_folder(self):
        a = M.parse(["--repo-dir", self.tmp])
        self.assertEqual(os.path.basename(M.log_path(a)), "morning-dispatch.log")
        self.assertEqual(os.path.basename(os.path.dirname(M.log_path(a))), ".macro-notes")

    def test_now_needs_a_time_zone(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(M.main(["--repo-dir", self.tmp, "--log", self.log, "--now", "2026-12-08T07:25:00"], run=FakeGh()), 2)
        self.assertFalse(os.path.exists(self.log))


class ReadmeTest(unittest.TestCase):
    def test_readme_counts_and_command(self):
        import re
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertIn(f" · 아침 PC 실행 {mine} · ", m.group(3))
        self.assertIn("python -X utf8 scripts/test_morning_dispatch.py", readme)


if __name__ == "__main__":
    unittest.main()
