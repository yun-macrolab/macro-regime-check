#!/usr/bin/env python3
"""push 전 관문(run_checks.py) 테스트 — 관문 고르기, CI 명령과의 대조, 검사어 위치 찾기, 종료코드 합치기, 출력에 검사어가 없는지.

무엇을:  git과 자식 과정은 가짜 실행기(FakeRunner)로 바꿔 끼운다 — 네트워크·git 원격·진짜 검사어(.blind_patterns) 없이 돈다.
         검사어는 지어낸 낱말(FAKE)만 쓴다. 워크플로 원문(.github/workflows)과 저녁 테스트 원문은 읽기만 한다.
왜:      관문을 덜 고르면 CI에서만 떨어지는 push가 나가고, 검사어가 화면에 찍히면 그 자체가 노출이다.
실행:    python -X utf8 scripts/test_run_checks.py   (또는 python -m unittest discover -s scripts)
종료코드: unittest 규약(0 통과 / 1 실패).
"""
import io
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import run_checks as RC  # noqa: E402
import test_page_parse  # noqa: E402

FAKE = "가짜검사어\nfakeblindword\n"          # 지어낸 검사어 — 진짜 목록과 무관
DEV = os.path.normpath("/fake/dev")
WT = os.path.normpath("/fake/worktrees/wt1")


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


class FakeRunner:
    """git 응답·파일·자식 종료코드를 정해 두는 실행기. 부른 자식은 calls에 (argv, cwd, env)로 남는다."""

    def __init__(self, top=DEV, common=".git", files=None, base=True, diff=(), dirty=(), new=(), rc=None, git_fail=()):
        self.repo, self.top, self.common = top, top, common
        self.files = {os.path.normpath(k): v for k, v in (files or {}).items()}
        self.base, self.diff, self.dirty, self.new = base, diff, dirty, new
        self.rc = rc or (lambda argv: 0)
        self.git_fail = set(git_fail)
        self.calls, self.git_calls = [], []

    def run(self, argv, cwd, env):
        self.calls.append((tuple(argv), cwd, dict(env)))
        return self.rc(tuple(argv))

    def git(self, *args):
        self.git_calls.append(args)
        if args[0] in self.git_fail:
            return 128, b""
        z = lambda names: b"".join(n.encode("utf-8") + b"\x00" for n in names)
        if args[:2] == ("rev-parse", "--show-toplevel"):
            return 0, self.top.replace("\\", "/").encode() + b"\n"
        if args[:2] == ("rev-parse", "--git-common-dir"):
            return 0, self.common.encode() + b"\n"
        if args[:2] == ("rev-parse", "--verify"):
            return (0, b"abc\n") if self.base else (1, b"")
        if args[0] == "diff":
            return 0, z(self.diff if args[-1].endswith("...HEAD") else self.dirty)
        if args[0] == "ls-files":
            return 0, z(self.new)
        raise AssertionError(f"예상하지 못한 git 호출: {args}")

    def read_bytes(self, path):
        return self.files.get(os.path.normpath(path))


def worktree_runner(**kw):
    """개발 사본에만 검사어 파일이 있는 worktree."""
    return FakeRunner(top=WT, common=os.path.join(DEV, ".git").replace("\\", "/"),
                      files={os.path.join(DEV, RC.PATTERN_FILE): FAKE.encode("utf-8")}, **kw)


def go(argv, runner, environ=None, node="/usr/bin/node", names=("test_a.cjs", "test_b.cjs")):
    lines = []
    t = iter(range(0, 10000, 2))
    rc = RC.main(argv, runner=runner, environ={} if environ is None else environ, which=lambda n: node,
                 out=lambda s="": lines.append(str(s)), clock=lambda: next(t), python="PY", names=list(names))
    return rc, "\n".join(lines)


