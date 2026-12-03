#!/usr/bin/env python3
"""갱신 상태(write_status) 테스트 — 사이트 첫 화면의 '마지막 성공 시각·실패 배너'가 여기서 나온다.

실행:  python -m unittest discover -s scripts   (저장소 루트에서)
실패한 날에도 상태 파일은 써야 하고(배너), 마지막 성공 시각과 공개본 날짜는 직전 값을 지켜야 한다.
문구는 정해 둔 것만 — 오류 원문(경로·URL·예외 문자열)은 공개 페이지에 싣지 않는다.
"""
import os, re, sys, json, datetime, tempfile, unittest, shutil

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)
import write_status as ws
from test_regime import run_cli

NOW = datetime.datetime(2026, 9, 28, 22, 20, 11, tzinfo=datetime.timezone.utc)
EARLIER = datetime.datetime(2026, 9, 25, 22, 19, 0, tzinfo=datetime.timezone.utc)
ENV = {"GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "someone/macro-regime-check",
       "GITHUB_RUN_ID": "123456789"}


class WriteStatusTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.out = os.path.join(self.tmp, "data")
        os.makedirs(self.out)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def put_public(self, date):
        with open(os.path.join(self.out, "public.json"), "w", encoding="utf-8") as f:
            json.dump({"schema": 1, "date": date}, f)

    def status(self):
        with open(os.path.join(self.out, "status.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_success(self):
        self.put_public("2026-09-28")
        st = ws.update(self.out, "success", "success", now=NOW, env=ENV)
        self.assertEqual(st, self.status())
        self.assertTrue(st["ok"])
        self.assertEqual(st["stage"], "ok")
        self.assertEqual(st["data_date"], "2026-09-28")
        self.assertEqual(st["checked_at"], "2026-09-28T22:20:11+00:00")
        self.assertEqual(st["last_success"], st["checked_at"])
        self.assertEqual(st["run_url"], "https://github.com/someone/macro-regime-check/actions/runs/123456789")

    def test_fetch_failure_keeps_last_success_and_data_date(self):
        self.put_public("2026-09-25")
        ws.update(self.out, "success", "success", now=EARLIER, env=ENV)
        st = ws.update(self.out, "failure", "skipped", now=NOW, env=ENV)
        self.assertFalse(st["ok"])
        self.assertEqual(st["stage"], "fetch")
        self.assertEqual(st["last_success"], "2026-09-25T22:19:00+00:00")
        self.assertEqual(st["data_date"], "2026-09-25")
        self.assertEqual(st["checked_at"], "2026-09-28T22:20:11+00:00")
        self.assertEqual(st["message"], ws.MESSAGES["fetch"])

    def test_render_failure(self):
        self.put_public("2026-09-25")
        st = ws.update(self.out, "success", "failure", now=NOW, env=ENV)
        self.assertFalse(st["ok"])
        self.assertEqual(st["stage"], "render")
        self.assertIsNone(st["last_success"])     # 성공한 적 없음

    def test_success_without_public_is_not_ok(self):
        # 단계가 성공이라고 해도 공개본이 없으면 성공이 아니다
        st = ws.update(self.out, "success", "success", now=NOW, env=ENV)
        self.assertFalse(st["ok"])
        self.assertEqual(st["stage"], "render")
        self.assertIsNone(st["data_date"])

    def test_cancelled_or_unknown_outcome_is_failure(self):
        self.put_public("2026-09-25")
        for fetch, render, stage in (("cancelled", "skipped", "fetch"), ("", "", "fetch"),
                                     ("success", "cancelled", "render"), ("success", "", "render")):
            st = ws.update(self.out, fetch, render, now=NOW, env=ENV)
            self.assertFalse(st["ok"], (fetch, render))
            self.assertEqual(st["stage"], stage)

    def test_only_fixed_strings(self):
        self.put_public("2026-09-28")
        for fetch, render in (("success", "success"), ("failure", "skipped"), ("success", "failure")):
            st = ws.update(self.out, fetch, render, now=NOW, env=ENV)
            self.assertIn(st["message"], ws.MESSAGES.values())
            # 화면이 읽는 여덟 칸 + 단계 결과·지연 장부 둘(refs · run — 2026-11-29 더함, 화면은 읽지 않는다)
            self.assertEqual(set(st), {"schema", "checked_at", "ok", "stage", "message", "data_date", "last_success", "run_url",
                                       "refs", "run"})
            self.assertEqual(st["schema"], 1)

    def test_run_url_only_from_valid_env(self):
        self.put_public("2026-09-28")
        self.assertIsNone(ws.update(self.out, "success", "success", now=NOW, env={})["run_url"])
        bad = {**ENV, "GITHUB_REPOSITORY": "x/y\"><script>", "GITHUB_RUN_ID": "12a"}
        self.assertIsNone(ws.update(self.out, "success", "success", now=NOW, env=bad)["run_url"])
        other = {**ENV, "GITHUB_SERVER_URL": "https://evil.example"}
        self.assertIsNone(ws.update(self.out, "success", "success", now=NOW, env=other)["run_url"])

    def test_broken_previous_status_is_ignored(self):
        with open(os.path.join(self.out, "status.json"), "w", encoding="utf-8") as f:
            f.write("{not json")
        self.put_public("2026-09-28")
        st = ws.update(self.out, "failure", "skipped", now=NOW, env=ENV)
        self.assertIsNone(st["last_success"])

    def test_previous_last_success_must_be_a_timestamp(self):
        with open(os.path.join(self.out, "status.json"), "w", encoding="utf-8") as f:
            json.dump({"last_success": "<img src=x>"}, f)
        self.put_public("2026-09-28")
        st = ws.update(self.out, "failure", "skipped", now=NOW, env=ENV)
        self.assertIsNone(st["last_success"])

    def test_public_date_must_be_a_date(self):
        self.put_public("2026-09-28<b>")
        st = ws.update(self.out, "success", "success", now=NOW, env=ENV)
        self.assertIsNone(st["data_date"])
        self.assertFalse(st["ok"])


class StepLedgerTest(unittest.TestCase):
    """단계 결과·지연 장부(refs · run) — 실행마다 커밋되는 status.json에 더해 git log가 영구 장부가 된다(2026-11-29)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.out = os.path.join(self.tmp, "data")
        os.makedirs(self.out)
        with open(os.path.join(self.out, "public.json"), "w", encoding="utf-8") as f:
            json.dump({"schema": 1, "date": "2026-09-28"}, f)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_refs_keep_the_order_and_only_known_outcomes(self):
        env = {**ENV, "MRC_STEP_OUTCOMES": "ktb=success supply=failure tic=skipped sec=cancelled oil= macro=<b> "
                                           "Bad=success a/b=success noeq ktb=failure lp=success"}
        st = ws.update(self.out, "success", "success", now=NOW, env=env)
        self.assertEqual(list(st["refs"].items()), [("ktb", "success"), ("supply", "failure"), ("tic", "skipped"),
                                                    ("sec", "cancelled"), ("oil", "?"), ("macro", "?"), ("lp", "success")])
        self.assertEqual(ws.update(self.out, "success", "success", now=NOW, env=ENV)["refs"], {})   # 변수가 없으면 빈 표

    def test_scheduled_run_records_the_slot_and_the_delay(self):
        env = {**ENV, "GITHUB_EVENT_NAME": "schedule", "MRC_RUN_STARTED": "2026-09-29T03:40:59+00:00"}
        st = ws.update(self.out, "success", "success", now=NOW, env=env)
        self.assertEqual(st["run"], {"event": "schedule", "scheduled_for": "2026-09-28T22:17:00+00:00",
                                     "started_at": "2026-09-29T03:40:59+00:00", "delay_min": 323})
        self.assertEqual(st, self.status())
        # 토요일에 늦게 시작한 예약 실행은 금요일 슬롯으로 센다(Z 꼴도 받는다)
        env["MRC_RUN_STARTED"] = "2026-10-03T01:17:00Z"
        run = ws.update(self.out, "success", "success", now=NOW, env=env)["run"]
        self.assertEqual((run["scheduled_for"], run["delay_min"], run["started_at"]),
                         ("2026-10-02T22:17:00+00:00", 180, "2026-10-03T01:17:00+00:00"))

    def status(self):
        with open(os.path.join(self.out, "status.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_other_runs_have_no_slot_and_a_bad_start_falls_back_to_now(self):
        for event in ("workflow_dispatch", "push"):
            env = {**ENV, "GITHUB_EVENT_NAME": event, "MRC_RUN_STARTED": "2026-09-28T22:19:00+00:00"}
            run = ws.update(self.out, "success", "success", now=NOW, env=env)["run"]
            self.assertEqual(run, {"event": event, "scheduled_for": None, "started_at": "2026-09-28T22:19:00+00:00",
                                   "delay_min": None})
        for bad in ("", "어제", "2026-09-28T22:19:00+09:00", "2026-09-28 22:19:00", "2026-13-40T22:19:00Z"):
            env = {**ENV, "GITHUB_EVENT_NAME": "schedule", "MRC_RUN_STARTED": bad}
            run = ws.update(self.out, "success", "success", now=NOW, env=env)["run"]
            self.assertEqual(run["started_at"], "2026-09-28T22:20:11+00:00", bad)          # 지금
            self.assertEqual((run["scheduled_for"], run["delay_min"]), ("2026-09-28T22:17:00+00:00", 3), bad)
        run = ws.update(self.out, "success", "success", now=NOW, env={**ENV, "GITHUB_EVENT_NAME": "x\"<y"})["run"]
        self.assertEqual(run["event"], "?")
        self.assertIsNone(ws.update(self.out, "success", "success", now=NOW, env=ENV)["run"]["event"])

    def test_a_run_the_pc_started_counts_as_scheduled(self):
        # 2026-12-04 — PC가 건 실행(source=pc)은 예약 실행과 같은 알림 규칙: 슬롯과 지연을 적는다(event는 그대로)
        pc = {**ENV, "GITHUB_EVENT_NAME": "workflow_dispatch", "MRC_SCHEDULED": "true", "MRC_RUN_STARTED": "2026-09-28T22:26:00+00:00"}
        run = ws.update(self.out, "success", "success", now=NOW, env=pc)["run"]
        self.assertEqual(run, {"event": "workflow_dispatch", "scheduled_for": "2026-09-28T22:17:00+00:00",
                               "started_at": "2026-09-28T22:26:00+00:00", "delay_min": 9})
        for env in ({**pc, "MRC_SCHEDULED": "false"}, {**pc, "MRC_SCHEDULED": ""}, {**pc, "GITHUB_EVENT_NAME": "push"}):
            run = ws.update(self.out, "success", "success", now=NOW, env=env)["run"]
            self.assertEqual((run["scheduled_for"], run["delay_min"]), (None, None), env)   # 운영자가 누른 실행 · push는 아니다

    def test_outputs_say_late_from_eighteen_hours(self):
        self.assertEqual(ws.LATE_MIN, 18 * 60)
        st = ws.update(self.out, "success", "success", now=NOW, env=ENV)
        self.assertEqual(ws.outputs(st), "ok=true\ndelay_min=\nlate=0\n")       # 지연을 모르면 늦지 않은 것으로
        for minutes, late in ((1079, 0), (1080, 1), (1152, 1), (323, 0), (0, 0)):
            st["run"]["delay_min"] = minutes
            self.assertEqual(ws.outputs(st), f"ok=true\ndelay_min={minutes}\nlate={late}\n", minutes)
        st = ws.update(self.out, "failure", "skipped", now=NOW, env=ENV)
        self.assertTrue(ws.outputs(st).startswith("ok=false\n"))

    def test_the_slot_is_the_one_ref_health_uses(self):
        import ref_health
        self.assertIs(ws.slot_of, ref_health.slot_of)

    def test_summary_table_carries_ids_outcomes_and_times_only(self):
        env = {**ENV, "GITHUB_EVENT_NAME": "schedule", "MRC_RUN_STARTED": "2026-09-29T03:40:59+00:00",
               "MRC_STEP_OUTCOMES": "ktb=success supply=failure tic=skipped"}
        st = ws.update(self.out, "success", "success", now=NOW, env=env)
        md = ws.summary_md(st)
        self.assertTrue(md.startswith("### 상태 기록\n"))
        self.assertIn("예약 2026-09-28T22:17:00+00:00 · 지연 323분", md)
        self.assertIn("| supply | failure |", md)
        self.assertIn("성공 아님 2개: supply tic", md)
        self.assertNotIn("https://", md)
        st = ws.update(self.out, "success", "success", now=NOW, env=ENV)
        self.assertIn("참고 단계 결과 없음", ws.summary_md(st))
        self.assertNotIn("예약", ws.summary_md(st))


class StatusWiringTest(unittest.TestCase):
    """daily.yml의 '상태 기록' 단계가 앞의 continue-on-error 단계 결과를 모두 넘기는가 · 화면이 새 칸을 읽지 않는가."""

    @classmethod
    def setUpClass(cls):
        from test_oil_fetch import job_steps, workflow_jobs
        with open(os.path.join(REPO, ".github", "workflows", "daily.yml"), encoding="utf-8") as f:
            cls.jobs = workflow_jobs(f.read())
        cls.steps = job_steps(cls.jobs["update"])
        cls.update = cls.jobs["update"]

    def test_every_soft_step_before_the_status_is_passed_in_order(self):
        ids = [s.get("id") for s in self.steps]
        before = self.steps[:ids.index("status")]
        want = [s["id"] for s in before if s.get("continue-on-error") == "true" and s.get("id") not in ("fetch", "render")]
        self.assertGreaterEqual(len(want), 15)
        step = self.update[self.update.index("        id: status\n"):]
        step = step[:step.index("\n      - name:")]
        block = step[step.index("MRC_STEP_OUTCOMES: >-\n"):step.index("MRC_RUN_STARTED:")]
        got = re.findall(r"^            ([a-z_]+)=\$\{\{ steps\.([a-z_]+)\.outcome \}\}$", block, re.M)
        self.assertEqual([a for a, _ in got], want)
        self.assertTrue(all(a == b for a, b in got))
        for late in ("ref", "commit", "realdata"):                              # 이 단계보다 뒤에 도는 단계는 넣을 수 없다
            self.assertNotIn(f"steps.{late}.", step)
        self.assertIn("MRC_RUN_STARTED: ${{ needs.check.outputs.started }}", step)
        self.assertIn('--step-summary "$GITHUB_STEP_SUMMARY"', step)
        self.assertNotIn("${{", step[step.index("run: |"):])

    def test_check_records_the_start_of_the_run(self):
        check = self.jobs["check"]
        self.assertIn("started: ${{ steps.started.outputs.at }}", check)
        first = check[check.index("    steps:\n"):].split("\n      - ")[1]
        self.assertTrue(first.startswith("name: 실행 시작 기록\n        id: started\n"), first)          # 첫 단계 — 시작 시각
        self.assertIn('run: echo "at=$(date -u +%Y-%m-%dT%H:%M:%S+00:00)" >> "$GITHUB_OUTPUT"', first)
        self.assertRegex("2026-09-29T03:40:59+00:00", ws.STARTED_RE)

    def test_the_page_reads_only_the_old_fields(self):
        with open(os.path.join(REPO, "site", "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("st.last_success", page)
        self.assertIsNone(re.search(r"\bst\.(refs|run)\b(?!_)", page))       # run_url은 옛 칸


class WriteStatusCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.out = os.path.join(self.tmp, "data")
        os.makedirs(self.out)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_cli_one_line_and_exit_0_even_on_failure(self):
        # 실패를 기록하는 것 자체는 성공이다 — 워크플로가 이 뒤에 커밋·배포하고, 마지막에 따로 실패로 끝낸다
        r = run_cli("write_status.py", "--out", self.out, "--fetch", "failure", "--render", "skipped")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        self.assertTrue(os.path.exists(os.path.join(self.out, "status.json")))

    def test_cli_appends_the_table_to_the_step_summary(self):
        summary = os.path.join(self.tmp, "summary")
        with open(summary, "w", encoding="utf-8") as f:
            f.write("앞 단계\n")
        r = run_cli("write_status.py", "--out", self.out, "--fetch", "success", "--render", "success", "--step-summary", summary)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(summary, encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("앞 단계\n### 상태 기록\n"))          # 덧붙인다(앞 단계의 요약을 지우지 않는다)

    def test_cli_appends_the_job_outputs(self):
        gh = os.path.join(self.tmp, "gh")
        with open(gh, "w", encoding="utf-8") as f:
            f.write("앞=1\n")
        r = run_cli("write_status.py", "--out", self.out, "--fetch", "success", "--render", "success", "--github-output", gh)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(gh, encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertEqual(lines[0], "앞=1")
        self.assertEqual([x.split("=", 1)[0] for x in lines[1:]], ["ok", "delay_min", "late"])

    def test_cli_missing_out_dir_fails_one_line(self):
        r = run_cli("write_status.py", "--out", os.path.join(self.tmp, "nope"), "--fetch", "success",
                    "--render", "success")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
