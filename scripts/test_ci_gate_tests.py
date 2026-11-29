#!/usr/bin/env python3
"""아침 CI 테스트 나누기(ci_gate_tests.py) 테스트 — 모든 아침 테스트가 check(핵심) · tests(나머지) 가운데 정확히 한쪽에 있는지,
나누기가 'update 잡이 돌리는 모듈을 import하는가' 규칙과 맞는지, 워크플로가 그 목록을 제 잡에서 부르는지.

무엇을:
  1. scripts/test*.py(= discover -s scripts가 찾는 파일)가 CORE ∪ REST와 같고 겹치지 않는다 — 새 테스트 파일은 분류하지 않으면 여기서 떨어진다.
     두 목록으로 읽은 테스트 수의 합 = discover가 찾는 테스트 수.
  2. CORE의 테스트는 update 잡 모듈(daily.yml의 update 명령과 그 import 닫힘)을 import하거나 CORE_WHY에 까닭이 있다. REST의 테스트는
     그런 모듈을 하나도 import하지 않는다(있으면 CORE여야 한다 — update를 막아야 할 테스트가 배포만 막는 쪽으로 새지 않게).
     CORE_WHY의 줄은 규칙으로는 REST인 것만(낡은 예외가 남지 않게).
  3. 덫: 지어낸 폴더 · 워크플로로 import 꼴(import · from · importlib) · 닫힘 · 주석 처리한 명령이 규칙대로 갈리는지.
  4. daily.yml: check는 core, tests는 rest · node, 배포(pages_build)는 tests 성공을 요구하고 alert는 tests 실패를 메일로 올린다.
왜:  2026-11-29 감사 ci-2 — 화면 · README 테스트 하나가 그날 판정 · 기록을 통째로 막았다. 나눈 뒤에는 나누기 자체가 낡으면
     (새 fetch 테스트가 REST에 들어가는 식) 판정 코드의 테스트가 update를 막지 못하게 된다.
실행:  python -X utf8 scripts/test_ci_gate_tests.py   (또는 python -m unittest discover -s scripts). 네트워크 불필요
"""
import contextlib
import io
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ci_gate_tests as CG  # noqa: E402


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


def write(folder, name, text):
    with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


class ListTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wf = read(".github", "workflows", "daily.yml")
        cls.classes = CG.classify(cls.wf)

    def test_every_test_file_is_in_exactly_one_list(self):
        names = CG.test_file_names()
        self.assertGreaterEqual(len(names), 40)
        self.assertEqual(sorted(set(CG.CORE) - set(names)), [], "없는 파일이 목록에 있다")
        self.assertEqual(sorted(set(names) - set(CG.CORE) - set(CG.REST)), [],
                         "분류하지 않은 테스트 파일 — scripts/ci_gate_tests.py의 CORE(update 잡 모듈을 import) 또는 REST에 더한다")
        self.assertEqual(sorted(set(CG.REST) - set(names)), [], "없는 파일이 목록에 있다")
        self.assertEqual(sorted(set(CG.CORE) & set(CG.REST)), [])
        for group in (CG.CORE, CG.REST):
            self.assertEqual(list(group), sorted(set(group)))                # 겹침 없이 이름순(사람이 찾기 쉽게)
        self.assertIn("test_ci_gate_tests.py", CG.CORE)

    def test_core_imports_an_update_module_or_says_why(self):
        bad = [n for n in CG.CORE if self.classes[n][0] != "core" and n not in CG.CORE_WHY]
        self.assertEqual(bad, [], "update 잡 모듈을 import하지 않는 핵심 테스트 — REST로 옮기거나 CORE_WHY에 까닭을 적는다")
        for n in ("test_regime.py", "test_render_public.py", "test_write_status.py", "test_oil_fetch.py", "test_korea_market.py"):
            self.assertEqual(self.classes[n][0], "core", n)                   # 규칙이 망가져 모두 REST로 읽히지 않게

    def test_rest_imports_no_update_module(self):
        bad = {n: self.classes[n][1] for n in CG.REST if self.classes[n][0] != "rest"}
        self.assertEqual(bad, {}, "update 잡 모듈을 import하는 테스트가 REST에 있다 — CORE로 옮긴다(update를 막아야 한다)")

    def test_every_why_is_still_needed(self):
        self.assertEqual(sorted(set(CG.CORE_WHY) - set(CG.CORE)), [])
        stale = [n for n in CG.CORE_WHY if self.classes[n][0] == "core"]
        self.assertEqual(stale, [], "규칙만으로 핵심인 테스트의 까닭 줄 — 지운다")
        for n, why in CG.CORE_WHY.items():
            self.assertGreater(len(why), 20, n)                               # 까닭 없는 예외는 두지 않는다

    def test_update_modules_come_from_the_update_job(self):
        cmds = CG.update_commands(self.wf)
        for m in ("regime_check", "render_public", "render_charts", "write_status", "check_blind", "korea_market",
                  "korea_status", "ref_health", "timeline_build", "oil_fetch", "lp_fetch"):
            self.assertIn(m, cmds)
        mods = CG.update_modules(self.wf)
        self.assertTrue({"regime_rules", "fred_fetch"} <= mods - cmds, mods - cmds)   # 명령이 import하는 모듈(닫힘)
        for m in ("run_checks", "people_push", "notes_build", "notes_charts", "fi_weekly", "prepush_guard", "ci_gate_tests"):
            self.assertNotIn(m, mods)                                         # 갱신에서 돌지 않는 모듈

    def test_the_two_lists_load_every_discovered_test(self):
        loader = unittest.TestLoader()
        core = loader.loadTestsFromNames([n[:-3] for n in CG.CORE]).countTestCases()
        rest = loader.loadTestsFromNames([n[:-3] for n in CG.REST]).countTestCases()
        found = unittest.TestLoader().discover(HERE, top_level_dir=HERE).countTestCases()
        self.assertGreater(core, rest)
        self.assertEqual(core + rest, found)

    def test_node_list_is_the_page_parse_rule(self):
        import test_page_parse
        self.assertEqual(CG.node_names(), test_page_parse.node_test_names())
        cjs = sorted(n for n in os.listdir(HERE) if n.startswith("test_") and n.endswith(".cjs"))
        self.assertEqual(sorted(CG.node_names() + [n for n in cjs if n.startswith("test_study_")]), cjs)
        self.assertGreaterEqual(len(CG.node_names()), 18)