def kinds(runner):
    """부른 자식을 종류 이름으로."""
    out = []
    for argv, _, _ in runner.calls:
        s = " ".join(argv)
        out.append("blind" if s.endswith("check_blind.py") else "morning" if s.endswith("-s scripts")
                   else "evening" if s.endswith("-s scripts/evening") else "node" if argv[0].endswith("node")
                   else "realdata" if "RealDataTest" in s or "PublishedTest" in s else s)
    return out


class GateRuleTest(unittest.TestCase):
    def test_paths_pick_the_expected_gates(self):
        both, m, e = {RC.MORNING, RC.EVENING}, {RC.MORNING}, {RC.EVENING}
        cases = {
            "scripts/oil_fetch.py": m, "scripts/test_oil_render.cjs": m, "notes/2026-11.md": m, ".githooks/pre-push": m,
            "requirements.txt": m,
            "scripts/evening/evening_dom.cjs": e,                              # 아침 테스트가 읽지 않는 저녁 파일
            "scripts/evening/digest_build.py": both,                           # 아침 테스트가 import 검사로 훑는다
            "scripts/evening/Evening-Summary.ps1": both,                       # test_fi_weekly가 읽는다
            ".github/workflows/evening.yml": both, ".github/workflows/daily.yml": both,
            "site/evening.js": both, "site/index.html": both, "site/study/app.js": both,
            "data/sources.json": both, "data/calendar.json": both, "data/oil.json": both,
            "README.md": both, ".gitignore": both, "LICENSE": both, "new_top_level.txt": both,   # 판단이 서지 않는 것
            "scripts/test_site_origin.py": both, "scripts/test_study_site.py": both, "scripts/study_fakes.cjs": both,
            "scripts/check_blind.py": both, "scripts/test_digest_new.py": both, "notes/log.jsonl": both,
            "scripts/ci_gate_tests.py": both, "scripts/test_ci_gate_tests.py": m,   # 아침 CI 목록은 저녁 워크플로 테스트도 읽는다
            "scripts\\evening\\evening_dom.cjs": e,                            # 역슬래시도 같은 경로
        }
        for path, want in cases.items():
            self.assertEqual(RC.gates_for(path), want, path)

    def test_pick_gates(self):
        self.assertEqual(RC.pick_gates([], True, False)[0], set())
        self.assertEqual(RC.pick_gates(["scripts/evening/evening_dom.cjs"], True, False)[0], {RC.EVENING})
        self.assertEqual(RC.pick_gates(["scripts/oil_fetch.py"], True, False)[0], {RC.MORNING})
        self.assertEqual(RC.pick_gates(["scripts/evening/evening_dom.cjs", "scripts/oil_fetch.py"], True, False)[0],
                         {RC.MORNING, RC.EVENING})
        self.assertEqual(RC.pick_gates([], False, False)[0], {RC.MORNING, RC.EVENING})   # base를 모르면 둘 다
        self.assertEqual(RC.pick_gates([], True, True)[0], {RC.MORNING, RC.EVENING})     # --all

    def test_every_outside_path_the_evening_tests_read_picks_the_evening_gate(self):
        """저녁 코드 원문에서 저장소 꼭대기 기준으로 여는 경로를 모두 꺼내, 그 경로(폴더면 그 아래 파일)가 저녁 관문을 부르는지."""
        tops = set()
        folder = os.path.join(HERE, "evening")
        for name in os.listdir(folder):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                src = f.read()
            for args in re.findall(r"(?:join\((?:S\.)?REPO|\bread\()((?:,? *\"[^\"]+\")+)", src):
                tops.add("/".join(re.findall(r"\"([^\"]+)\"", args)))
            if "S.DATA" in src:
                tops.add("data")
        self.assertTrue({"site", "data", ".github/workflows/daily.yml", "README.md", "scripts"} <= tops, tops)   # 꺼내기가 망가지지 않았다
        probes = {"scripts": "scripts/test_digest_new.py"}       # test_evening_workflow가 scripts/에서 test_digest_*를 찾는다(없어야 한다)
        for top in tops:
            if top.split("/")[0] == ".work":                     # git이 보지 않는 작업 폴더 — 바뀐 파일로 잡히지 않는다
                continue
            last = top.rsplit("/", 1)[-1].lstrip(".")
            probe = probes.get(top, top if "." in last else top + "/x.json")
            self.assertIn(RC.EVENING, RC.gates_for(probe), top)
        # 저녁 묶음이 싣는 아침 쪽 테스트(test_site_gate)
        for mod in re.findall(r"^from (test_\w+) import \*", read("scripts", "evening", "test_site_gate.py"), re.M):
            self.assertIn(RC.EVENING, RC.gates_for(f"scripts/{mod}.py"), mod)


