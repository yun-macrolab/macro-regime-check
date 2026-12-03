#!/usr/bin/env python3
"""운영 안내서(docs/RUNBOOK.md)가 지금 코드와 어긋나지 않는지 — 글자만 본다 (2026-11-29 감사 runbook-1).

무엇을:
  1. 두 워크플로(.github/workflows/daily.yml · evening.yml)의 주석 아닌 줄에서 '::error::' · '::warning::' 뒤 문구와 저녁 alert의
     bad "…" · note "…" 문구를 모두 모아, 머리 구절(첫 '(' 또는 ' — ' 앞)이 RUNBOOK 표 줄('|'로 시작)의 첫 칸과 그대로 같은지
     (줄 어디에나 있으면 되는 게 아니다 — '실자료 테스트 실패'가 '봇 커밋 뒤 실자료 테스트 실패' 줄에 기대어 통과하지 않게, 문구마다 제 줄).
     문구가 셸 변수 하나뿐인 줄(::error::$1 — bad · note의 몸)은 건너뛴다(그 문구는 bad · note 호출에서 모은다).
  2. scripts/evening/Evening-Summary.ps1의 오류 안내문($lines)에 나오는 code=<낱말> · why=<낱말>이 모두 RUNBOOK 표 줄에 같은 꼴로 있는지.
  3. RUNBOOK이 300줄 이하인지, 두 docs 파일(RUNBOOK · maintenance.json)에 개인 경로 · 이 PC의 사용자 이름 · 연락처 꼴(전자우편)이
     없는지(사용자 폴더는 %USERPROFILE% 같은 변수 표기만). 토큰 꼴과 검사어 목록은 공개 전 검사(check_blind)가 docs/까지 본다 —
     여기서는 읽지도 적지도 않는다(이 파일 자체가 검사어에 걸리지 않게).
  4. 덫: 지어낸 워크플로 글로 모으기 · 머리 구절 규칙이 꼴마다 맞는지.
왜:  복구 안내가 README 속에 묻혀 코드와 어긋났다(감사 runbook-1). 알림 문구를 바꾸면 이 테스트가 떨어져 RUNBOOK도 같은 커밋에서 고치게 한다.
실행:  python -X utf8 scripts/test_runbook.py   (네트워크 불필요)
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
RUNBOOK = os.path.join(REPO, "docs", "RUNBOOK.md")
MAINT = os.path.join(REPO, "docs", "maintenance.json")
WORKFLOWS = ("daily.yml", "evening.yml")
PS1 = os.path.join(REPO, "scripts", "evening", "Evening-Summary.ps1")
MAX_LINES = 300


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def head(text):
    """문구의 머리 구절 — 첫 '(' 또는 ' — ' 가운데 앞의 것 앞까지(앞뒤 빈칸 없이)."""
    cuts = [i for i in (text.find("("), text.find(" — ")) if i >= 0]
    return (text[:min(cuts)] if cuts else text).strip()


def alert_texts(text):
    """워크플로 글 → [(줄 번호, 종류, 문구)] — 주석 줄은 빼고, 셸 변수 하나뿐인 문구는 건너뛴다."""
    out = []
    for n, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith("#"):
            continue
        for m in re.finditer(r"::(error|warning)::([^\"]*)\"", line):
            if not re.fullmatch(r"\$\w+|\$\{\w+\}", m.group(2).strip()):
                out.append((n, m.group(1), m.group(2)))
        for m in re.finditer(r"(?<![\w-])(bad|note) \"([^\"]*)\"", line):
            out.append((n, "error" if m.group(1) == "bad" else "warning", m.group(2)))
    return out


def ps1_words(text):
    """오류 안내문의 code= · why= 낱말 — {'code=exit', 'why=auth', …}. 저녁 실행의 $lines = @( … ) 블록과, 있으면 아침 PC 실행
    (-MorningDispatch, 2026-12-04)의 $morningLines = @( … ) 블록."""
    block = text[text.index("$lines = @("):text.index("Set-Content -LiteralPath $ErrorFile")]
    if "$morningLines = @(" in text:
        block += text[text.index("$morningLines = @("):text.index("Set-Content -LiteralPath $MorningErrorFile")]
    return set(re.findall(r"\b(?:code|why)=\w+", block))


def table_lines(text):
    return "\n".join(ln for ln in text.split("\n") if ln.startswith("|"))


def row_heads(table):
    """표 줄들 → 첫 칸 글자의 집합(앞뒤 빈칸 없이) — 알림 문구 하나에 제 줄 하나."""
    return {ln.split("|")[1].strip() for ln in table.split("\n") if ln.count("|") >= 2}


class RunbookTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = read(RUNBOOK)
        cls.table = table_lines(cls.text)
        cls.heads = row_heads(cls.table)

    def test_every_workflow_alert_has_a_row(self):
        seen = 0
        for wf in WORKFLOWS:
            for n, kind, msg in alert_texts(read(os.path.join(REPO, ".github", "workflows", wf))):
                seen += 1
                with self.subTest(workflow=wf, line=n, kind=kind):
                    h = head(msg)
                    self.assertTrue(len(h) >= 4, msg)
                    self.assertTrue(h in self.heads, f"{wf}:{n} '{h}'으로 된 첫 칸이 RUNBOOK 표에 없다")
        self.assertGreaterEqual(seen, 30)                                         # 모으기가 비지 않았다(2026-11-29 31줄)

    def test_every_ps1_code_and_why_word_has_a_row(self):
        words = ps1_words(read(PS1))
        self.assertGreaterEqual(len(words), 18)
        for w in sorted(words):
            with self.subTest(word=w):
                self.assertRegex(self.table, r"(?<![\w=])" + re.escape(w) + r"(?!\w)")

    def test_length(self):
        self.assertLessEqual(len(self.text.split("\n")), MAX_LINES)
        self.assertTrue(self.text.endswith("\n") and "\r" not in self.text)

    def test_mail_and_warning_are_marked(self):
        """알림 표(머리 '| 문구(머리 구절) | 알림 |')의 줄마다 둘째 칸이 메일인지 경고인지 적혀 있다."""
        tables, rows = 0, 0
        for block in re.split(r"\n(?!\|)", self.text):
            lines = [ln for ln in block.split("\n") if ln.startswith("|")]
            if not lines or not lines[0].startswith("| 문구(머리 구절) | 알림 |"):
                continue
            tables += 1
            for ln in lines[2:]:
                rows += 1
                cell = ln.split(" | ")[1]
                self.assertTrue(cell.startswith(("메일", "경고")), ln[:60])
        self.assertEqual(tables, 2)                                                # 아침 · 저녁
        self.assertGreaterEqual(rows, 30)

    def test_sections(self):
        for sec in ("## 1. 알림 문구", "## 2. 운영자가 자리를 비울 때", "## 3. 공개 전 검사가 과거 기록에서 걸렸을 때",
                    "## 4. PC를 다시 꾸릴 때", "## 5. 재해 복구 목록"):
            self.assertIn(sec, self.text)
        for fact in ("EVENING_ENABLED", "FI_WEEKLY_OFF", "Disable-ScheduledTask", "-Unschedule", "BLIND_PATTERNS", "SEC_USER_AGENT",
                     "main 외 가지 생성 차단", "main 보호 — 강제 push·삭제 차단", "core.hooksPath", "Export-ScheduledTask",
                     "git bundle", "확인 필요"):
            self.assertIn(fact, self.text)

    def test_no_personal_shapes(self):
        names = {os.path.basename(os.environ.get(k, "").rstrip("\\/")) for k in ("USERPROFILE", "HOME")} | {os.environ.get("USERNAME", "")}
        names = {n.lower() for n in names if len(n) >= 3 and n.lower() not in ("runner", "root", "home", "users")}
        for path in (RUNBOOK, MAINT):
            text = read(path)
            with self.subTest(file=os.path.basename(path)):
                self.assertNotRegex(text, r"(?i)\b[a-z]:[\\/]+users[\\/]|/home/\w|/Users/\w")
                self.assertNotRegex(text, r"[\w.+-]+@[\w-]+\.[\w.]+")
                low = text.lower()
                self.assertFalse(any(n in low for n in names), "이 PC의 사용자 이름이 들어 있다")


class TrapTest(unittest.TestCase):
    def test_head_rules(self):
        self.assertEqual(head("나머지 테스트(tests 잡 — 화면) 실패 — 뒤"), "나머지 테스트")
        self.assertEqual(head("봇 커밋 push가 밀렸다 — 5초 뒤"), "봇 커밋 push가 밀렸다")
        self.assertEqual(head("짧은 문구"), "짧은 문구")

    def test_collect_rules(self):
        wf = ("# echo \"::error::주석은 뺀다 — x\"\n"
              "          echo \"::error::한 줄 — 뒤\"\n"
              "          bad() { echo \"::error::$1\"; }\n"
              "              short) bad \"수집 부족 — 뒤\" ;;\n"
              "              x) note \"채널 확인 필요 — 뒤\" ;;\n"
              "          echo \"::warning::경고 줄(괄호) 뒤\"\n")
        got = [(k, head(m)) for _, k, m in alert_texts(wf)]
        self.assertEqual(got, [("error", "한 줄"), ("error", "수집 부족"), ("warning", "채널 확인 필요"), ("warning", "경고 줄")])

    def test_row_heads_need_own_row(self):
        table = table_lines("| 문구(머리 구절) | 알림 |\n|---|---|\n| 봇 커밋 뒤 실자료 테스트 실패 | 메일 |\n글 줄\n")
        self.assertIn("봇 커밋 뒤 실자료 테스트 실패", row_heads(table))
        self.assertNotIn("실자료 테스트 실패", row_heads(table))                  # 다른 줄 안의 글자로는 안 된다
        self.assertIn("실자료 테스트 실패", table)                                # 옛 검사(표 전체의 부분 글자)라면 통과했다

    def test_ps1_words(self):
        text = "$lines = @(\n \"  code=exit, result: why=auth x\",\n \"  code=dirty, scope or head\"\n)\nSet-Content -LiteralPath $ErrorFile"
        self.assertEqual(ps1_words(text), {"code=exit", "why=auth", "code=dirty"})
        more = text + "\n$morningLines = @(\n \"  code=gh  x\",\n \"  code=shape y\"\n)\nSet-Content -LiteralPath $MorningErrorFile"
        self.assertEqual(ps1_words(more), {"code=exit", "why=auth", "code=dirty", "code=gh", "code=shape"})
        self.assertIn("code=gh", ps1_words(read(PS1)))                           # 지금 스크립트의 아침 블록도 모은다


class ReadmeTest(unittest.TestCase):
    def test_readme_points_here_and_counts(self):
        readme = read(os.path.join(REPO, "README.md"))
        sec = readme[readme.index("## 매일 갱신할 때의 주의사항과 복구"):]
        sec = sec[:sec.index("\n## ", 4)]
        self.assertIn("docs/RUNBOOK.md", sec)
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertIn(f" · 운영 안내서 {mine} · ", m.group(3))
        self.assertIn("python -X utf8 scripts/test_runbook.py", readme)


if __name__ == "__main__":
    unittest.main()