class TrapTest(unittest.TestCase):
    """지어낸 scripts/ 폴더와 워크플로로 — 규칙이 꼴마다 갈리는지."""

    WF = ("on: push\njobs:\n  check:\n    steps:\n      - run: python scripts/ci_gate_tests.py core\n"
          "  update:\n    steps:\n      - run: python scripts/fetch_a.py\n      # - run: python scripts/fetch_old.py\n"
          "      - run: |\n          python scripts/build_b.py --out data\n  pages_build:\n    steps:\n"
          "      - run: python scripts/page_tool.py\n")

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        files = {
            "fetch_a.py": "import shared_c\n", "build_b.py": "", "shared_c.py": "import os\n", "fetch_old.py": "",
            "page_tool.py": "import shared_c\n", "lonely.py": "",
            "test_a.py": "import fetch_a\n", "test_c.py": "from shared_c import x\n",
            "test_dyn.py": "import importlib\nM = importlib.import_module('build_b')\n",
            "test_page.py": "import page_tool, test_a\n", "test_old.py": "import fetch_old\n", "test_none.py": "import os\n",
            "helper.cjs": "", "notatest.txt": "",
        }
        for name, text in files.items():
            write(self.tmp, name, text)
        os.mkdir(os.path.join(self.tmp, "evening"))
        write(os.path.join(self.tmp, "evening"), "test_evening.py", "import fetch_a\n")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp)

    def test_commands_and_closure(self):
        self.assertEqual(CG.update_commands(self.WF), {"fetch_a", "build_b"})        # 주석 줄 · 다른 잡의 명령은 세지 않는다
        self.assertEqual(CG.update_modules(self.WF, self.tmp), {"fetch_a", "build_b", "shared_c"})

    def test_each_import_shape_is_classified(self):
        got = {n: v[0] for n, v in CG.classify(self.WF, self.tmp).items()}
        self.assertEqual(got, {"test_a.py": "core", "test_c.py": "core", "test_dyn.py": "core",
                               "test_page.py": "rest",     # 다른 테스트 모듈을 import해도 그것만으로는 핵심이 아니다
                               "test_old.py": "rest", "test_none.py": "rest"})       # 하위 폴더(evening)는 보지 않는다
        self.assertEqual(CG.classify(self.WF, self.tmp)["test_a.py"][1], ["fetch_a"])

    def test_a_new_file_shows_up(self):
        before = CG.test_file_names(self.tmp)
        write(self.tmp, "test_new.py", "")
        self.assertEqual(sorted(set(CG.test_file_names(self.tmp)) - set(before)), ["test_new.py"])


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wf = read(".github", "workflows", "daily.yml")
        cls.jobs = CG.workflow_jobs(cls.wf)

    def test_each_group_runs_in_its_job(self):
        runs = {name: re.findall(r"python scripts/ci_gate_tests\.py (\w+)", "\n".join(
                    x for x in job.split("\n") if not x.lstrip().startswith("#"))) for name, job in self.jobs.items()}
        self.assertEqual({k: v for k, v in runs.items() if v}, {"check": ["core"], "tests": ["rest", "node"]})
        self.assertNotIn("node --test", self.wf)                                  # node 목록을 워크플로에 손으로 적지 않는다
        check = self.jobs["check"]
        self.assertLess(check.index("python scripts/check_blind.py"), check.index("ci_gate_tests.py core"))   # 공개 전 검사가 먼저

    def test_tests_job_is_after_check_on_the_same_commit(self):
        t = self.jobs["tests"]
        self.assertIn("    needs: check", t.split("\n"))
        self.assertIn("    if: needs.check.outputs.skip != 'true'", t.split("\n"))
        self.assertIn("ref: ${{ needs.check.outputs.sha }}", t)
        self.assertIn("    needs: check", self.jobs["update"].split("\n"))         # update는 tests를 기다리지 않는다
        self.assertNotIn("needs.tests", self.jobs["update"])

    def test_deploy_needs_tests_and_alert_mails_its_failure(self):
        b = self.jobs["pages_build"]
        self.assertIn("    needs: [check, tests, update]", b.split("\n"))
        cond = " ".join(b[b.index("if: >-"):b.index("runs-on:")].split())
        self.assertIn("needs.check.result == 'success' && needs.tests.result == 'success' &&", cond)
        a = self.jobs["alert"]
        self.assertIn("    needs: [tests, update, pages_build, deploy]", a.split("\n"))
        cond = " ".join(a[a.index("if: >-"):a.index("runs-on:")].split())
        self.assertIn("(needs.tests.result == 'failure' || needs.pages_build.result == 'failure' ||", cond)
        self.assertIn("TESTS: ${{ needs.tests.result }}", a)
        self.assertRegex(a, r'if \[ "\$TESTS" = "failure" \]; then\n\s+echo "::error::나머지 테스트[^"]*검사 안 된 site/는 배포하지 않았다')
        self.assertLess(a.index('"$TESTS" = "failure"'), a.index('if [ "$UPDATE" != "success" ]'))   # push 실행에서도 알린다