class ChangedFilesTest(unittest.TestCase):
    def test_union_of_base_diff_uncommitted_and_new(self):
        r = FakeRunner(diff=["scripts/a.py", "site/b.js"], dirty=["scripts/a.py", "README.md"], new=["scripts/c.py"])
        self.assertEqual(RC.changed_files(r, "origin/main"), (["README.md", "scripts/a.py", "scripts/c.py", "site/b.js"], True))
        self.assertIn(("diff", "-z", "--name-only", "--no-renames", "origin/main...HEAD"), r.git_calls)

    def test_missing_base_skips_the_base_diff(self):
        r = FakeRunner(base=False, diff=["never.py"], dirty=["scripts/a.py"])
        self.assertEqual(RC.changed_files(r, "origin/main"), (["scripts/a.py"], False))
        self.assertFalse([c for c in r.git_calls if c[-1].endswith("...HEAD")])

    def test_git_failure_is_unable(self):
        with self.assertRaises(RC.Unable):
            RC.changed_files(FakeRunner(git_fail={"ls-files"}), "origin/main")


class CommandMirrorTest(unittest.TestCase):
    """이 명령이 돌리는 것 = CI가 돌리는 것."""

    def steps(self, gates, realdata=True):
        return RC.plan(gates, realdata, {}, "PY", "NODE", repo=REPO)

    def test_node_list_is_node_test_names(self):
        node = [s for s in self.steps({RC.MORNING}) if s.name.startswith("아침 node")][0]
        names = test_page_parse.node_test_names()
        self.assertEqual([c for c in node.cmds], [("NODE", "--test", "scripts/" + n) for n in names])
        self.assertGreaterEqual(len(names), 18)
        self.assertEqual(test_page_parse.missing_in_node_job(read(".github", "workflows", "daily.yml"), names), [])

    def test_unit_commands_are_the_check_jobs(self):
        """아침: CI는 check(핵심) · tests(나머지 + node)로 나눠 돌고(2026-11-29), 이 명령은 discover 전체 — 두 목록의 합이 discover가
        찾는 파일 전부인지는 test_ci_gate_tests가 본다. 저녁: check 잡의 discover 그대로."""
        import ci_gate_tests as CG
        daily, evening = read(".github", "workflows", "daily.yml"), read(".github", "workflows", "evening.yml")
        djobs = CG.workflow_jobs(daily)
        dcheck, dtests, echeck = djobs["check"], djobs["tests"], evening[evening.index("\n  check:"):evening.index("\n  collect:")]
        self.assertEqual(RC.MORNING_UNIT, ("-m", "unittest", "discover", "-s", "scripts"))
        self.assertRegex(dcheck, r'\n        run: python scripts/ci_gate_tests\.py core --summary "\$GITHUB_STEP_SUMMARY"\n')
        for what in ("rest", "node"):
            self.assertRegex(dtests, rf'\n        run: python scripts/ci_gate_tests\.py {what} --summary "\$GITHUB_STEP_SUMMARY"\n')
            self.assertNotIn(f"ci_gate_tests.py {what}", dcheck)
        self.assertNotIn("ci_gate_tests.py core", dtests)
        self.assertNotIn("unittest discover", daily)                              # 아침 CI는 목록으로만 돈다
        self.assertRegex(echeck, r"python " + re.escape(" ".join(RC.EVENING_UNIT)) + r"\n")
        for job in (dcheck, dtests, echeck):
            self.assertIn(f'{RC.SKIP}: "1"', job)
        for job in (dcheck, echeck):
            self.assertRegex(job, r"\n +(run: )?python scripts/check_blind\.py( \|\| rc=\$\?)?\n")
        self.assertNotIn("check_blind", dtests)                                  # tests 잡에는 검사어를 넘기지 않는다
        self.assertNotIn("secrets.", dtests)

    def test_morning_row_notes_the_ci_split(self):
        import ci_gate_tests as CG
        (step,) = [s for s in self.steps({RC.MORNING}, realdata=False) if s.name == "아침 Python 단위 테스트"]
        self.assertEqual(step.note, f"CI: check=핵심 {len(CG.CORE)} · tests=나머지 {len(CG.REST)}(파일 수 — scripts/ci_gate_tests.py)")
        self.assertEqual([s.note for s in self.steps({RC.EVENING})], ["", ""])

    def test_realdata_commands_are_the_warning_steps(self):
        for gate, wf in ((RC.MORNING, "daily.yml"), (RC.EVENING, "evening.yml")):
            text = read(".github", "workflows", wf)
            step = text[text.index("name: 실자료 테스트(커밋 뒤 — 실패하면 메일)"):][:900]   # 2026-11-29부터 실패하면 alert가 메일(공개는 막지 않음)
            cwd, tests = RC.REALDATA[gate]
            self.assertIn(f"working-directory: {cwd}\n", step, wf)
            self.assertIn("python -m unittest " + " ".join(tests) + ";", step, wf)

    def test_environments_match_ci(self):
        env = {"PATH": "x", RC.ENV: "secret", RC.SKIP: "0"}
        steps = RC.plan({RC.MORNING, RC.EVENING}, True, env, "PY", "NODE", repo=REPO, names=["test_a.cjs"])
        self.assertEqual([s.kind for s in steps], ["gate", "gate", "gate", "realdata", "realdata"])
        for s in steps:
            self.assertNotIn(RC.ENV, s.env)                                    # 검사어는 공개 전 검사 자식에게만
            self.assertEqual(s.env.get(RC.SKIP), "1" if s.kind == "gate" else None)
            self.assertEqual(s.env["PATH"], "x")
            for c in s.cmds:
                if c[0] == "PY":
                    self.assertEqual(c[1:3], ("-X", "utf8"))
        self.assertEqual(steps[3].cwd, os.path.join(REPO, "scripts"))
        self.assertEqual(steps[4].cwd, os.path.join(REPO, "scripts", "evening"))
        self.assertFalse([s for s in RC.plan({RC.MORNING}, False, env, "PY", "NODE", names=[]) if s.kind == "realdata"])


