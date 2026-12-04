#!/usr/bin/env python3
"""push 가드(prepush_guard.py) 테스트 — 임시 git 저장소에서 진짜 git으로 세 규칙을 보고, 생성 파일 목록이 낡지 않았는지 대조한다.

무엇을:
  - 임시 저장소(git init · 커밋 · refs/remotes/origin/main을 손으로 세움)에 훅 표준입력 꼴의 줄을 흘려 종료코드를 본다:
    main 외 ref(가지 · 태그) 거부, main 아닌 ref 지우기 통과 · main 지우기 거부, 'data:' 커밋이 PC 게시기 파일 하나만
    바꾸면 통과 · 'data:' 제목으로 data/public.json 같은 다른 생성 자료를 바꾸면 1, 목록에 없는 새 data/ 파일도 보호,
    운영자 커밋이 data/public.json · data/history/…를 바꾸면 트레일러 없이 1 · 있으면 0('---' 줄 뒤의 트레일러도), 빈 값 트레일러는 1,
    손으로 쓰는 파일(data/calendar.json)은 트레일러 없이 0, fred_fetch.py 변경 · 이름 바꾸기에 Shared-Sync 요구,
    병합 커밋(첫 부모 기준), remote_sha를 모르는 경우(origin/main으로 — 그것도 없으면 2), 표준입력 꼴 오류 2.
    진짜 스크립트를 자식 과정으로 한 번 돌려(cwd = 임시 저장소) 출력에 짧은 sha · 경로만 실리는지도 본다.
  - 목록이 맞는지: data/는 기본 보호이고 HAND · OPERATOR_BUILT만 빠진다(두 목록은 실제 추적 파일이고 겹치지 않는다).
    KNOWN_GENERATED를 두 워크플로의 봇 커밋 'git add' 줄(지금은 'git add data' — 폴더 전체), 이 저장소의 봇(github-actions)
    커밋이 바꾼 data/ 경로, 네 게시기(people_push · picks_push · fi_weekly · foreign_push)의 PATH 상수(= PUBLISHER) · 'data:' 메시지 ·
    HEAD:main refspec과 대조한다. 봇이 새 파일을 처음 커밋해도 CI check 잡이 깨지지 않게 '목록에 정확히 하나'는 요구하지 않는다.
  - .githooks/pre-push가 가드를 check_blind보다 먼저(cd 바로 뒤에) 부르는지.
왜:  가드가 PC 게시기를 막으면 매일 게시가 멈추고, 목록이 낡으면 새 생성 파일의 손편집이 표시 없이 지나간다.
실행:  python -X utf8 scripts/test_prepush_guard.py   (또는 python -m unittest discover -s scripts). 네트워크 불필요, git 필요
종료코드: unittest 규약(0 통과 / 1 실패).
"""
import ast
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import prepush_guard as G  # noqa: E402

ZERO = "0" * 40
GIT_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