class MainTest(unittest.TestCase):
    def test_list_shows_counts_and_reasons(self):
        lines = []
        self.assertEqual(CG.main(["list"], out=lines.append), 0)
        self.assertEqual(lines[0], f"핵심(check) {len(CG.CORE)}개 파일 · 나머지(tests) {len(CG.REST)}개 파일 · "
                                   f"node(tests) {len(CG.node_names())}개")
        self.assertIn("  core  test_check_blind.py  — " + CG.CORE_WHY["test_check_blind.py"], lines)
        self.assertIn("  rest  test_page_parse.py", lines)

    def test_node_without_node_is_unable(self):
        lines = []
        self.assertEqual(CG.main(["node"], which=lambda n: None, out=lines.append), 2)
        self.assertTrue(lines[0].startswith("::error::node가 PATH에 없다"))

    def test_node_failures_are_named(self):
        calls = []
        bad = CG.run_node(["test_a.cjs", "test_b.cjs"], "NODE", run=lambda argv, cwd: calls.append((argv, cwd)) or
                          (1 if argv[-1].endswith("test_b.cjs") else 0))
        self.assertEqual(bad, ["test_b.cjs"])
        self.assertEqual(calls, [(["NODE", "--test", "scripts/test_a.cjs"], REPO), (["NODE", "--test", "scripts/test_b.cjs"], REPO)])

    def test_summary_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "summary")
            CG.summary_line(path, CG.LABEL["core"], 12, 3.04, True)
            CG.summary_line(path, CG.LABEL["rest"], 5, 1.0, False)
            CG.summary_line(None, "x", 1, 1, True)                                 # 파일을 주지 않으면 아무것도 쓰지 않는다
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "- 핵심 Python 테스트(check): 12개 · 3.0초 · 통과\n"
                                           "- 나머지 Python 테스트(tests): 5개 · 1.0초 · 실패\n")

    def test_runner_hides_its_own_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "test_argv_probe.py", "import sys, unittest\nclass T(unittest.TestCase):\n"
                                             "    def test(self):\n        self.assertEqual(sys.argv[1:], [])\n")
            sys.path.insert(0, tmp)
            saved = sys.argv
            sys.argv = ["ci_gate_tests.py", "core", "--summary", "x"]
            try:
                with contextlib.redirect_stderr(io.StringIO()):
                    ok, count = CG.run_unittest(["test_argv_probe.py"], stream=io.StringIO())
                self.assertEqual(sys.argv, ["ci_gate_tests.py", "core", "--summary", "x"])   # 끝나면 돌려놓는다
            finally:
                sys.argv = saved
                sys.path.remove(tmp)
                sys.modules.pop("test_argv_probe", None)
        self.assertEqual((ok, count), (True, 1))


class ReadmeTest(unittest.TestCase):
    def test_readme_count_and_ci_text(self):
        readme = read("README.md")
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        py_part = m.group(3).split(" / node: ")[0]
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertRegex(py_part, rf"(^| · )CI 테스트 나누기 {mine}( · |$)")
        self.assertIn("python -X utf8 scripts/test_ci_gate_tests.py", readme)
        self.assertIn("python scripts/ci_gate_tests.py list", readme)


if __name__ == "__main__":
    unittest.main()
