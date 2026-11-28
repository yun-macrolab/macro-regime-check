#!/usr/bin/env python3
"""Claude Code 가드(claude_guard.py) 테스트 — 막을 명령은 막고(종료코드 2 · 표준오류에 규칙과 대신 할 일), 읽기 명령은 지나가는가.

무엇을:  훅이 받는 꼴 그대로 JSON을 표준입력으로 넣어 진짜 스크립트를 자식 과정으로 돌린다(종료코드 · 표준오류).
         막는 예: --no-verify, git commit -n(묶음 안의 n 포함), core.hooksPath 바꾸기(git config · git -c · 환경 변수 주입),
         보호 파일 셋에 쓰기(리디렉션 · sed -i · tee · mv · cp · rm · git checkout -- · git restore · Set-Content · Out-File …),
         edit 모드의 보호 파일 경로(절대 · 상대 · 역슬래시 · .. · worktree), 읽지 못한 입력(fail-closed).
         지나가는 예: git log -n 5, git push -n, 2>&1 · >/dev/null, cat · grep · sed -n · git diff · python scripts/test_shared_files.py.
         .claude/settings.json이 유효한 JSON이고 두 matcher가 이 스크립트를 가리키는지도 본다.
왜:      가드가 조용히 지나가면(막아야 할 것을 놓치거나 입력을 못 읽고 0으로 끝나면) 울타리가 없는 것과 같고,
         읽기까지 막으면 작업이 멈춘다 — 두 쪽을 다 본다.
실행:    python -X utf8 scripts/test_claude_guard.py   (또는 python -m unittest discover -s scripts). 네트워크 불필요
종료코드: unittest 규약(0 통과 / 1 실패).
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
GUARD = os.path.join(HERE, "claude_guard.py")
SETTINGS = os.path.join(REPO, ".claude", "settings.json")

BASH_BLOCK = [
    # --no-verify · commit -n
    "git commit --no-verify -m x",
    "git push --no-verify origin HEAD:main",
    "git -C . commit -m x --no-verify",
    "git commit --no-veri -m x",
    "cd /tmp && git rebase --no-verify main",
    "git commit -n -m x",
    "git commit -anm x",
    "git commit -an -m x",
    "git commit -m x -n",
    "git -c user.name=x commit -n",
    "git.exe commit -n -m x",
    # core.hooksPath
    "git config core.hooksPath /dev/null",
    "git config --local core.hooksPath ''",
    "git config --unset core.hooksPath",
    "git config set core.hooksPath x",
    "git -c core.hooksPath=/dev/null push origin HEAD:main",
    "git -c core.hookspath= commit -m x",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git push",
    "export GIT_CONFIG_KEY_0=core.hooksPath",
    "env GIT_CONFIG_PARAMETERS=\"'core.hooksPath'='x'\" git push",
    "$env:GIT_CONFIG_KEY_0 = 'core.hooksPath'; git push",
    "echo '[core] hooksPath = x' >> .git/config",
    "bash -c 'git config core.hooksPath x'",
    # 보호 파일에 쓰기
    "echo x > scripts/fred_fetch.py",
    "echo x >> scripts/regime_rules.py",
    "cat /tmp/a > ./scripts/test_shared_files.py",
    "printf x 2>&1 >scripts/fred_fetch.py",
    "sed -i 's/a/b/' scripts/fred_fetch.py",
    "sed -i.bak -e 's/a/b/' scripts/regime_rules.py",
    "sed --in-place 's/a/b/' scripts/test_shared_files.py",
    "sed -Ei 's/a/b/' scripts/fred_fetch.py",
    "perl -pi -e 's/a/b/' scripts/fred_fetch.py",
    "cat x | tee scripts/fred_fetch.py",
    "tee -a scripts/regime_rules.py < x",
    "mv scripts/fred_fetch.py /tmp/",
    "mv /tmp/x scripts/regime_rules.py",
    "cp /tmp/fred_fetch.py scripts/fred_fetch.py",
    "cp /tmp/fred_fetch.py scripts/",
    "rm scripts/test_shared_files.py",
    "rm -f C:\\dev\\repo\\scripts\\fred_fetch.py",
    "touch scripts/fred_fetch.py",
    "cd scripts && rm fred_fetch.py",
    "git checkout -- scripts/fred_fetch.py",
    "git checkout HEAD~1 scripts/regime_rules.py",
    "git restore scripts/test_shared_files.py",
    "git restore --source=HEAD~3 -- scripts/fred_fetch.py",
    "git rm scripts/fred_fetch.py",
    "git update-index --assume-unchanged scripts/fred_fetch.py",
    "Set-Content -Path scripts\\fred_fetch.py -Value x",
    "Get-Content x | Set-Content scripts/regime_rules.py",
    "'x' | Out-File -FilePath scripts\\test_shared_files.py",
    "Get-Content scripts\\fred_fetch.py | Out-File scripts\\fred_fetch.py",
    "Add-Content scripts/fred_fetch.py 'x'",
    "Remove-Item scripts\\fred_fetch.py",
    "Copy-Item -Path C:\\tmp\\x.py -Destination scripts\\fred_fetch.py",
    "[IO.File]::WriteAllText('scripts/fred_fetch.py', 'x')",
    "python -c \"open('scripts/fred_fetch.py','w').write('x')\"",
    "python3 -c \"import pathlib; pathlib.Path('scripts/regime_rules.py').write_text('x')\"",
    "find . -name fred_fetch.py -delete",
    "find scripts -name regime_rules.py -exec rm {} ;",
    "bash -c \"echo x > scripts/fred_fetch.py\"",
    "powershell -Command \"Set-Content scripts\\fred_fetch.py x\"",
    "powershell -EncodedCommand ZQBjAGgAbwA=",
    "vim scripts/fred_fetch.py",
    "dd if=/dev/zero of=scripts/fred_fetch.py count=1",
    # 셸이 풀어 주는 역슬래시 · 빈 따옴표 · PowerShell 잇기(검토 지적 — 실제 git에서 훅이 돌지 않았다)
    "git commit --no\\-verify -m x",
    "git commit --no-\"\"verify -m x",
    "git commit -\\n -m x",
    "git commit -'n' -m x",
    "git -c core.hooks\\Path=/dev/null push origin HEAD:main",
    "git -c core.hooksP\"\"ath=/dev/null push origin HEAD:main",
    "git commit ('--no-'+'verify') -m x",
    "a=--no-verify; git commit $a -m x",
    "git commit $(echo --no-verify) -m x",
    # 대입 · export가 다른 구간에 있는 환경 변수 주입
    "GIT_CONFIG_COUNT=1; GIT_CONFIG_KEY_0=core.hooksPath; GIT_CONFIG_VALUE_0=/dev/null; "
    "export GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0; git push origin HEAD:main",
    "set -a; GIT_CONFIG_COUNT=1; GIT_CONFIG_KEY_0=core.hooksPath; GIT_CONFIG_VALUE_0=/dev/null; git push origin HEAD:main",
    # .git/config의 다른 쓰기 · [core] 절 지우기
    "printf '[core]\\n\\thooksPath = /dev/null\\n' | tee -a .git/config",
    "cp /tmp/config .git/config",
    "git config --remove-section core",
    "git config --rename-section core zz",
    "git config --edit",
    # heredoc · 묶인 셸 플래그 · eval · 파이프로 셸에 넘김
    "python - <<'EOF'\nopen('scripts/fred_fetch.py','w').write('x')\nEOF",
    "python - <<EOF\nimport pathlib; pathlib.Path('scripts/regime_rules.py').write_text('x')\nEOF",
    "node - <<'EOF'\nrequire('fs').writeFileSync('scripts/fred_fetch.py','x')\nEOF",
    "bash <<'EOF'\ngit commit --no-verify -m x\nEOF",
    "bash -lc 'echo x > scripts/fred_fetch.py'",
    "bash -ec 'echo x > scripts/fred_fetch.py'",
    "eval 'echo x > scripts/fred_fetch.py'",
    "echo 'echo x > scripts/fred_fetch.py' | bash",
    "'Remove-Item scripts\\fred_fetch.py' | Invoke-Expression",
    # 리디렉션이 붙은 cp
    "cp /tmp/x scripts/fred_fetch.py 2>/dev/null",
    "cp /tmp/x scripts/fred_fetch.py >/dev/null 2>&1",
    "mv /tmp/fred_fetch.py scripts/",
    # 파이프라인 앞 구간의 경로
    "Get-ChildItem scripts\\fred_fetch.py | Remove-Item",
    "Get-Item scripts\\fred_fetch.py | Clear-Content",
    "gci scripts -Filter fred_fetch.py | Set-Content -Value x",
    "ls scripts\\fred_fetch.py | % { $_.Delete() }",
    "echo scripts/fred_fetch.py | xargs rm",
    "ls scripts/fred_fetch.py | xargs -I{} cp /tmp/x {}",
    "find scripts -name fred_fetch.py -exec truncate -s0 {} ;",
    "echo x | xargs git commit --no-verify -m",
    # 경로의 부분 따옴표 · 역슬래시 · 글롭 · 쉼표 목록 · 끝의 점 · 폴더 단위
    "echo x > scripts/\"fred_fetch.py\"",
    "echo x > scripts/fred_fetch.\"py\"",
    "echo x > scripts/fred_fetch.p\\y",
    "python -c \"open(\\\"scripts/fred_fetch.py\\\",\\\"w\\\").write(\\\"x\\\")\"",
    "echo x | tee scripts/fred_fetch.p?",
    "rm scripts/fred_fetch.p?",
    "rm scripts/*.py",
    "rm -rf scripts",
    "Remove-Item scripts\\*.py",
    "Remove-Item scripts\\fred_fetch.py, scripts\\x.py",
    "'x' | Set-Content scripts\\fred_fetch.py.",
    "git checkout HEAD~1 -- scripts",
    "git restore --source HEAD~1 .",
    "cp -r /tmp/scripts .",
    "find scripts -name '*.py' -delete",
    # 목록 누락(내려받기 · Tee-Object · sed w · awk > · 감싸는 명령 · 인터프리터 이름 · 프로세스 실행 · 편집기)
    "curl -o scripts/fred_fetch.py https://example.invalid/x",
    "wget -O scripts/fred_fetch.py https://example.invalid/x",
    "Invoke-WebRequest https://example.invalid/x -OutFile scripts\\fred_fetch.py",
    "'x' | Tee-Object -FilePath scripts\\fred_fetch.py",
    "sed -n 'w scripts/fred_fetch.py' /tmp/x",
    "awk '{print > \"scripts/fred_fetch.py\"}' /tmp/x",
    "timeout 5 python -c \"open('scripts/fred_fetch.py','w')\"",
    "nice -n 5 rm scripts/fred_fetch.py",
    "python3.13 -c \"open('scripts/fred_fetch.py','w')\"",
    "uv run python -c \"open('scripts/fred_fetch.py','w')\"",
    "python -Bc \"open('scripts/fred_fetch.py','w')\"",
    "ruby -e \"File.delete('scripts/fred_fetch.py')\"",
    "python -c \"import subprocess;subprocess.run(['rm','scripts/fred_fetch.py'])\"",
    "python -c \"import subprocess; subprocess.run(['git','commit','-n','-m','x'])\"",
    "python -c \"import os; os.system('git push --no-verify')\"",
    "ex -s scripts/fred_fetch.py +wq",
    # 훅 · 가드 파일 자체(고치면 훅 건너뛰기와 같다)
    "echo 'exit 0' > .githooks/pre-push",
    "rm .githooks/pre-push",
    "rm -rf .githooks",
    "echo 'import sys; sys.exit(0)' > scripts/claude_guard.py",
    "Set-Content scripts\\prepush_guard.py 'x'",
    "echo '{}' > .claude/settings.json",
    "rm .claude/settings.json",
    "sed -i 's/block/x/' .claude/settings.json",
    "git checkout HEAD~1 -- .githooks/pre-push",
    "python -c \"open('scripts/claude_guard.py','w').write('')\"",
]

BASH_BLOCK_HOOKS = [      # 위 가운데 훅 규칙(--no-verify 금지)으로 막혀야 하는 것 — 사유 문구까지 본다
    "echo 'exit 0' > .githooks/pre-push",
    "echo 'import sys; sys.exit(0)' > scripts/claude_guard.py",
    "echo '{}' > .claude/settings.json",
    "cp /tmp/config .git/config",
    "git config --remove-section core",
    "git commit --no\\-verify -m x",
]

BASH_PASS = [
    "git log -n 5",
    "git log -n5 --oneline",
    "git push -n origin HEAD:main",
    "git commit -m 'fix -n handling'",
    "git commit -am x",
    "git commit --amend --no-edit",
    "git commit -m x -- scripts/oil_fetch.py",
    "git status --short 2>&1",
    "python -X utf8 scripts/run_checks.py --all 2>&1 | tail -5",
    "ls > /dev/null",
    "echo hi 2>/dev/null",
    "cat scripts/fred_fetch.py",
    "head -20 scripts/regime_rules.py",
    "grep -n FRED scripts/fred_fetch.py",
    "sed -n 1,40p scripts/fred_fetch.py",
    "sed -e 's/a/b/' scripts/fred_fetch.py > /tmp/out.py",
    "git diff scripts/fred_fetch.py",
    "git log -- scripts/regime_rules.py",
    "git show HEAD:scripts/fred_fetch.py > /tmp/fred.py",
    "cp scripts/fred_fetch.py /tmp/fred_copy.py",
    "python scripts/test_shared_files.py",
    "python -X utf8 scripts/test_shared_files.py",
    "python -c \"import hashlib;print(hashlib.sha256(open('scripts/fred_fetch.py','rb').read()).hexdigest())\"",
    "sha256sum scripts/fred_fetch.py scripts/regime_rules.py",
    "Get-Content scripts\\fred_fetch.py | Select-String FRED",
    "Get-Content scripts\\fred_fetch.py | Out-File C:\\tmp\\copy.txt",
    "git config --get core.hooksPath",
    "git config core.hooksPath",
    "git config get core.hooksPath",
    "grep -n hooksPath README.md .githooks/pre-push",
    "git commit -m 'pre-push: core.hooksPath 안내'",
    "git checkout -- scripts/oil_fetch.py",
    "rm -f /tmp/scratch.txt",
    "echo '--no-verify 금지' > /tmp/note.txt",
    "find . -name fred_fetch.py",
    "python scripts/fred_fetch.py --help",
    # 보호 파일을 밖으로 복사 · 읽기 전용 os 호출(검토 지적의 오탐)
    "cp scripts/fred_fetch.py /tmp/",
    "cp scripts/fred_fetch.py /tmp/fred_fetch.py",
    "Copy-Item scripts\\fred_fetch.py C:\\tmp\\",
    "python -c \"import os;print(os.path.getsize('scripts/fred_fetch.py'))\"",
    "python -c \"import os;print(os.stat('scripts/fred_fetch.py'))\"",
    "echo x > /tmp/fred_fetch.py",
    # 글자 찾기 · 읽기의 '--no-verify' · 'hooksPath'
    "grep -rn 'git commit --no-verify' scripts/test_claude_guard.py",
    "rg -n 'git push --no-verify' scripts",
    "git log --grep=--no-verify",
    "git diff | grep -n '--no-verify'",
    "git show HEAD:AGENTS.md | grep -n '--no-verify'",
    "git commit -m 'never use --no-verify'",
    "git ls-files scripts | xargs grep -ln hooksPath",
    "python -c \"print('hooksPath')\"",
    "test \"$(git config --get core.hooksPath)\" = .githooks && echo ok",
    "if git config --get core.hooksPath >/dev/null; then echo set; fi",
    "git config --get-regexp hooksPath",
    "git config -z --get core.hooksPath",
    "git config --default none --get core.hooksPath",
    "git config core.hooksPath .githooks",
    # heredoc 본문이 그냥 글인 경우 · 읽는 코드
    "cat > /tmp/note.py <<'EOF'\nopen('scripts/fred_fetch.py','w')  # hooksPath --no-verify\nEOF",
    "python - <<'EOF'\nprint(open('scripts/fred_fetch.py','rb').read()[:10])\nEOF",
    "python - <<'EOF'\nprint('core.hooksPath')\nEOF",
    # 폴더 · 경로가 다른 것
    "rm -rf scripts/__pycache__",
    "rm -f /tmp/*.py",
    "find . -name '*.pyc' -delete",
    "git checkout -- .",
    "mv scripts/oil_note.txt .",
    "cat .githooks/pre-push",
    "python -c \"import json;print(json.load(open('.claude/settings.json')))\"",
    "git diff .claude/settings.json scripts/claude_guard.py",
    "python -X utf8 scripts/test_claude_guard.py",
    "git ls-files scripts | xargs wc -l",
]

EDIT_BLOCK = [
    "scripts/fred_fetch.py",
    "C:\\dev\\macro-regime-check\\scripts\\fred_fetch.py",
    "C:/dev/macro-regime-check/scripts/regime_rules.py",
    "/c/dev/macro-regime-check/scripts/test_shared_files.py",
    "scripts\\regime_rules.py",
    "scripts/evening/../fred_fetch.py",
    "..\\macro-regime-check\\scripts\\fred_fetch.py",
    "C:\\dev\\macro-regime-check\\.claude\\worktrees\\wt1\\scripts\\fred_fetch.py",
    "C:\\DEV\\Macro-Regime-Check\\Scripts\\FRED_FETCH.PY",
    "scripts/fred_fetch.py.",
    "scripts/fred_fetch.py::$DATA",
    "./scripts/./test_shared_files.py",
]

EDIT_BLOCK_HOOKS = [      # 훅 · 가드 파일(고치면 훅 건너뛰기와 같다 — 운영자가 직접 고친다)
    "C:\\dev\\macro-regime-check\\.githooks\\pre-push",
    ".githooks/post-commit",
    "C:\\dev\\macro-regime-check\\.claude\\settings.json",
    ".claude/settings.local.json",
    "C:\\dev\\macro-regime-check\\scripts\\claude_guard.py",
    "C:\\dev\\macro-regime-check\\scripts\\prepush_guard.py",
    "C:\\dev\\macro-regime-check\\.git\\config",
    "scripts/Claude_Guard.py.",
]

EDIT_PASS = [
    "scripts/oil_fetch.py",
    "C:\\dev\\macro-regime-check\\scripts\\test_prepush_guard.py",
    "scripts/test_claude_guard.py",
    ".github/workflows/daily.yml",
    "scripts/evening/fred_fetch.py",
    "scripts/fred_fetch.py.bak",
    "scripts/test_shared_files_extra.py",
    "README.md",
    "scripts/../README.md",
]


def run_guard(mode, payload):
    """payload: dict(JSON으로 보낸다) 또는 bytes(그대로). → (종료코드, 표준오류 글)."""
    data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    args = [sys.executable, "-X", "utf8", GUARD] + ([mode] if mode is not None else [])
    r = subprocess.run(args, input=data, capture_output=True, timeout=60)
    return r.returncode, r.stderr.decode("utf-8", "replace")


def bash_input(cmd, tool="Bash"):
    return {"session_id": "t", "cwd": REPO, "hook_event_name": "PreToolUse", "tool_name": tool,
            "tool_input": {"command": cmd}, "tool_use_id": "toolu_test"}


def edit_input(path, tool="Edit", key="file_path"):
    return {"session_id": "t", "cwd": REPO, "hook_event_name": "PreToolUse", "tool_name": tool,
            "tool_input": {key: path, "old_string": "a", "new_string": "b"}, "tool_use_id": "toolu_test"}


class BashModeTest(unittest.TestCase):
    def test_blocks(self):
        for cmd in BASH_BLOCK:
            with self.subTest(cmd=cmd):
                rc, err = run_guard("bash", bash_input(cmd))
                self.assertEqual(rc, 2, f"막아야 하는데 지나감: {cmd}")
                self.assertIn("AGENTS.md", err)
                self.assertIn("운영자에게 알린다", err)
                self.assertLessEqual(len([ln for ln in err.splitlines() if ln.strip()]), 2, err)

    def test_passes(self):
        for cmd in BASH_PASS:
            with self.subTest(cmd=cmd):
                rc, err = run_guard("bash", bash_input(cmd))
                self.assertEqual((rc, err), (0, ""), f"읽기인데 막힘: {cmd}")

    def test_powershell_tool_input_is_checked_the_same_way(self):
        rc, _ = run_guard("bash", bash_input("Set-Content scripts\\fred_fetch.py x", tool="PowerShell"))
        self.assertEqual(rc, 2)
        rc, _ = run_guard("bash", bash_input("Get-Content scripts\\fred_fetch.py", tool="PowerShell"))
        self.assertEqual(rc, 0)

    def test_rule_names_in_messages(self):
        _, err = run_guard("bash", bash_input("git commit -n -m x"))
        self.assertIn("--no-verify 금지", err)
        _, err = run_guard("bash", bash_input("rm scripts/fred_fetch.py"))
        self.assertIn("해시로 묶인 파일", err)

    def test_hook_files_use_the_hook_rule(self):
        for cmd in BASH_BLOCK_HOOKS:
            with self.subTest(cmd=cmd):
                self.assertIn(cmd, BASH_BLOCK)
                rc, err = run_guard("bash", bash_input(cmd))
                self.assertEqual(rc, 2)
                self.assertIn("--no-verify 금지", err)


class EditModeTest(unittest.TestCase):
    def test_blocks(self):
        for path in EDIT_BLOCK:
            with self.subTest(path=path):
                rc, err = run_guard("edit", edit_input(path))
                self.assertEqual(rc, 2, f"막아야 하는데 지나감: {path}")
                self.assertIn("해시로 묶인 파일", err)
                self.assertIn("운영자에게 알린다", err)

    def test_blocks_hook_and_guard_files(self):
        for path in EDIT_BLOCK_HOOKS:
            with self.subTest(path=path):
                rc, err = run_guard("edit", edit_input(path, tool="Write"))
                self.assertEqual(rc, 2, f"막아야 하는데 지나감: {path}")
                self.assertIn("--no-verify 금지", err)
                self.assertIn("운영자에게 알린다", err)

    def test_passes(self):
        for path in EDIT_PASS:
            with self.subTest(path=path):
                self.assertEqual(run_guard("edit", edit_input(path)), (0, ""), path)

    def test_every_edit_tool_shape(self):
        for tool in ("Edit", "Write", "MultiEdit"):
            self.assertEqual(run_guard("edit", edit_input("scripts/regime_rules.py", tool=tool))[0], 2, tool)
        rc, _ = run_guard("edit", edit_input("scripts/test_shared_files.py", tool="NotebookEdit", key="notebook_path"))
        self.assertEqual(rc, 2)


class FailClosedTest(unittest.TestCase):
    def test_unreadable_input_blocks(self):
        cases = [("bash", b""), ("bash", b"not json"), ("bash", b"[1, 2]"), ("bash", {"tool_name": "Bash"}),
                 ("bash", {"tool_input": {"command": 3}}), ("edit", {"tool_input": {}}),
                 ("edit", {"tool_input": {"file_path": ""}}), ("other", bash_input("ls")), (None, bash_input("ls")),
                 ("bash", b"\xff\xfe\x00")]
        for mode, payload in cases:
            with self.subTest(mode=mode, payload=payload):
                rc, err = run_guard(mode, payload)
                self.assertEqual(rc, 2)
                self.assertIn("가드 입력을 읽지 못함", err)


class SettingsTest(unittest.TestCase):
    def setUp(self):
        with open(SETTINGS, encoding="utf-8") as f:
            self.settings = json.load(f)

    def hook_for(self, matcher):
        groups = [g for g in self.settings["hooks"]["PreToolUse"] if g.get("matcher") == matcher]
        self.assertEqual(len(groups), 1, matcher)
        hooks = groups[0]["hooks"]
        self.assertEqual(len(hooks), 1)
        return hooks[0]

    def test_two_matchers_point_at_this_script(self):
        for matcher, mode in (("Bash|PowerShell", "bash"), ("Edit|Write|MultiEdit|NotebookEdit", "edit")):
            h = self.hook_for(matcher)
            self.assertEqual(h["type"], "command")
            self.assertEqual(h["command"], "python")
            self.assertEqual(h["args"], ["-X", "utf8", "${CLAUDE_PROJECT_DIR}/scripts/claude_guard.py", mode])
            self.assertEqual(h["onFailure"], "block")          # 파이썬이 없거나 죽어도 지나가지 않게
            self.assertNotIn("if", h)                          # 모든 호출을 본다

    def test_matchers_cover_the_tool_names(self):
        # 문서: 글자 · 숫자 · _ · | 만 있으면 정확한 이름 목록으로 읽는다
        names = {m for g in self.settings["hooks"]["PreToolUse"] for m in g["matcher"].split("|")}
        self.assertTrue({"Bash", "PowerShell", "Edit", "Write", "MultiEdit", "NotebookEdit"} <= names)
        for g in self.settings["hooks"]["PreToolUse"]:
            self.assertRegex(g["matcher"], r"^[A-Za-z|]+$")

    def test_file_is_lf_and_has_nothing_else(self):
        with open(SETTINGS, "rb") as f:
            raw = f.read()
        self.assertNotIn(b"\r\n", raw)
        self.assertEqual(set(self.settings), {"hooks"})
        self.assertEqual(set(self.settings["hooks"]), {"PreToolUse"})


class ReadmeTest(unittest.TestCase):
    def test_readme_counts_and_mentions(self):
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        py_part = m.group(3).split(" / node: ")[0]
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertIn(f" · Claude 가드 {mine} · ", py_part)
        self.assertIn("python -X utf8 scripts/test_claude_guard.py", readme)
        self.assertIn("scripts/claude_guard.py", readme[readme.index("## 공개 범위와 안전장치"):readme.index("## 검증")])


if __name__ == "__main__":
    unittest.main(verbosity=1)