class TempRepo:
    """테스트용 저장소. 원격은 refs/remotes/origin/main을 손으로 세워 흉내 낸다(네트워크 없음)."""

    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="prepush-guard-")
        self.hooks = os.path.join(self.dir, ".nohooks")
        os.makedirs(self.hooks)
        self.git("init", "-q", "-b", "main")
        for k, v in (("user.name", "guard test"), ("user.email", "guard-test@users.noreply.github.com"),
                     ("commit.gpgsign", "false"), ("core.autocrlf", "false"),
                     ("core.hooksPath", self.hooks)):       # 이 임시 저장소에는 훅이 없다(사용자 전역 훅이 끼지 않게)
            self.git("config", k, v)
        self.write("README.md", "x\n")
        self.commit("첫 커밋")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def git(self, *args):
        env = {**os.environ, **GIT_ENV}
        r = subprocess.run(["git", *args], cwd=self.dir, capture_output=True, env=env, timeout=60)
        if r.returncode != 0:
            raise AssertionError(f"git {args[0]} 실패: {r.stderr.decode('utf-8', 'replace')}")
        return r.stdout.decode("utf-8").strip()

    def write(self, path, text):
        full = os.path.join(self.dir, *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def commit(self, message, files=None):
        for path, text in (files or {}).items():
            self.write(path, text)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def head(self):
        return self.git("rev-parse", "HEAD")

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


class GuardCase(unittest.TestCase):
    def setUp(self):
        self.r = TempRepo()
        self.base = self.r.head()

    def tearDown(self):
        self.r.close()

    def guard(self, *lines):
        err = io.StringIO()
        rc = G.run("".join(ln + "\n" for ln in lines), self.r.dir, err=err)
        return rc, err.getvalue()

    def push_main(self, local=None, remote=None, ref="refs/heads/main"):
        return self.guard(f"refs/heads/main {local or self.r.head()} {ref} {remote or self.base}")


class RefRuleTest(GuardCase):
    def test_other_branch_is_refused(self):
        rc, err = self.guard(f"refs/heads/x {self.r.head()} refs/heads/x {ZERO}")
        self.assertEqual(rc, 1)
        self.assertIn("refs/heads/x", err)
        self.assertIn("규칙 1", err)

    def test_tag_and_notes_are_refused(self):
        for ref in ("refs/tags/v1", "refs/notes/commits", "refs/heads/main-old"):
            rc, _ = self.guard(f"refs/tags/v1 {self.r.head()} {ref} {ZERO}")
            self.assertEqual(rc, 1, ref)

    def test_delete_passes(self):
        self.assertEqual(self.guard(f"(delete) {ZERO} refs/heads/x {self.r.head()}")[0], 0)

    def test_deleting_main_is_refused(self):
        rc, err = self.guard(f"(delete) {ZERO} refs/heads/main {self.r.head()}")
        self.assertEqual(rc, 1)
        self.assertIn("규칙 1", err)
        self.assertIn("지우기", err)

    def test_main_with_nothing_new_passes(self):
        self.assertEqual(self.push_main(), (0, ""))

    def test_head_colon_main_shape_of_the_publishers(self):
        sha = self.r.commit("data: 2026-11-28 저녁판 AI 요약", {"data/digest_picks.json": "{}\n"})
        self.assertEqual(self.guard(f"HEAD {sha} refs/heads/main {self.base}"), (0, ""))

    def test_one_bad_line_fails_the_whole_push(self):
        rc, _ = self.guard(f"refs/heads/main {self.r.head()} refs/heads/main {self.base}",
                           f"refs/heads/x {self.r.head()} refs/heads/x {ZERO}")
        self.assertEqual(rc, 1)

    def test_malformed_stdin_is_unknown(self):
        for text in ("refs/heads/main abc refs/heads/main def", "only three fields here", "a b c d e"):
            err = io.StringIO()
            self.assertEqual(G.run(text + "\n", self.r.dir, err=err), 2, text)

    def test_empty_stdin_passes(self):
        self.assertEqual(G.run("", self.r.dir, err=io.StringIO()), 0)


class GeneratedRuleTest(GuardCase):
    def test_publisher_data_commits_pass(self):
        for path in ("data/digest_picks.json", "data/people_remarks.json", "data/fi_weekly.json", "data/foreign_flows.json"):
            self.r.commit(f"data: 2026-11-28 {path}", {path: "{\"v\": 1}\n"})
        self.assertEqual(self.push_main(), (0, ""))

    def test_operator_commit_on_public_json_needs_trailer(self):
        sha = self.r.commit("공개본 숫자 손질", {"data/public.json": "{\"ok\": true}\n"})
        rc, err = self.push_main()
        self.assertEqual(rc, 1)
        self.assertIn(sha[:10], err)
        self.assertNotIn(sha, err)                     # 짧은 sha만
        self.assertIn("data/public.json", err)
        self.assertIn("Data-Regenerated-By", err)
        self.assertIn("--amend", err)                  # 고치는 법
        self.assertIn("되돌린다", err)

    def test_trailer_lets_it_through(self):
        self.r.commit("고지 형식 변경 뒤 공개본 재생성\n\nData-Regenerated-By: scripts/render_public.py",
                      {"data/public.json": "{}\n", "data/history/2026-09-27.json": "{}\n"})
        self.assertEqual(self.push_main(), (0, ""))

    def test_trailer_key_is_case_insensitive_but_value_must_not_be_empty(self):
        self.r.commit("재생성\n\ndata-regenerated-by: scripts/ledger_build.py", {"data/ledger.json": "{}\n"})
        self.assertEqual(self.push_main()[0], 0)
        self.r.commit("재생성 2\n\nData-Regenerated-By:", {"data/ledger.json": "{\"a\": 1}\n"})
        self.assertEqual(self.push_main()[0], 1)

    def test_trailer_in_body_text_is_not_a_trailer(self):
        self.r.commit("손질\n\nData-Regenerated-By: x 라고 적으면 되나?\n\n마지막 문단은 그냥 글이다.", {"data/charts.json": "{}\n"})
        self.assertEqual(self.push_main()[0], 1)

    def test_directory_prefixes(self):
        self.r.commit("기록 손질", {"data/history/2026-01-01.json": "{}\n"})
        self.assertEqual(self.push_main()[0], 1)
        self.base = self.r.head()
        self.r.commit("판 손질", {"data/digest/2026-01-01.json": "{}\n"})
        self.assertEqual(self.push_main()[0], 1)

    def test_deleting_a_generated_file_counts(self):
        self.r.commit("data: 첫 자료", {"data/tic.json": "{}\n"})
        self.base = self.r.head()
        os.remove(os.path.join(self.r.dir, "data", "tic.json"))
        self.r.commit("tic 지움")
        self.assertEqual(self.push_main()[0], 1)

    def test_hand_managed_files_need_nothing(self):
        self.r.commit("일정 더함", {"data/calendar.json": "{}\n", "data/sources.json": "{}\n",
                                   "data/digest_overrides.json": "{}\n", "data/notes.json": "{}\n"})
        self.assertEqual(self.push_main(), (0, ""))

    def test_data_title_does_not_cover_code_changes(self):
        self.r.commit("data: 숫자와 코드", {"data/public.json": "{}\n", "scripts/render_public.py": "x\n"})
        self.assertEqual(self.push_main()[0], 1)

    def test_data_title_does_not_cover_hand_edits_of_other_generated_files(self):
        # 봇 커밋은 CI에서 이 훅 없이 올라가므로, 'data:' 예외는 PC 게시기 파일(PUBLISHER)에만 열려 있다
        sha = self.r.commit("data: 2026-11-28 저녁판 AI 요약", {"data/public.json": "{\"ok\": true, \"hand\": 1}\n",
                                                               "data/status.json": "{}\n"})
        rc, err = self.push_main()
        self.assertEqual(rc, 1)
        self.assertIn(sha[:10], err)
        self.assertIn("data/public.json", err)
        self.assertIn("data/status.json", err)
        self.base = self.r.head()
        self.r.commit("data: 게시기 파일과 다른 파일", {"data/digest_picks.json": "{\"v\": 2}\n", "data/oil.json": "{}\n"})
        rc, err = self.push_main()
        self.assertEqual(rc, 1)
        self.assertIn("data/oil.json", err)

    def test_unlisted_new_data_file_is_protected_by_default(self):
        # 목록(KNOWN_GENERATED)에 아직 없는 새 생성 파일도 손편집은 표시를 요구한다
        self.assertFalse(G.is_known_generated("data/new_card.json"))
        self.r.commit("새 카드 숫자", {"data/new_card.json": "{}\n"})
        rc, err = self.push_main()
        self.assertEqual(rc, 1)
        self.assertIn("data/new_card.json", err)

    def test_trailer_after_a_dash_line_in_the_body_is_read(self):
        # interpret-trailers는 기본으로 '---' 뒤를 패치로 보고 버린다 — --no-divider로 읽어야 한다
        self.r.commit("재생성\n\n설명\n---\n위는 구분선\n\nData-Regenerated-By: scripts/render_public.py",
                      {"data/public.json": "{\"v\": 3}\n"})
        self.assertEqual(self.push_main(), (0, ""))

    def test_every_new_commit_is_checked_not_only_the_tip(self):
        self.r.commit("손질", {"data/status.json": "{}\n"})
        self.r.commit("뒤 커밋", {"README.md": "y\n"})
        self.assertEqual(self.push_main()[0], 1)


class SharedRuleTest(GuardCase):
    def test_shared_file_needs_shared_sync(self):
        for path in G.SHARED:
            with self.subTest(path=path):
                self.base = self.r.head()
                self.r.commit(f"{path} 고침", {path: f"# {path}\n"})
                rc, err = self.push_main()
                self.assertEqual(rc, 1)
                self.assertIn("Shared-Sync", err)
                self.assertIn(path, err)

    def test_shared_sync_trailer_passes(self):
        self.r.commit("비공개 쪽과 맞춤\n\nShared-Sync: private@2026-11-28", {"scripts/fred_fetch.py": "x\n"})
        self.assertEqual(self.push_main(), (0, ""))

    def test_rename_away_counts(self):
        self.r.commit("data: 첫", {"scripts/regime_rules.py": "x\n"})
        self.base = self.r.head()
        self.r.git("mv", "scripts/regime_rules.py", "scripts/rules_old.py")
        self.r.commit("이름 바꿈")
        self.assertEqual(self.push_main()[0], 1)

    def test_data_title_is_no_exemption(self):
        self.r.commit("data: 몰래", {"scripts/test_shared_files.py": "x\n"})
        self.assertEqual(self.push_main()[0], 1)

    def test_both_trailers_both_rules(self):
        self.r.commit("둘 다\n\nData-Regenerated-By: scripts/regime_check.py", {"scripts/fred_fetch.py": "x\n", "data/public.json": "{}\n"})
        rc, err = self.push_main()
        self.assertEqual(rc, 1)
        self.assertIn("Shared-Sync", err)
        self.assertNotIn("생성 자료", err)


class MergeAndRangeTest(GuardCase):
    def side_branch(self, files, message):
        self.r.git("checkout", "-q", "-b", "side")
        self.r.commit(message, files)
        self.r.git("checkout", "-q", "main")
        self.r.commit("main 쪽", {"other.txt": "m\n"})

    def merge(self, message):
        self.r.git("merge", "-q", "--no-ff", "side", "-m", message)
        return self.r.head()

    def test_merge_is_judged_against_first_parent(self):
        self.side_branch({"data/public.json": "{}\n"}, "재생성\n\nData-Regenerated-By: scripts/render_public.py")
        sha = self.merge("side 합침")
        rc, err = self.push_main()
        self.assertEqual(rc, 1)                       # 첫 부모와 견주면 병합이 public.json을 들여온다
        self.assertIn(sha[:10], err)
        self.assertEqual(err.count("'Data-Regenerated-By:' 트레일러가 없다"), 1)   # 옆 가지 커밋은 트레일러가 있어 지나간다

    def test_merge_with_trailer_passes(self):
        self.side_branch({"data/public.json": "{}\n"}, "재생성\n\nData-Regenerated-By: scripts/render_public.py")
        self.merge("side 합침\n\nData-Regenerated-By: scripts/render_public.py")
        self.assertEqual(self.push_main(), (0, ""))

    def test_side_commit_without_trailer_is_caught_even_if_merge_has_one(self):
        self.side_branch({"data/public.json": "{}\n"}, "손질")
        self.merge("합침\n\nData-Regenerated-By: scripts/render_public.py")
        self.assertEqual(self.push_main()[0], 1)

    def test_merge_of_code_only_passes(self):
        self.side_branch({"scripts/oil_fetch.py": "x\n"}, "코드")
        self.merge("합침")
        self.assertEqual(self.push_main(), (0, ""))

    def test_unknown_remote_sha_falls_back_to_origin_main(self):
        self.r.commit("손질", {"data/public.json": "{}\n"})
        rc, _ = self.push_main(remote="1" * 40)
        self.assertEqual(rc, 1)
        self.r.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertEqual(self.push_main(remote="1" * 40), (0, ""))

    def test_new_main_on_remote_uses_origin_main(self):
        self.r.commit("손질", {"data/public.json": "{}\n"})
        self.assertEqual(self.push_main(remote=ZERO)[0], 1)

    def test_no_base_at_all_is_unknown(self):
        self.r.commit("코드", {"a.txt": "a\n"})
        self.r.git("update-ref", "-d", "refs/remotes/origin/main")
        rc, err = self.push_main(remote="1" * 40)
        self.assertEqual(rc, 2)
        self.assertIn("검사 불가", err)

    def test_unknown_local_sha_is_unknown(self):
        self.assertEqual(self.push_main(local="2" * 40)[0], 2)


class ScriptTest(GuardCase):
    def run_script(self, text):
        r = subprocess.run([sys.executable, os.path.join(HERE, "prepush_guard.py")], cwd=self.r.dir,
                           input=text.encode("utf-8"), capture_output=True, timeout=60)
        return r.returncode, r.stderr.decode("utf-8")

    def test_real_script_exit_codes_and_output(self):
        sha = self.r.commit("손질", {"data/public.json": "{}\n"})
        rc, err = self.run_script(f"refs/heads/main {sha} refs/heads/main {self.base}\n")
        self.assertEqual(rc, 1)
        self.assertIn(sha[:10], err)
        self.assertNotIn(self.r.dir, err)
        self.assertEqual(self.run_script(f"refs/heads/x {sha} refs/heads/x {ZERO}\n")[0], 1)
        self.assertEqual(self.run_script(f"(delete) {ZERO} refs/heads/x {sha}\n")[0], 0)
        self.assertEqual(self.run_script("garbage\n")[0], 2)


def bot_paths():
    """이 저장소의 봇(github-actions) 커밋이 바꾼 data/ 경로. git이 없거나 기록이 없으면 None."""
    try:
        r = subprocess.run(["git", "-c", "core.quotePath=false", "log", "--author=github-actions", "--no-renames",
                            "--diff-merges=first-parent", "--name-only", "--format=", "--", "data"],
                           cwd=REPO, capture_output=True, timeout=120)
    except OSError:
        return None
    if r.returncode != 0:
        return None
    paths = {ln for ln in r.stdout.decode("utf-8").splitlines() if ln.strip()}
    return paths or None


def tracked_data():
    r = subprocess.run(["git", "-c", "core.quotePath=false", "ls-files", "-z", "--", "data"], cwd=REPO,
                       capture_output=True, timeout=60, check=True)
    return {p for p in r.stdout.decode("utf-8").split("\0") if p}


def const(path, name):
    """모듈의 최상위 대입 name = <글자 상수 또는 튜플>의 값(ast로 — import하지 않는다)."""
    tree = ast.parse(read(*path.split("/")))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return node.value
    raise AssertionError(f"{path}에 {name} 없음")


class GeneratedListTest(unittest.TestCase):
    def test_workflow_bot_commit_adds_are_covered(self):
        for wf in ("daily.yml", "evening.yml"):
            adds = re.findall(r"^\s*git add (.+)$", read(".github", "workflows", wf), flags=re.M)
            self.assertTrue(adds, f"{wf}에 봇 커밋의 git add 줄이 없다")
            for line in adds:
                for arg in line.split():
                    arg = arg.strip("'\"").rstrip("/")
                    if arg == "data":
                        continue                             # 폴더 전체 — 아래 test_every_tracked_data_file_is_classified가 본다
                    self.assertTrue(arg.startswith("data/") and G.is_known_generated(arg),
                                    f"{wf}의 git add {arg}가 KNOWN_GENERATED에 없다 — prepush_guard.py의 KNOWN_GENERATED를 고칠 것")

    def test_data_is_protected_by_default_and_the_lists_are_consistent(self):
        # 봇 커밋이 'git add data'(폴더 전체)라 data/는 기본 보호다 — HAND · OPERATOR_BUILT만 빠진다.
        # 이 테스트는 CI check 잡(아침 갱신의 앞 관문)에서도 돈다: 봇이 새 파일을 처음 커밋해도 깨지지 않게
        # '목록에 정확히 하나'가 아니라 '보호되거나 명시적으로 빠졌다'를 본다
        loose = set(G.HAND) | set(G.OPERATOR_BUILT)
        tracked = tracked_data()
        for path in sorted(tracked):
            self.assertEqual(G.is_generated(path), path not in loose, path)
        self.assertEqual(len(loose), len(G.HAND) + len(G.OPERATOR_BUILT))          # 두 목록이 겹치지 않는다
        for path in sorted(loose):
            self.assertIn(path, tracked, f"{path}가 data/에 없다 — 목록의 오타이거나 낡은 이름")
            self.assertFalse(G.is_known_generated(path), path)
            self.assertFalse(G.is_generated(path), path)
        for g in G.KNOWN_GENERATED:
            self.assertTrue(g.startswith("data/") and G.is_generated(g.rstrip("/") + ("/x.json" if g.endswith("/") else "")), g)
        for path in ("data/new_card.json", "data/history/2099-01-01.json", "data/sub/x.json"):
            self.assertTrue(G.is_generated(path), path)
        for path in ("scripts/oil_fetch.py", "README.md", "database.json", "notes/data/x.json"):
            self.assertFalse(G.is_generated(path), path)

    def test_bot_history_is_covered_and_never_touches_hand_files(self):
        paths = bot_paths()
        if paths is None:
            self.skipTest("이 사본에 봇 커밋 기록이 없다(얕은 클론 · git 없음)")
        for p in sorted(paths):
            self.assertTrue(G.is_generated(p), f"봇 커밋이 바꾼 {p}가 보호되지 않는다")
            self.assertNotIn(p, G.HAND + G.OPERATOR_BUILT,
                             f"봇 커밋이 손 관리 파일 {p}를 바꿨다 — HAND · OPERATOR_BUILT에서 빼고 KNOWN_GENERATED에 넣을 것")

    def test_publisher_constants(self):
        files = {"scripts/people_push.py": const("scripts/people_push.py", "PATH").value,
                 "scripts/fi_weekly.py": const("scripts/fi_weekly.py", "PATH").value,
                 "scripts/foreign_push.py": const("scripts/foreign_push.py", "PATH").value}
        picks = const("scripts/evening/picks_push.py", "PATH")
        self.assertEqual(ast.unparse(picks), "'data/' + K.FILE")
        files["scripts/evening/picks_push.py"] = "data/" + const("scripts/evening/digest_picks.py", "FILE").value
        self.assertEqual(sorted(files.values()), ["data/digest_picks.json", "data/fi_weekly.json", "data/foreign_flows.json",
                                                 "data/people_remarks.json"])
        self.assertEqual(sorted(files.values()), sorted(G.PUBLISHER))             # 'data:' 예외가 열린 파일 = 네 게시기의 PATH
        for script, path in files.items():
            with self.subTest(script=script):
                self.assertTrue(G.is_known_generated(path) and G.is_generated(path), f"{script}의 PATH {path}가 KNOWN_GENERATED에 없다")
                push = ast.literal_eval(const(script, "PUSH"))
                self.assertEqual(push[-3:], ("push", "origin", "HEAD:main"))      # 규칙 1: main으로만
                self.assertTrue(ast.literal_eval(const(script, "MESSAGE")).startswith(G.DATA_PREFIX))   # 규칙 2의 예외 꼴

    def test_new_card_outputs_are_generated(self):
        daily = read(".github", "workflows", "daily.yml")
        for name in ("tic", "macro"):
            self.assertIn(f"python scripts/{name}_fetch.py", daily)
            self.assertIn(f"{name}.json", read("scripts", f"{name}_fetch.py"))
            self.assertTrue(G.is_known_generated(f"data/{name}.json"))

    def test_hand_files_have_no_writer_in_the_workflows(self):
        for wf in ("daily.yml", "evening.yml"):
            text = read(".github", "workflows", wf)
            for path in G.HAND:
                self.assertNotRegex(text, rf"(>|--out\s+){re.escape(path)}", f"{wf}가 {path}에 쓴다")


class HookFileTest(unittest.TestCase):
    def test_guard_runs_first(self):
        text = read(".githooks", "pre-push")
        self.assertTrue(text.startswith("#!/bin/sh\n"))
        lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
        self.assertTrue(lines[0].startswith("cd "), lines[0])
        self.assertTrue(lines[1].startswith("python scripts/prepush_guard.py || {"), lines[1])   # cd 바로 뒤 — 표준입력을 이것이 받는다
        self.assertTrue(lines[1].endswith("exit 1; }"), lines[1])
        self.assertLess(text.index("scripts/prepush_guard.py"), text.index("scripts/check_blind.py"))
        for later in ("scripts/check_blind.py", "scripts/test_site_origin.py", "scripts/test_page_parse.py"):
            self.assertIn(f"python {later} ||", text)

    def test_hook_is_lf(self):
        with open(os.path.join(REPO, ".githooks", "pre-push"), "rb") as f:
            self.assertNotIn(b"\r\n", f.read())


class ReadmeTest(unittest.TestCase):
    def test_readme_counts_and_mentions(self):
        readme = read("README.md")
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        py_part = m.group(3).split(" / node: ")[0]
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertIn(f" · push 가드 {mine} · ", py_part)
        self.assertIn("python -X utf8 scripts/test_prepush_guard.py", readme)
        safety = readme[readme.index("## 공개 범위와 안전장치"):readme.index("## 검증")]
        for word in ("scripts/prepush_guard.py", G.TRAILER_DATA, G.TRAILER_SHARED):
            self.assertIn(word, safety)


if __name__ == "__main__":
    unittest.main(verbosity=1)