class PatternLocationTest(unittest.TestCase):
    def test_worktree_borrows_the_dev_copy_file_through_the_environment(self):
        source, extra, text = RC.find_patterns(worktree_runner(), {})
        self.assertIn("개발 사본", source)
        self.assertEqual(extra, {RC.ENV: FAKE})
        self.assertEqual(text, FAKE)
        self.assertNotIn(FAKE.split()[0], source)

    def test_file_in_the_work_tree_is_left_to_check_blind(self):
        r = FakeRunner(files={os.path.join(DEV, RC.PATTERN_FILE): FAKE.encode()})
        self.assertEqual(RC.find_patterns(r, {})[:2], ("작업 트리의 .blind_patterns", {}))

    def test_environment_wins_and_is_not_copied(self):
        source, extra, _ = RC.find_patterns(worktree_runner(), {RC.ENV: FAKE})
        self.assertEqual((source, extra), ("환경 변수 BLIND_PATTERNS", {}))

    def test_nowhere_is_unable(self):
        with self.assertRaises(RC.Unable):
            RC.find_patterns(FakeRunner(), {})                                     # 개발 사본 자신에 파일이 없다
        with self.assertRaises(RC.Unable):
            RC.find_patterns(FakeRunner(top=WT, common=DEV + "/.git"), {})          # worktree이고 개발 사본에도 없다
        with self.assertRaises(RC.Unable):
            RC.find_patterns(FakeRunner(top=WT, common=DEV + "/.git",
                                        files={os.path.join(DEV, RC.PATTERN_FILE): "가".encode("utf-16")}), {})
        with self.assertRaises(RC.Unable):
            RC.find_patterns(FakeRunner(git_fail={"rev-parse"}), {})

    def test_masker_hides_names_with_a_pattern(self):
        name = RC.masker(FAKE)
        self.assertEqual(name("scripts/oil_fetch.py"), "scripts/oil_fetch.py")
        self.assertEqual(name("notes/FakeBlindWord.md"), RC.CB.MASK)
        self.assertIsNone(RC.masker(None))


