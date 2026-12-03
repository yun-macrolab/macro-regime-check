#!/usr/bin/env python3
"""예약 등록 스크립트(Evening-Summary.ps1)의 정적 검사 — ASCII, 문법, 기본값, 등록되는 작업의 꼴. 실행하지 않는다.

실행:  python -m unittest discover -s scripts/evening   (저장소 루트에서)
파일의 글자만 본다. 문법은 PowerShell의 파서로만 확인한다(스크립트를 돌리지 않는다 — 예약 작업을 만들지도, 요약을 돌리지도 않는다).
PowerShell이 없는 곳에서는 문법 검사만 건너뛴다.
"""
import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "Evening-Summary.ps1")
PARSE = ("$e = $null; $t = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($env:EVENING_PS1, [ref]$t, [ref]$e); "
         "exit $e.Count")


class ScriptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(PATH, "rb") as f:
            cls.raw = f.read()
        cls.text = cls.raw.decode("ascii", "replace").replace("\r\n", "\n")
        cls.code = "\n".join(x for x in cls.text.split("#>", 1)[1].split("\n") if not x.lstrip().startswith("#"))

    def test_ascii_only_with_consistent_line_endings(self):
        self.assertTrue(self.raw.isascii())                                   # 주석도 영어 — 어느 코드 페이지의 PowerShell이 읽어도 같다
        self.assertFalse(self.raw.startswith(b"\xef\xbb\xbf"))
        crlf, lf = self.raw.count(b"\r\n"), self.raw.count(b"\n")
        self.assertIn(crlf, (0, lf))                                          # 줄 끝이 섞이지 않는다(Windows에 받으면 CRLF)
        self.assertNotIn(b"\t", self.raw)

    def test_syntax(self):
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if not ps:
            self.skipTest("PowerShell이 없다")
        r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-Command", PARSE], env={**os.environ, "EVENING_PS1": PATH},
                           capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-500:])

    def test_parameters_and_defaults(self):
        block = self.code.split("param(", 1)[1].split("\n)", 1)[0]
        want = {"RepoDir": '[string]$RepoDir = ""', "Yes": "[switch]$Yes", "Schedule": "[switch]$Schedule", "Unschedule": "[switch]$Unschedule",
                "At": '[string]$At = "17:45"', "Late": '[string]$Late = "23:30"', "Morning": '[string]$Morning = "07:30"', "TaskName": '[string]$TaskName = "MacroEveningSummary"',
                # 아침 판 PC 1차 실행(2026-12-04) — 저녁 인자 뒤에 더했다($Morning은 저녁 작업의 07:30 트리거 시각이라 실행 스위치는 -MorningDispatch)
                "MorningDispatch": "[switch]$MorningDispatch", "ScheduleMorning": "[switch]$ScheduleMorning",
                "UnscheduleMorning": "[switch]$UnscheduleMorning", "MorningAt": '[string]$MorningAt = "07:25"',
                "MorningTaskName": '[string]$MorningTaskName = "MacroMorningDispatch"'}
        self.assertEqual(re.findall(r"\$(\w+)", block), list(want))
        for line in want.values():
            self.assertIn(line, block)

    def test_registered_task(self):
        """평일 17:45 · 23:30과 이튿날 07:30(화~토), 숨김 실행, 놓친 실행은 켜진 뒤에, 배터리에서도, 40분 제한, 겹치면 새 실행을 버린다.
        뒤의 두 트리거는 늦게 돈 예약 수집이 다시 계산한 판을 따라간다 — 17:45 한 번뿐이면 그날의 마지막 판에 문장이 없다."""
        code = self.code
        week, after = "Monday,Tuesday,Wednesday,Thursday,Friday", "Tuesday,Wednesday,Thursday,Friday,Saturday"
        self.assertEqual(re.findall(r"New-ScheduledTaskTrigger -Weekly -DaysOfWeek (\S+) -At (\$\w+)\)", code),
                         [(week, "$when"), (week, "$whenLate"), (after, "$whenMorning")])
        self.assertIn("-Trigger $triggers", code)
        for name in ("At", "Late", "Morning"):
            self.assertIn('[datetime]::ParseExact($%s, "HH:mm", $culture)' % name, code)
        self.assertNotIn("Sunday", code)
        for word in ("-StartWhenAvailable",
                     "-AllowStartIfOnBatteries", "-DontStopIfGoingOnBatteries", "-ExecutionTimeLimit (New-TimeSpan -Minutes 40)",
                     "-MultipleInstances IgnoreNew", "-LogonType Interactive", "-RunLevel Limited",
                     "Register-ScheduledTask -TaskName $TaskName", "Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false"):
            self.assertIn(word, code, word)
        action = re.search(r"\$arg = '([^']+)' -f \$self, \$repo", code)
        self.assertEqual(action.group(1), '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Yes -RepoDir "{1}"')
        self.assertIn('$self = Join-Path $repo "scripts\\evening\\Evening-Summary.ps1"', code)     # 게시 전용 폴더 안의 것을 등록한다
        self.assertIn('New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arg', code)
        self.assertNotIn("-RunLevel Highest", code)

    def test_morning_task_is_separate(self):
        """아침 판 PC 1차 실행(2026-12-04) — 따로 등록하는 작업 MacroMorningDispatch: 화~토 07:25(미국 영업일 다음 날 아침, GitHub 예약
        07:17 뒤), 5분 제한, 저녁 작업과 같은 Principal · Settings 꼴. 저녁 작업의 인자 · 트리거는 그대로(재등록 불필요)."""
        code = self.code
        block = code[code.index("if ($ScheduleMorning) {"):code.index("if ($MorningDispatch) {")]
        self.assertEqual(re.findall(r"New-ScheduledTaskTrigger -Weekly -DaysOfWeek (\S+) -At (\$\w+)\s*$", block, re.M),
                         [("Tuesday,Wednesday,Thursday,Friday,Saturday", "$whenDispatch")])
        self.assertIn('[datetime]::ParseExact($MorningAt, "HH:mm", $culture)', block)
        for word in ("-StartWhenAvailable", "-AllowStartIfOnBatteries", "-DontStopIfGoingOnBatteries",
                     "-ExecutionTimeLimit (New-TimeSpan -Minutes 5)", "-MultipleInstances IgnoreNew", "-LogonType Interactive",
                     "-RunLevel Limited", "Register-ScheduledTask -TaskName $MorningTaskName", 'Join-Path $repo "scripts\\morning_dispatch.py"',
                     'New-ScheduledTaskAction -Execute "powershell.exe" -Argument $argMorning'):
            self.assertIn(word, block, word)
        action = re.search(r"\$argMorning = '([^']+)' -f \$self, \$repo", block)
        self.assertEqual(action.group(1), '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -MorningDispatch -RepoDir "{1}"')
        self.assertNotIn("$TaskName -", block)                                  # 저녁 작업을 건드리지 않는다
        gone = code[code.index("if ($UnscheduleMorning) {"):code.index("if ($ScheduleMorning) {")]
        self.assertIn("Unregister-ScheduledTask -TaskName $MorningTaskName -Confirm:$false", gone)
        self.assertNotIn("-TaskName $TaskName", gone)
        self.assertEqual(code.count("Unregister-ScheduledTask -TaskName $TaskName "), 1)          # 저녁 작업을 지우는 곳은 -Unschedule 하나
        self.assertLess(code.index("if ($Schedule) {"), code.index("if ($ScheduleMorning) {"))
        self.assertLess(code.index("if ($MorningDispatch) {"), code.index("if (-not $Yes) {"))

    def test_morning_run_passes_its_exit_code_and_touches_no_evening_step(self):
        code = self.code
        block = code[code.index("if ($MorningDispatch) {"):code.index("if (-not $Yes) {")]
        self.assertIn('$mdArgs = @("-X", "utf8", (\'"{0}"\' -f $md), "--repo-dir", (\'"{0}"\' -f $repo))', block)
        self.assertIn("Start-Process -FilePath $py -ArgumentList $mdArgs -WindowStyle Hidden -Wait -PassThru", block)
        self.assertIn("$mcode = $m.ExitCode", block)
        self.assertRegex(block, r"exit \$mcode\s*\}\s*$")
        self.assertLess(block.index("if ($mcode -eq 0)"), block.index("Set-Content -LiteralPath $MorningErrorFile"))
        self.assertIn('$MorningErrorFile = Join-Path $NotesDir "morning-dispatch-error.txt"', code)
        for word in ("evening_llm", "people_push", "fi_weekly", "$ErrorFile", "$code"):
            self.assertNotIn(word, block.replace("$MorningErrorFile", ""), word)          # 저녁 단계 · 저녁 오류 파일 · 저녁 종료코드와 무관
        lines = block[block.index("$morningLines = @("):block.index("Set-Content -LiteralPath $MorningErrorFile")]
        self.assertEqual(set(re.findall(r"\bcode=(\w+)", lines)), {"have", "dispatched", "gh", "shape", "error"})
        self.assertIn("morning-dispatch.log", lines)                         # 로그는 파이썬(scripts/morning_dispatch.py)이 남긴다
        self.assertNotIn("Add-Content", block)

    def test_run_is_hidden_guarded_and_passes_the_exit_code_on(self):
        code = self.code
        self.assertRegex(code, r"if \(-not \$Yes\) \{[^}]*exit 64\s*\}")        # -Yes 없이 그냥 열면(더블클릭) 아무것도 돌지 않는다
        self.assertIn('"run", "--repo-dir", (\'"{0}"\' -f $repo), "--dispatch"', code)
        self.assertIn('"-X", "utf8"', code)
        self.assertIn("Start-Process -FilePath $py -ArgumentList $argList -WindowStyle Hidden -Wait -PassThru", code)
        self.assertIn("$code = $p.ExitCode", code)
        self.assertRegex(code, r"exit \$code\s*$")
        self.assertIn("Python313", code)
        for word in ('".macro-notes"', '"evening-summary-error.txt"', "Remove-Item -LiteralPath $ErrorFile", "Set-Content -LiteralPath $ErrorFile"):
            self.assertIn(word, code, word)
        self.assertLess(code.index("if ($code -eq 0)"), code.index("Set-Content -LiteralPath $ErrorFile"))
        for word in ("code=context", "code=switch", "code=moved", "code=unread", "code=exit, result or timeout", "dirty, scope or head",
                     "code=missing", "code=stream", "code=tools or code=tool_use", "code=account", "MRC_CLAUDE_API_KEY", "key= is not api"):
            self.assertIn(word, code, word)                                   # 오류 안내에 새로 생긴 코드도 있다
        self.assertNotIn("result, timeout or missing", code)                  # 모든 실패를 '로그인 만료'로 뭉쳐 안내하지 않는다
        account = next(line for line in code.splitlines() if '"  code=account' in line)
        self.assertIn("did reach claude", account)                            # account는 변수가 claude까지 간 뒤에만 난다 —
        self.assertNotIn("sign out", account)                                 # 재로그인(변수를 못 본 경우)은 원인이 아니다(그때는 key=login으로 그냥 돈다)
        self.assertIn("managed setting", account)
        for word in ("Invoke-Expression", "iex ", "DownloadString", "Invoke-WebRequest", "token", "password", "git push", "-Force origin"):
            self.assertNotIn(word.lower(), code.lower(), word)

    def test_failure_guidance_follows_the_why_word(self):
        """claude 실패의 하위 사유(evening_llm의 why=)마다 할 일이 다르다 — 사용량 한도 · 청구 · 모델 · 실행 전 거부를 로그인 만료와 가른다.
        낱말 목록은 evening_llm의 것과 같다(WHY · STATUS의 값 + other · start)."""
        import sys
        sys.path.insert(0, HERE)
        import evening_llm as L
        code = self.code
        block = code[code.index("$lines = @("):code.index("Set-Content -LiteralPath $ErrorFile")]
        words = set(re.findall(r"why=(\w+)", block))
        self.assertEqual(words, set(L.WHY.values()) | set(L.STATUS.values()) | {"other", "start"})
        rows = {w: next(x for x in block.split("\n") if f"why={w} " in x) for w in words}
        for word, want in {"auth": ("/login",), "limit": ("/usage", "reset time", "23:30 and 07:30"), "billing": ("billing", "credits"),
                           "model": ("--model", "claude-opus-5-5", "model access"), "start": ("claude --version", "ARGS in evening_llm.py", "start claude once", "login"),
                           "server": ("next scheduled run",)}.items():
            for w in want:
                self.assertIn(w, rows[word], (word, w))
        self.assertIn(L.DEFAULT_MODEL, rows["model"])
        self.assertNotIn("/login", rows["limit"] + rows["billing"] + rows["start"])    # 로그인 만료로 안내하지 않는다
        self.assertIn("remap=1", block)

    def test_people_step_runs_first_and_cannot_change_the_result(self):
        """연준 인물 발언 게시(scripts/people_push.py, 2026-11-04) — 저녁판 앞에 따로 돈다(2026-11-04 검토 push-3: 그 sync가 끊긴 앞
        실행의 잔재 — 제 파일과 저녁판 파일 — 를 되돌리고, 멈추면 제 파일을 되돌리므로 저녁판의 picks_push.sync가 dirty로 막히지 않는다).
        제 try/catch 안에서만, 스위치와 무관하게(스위치를 읽지 않는다), 준비(폴더 · Python · PATH)가 끝났을 때만, 파일이 아직 없으면
        조용히 건너뛴다. 종료코드 · 오류 파일은 그 뒤의 저녁판만 정한다."""
        code = self.code
        start = code.index('$people = Join-Path $repo "scripts\\people_push.py"')
        block_at = code.rindex("try {", 0, start)
        block = code[block_at:code.index("\ntry {", start)].rstrip()                       # 다음 try(저녁판) 앞까지 — 제 try/catch 하나
        evening = code.index("$p = Start-Process -FilePath $py -ArgumentList $argList")
        self.assertLess(code.index("$ready = $true"), block_at)                              # 준비가 끝난 뒤
        self.assertLess(block_at, evening)                                                   # 저녁판보다 먼저
        self.assertLess(start, code.index('$script = Join-Path $repo "scripts\\evening\\evening_llm.py"'))
        self.assertLess(evening, code.index("if ($code -eq 0)"))                             # 결과는 저녁판의 것으로 정한다
        self.assertIn("if ($ready) {", block)
        self.assertIn("if (Test-Path -LiteralPath $people) {", block)                       # 그 폴더에 아직 없으면 건너뛴다
        self.assertIn('$source = Join-Path $NotesDir "people-remarks.json"', block)
        self.assertIn('@("-X", "utf8", (\'"{0}"\' -f $people), "--repo-dir", (\'"{0}"\' -f $repo), "--source", (\'"{0}"\' -f $source))', block)
        self.assertIn("Start-Process -FilePath $py -ArgumentList $peopleArgs -WindowStyle Hidden -Wait -PassThru", block)
        self.assertRegex(block, r"^try \{")
        self.assertRegex(block, r"\} catch \{\s*\}$")                                       # 실패는 삼킨다 — 저녁판 종료코드에 닿지 않는다
        self.assertNotRegex(block, r"\$code\s*=")
        for word in ("$ErrorFile", "EVENING_ENABLED", "switch", "exit", "throw"):
            self.assertNotIn(word, block, word)
        self.assertEqual(code.count('Join-Path $repo "scripts\\people_push.py"'), 1)
        self.assertRegex(code, r"if \(-not \$ready\) \{ throw [^}]*\}\s*\$script = ")      # 준비가 안 됐으면 저녁판은 실패(1)로
        self.assertRegex(code, r"\}\s*exit \$code\s*$")                                       # 끝은 그대로 저녁판의 종료코드

    def test_unschedule_says_it_also_stops_the_people_publisher(self):
        """작업을 지우면 연준 인물 게시도(내리기 포함) 멈춘다 — 지우는 출력 · 머리말이 그렇게 말하고, 저녁판만 멈추려면 스위치를 끄라고
        한다(2026-11-04 검토 push-2)."""
        block = self.code[self.code.index("if ($Unschedule) {"):self.code.index("if ($Schedule) {")]
        removed = block[block.index('Write-Output "removed task $TaskName"'):block.index("} else {")]
        for word in ("Fed people remark publisher", "takedowns included", "stays on people.html", "EVENING_ENABLED off",
                     "data/people_remarks.json", "scripts/people_push.py"):
            self.assertIn(word, removed, word)
        head = self.text.split("#>", 1)[0]
        for word in ("ALSO STOPS THE FED PEOPLE REMARK PUBLISHER", "takedowns included", "keep the task",
                     "the people step runs regardless of the switch", "first delete data/people_remarks.json"):
            self.assertIn(word, head, word)

    def test_header_says_which_copy_to_register(self):
        head = self.text.split("#>", 1)[0]
        for word in ("INSIDE the publish-only folder", "-Schedule -RepoDir", "-Unschedule", "-Yes -RepoDir", "evening-summary.log",
                     "evening-summary-error.txt", "EVENING_ENABLED", "only when it is due", "AND run -Unschedule", "three triggers",
                     "SEPARATE step runs scripts\\people_push.py", "BEFORE the evening run", "people-remarks.json", "people-push.log",
                     "whether", "MacroMorningDispatch", "-ScheduleMorning", "-UnscheduleMorning", "-MorningDispatch",
                     "morning-dispatch.log", "morning-dispatch-error.txt", "source=pc", "never changes the evening task"):
            self.assertIn(word, head, word)


if __name__ == "__main__":
    unittest.main()
