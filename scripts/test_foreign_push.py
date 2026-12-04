#!/usr/bin/env python3
"""외국인 국채선물 순매수 PC 게시기(scripts/foreign_push.py) — 네트워크 없이 돈다 (2026-12-04).

KRX 요청은 가짜 opener로, git은 임시 폴더의 진짜 저장소(맨 원격 origin.git + 작업 사본 — 훅 없음)로, 공개 전 검사는 가짜 실행기로 본다.
"""
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
import urllib.error
import ast

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import foreign_push as F                                   # noqa: E402
import korea_market as km                                  # noqa: E402

KST = F.KST
# 목 2026-10-08 18:00 KST — 그날 값을 기대한다(READY_HOUR 17시 뒤)
NOW = datetime.datetime(2026, 10, 8, 18, 0, tzinfo=KST)
TODAY = NOW.date()
FAKE_PY = "fake-python-for-check-blind"
GIT_ENV = {"GIT_CONFIG_NOSYSTEM": "1"}


def table(rows):
    """KRX 표 꼴(korea_market.parse_flows가 읽는 것) — rows = [(YYYY/MM/DD, 외국인 계약수)]. 은행 칸이 반대 부호라 합이 0."""
    body = "".join(f"<tr><td>{d}</td><td>{-v:,}</td><td>{v:,}</td><td>0</td></tr>" for d, v in rows)
    return ("<div>단위:계약, 백만원</div><table><tr><th>년/월/일</th><th>은행</th><th>외국인</th><th>합계</th></tr>"
            + body + "</table>").encode()


DAYS = [("2026/10/06", 100), ("2026/10/07", -200), ("2026/10/08", 300)]