class CombineTest(unittest.TestCase):
    def test_exit_codes(self):
        r = lambda *states: [("x", s, 1.0) for s in states]
        self.assertEqual(RC.combine(r(RC.PASS, RC.PASS)), 0)
        self.assertEqual(RC.combine(r(RC.PASS, RC.WARN, RC.SKIPPED)), 0)          # 실자료 경고는 넣지 않는다
        self.assertEqual(RC.combine(r(RC.PASS, RC.FAIL, RC.UNABLE)), 1)
        self.assertEqual(RC.combine(r(RC.PASS, RC.UNABLE)), 2)
        self.assertEqual([RC.blind_state(c) for c in (0, 1, 2, 3, -1073741819)],
                         [RC.PASS, RC.FAIL, RC.UNABLE, RC.UNABLE, RC.UNABLE])   # 0·1 밖은 비정상 종료 — 검사 불가


class MainTest(unittest.TestCase):
    def test_worktree_full_run(self):
        r = worktree_runner(diff=["scripts/oil_fetch.py", "notes/fakeblindword.md"], dirty=["scripts/evening/evening_dom.cjs"])
        rc, out = go([], r, environ={"PATH": "p"})
        self.assertEqual(rc, 0, out)
        self.assertEqual(kinds(r), ["blind", "morning", "node", "node", "evening", "realdata", "realdata"])
        blind_env = r.calls[0][2]
        self.assertEqual(blind_env[RC.ENV], FAKE)                                 # 개발 사본의 검사어는 이 자식에게만
        self.assertEqual(r.calls[0][0], ("PY", "-X", "utf8", os.path.join("scripts", "check_blind.py")))
        for argv, cwd, env in r.calls[1:]:
            self.assertNotIn(RC.ENV, env)
        for word in FAKE.split():
            self.assertNotIn(word.casefold(), out.casefold())                     # 화면에 검사어가 없다 — 파일 이름도 가렸다
        self.assertIn(RC.CB.MASK, out)
        self.assertIn("통과 (종료코드 0)", out)

    def test_no_changes_runs_only_the_blind_check(self):
        r = worktree_runner()
        rc, out = go([], r)
        self.assertEqual((rc, kinds(r)), (0, ["blind"]))
        self.assertIn("바뀐 것이 없다", out)

    def test_all_runs_both(self):
        r = worktree_runner()
        rc, _ = go(["--all", "--no-realdata"], r)
        self.assertEqual((rc, kinds(r)), (0, ["blind", "morning", "node", "node", "evening"]))

    def test_evening_only_change(self):
        r = worktree_runner(new=["scripts/evening/evening_dom.cjs"])
        rc, _ = go(["--no-realdata"], r)
        self.assertEqual((rc, kinds(r)), (0, ["blind", "evening"]))

    def test_blind_failure_stops_before_the_gates(self):
        for code, want, state in ((1, 1, RC.FAIL), (2, 2, RC.UNABLE), (3, 2, RC.UNABLE), (-1073741819, 2, RC.UNABLE)):
            r = worktree_runner(diff=["scripts/a.py"], rc=lambda argv, c=code: c if argv[-1].endswith("check_blind.py") else 0)
            rc, out = go([], r)
            self.assertEqual((rc, kinds(r)), (want, ["blind"]), out)
            self.assertIn(RC.SKIPPED, out)
            row = next(l for l in out[out.index("── 결과"):].splitlines() if l.startswith("공개 전 검사"))
            other = RC.UNABLE if state == RC.FAIL else RC.FAIL
            self.assertIn(state, row)                                             # 표와 종료코드가 같은 말을 한다
            self.assertNotIn(other, row)

    def test_no_patterns_is_unable_and_runs_nothing(self):
        r = FakeRunner(diff=["scripts/a.py"])
        rc, out = go([], r)
        self.assertEqual((rc, r.calls), (2, []))
        self.assertIn("검사어 없음", out)

    def test_no_node_is_unable(self):
        r = worktree_runner(diff=["scripts/a.py"])
        rc, out = go([], r, node=None)
        self.assertEqual((rc, kinds(r)), (2, ["blind"]))
        self.assertIn("node", out)

    def test_gate_failure_is_one_and_names_the_node_file(self):
        r = worktree_runner(diff=["scripts/a.py"], rc=lambda argv: 1 if argv[-1] == "scripts/test_b.cjs" else 0)
        rc, out = go(["--no-realdata"], r)
        self.assertEqual(rc, 1)
        self.assertIn("test_b.cjs", out)
        self.assertEqual(kinds(r), ["blind", "morning", "node", "node"])         # 하나가 떨어져도 나머지는 돈다

    def test_realdata_failure_is_only_a_warning(self):
        r = worktree_runner(diff=["scripts/a.py"], rc=lambda argv: 1 if "test_ledger_build.RealDataTest" in argv else 0)
        rc, out = go([], r)
        self.assertEqual(rc, 0)
        self.assertIn(RC.WARN, out)
        self.assertEqual(kinds(r)[-1], "realdata")
        self.assertNotIn(RC.SKIP, r.calls[-1][2])

    def test_list_runs_nothing(self):
        r = worktree_runner(diff=["scripts/a.py"])
        rc, out = go(["--list"], r)
        self.assertEqual((rc, r.calls), (0, []))
        self.assertIn("check_blind.py", out)
        self.assertIn("discover -s scripts", out)
        r = FakeRunner(diff=["scripts/a.py"])                                    # 검사어가 없어도 계획은 끝까지 보여 준다
        rc, out = go(["--list"], r)
        self.assertEqual((rc, r.calls), (0, []))
        self.assertTrue(out.splitlines()[0].startswith("공개 전 검사: 검사 불가가 된다"), out)
        self.assertIn("discover -s scripts", out)
        self.assertIn("아침 관문 — (이름은 싣지 않는다)", out)                  # 가릴 수 없으니 이름은 싣지 않는다
        self.assertNotIn("scripts/a.py", out)
        self.assertNotIn("검사어는", out)

    def test_missing_base_runs_both(self):
        r = worktree_runner(base=False)
        rc, out = go(["--no-realdata", "--base", "origin/nope"], r)
        self.assertEqual((rc, kinds(r)), (0, ["blind", "morning", "node", "node", "evening"]))
        self.assertIn("base를 찾지 못했다", out)

    def test_table_lists_every_step(self):
        r = worktree_runner(diff=["README.md"])
        _, out = go([], r)
        tail = out[out.index("── 결과"):]
        for name in ("공개 전 검사", "아침 Python 단위 테스트", "아침 node 테스트 2개", "저녁 테스트", "아침 실자료 테스트(경고만)",
                     "저녁 실자료 테스트(경고만)"):
            self.assertIn(name, tail)
        self.assertRegex(tail, r"\d+\.\d초")
        row = next(l for l in tail.splitlines() if l.startswith("아침 Python 단위 테스트"))
        self.assertRegex(row, r"통과 +\d+\.\d초  — CI: check=핵심 \d+ · tests=나머지 \d+\(파일 수")   # CI의 두 잡 나누기


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    unittest.main()
