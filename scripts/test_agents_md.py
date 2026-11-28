#!/usr/bin/env python3
"""작업 지침 대조 — 저장소 루트의 AGENTS.md(AI 도구용 작업 지침)와 CLAUDE.md가 지금 저장소와 맞는지 본다.

무엇을:
  - CLAUDE.md가 '@AGENTS.md' 한 줄인가(지침 본문은 AGENTS.md 하나에만 둔다)
  - AGENTS.md가 8192바이트 이하인가(늘 읽히는 파일이라 짧게 둔다)
  - AGENTS.md에 적힌 저장소 경로(scripts/·site/·data/·docs/·.githooks/·.github/로 시작하는 것)가 모두 있는가.
    '<'가 든 틀(scripts/<이름>_fetch.py)은 건너뛴다. .blind_patterns는 git에서 빠진 파일이라 존재를 요구하지 않는다
  - 「…」로 적힌 README 절 제목이 README.md의 '## ' 머리글 가운데 하나로 시작하는가('<'가 든 틀은 건너뜀)
  - '산식·약속 상수가 짝인 모듈' 목록 = scripts/ 아래 테스트가 아닌 .py 가운데 머리말 독스트링에 짝 표지가 있는 파일.
    표지는 grep으로 정했다(2026-11-28): '양쪽을 같이'(cds·credit·fedbs·liquidity·lp·ois·sec·tp) · '두 저장소가 같아야'
    (people_push) · '짝 테스트'(앞의 둘과 늘 함께 나온다). 그냥 '짝'(ai_invest_fetch의 '같은 짝', timeline_build의 '짝:')은
    산식 이야기가 아니라 넣지 않는다
  - '해시로 묶인 파일' 목록 = test_shared_files.py가 digest("…")로 고정하는 파일
  - .gitignore에 CLAUDE.local.md 줄이 있는가(개인 메모는 올리지 않는다)
왜:  지침이 코드와 어긋나면 AI 도구가 틀린 지침을 따른다 — 문서가 낡으면 여기서 실패한다.
실행:  python -X utf8 scripts/test_agents_md.py   또는   python -m unittest discover -s scripts   (저장소 루트에서)
       네트워크 불필요
종료코드: 0 통과 / 1 실패 (unittest 기본)
"""
import ast
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LIMIT = 8192
PATH_RE = re.compile(r"(?<![\w./<>-])((?:scripts|site|data|docs|\.githooks|\.github)/[A-Za-z0-9_./<>-]*)")
TITLE_RE = re.compile(r"「([^」]+)」")
PAIR_MARKS = ("양쪽을 같이", "두 저장소가 같아야", "짝 테스트")
PAIR_LINE = "산식·약속 상수가 짝인 모듈"
HASH_LINE = "해시로 묶인 파일"
UNTRACKED = {".blind_patterns"}


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


def line_with(text, label):
    """label이 든 줄 하나. 없거나 둘 이상이면 None(테스트가 실패하게)."""
    hits = [ln for ln in text.splitlines() if label in ln]
    return hits[0] if len(hits) == 1 else None


def listed_py(line):
    """줄에서 scripts/…py 경로를 뽑는다."""
    return set(re.findall(r"scripts/[A-Za-z0-9_/]+\.py", line))


def has_pair_mark(path):
    with open(path, encoding="utf-8") as f:
        doc = ast.get_docstring(ast.parse(f.read())) or ""
    return any(m in doc for m in PAIR_MARKS)


def paired_modules():
    """scripts/ 아래 테스트가 아닌 .py 가운데 머리말에 짝 표지가 있는 것(저장소 상대 경로, '/' 구분)."""
    out = set()
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            if name.endswith(".py") and not name.startswith("test_"):
                full = os.path.join(root, name)
                if has_pair_mark(full):
                    out.add(os.path.relpath(full, REPO).replace(os.sep, "/"))
    return out


class AgentsMdTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = read("AGENTS.md")

    def test_claude_md_only_imports_agents_md(self):
        self.assertEqual(read("CLAUDE.md").strip(), "@AGENTS.md")

    def test_agents_md_is_short(self):
        size = os.path.getsize(os.path.join(REPO, "AGENTS.md"))
        self.assertLessEqual(size, LIMIT, f"AGENTS.md {size}바이트 — {LIMIT} 이하로 줄일 것")

    def test_paths_exist(self):
        paths = {p.rstrip(".") for p in PATH_RE.findall(self.agents) if "<" not in p}
        self.assertTrue(paths)
        missing = sorted(p for p in paths if p not in UNTRACKED and not os.path.exists(os.path.join(REPO, p)))
        self.assertEqual(missing, [], "AGENTS.md가 가리키는 경로가 없다")

    def test_path_pattern_stops_before_korean_particles(self):
        found = PATH_RE.findall("scripts/test_shared_files.py의 해시, data/의 숫자, (.githooks/pre-push)이")
        self.assertEqual(found, ["scripts/test_shared_files.py", "data/", ".githooks/pre-push"])

    def test_readme_section_titles_exist(self):
        heads = [ln[3:] for ln in read("README.md").splitlines() if ln.startswith("## ")]
        titles = [t for t in TITLE_RE.findall(self.agents) if "<" not in t]
        self.assertTrue(titles)
        missing = [t for t in titles if not any(h.startswith(t) for h in heads)]
        self.assertEqual(missing, [], "AGENTS.md의 README 절 제목이 README.md 머리글에 없다")

    def test_paired_module_list_matches_code(self):
        line = line_with(self.agents, PAIR_LINE)
        self.assertIsNotNone(line, f"'{PAIR_LINE}' 줄이 하나여야 한다")
        self.assertEqual(listed_py(line), paired_modules(),
                         "AGENTS.md의 짝 모듈 목록과 머리말에 짝 표지가 있는 파일이 다르다 — 둘 중 맞는 쪽으로 고칠 것")

    def test_hashed_files_match_shared_files_test(self):
        line = line_with(self.agents, HASH_LINE)
        self.assertIsNotNone(line, f"'{HASH_LINE}' 줄이 하나여야 한다")
        pinned = {"scripts/" + n for n in re.findall(r'digest\("([^"]+)"', read("scripts", "test_shared_files.py"))}
        self.assertEqual(len(pinned), 2)
        self.assertEqual(listed_py(line) - {"scripts/test_shared_files.py"}, pinned)

    def test_gitignore_keeps_local_notes_out(self):
        lines = [ln.strip() for ln in read(".gitignore").splitlines()]
        self.assertIn("CLAUDE.local.md", lines)


if __name__ == "__main__":
    unittest.main()