class Opener:
    """가짜 urlopen — 부를 때마다 answers의 다음 것을 돌려주거나(바이트) 던진다(예외). 부른 인자를 남긴다."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, BaseException):
            raise a
        return io.BytesIO(a)


def http(code):
    return urllib.error.HTTPError(F.FLOW_URL, code, "x", {}, io.BytesIO(b""))


def doc(last="2026-10-08", asof="2026-10-08", v=300):
    rows = [["2026-10-06", 100], ["2026-10-07", -200]] + ([[last, v]] if last > "2026-10-07" else [])
    return {"schema": 1, "asof": asof, "foreign3": rows, "foreign10": rows}


class FetchTest(unittest.TestCase):
    def test_parses_both_series_with_the_old_request_body_and_no_headers(self):
        op = Opener(table(DAYS))
        got = F.fetch_doc(TODAY, op, sleep=lambda s: None)
        rows = [["2026-10-06", 100], ["2026-10-07", -200], ["2026-10-08", 300]]
        self.assertEqual(got, {"schema": 1, "asof": "2026-10-08", "foreign3": rows, "foreign10": rows})
        self.assertEqual([u for u, _ in op.calls], [F.FLOW_URL] * 2)
        self.assertEqual([sorted(kw) for _, kw in op.calls], [["data", "timeout"]] * 2)    # Request · 머리글을 만들지 않는다
        bodies = [dict(x.split("=") for x in kw["data"].decode().split("&")) for _, kw in op.calls]
        self.assertEqual([b["isu_cd"] for b in bodies], ["KRDRVFUBM3", "KRDRVFUBMA"])
        self.assertEqual((bodies[0]["fr_work_dt"], bodies[0]["to_work_dt"], bodies[0]["date_sch_type"], bodies[0]["spread_tp"]),
                         ("20260630", "20261008", "dd", "1"))
        with open(F.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("User-Agent", src)
        self.assertNotIn("Request(", src)

    def test_403_stops_at_once_without_the_second_request(self):
        op, sleeps = Opener(http(403)), []
        with self.assertRaises(F.Stop) as c:
            F.fetch_doc(TODAY, op, sleeps.append)
        self.assertEqual((c.exception.code, c.exception.why, len(op.calls), sleeps), ("fetch", "http_403", 1, []))

    def test_transient_errors_retry_once(self):
        op, sleeps = Opener(http(503), table(DAYS)), []
        self.assertEqual(F.ask("KRDRVFUBM3", TODAY, op, sleeps.append), table(DAYS))
        self.assertEqual((len(op.calls), sleeps), (2, [F.RETRY_GAP_S]))
        for first in (http(429), urllib.error.URLError("down"), TimeoutError()):
            op = Opener(first, first)
            with self.assertRaises(F.Stop) as c:
                F.ask("KRDRVFUBM3", TODAY, op, lambda s: None)
            self.assertEqual(len(op.calls), 2)                                     # 한 번만 다시
            self.assertEqual(c.exception.why, "http_429" if isinstance(first, urllib.error.HTTPError) else "network")

    def test_changed_table_is_format(self):
        for raw in (b"<p>changed</p>", table(DAYS).replace("외국인".encode(), b"x"), table([("2026/10/09", 1)])):
            with self.assertRaises(F.Stop) as c:
                F.fetch_doc(TODAY, Opener(raw), lambda s: None)
            self.assertEqual(c.exception.code, "format")


class DueTest(unittest.TestCase):
    def test_expected_day(self):
        at = lambda d, h: datetime.datetime(2026, 10, d, h, 30, tzinfo=KST)
        self.assertEqual(F.expected_day(at(8, 17)), datetime.date(2026, 10, 8))     # 목 17:30 — 그날
        self.assertEqual(F.expected_day(at(8, 7)), datetime.date(2026, 10, 7))      # 목 07:30 — 전날
        self.assertEqual(F.expected_day(at(10, 7)), datetime.date(2026, 10, 9))     # 토 07:30 — 금요일
        self.assertEqual(F.expected_day(at(12, 7)), datetime.date(2026, 10, 9))     # 월 07:30 — 금요일
        utc = datetime.datetime(2026, 10, 8, 8, 45, tzinfo=datetime.timezone.utc)   # = KST 17:45
        self.assertEqual(F.expected_day(utc), datetime.date(2026, 10, 8))

    def test_due(self):
        e = datetime.date(2026, 10, 8)
        self.assertEqual(F.due(doc(), {}, e), "same")
        self.assertIsNone(F.due(doc(last="2026-10-07"), {}, e))
        self.assertIsNone(F.due(None, {}, e))
        mixed = doc(); mixed["foreign10"] = mixed["foreign10"][:2]              # 한 칸만 그날 값 — 둘 다 있어야 같은 것
        self.assertIsNone(F.due(mixed, {}, e))
        self.assertIsNone(F.due(None, {"day": "2026-10-08", "tries": F.TRIES - 1}, e))
        self.assertEqual(F.due(None, {"day": "2026-10-08", "tries": F.TRIES}, e), "later")
        self.assertIsNone(F.due(None, {"day": "2026-10-07", "tries": 9}, e))
        s = {"day": "2026-10-07", "tries": 9}
        F.count(s, e); F.count(s, e)
        self.assertEqual(s, {"day": "2026-10-08", "tries": 2})


class Box:
    """임시 원격(origin.git) + 게시 전용 작업 사본. 작업 사본에 scripts/foreign_push.py(gone 검사)와 data/ 하나를 둔다."""

    def __init__(self, published=None):
        self.dir = tempfile.mkdtemp(prefix="foreign-push-")
        self.origin = os.path.join(self.dir, "origin.git")
        self.repo = os.path.join(self.dir, "pub")
        hooks = os.path.join(self.dir, "nohooks")
        os.makedirs(hooks)
        self.git(self.dir, "init", "-q", "--bare", "-b", "main", self.origin)
        self.git(self.dir, "clone", "-q", self.origin, self.repo)
        for k, v in (("user.name", "foreign test"), ("user.email", "foreign-test@users.noreply.github.com"),
                     ("commit.gpgsign", "false"), ("core.autocrlf", "false"), ("core.hooksPath", hooks)):
            self.git(self.repo, "config", k, v)
        self.write("scripts/foreign_push.py", "# stand-in\n")
        self.write("data/korea.json", "{}\n")
        self.write(".gitignore", ".work/\n")                  # 실제 저장소와 같이 — 상태 · 임시 파일은 git 밖
        if published is not None:
            self.write(F.PATH, F.dump(published).decode())
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "start")
        self.git(self.repo, "push", "-q", "origin", "HEAD:main")
        self.git(self.repo, "fetch", "-q", "origin")
        self.blind = 0                                     # 가짜 공개 전 검사의 종료코드
        self.calls = []

    def git(self, cwd, *args):
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, env={**os.environ, **GIT_ENV}, timeout=60)
        if r.returncode != 0:
            raise AssertionError(f"git {args[0]}: {r.stderr.decode('utf-8', 'replace')}")
        return r.stdout.decode("utf-8").strip()

    def write(self, path, text):
        full = os.path.join(self.repo, *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def run(self, cmd, **kw):
        """게시기가 부르는 실행기 — 공개 전 검사만 가짜, git은 진짜(이 임시 저장소에서만)."""
        self.calls.append(list(cmd))
        if cmd[0] == FAKE_PY:
            return subprocess.CompletedProcess(cmd, self.blind, b"", b"")
        assert cmd[0] == "git" and os.path.abspath(kw["cwd"]).startswith(self.dir), cmd
        return subprocess.run(cmd, env={**os.environ, **GIT_ENV}, **kw)

    def pushes(self):
        return [c for c in self.calls if "push" in c]

    def remote_file(self):
        try:
            return json.loads(self.git(self.dir, "--git-dir", self.origin, "show", f"main:{F.PATH}"))
        except AssertionError:
            return None

    def remote_log(self):
        return self.git(self.dir, "--git-dir", self.origin, "log", "--format=%s", "main").split("\n")

    def close(self):
        def onerror(fn, path, _):                          # Windows — git 객체가 읽기 전용이다
            os.chmod(path, 0o700)
            fn(path)
        shutil.rmtree(self.dir, onerror=onerror)


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.log = None

    def box(self, published=None):
        b = Box(published)
        self.addCleanup(b.close)
        self.log = os.path.join(b.dir, "foreign-push.log")
        return b

    def main(self, b, opener, *more, now=NOW):
        with unittest.mock.patch("builtins.print"):
            return F.main(["--repo-dir", b.repo, "--log", self.log, *more], run=b.run, python=FAKE_PY, open_=opener,
                          sleep=lambda s: None, now=lambda: now)

    def lines(self):
        with open(self.log, encoding="utf-8") as f:
            return f.read().splitlines()

    def test_first_run_publishes_one_commit_with_one_file(self):
        b = self.box()
        op = Opener(table(DAYS))
        self.assertEqual(self.main(b, op), 0)
        self.assertEqual(b.remote_file()["foreign10"][-1], ["2026-10-08", 300])
        self.assertEqual(b.remote_log()[0], "data: 2026-10-08 외국인 국채선물 순매수")
        self.assertEqual(b.git(b.dir, "--git-dir", b.origin, "show", "--name-only", "--format=", "main"), F.PATH)
        self.assertEqual(b.git(b.repo, "status", "--porcelain"), "")
        self.assertRegex(self.lines()[-1], r"^\S+ \[foreign_push\] run code=ok result=pushed last=2026-10-08 rows=6 push_s=\d+$")
        self.assertEqual(len(op.calls), 2)

    def test_no_new_trading_day_means_no_request(self):
        b = self.box(doc())
        op = Opener(table(DAYS))
        self.assertEqual(self.main(b, op), 0)
        self.assertEqual(op.calls, [])
        self.assertEqual(b.pushes(), [])
        self.assertIn("code=ok result=same last=2026-10-08 rows=6", self.lines()[-1])

    def test_a_holiday_is_asked_at_most_tries_times(self):
        b = self.box(doc(last="2026-10-07", asof="2026-10-07"))
        op = Opener(table(DAYS[:2]))                     # 그날 값이 나오지 않았다(공휴일 · 늦은 게시)
        for _ in range(F.TRIES + 1):
            self.assertEqual(self.main(b, op), 0)
        self.assertEqual(len(op.calls), 2 * F.TRIES)
        self.assertEqual(b.pushes(), [])                  # 같은 창 · asof 하루 차이 — 커밋 없음
        self.assertIn("result=later", self.lines()[-1])

    def test_403_fails_at_once_and_logs_the_code(self):
        b = self.box(doc(last="2026-10-07", asof="2026-10-07"))
        op = Opener(http(403))
        self.assertEqual(self.main(b, op), 2)
        self.assertEqual(len(op.calls), 1)
        self.assertEqual(b.pushes(), [])
        self.assertRegex(self.lines()[-1], r"^\S+ \[foreign_push\] run code=fetch why=http_403$")
        self.assertEqual(b.git(b.repo, "status", "--porcelain"), "")
        with open(F._state_path(b.repo), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"day": "2026-10-08", "tries": 1})   # 실패도 센다

    def test_blind_failure_never_pushes_and_restores_the_file(self):
        b = self.box(doc(last="2026-10-07", asof="2026-10-07"))
        b.blind = 1
        self.assertEqual(self.main(b, Opener(table(DAYS))), 2)
        self.assertEqual(b.pushes(), [])
        self.assertTrue(any(c[0] == FAKE_PY for c in b.calls))
        self.assertIn("code=blind", self.lines()[-1])
        self.assertEqual(b.git(b.repo, "status", "--porcelain"), "")          # 다음 게시기가 dirty로 막히지 않게
        self.assertEqual(b.remote_file()["foreign3"][-1][0], "2026-10-07")
        b.blind = 2                                                             # 검사할 수 없음도 통과가 아니다
        self.assertEqual(self.main(b, Opener(table(DAYS)), now=NOW + datetime.timedelta(days=1)), 2)
        self.assertEqual(b.pushes(), [])

    def test_regressed_window_is_not_published(self):
        b = self.box(doc(last="2026-10-09", asof="2026-10-09"))
        op = Opener(table(DAYS))
        self.assertEqual(self.main(b, op, now=NOW + datetime.timedelta(days=4)), 2)   # 월 18:00 — 기대일 10-12, 받은 끝은 10-08
        self.assertIn("code=regressed", self.lines()[-1])
        self.assertEqual(b.pushes(), [])

    def test_same_window_is_touched_only_when_asof_is_old(self):
        b = self.box(doc(last="2026-10-07", asof="2026-10-07"))
        later = NOW + datetime.timedelta(days=4)                                 # 월 10-12 — 같은 창(공휴일 같은 날), asof가 5일 묵음
        self.assertEqual(self.main(b, Opener(table(DAYS[:2])), now=later), 0)
        self.assertEqual(b.remote_file()["asof"], "2026-10-12")                 # asof만 새로(생존 신호)
        self.assertEqual(b.remote_file()["foreign3"][-1], ["2026-10-07", -200])
        self.assertIn("result=touched", self.lines()[-1])

    def test_dry_run_and_no_fetch_never_call_git(self):
        b = self.box(doc())
        op = Opener(table(DAYS))
        self.assertEqual(self.main(b, op, "--dry-run"), 0)
        self.assertEqual((b.calls, len(op.calls)), ([], 2))
        with open(F.dry_out(b.repo), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["foreign3"][-1], ["2026-10-08", 300])
        op = Opener(http(500))
        self.assertEqual(self.main(b, op, "--no-fetch"), 0)
        self.assertEqual((b.calls, op.calls), ([], []))
        self.assertIn("result=checked last=2026-10-08 rows=6", self.lines()[-1])
        b.write(F.PATH, "{broken")
        self.assertEqual(self.main(b, op, "--no-fetch"), 2)
        self.assertIn("code=file why=published", self.lines()[-1])

    def test_leftovers_of_every_publisher_are_undone_but_other_changes_stop(self):
        b = self.box(doc())
        for path in (F.PATH, *F.OTHERS):
            b.write(path, "{}\n")
        self.assertEqual(self.main(b, Opener(table(DAYS))), 0)
        self.assertEqual(b.git(b.repo, "status", "--porcelain"), "")
        b.write("README.md", "x\n")
        self.assertEqual(self.main(b, Opener(table(DAYS))), 2)
        self.assertIn("code=dirty", self.lines()[-1])
        self.assertTrue(os.path.exists(os.path.join(b.repo, "README.md")))     # 다른 변경은 건드리지 않는다

    def test_tidy_puts_the_file_back(self):
        b = self.box(doc())
        b.write(F.PATH, "{}\n")
        self.assertEqual(self.main(b, Opener(http(500)), "--tidy"), 0)
        self.assertEqual(b.git(b.repo, "status", "--porcelain"), "")

    def test_log_hides_anything_that_is_not_a_code(self):
        log = os.path.join(tempfile.mkdtemp(), "x.log")
        self.addCleanup(shutil.rmtree, os.path.dirname(log))
        with unittest.mock.patch("builtins.print"):
            F.note(log, "t", code="ok", why="C:\\Users\\secret", kind="Bad Kind!")
        with open(log, encoding="utf-8") as f:
            self.assertEqual(f.read(), "t [foreign_push] run code=ok why=(hidden) kind=(hidden)\n")


class WiringTest(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
            return f.read()

    def test_evening_task_runs_this_step_first_and_tidies_on_timeout(self):
        ps = self.read("scripts", "evening", "Evening-Summary.ps1")
        body = ps[ps.index("#>"):]
        fx = body.index('$fx = Join-Path $repo "scripts\\foreign_push.py"')
        self.assertLess(fx, body.index('$fi = Join-Path $repo "scripts\\fi_weekly.py"'))
        self.assertLess(fx, body.index('$script = Join-Path $repo "scripts\\evening\\evening_llm.py"'))
        self.assertLess(body.index("$ready = $true"), fx)
        step = body[body.index("# Foreign net futures flows"):body.index("# Valuation-house weekly reports")]
        code = "\n".join(x for x in step.split("\n") if not x.lstrip().startswith("#"))
        self.assertIn("if (Test-Path -LiteralPath $fx) {", code)
        self.assertNotIn("$code", code)                                         # 저녁판의 종료코드 · 오류 파일을 건드리지 않는다
        self.assertNotIn("$ErrorFile", code)
        self.assertIn('Start-Process -FilePath $py -ArgumentList ($fxArgs + @("--tidy"))', code)
        self.assertRegex(code, r"try \{[\s\S]*\} catch \{\s*\}\s*$")
        self.assertTrue(ps.isascii())

    def const(self, name, key):
        """다른 게시기의 상수 — import하지 않고 글에서 읽는다(그 모듈을 import하는 테스트를 하나로 묶어 둔 규칙)."""
        for node in ast.parse(self.read("scripts", name)).body:
            if isinstance(node, ast.Assign) and [t.id for t in node.targets if isinstance(t, ast.Name)] == [key]:
                return ast.literal_eval(node.value)
        raise KeyError(key)

    def test_publisher_files_match_the_other_publishers(self):
        self.assertEqual(set(F.OTHERS), {self.const("fi_weekly.py", "PATH"), self.const("people_push.py", "PATH")})
        for name in ("fi_weekly.py", "people_push.py"):
            self.assertEqual((F.PUSH, F.STATUS), (self.const(name, "PUSH"), self.const(name, "STATUS")), name)
        self.assertTrue(F.MESSAGE.startswith("data: "))
        src = self.read("scripts", "foreign_push.py")
        self.assertFalse(re.search(r"^\s*(import|from)\s+(people_push|fi_weekly)\b", src, flags=re.M))   # 복제 — import하지 않는다

    def test_github_side_reads_the_same_file_name(self):
        self.assertEqual(F.PATH, "data/" + km.FLOWS_FILE)
        self.assertNotIn("kasp.krx", self.read("scripts", "korea_market.py"))

    def test_ref_health_watches_the_file(self):
        import ref_health
        self.assertEqual(ref_health.LAYERS["foreign"], (km.FLOWS_FILE, 7))
        self.assertLess(F.TOUCH_DAYS, ref_health.LAYERS["foreign"][1] - 2)    # 살아 있으면 문턱에 닿지 않게


class ReadmeTest(unittest.TestCase):
    def test_readme_counts_and_section(self):
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        py_part = m.group(3).split(" / node: ")[0]
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertRegex(py_part, rf"(^| · )외국인 순매수 PC 게시 {mine}( · |$)")
        sec = readme[readme.index("**외국인 순매수는 PC 층"):]
        sec = sec[:sec.index("\n\n")]
        for word in ("foreign_push.py", "data/foreign_flows.json", "Evening-Summary.ps1", "foreign-push.log", "--no-fetch", "403"):
            self.assertIn(word, sec, word)

if __name__ == "__main__":
    unittest.main()
