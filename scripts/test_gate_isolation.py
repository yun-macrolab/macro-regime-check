#!/usr/bin/env python3
"""관문 격리 — 봇·게시기가 다시 쓰는 data/ 파일을 읽는 테스트가 CI 관문(아침 check · tests 잡, 저녁 verify 잡)에 남지 않았는지 본다.

무엇을:
  1. scripts/test_*.py · scripts/evening/test_*.py를 구문 트리(ast)로 읽어, 저장소의 data/ 아래 '생성' 파일
     (prepush_guard.is_generated — HAND·OPERATOR_BUILT 밖의 data/ 전부, 폴더 data/ 자체 · 이름을 모르는 경로 포함)을 가리키는
     식을 모두 찾는다. 찾는 꼴: os.path.join(REPO, "data", …) · os.path.join(REPO, *"data/…".split("/")) ·
     os.path.join(REPO, FILE)(FILE = "data/…" 모듈 글자 상수) · pathlib의 REPO / "data" / … · f"{REPO}/data/…" ·
     그 결과를 담은 이름(모듈 상수 · 클래스 속성 self.X · 함수 안 지역 이름) · 모듈 속성 S.DATA · lb.DEFAULT_DATA · *.DEFAULT_OUT ·
     open("data/…") 같은 상대 경로 · read("data", …) 도우미.
     찾은 식이 든 클래스에 @unittest.skipIf(os.environ.get("MRC_SKIP_REAL_DATA") == "1", …) 장식이 없으면 실패한다 —
     허용 목록(ALLOW — 일부러 관문에 두는 것, 까닭과 함께)에 있는 곳만 지나간다. 쓰이지 않는 허용 줄도 실패다(낡은 예외가 남지 않게).
  2. 두 워크플로의 '실자료 테스트(커밋 뒤 — 실패하면 메일)' 단계의 명령(working-directory · python -m unittest <모듈.클래스>…)이
     run_checks.REALDATA와 같고, 적힌 클래스가 그 폴더에 실제로 있으며 위 장식이 붙어 있는지, 거꾸로 장식이 붙은 클래스가
     모두 그 명령에 적혀 있는지(관문에서 빠진 채 어디서도 돌지 않는 테스트가 없게) 본다.
  3. 덫: 지어낸 테스트 원문으로 찾기 규칙이 꼴마다 걸리는지(그리고 손 관리 파일 · 임시 폴더는 걸리지 않는지) 본다.
왜:  봇이 아침·저녁마다 data/를 다시 쓴다. 그 파일을 읽는 테스트가 관문에 있으면 봇 커밋 하나가 다음 예약 실행의 문을 막는다
     (2026-11-20 push 2건 · 2026-10-09 예약 2건). 6e10fde가 넷을 옮긴 뒤에도 셋이 남아 있었다(2026-11-29 감사 mnt-2 —
     test_tic_fetch의 data/tic.json, test_evening_site_more의 이미 나간 판). 손으로 고르면 다음 카드에서 또 빠진다.
분류:  HAND(calendar · sources · digest_overrides — 사람이 쓴다)와 OPERATOR_BUILT(notes · notes_charts — 운영자가 손으로 커밋)를
     읽는 테스트는 관문에 남는다 — 봇이 바꾸지 않는다(test_notes_build · test_notes_charts · test_notes_site · test_calendar ·
     test_digest_schema · test_tg_collect · test_evening_run · test_evening_site의 출처 라벨).
실행:  python -X utf8 scripts/test_gate_isolation.py   (네트워크 불필요 — 파일의 글자만 본다)
"""
import ast
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import prepush_guard as PG  # noqa: E402 — 생성·손 관리 분류는 push 가드의 것 하나만 쓴다
import run_checks as RC  # noqa: E402

SKIP_VAR = "MRC_SKIP_REAL_DATA"
FOLDERS = {RC.MORNING: "scripts", RC.EVENING: "scripts/evening"}
WORKFLOWS = {RC.MORNING: "daily.yml", RC.EVENING: "evening.yml"}
REALDATA_STEP = "name: 실자료 테스트(커밋 뒤 — 실패하면 메일)"
ROOTS = {"REPO", "ROOT"}                         # 저장소 꼭대기를 가리키는 이름(evening 테스트는 test_evening_site에서 가져온다)
DATA_ATTRS = {"DATA", "DEFAULT_DATA", "DEFAULT_OUT"}   # 모듈 속성(S.DATA · lb.DEFAULT_DATA …) — 저장소의 data/를 가리킨다
READERS = {"open", "read_json", "load_json", "read_text", "read_bytes", "Path"}   # 첫 인자가 'data/…' 상대 경로면 읽기로 본다
HELPERS = {"read", "_read"}                      # read("data", "x.json") — 저장소 꼭대기에 붙이는 도우미

# 일부러 관문에 두는 곳 — (파일, 범위): 까닭. 범위는 클래스 이름 · 모듈 단의 함수 'f()' · 모듈 단 '<module>'
ALLOW = {
    ("test_people_push.py", "<module>"):
        "import 때 data/people_remarks.json이 있는지만 본다(게시기를 지운 저장소에서 파일만 남은 것을 잡는다 — 내용은 읽지 않는다)",
    ("test_fi_weekly.py", "<module>"):
        "import 때 data/fi_weekly.json이 있는지만 본다(people_push의 <module>과 같은 까닭 — 내용은 읽지 않는다)",
    ("test_people_push.py", "DataFileTest"):
        "PC 게시기 파일(PUBLISHER) — 봇이 바꾸지 않고 게시기가 같은 검사(check_public)를 거쳐 올린다. 손으로 깨뜨린 파일이 배포되지 "
        "않게 하는 배포 앞 검사라 관문에 둔다(날짜는 미래만 막아 시간이 지나도 떨어지지 않는다)",
    ("test_fi_weekly.py", "DataFileTest"):
        "PC 게시기 파일(PUBLISHER) — people_push의 DataFileTest와 같은 까닭(validate strict=False, 미래 날짜만 막는다)",
    ("test_evening_run.py", "CalendarWarningTest"):
        "S.DATA를 data 폴더로 넘기지만 evening_run._calendar_warning은 손 관리 파일 calendar.json만 읽는다(test_calendar와 같은 분류)",
    ("test_site_origin.py", "SiteTrapTest"):
        "data/ 아래 파일 이름만 본다(.json이 아닌 파일이 없는지) — 내용을 읽지 않고, 봇은 .json만 쓴다",
    ("test_preview.py", "PreviewTest"):
        "미리보기 조립이 공개 폴더(data/ · site/)를 거부하는지 — 폴더의 파일 목록이 앞뒤로 같은지만 보고 내용은 읽지 않는다",
}


# ---------- 찾기 ----------

def _str(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _name(func):
    return func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None


def _join_parts(args, consts):
    """os.path.join의 나머지 인자 → 경로 조각 목록. 글자가 아닌 조각은 '*'."""
    parts = []
    for a in args:
        s = _str(a)
        if s is None and isinstance(a, ast.Name):
            s = consts.get(a.id)                       # join(REPO, FILE) — FILE = "data/x.json" 같은 모듈 글자 상수
        if s is not None:
            parts += s.split("/")
            continue
        if isinstance(a, ast.Starred) and isinstance(a.value, ast.Call) and _name(a.value.func) == "split":
            base = a.value.func.value if isinstance(a.value.func, ast.Attribute) else None
            s = _str(base) if base is not None else None
            if s is None and isinstance(base, ast.Name):
                s = consts.get(base.id)
            if s is not None:
                parts += s.split("/")
                continue
        parts.append("*")
    return parts


def _is_root(node):
    """저장소 꼭대기 — REPO · ROOT · X.REPO · Path(REPO)."""
    if isinstance(node, ast.Name):
        return node.id in ROOTS
    if isinstance(node, ast.Attribute):
        return node.attr == "REPO"
    if isinstance(node, ast.Call) and _name(node.func) == "Path" and len(node.args) == 1:
        return _is_root(node.args[0])
    return False


def _div_chain(node):
    """pathlib의 a / "b" / "c" → [a, "b", "c"]의 식 목록(왼쪽부터)."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _div_chain(node.left) + [node.right]
    return [node]


def _as_path(parts):
    parts = [p for p in parts if p]
    if not parts or parts[0] != "data":
        return None
    return "data/" if len(parts) == 1 else "/".join(parts)


_FINDERS = {}


def finder(src):
    """같은 원문은 한 번만 읽는다(파일 100여 개를 검사마다 다시 읽지 않게)."""
    if src not in _FINDERS:
        _FINDERS[src] = Finder(src)
    return _FINDERS[src]


class Finder:
    """테스트 원문 하나 → [(줄, 범위, 경로)] — 경로는 'data/…'(폴더면 끝이 '/', 이름을 모르는 조각은 '*')."""

    def __init__(self, src):
        self.tree = ast.parse(src)
        self.consts, self.module = {}, {}
        for st in self.tree.body:                      # 모듈 상수 — 글자 상수와 data 경로를 담은 이름
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                name, s = st.targets[0].id, _str(st.value)
                if s is not None:
                    self.consts[name] = s
                t = self.target(st.value, {}, {})
                if t:
                    self.module[name] = t

    def target(self, node, local, attrs):
        """식이 저장소의 data/ 아래를 가리키면 그 경로, 아니면 None."""
        env = {**self.module, **local}
        if isinstance(node, ast.Name):
            return env.get(node.id) if isinstance(node.ctx, ast.Load) else None   # 담는 쪽(d = …의 d)은 세지 않는다
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "self":
                return attrs.get(node.attr)
            if node.attr in DATA_ATTRS:
                return "data/"
            return None
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):   # pathlib — REPO / "data" / "x.json"
            chain = _div_chain(node)
            if _is_root(chain[0]):
                return _as_path(_join_parts(chain[1:], self.consts))
            base = self.target(chain[0], local, attrs)
            if base and base.endswith("/"):
                return _as_path(base.rstrip("/").split("/") + _join_parts(chain[1:], self.consts))
            return None
        if isinstance(node, ast.JoinedStr):            # f"{REPO}/data/x.json" — 첫 조각이 저장소 꼭대기일 때만
            vals = node.values
            if not vals or not isinstance(vals[0], ast.FormattedValue) or not _is_root(vals[0].value):
                return None
            text = "".join(v.value if isinstance(v, ast.Constant) else "*" for v in vals[1:])
            return _as_path(text.split("/"))
        if not isinstance(node, ast.Call):
            return None
        fn, args = _name(node.func), node.args
        if fn == "join" and args:
            a0 = args[0]
            if _is_root(a0):
                return _as_path(_join_parts(args[1:], self.consts))
            base = self.target(a0, local, attrs)
            if base and base.endswith("/"):
                return _as_path(base.rstrip("/").split("/") + _join_parts(args[1:], self.consts))
            return None
        if fn in HELPERS and args and _str(args[0]) == "data":
            return _as_path(_join_parts(args, self.consts))
        if fn in READERS and args:
            s = _str(args[0])
            if s is not None and (s == "data" or s.startswith("data/")):
                return _as_path(s.split("/"))
        return None

    def _walk(self, node, local, attrs, out, scope):
        t = self.target(node, local, attrs)
        if t:
            out.append((getattr(node, "lineno", 0), scope, t))
            return                                     # 안쪽(join의 첫 인자 같은)은 다시 세지 않는다
        for child in ast.iter_child_nodes(node):
            self._walk(child, local, attrs, out, scope)

    def _locals(self, fn, attrs):
        """함수 안에서 data 경로를 담은 지역 이름(차례대로 — 앞의 이름을 뒤에서 이어 쓴다)."""
        local = {}
        for st in ast.walk(fn):
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                t = self.target(st.value, local, attrs)
                if t:
                    local[st.targets[0].id] = t
        return local

    def _class_attrs(self, cls):
        attrs = {}
        for st in cls.body:                            # 클래스 몸의 DATA = os.path.join(REPO, "data")
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                t = self.target(st.value, {}, {})
                if t:
                    attrs[st.targets[0].id] = t
        for st in ast.walk(cls):                       # 메서드 안의 self.X = …
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Attribute) \
                    and isinstance(st.targets[0].value, ast.Name) and st.targets[0].value.id == "self":
                t = self.target(st.value, {}, attrs)
                if t:
                    attrs[st.targets[0].attr] = t
        return attrs

    def refs(self):
        out = []
        for st in self.tree.body:
            if isinstance(st, ast.ClassDef):
                attrs = self._class_attrs(st)
                for sub in st.body:
                    local = self._locals(sub, attrs) if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) else {}
                    self._walk(sub, local, attrs, out, st.name)
            elif isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._walk(st, self._locals(st, {}), {}, out, st.name + "()")
            elif isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name) \
                    and st.targets[0].id in self.module:
                continue                               # 모듈 상수의 정의 — 쓰는 곳(클래스)에서 센다
            else:
                self._walk(st, {}, {}, out, "<module>")
        return out

    def skipped_classes(self):
        """MRC_SKIP_REAL_DATA skipIf 장식이 붙은 클래스(같은 파일 안에서 그 클래스를 물려받은 것 포함)."""
        found = set()
        for st in self.tree.body:
            if not isinstance(st, ast.ClassDef):
                continue
            marked = any(SKIP_VAR in ast.unparse(d) and "skipIf" in ast.unparse(d) for d in st.decorator_list)
            if marked or any(isinstance(b, ast.Name) and b.id in found for b in st.bases):
                found.add(st.name)
        return found

    def classes(self):
        return {st.name for st in self.tree.body if isinstance(st, ast.ClassDef)}


def problems(name, src):
    """[(줄, 범위, 경로)] — 생성 파일을 가리키는데 장식도 허용도 없는 곳."""
    f = finder(src)
    skipped = f.skipped_classes()
    return [(line, scope, path) for line, scope, path in f.refs()
            if PG.is_generated(path) and scope not in skipped and (name, scope) not in ALLOW]


def test_files():
    """{(관문, 파일 이름): 원문}."""
    out = {}
    for gate, folder in FOLDERS.items():
        d = os.path.join(REPO, *folder.split("/"))
        for n in sorted(os.listdir(d)):
            if n.startswith("test_") and n.endswith(".py"):
                with open(os.path.join(d, n), encoding="utf-8") as fh:
                    out[(gate, n)] = fh.read()
    return out


def realdata_command(workflow):
    """워크플로의 실자료 단계 → (working-directory, [모듈.클래스 …]). run_checks.REALDATA와 같은 꼴."""
    step = workflow[workflow.index(REALDATA_STEP):]
    step = step[:step.index("\n      - ")] if "\n      - " in step else step.split("\n\n", 1)[0]
    cwd = re.search(r"^ +working-directory: (\S+)$", step, re.M).group(1)
    names = re.search(r"python -m unittest ([\w. ]+);", step).group(1).split()
    return cwd, names


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


# ---------- 검사 ----------

class RepoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = test_files()

    def test_no_gate_test_reads_a_generated_data_file(self):
        bad = []
        for (gate, name), src in self.files.items():
            for line, scope, path in problems(name, src):
                bad.append(f"{FOLDERS[gate]}/{name}:{line} {scope} → {path}")
        self.assertEqual(bad, [], "생성 data/ 파일을 읽는 테스트가 관문에 있다 — 클래스에 "
                         f'@unittest.skipIf(os.environ.get("{SKIP_VAR}") == "1", …)를 붙이고 워크플로의 실자료 명령에 더하거나, '
                         "일부러 남기는 것이면 ALLOW에 까닭과 함께 적는다")

    def test_every_allow_entry_is_still_used(self):
        used = set()
        for (gate, name), src in self.files.items():
            for _, scope, path in finder(src).refs():
                if PG.is_generated(path) and (name, scope) in ALLOW:
                    used.add((name, scope))
        self.assertEqual(sorted(set(ALLOW) - used), [], "쓰이지 않는 허용 줄 — 지운다")
        for key, why in ALLOW.items():
            self.assertGreater(len(why), 20, key)              # 까닭 없는 허용은 두지 않는다

    def test_known_reads_are_found(self):
        """찾기가 망가져 아무것도 못 찾고 지나가지 않게 — 이미 옮긴 실자료 테스트와 허용 줄이 찾아져야 한다."""
        found = {(name, scope) for (gate, name), src in self.files.items() for _, scope, path in finder(src).refs()
                 if PG.is_generated(path)}
        for want in [("test_ledger_build.py", "RealDataTest"), ("test_timeline_build.py", "RealDataTest"),
                     ("test_tic_fetch.py", "RealDataTest"), ("test_digest_more.py", "PublishedTest"),
                     ("test_digest_picks.py", "PublishedFileTest"), ("test_evening_site_more.py", "PublishedTest"), *ALLOW]:
            self.assertIn(want, found)
        hand = {(name, path) for (gate, name), src in self.files.items() for _, _, path in finder(src).refs()
                if not PG.is_generated(path)}
        for want in [("test_notes_build.py", "data/notes.json"), ("test_notes_charts.py", "data/notes_charts.json"),
                     ("test_calendar.py", "data/calendar.json"), ("test_evening_site.py", "data/sources.json")]:
            self.assertIn(want, hand)                          # 손 관리·운영자 파일은 찾되 관문에 남긴다

    def test_realdata_commands_name_the_skipped_classes(self):
        for gate in (RC.MORNING, RC.EVENING):
            cwd, names = realdata_command(read(".github", "workflows", WORKFLOWS[gate]))
            self.assertEqual((cwd, tuple(names)), RC.REALDATA[gate], gate)       # push 전 관문과 같은 명령
            self.assertEqual(cwd, FOLDERS[gate])
            listed = set()
            for dotted in names:
                mod, cls = dotted.split(".")
                src = self.files.get((gate, mod + ".py"))
                self.assertIsNotNone(src, dotted)                                 # 그 폴더에 있는 모듈
                f = finder(src)
                self.assertIn(cls, f.classes(), dotted)
                self.assertIn(cls, f.skipped_classes(), dotted)                   # 관문에서는 건너뛴다
                listed.add((mod + ".py", cls))
            marked = {(name, cls) for (g, name), src in self.files.items() if g == gate
                      for cls in finder(src).skipped_classes()}
            self.assertEqual(marked, listed, gate)              # 관문에서 뺀 것은 모두 봇 커밋 뒤에 돈다(어디서도 안 도는 테스트가 없게)

    def test_both_morning_gate_jobs_skip_the_real_data(self):
        """아침 CI의 관문은 두 잡이다(2026-11-29 — check: 핵심, update를 막는다 · tests: 나머지, 배포를 막는다). 둘 다 잡 환경에
        MRC_SKIP_REAL_DATA=1이어야 이 파일의 격리 규칙이 두 잡에 같이 선다. update 잡에는 없다(실자료 단계가 그 테스트를 돈다)."""
        import ci_gate_tests as CG
        jobs = CG.workflow_jobs(read(".github", "workflows", WORKFLOWS[RC.MORNING]))
        for name in ("check", "tests"):
            job = jobs[name]
            env = job[job.index("\n    env:\n"):job.index("\n    steps:\n")]
            self.assertRegex(env, rf'\n      {SKIP_VAR}: "1" ', name)
        self.assertNotIn(SKIP_VAR, jobs["update"])


class TrapTest(unittest.TestCase):
    """지어낸 테스트 원문 — 꼴마다 걸리는지, 걸리지 않아야 할 것은 지나가는지."""

    HEAD = 'import os, unittest\nREPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n'
    DECO = '@unittest.skipIf(os.environ.get("MRC_SKIP_REAL_DATA") == "1", "x")\n'

    def found(self, body, name="test_x.py"):
        return [(scope, path) for _, scope, path in problems(name, self.HEAD + body)]

    def test_each_shape_is_caught(self):
        shapes = {
            'class A(unittest.TestCase):\n    def test(self):\n        open(os.path.join(REPO, "data", "status.json"))\n':
                [("A", "data/status.json")],
            'class A(unittest.TestCase):\n    def test(self):\n        os.listdir(os.path.join(REPO, "data", "history"))\n':
                [("A", "data/history")],
            'class A(unittest.TestCase):\n    def test(self):\n        d = os.path.join(REPO, "data")\n'
            '        open(os.path.join(d, "digest", "x.json"))\n':
                [("A", "data/"), ("A", "data/digest/x.json")],
            'class A(unittest.TestCase):\n    DATA = os.path.join(REPO, "data")\n    def test(self):\n'
            '        open(os.path.join(self.DATA, "ledger.json"))\n':
                [("A", "data/"), ("A", "data/ledger.json")],
            'F = os.path.join(REPO, "data", "fi.json")\nclass A(unittest.TestCase):\n    def test(self):\n        open(F)\n':
                [("A", "data/fi.json")],
            'P = "data/people.json"\nG = os.path.join(REPO, *P.split("/"))\nclass A(unittest.TestCase):\n'
            '    def test(self):\n        open(G)\n':
                [("A", "data/people.json")],
            'class A(unittest.TestCase):\n    def test(self):\n        open(os.path.join(S.DATA, "digest_status.json"))\n':
                [("A", "data/digest_status.json")],
            'class A(unittest.TestCase):\n    def test(self):\n        open(os.path.join(REPO, "data", K.FILE))\n':
                [("A", "data/*")],
            'class A(unittest.TestCase):\n    def test(self):\n        open("data/public.json")\n':
                [("A", "data/public.json")],
            'if os.path.exists(os.path.join(REPO, "data", "a.json")):\n    pass\n':
                [("<module>", "data/a.json")],
            'FILE = "data/public.json"\nclass A(unittest.TestCase):\n    def test(self):\n        open(os.path.join(REPO, FILE))\n':
                [("A", "data/public.json")],
            'class A(unittest.TestCase):\n    def test(self):\n        (P.Path(REPO) / "data" / "oil.json").read_text()\n'
            '        (REPO / "data/history").iterdir()\n':
                [("A", "data/oil.json"), ("A", "data/history")],
            'D = REPO / "data"\nclass A(unittest.TestCase):\n    def test(self):\n        (D / "fx.json").read_text()\n':
                [("A", "data/fx.json")],
            'class A(unittest.TestCase):\n    def test(self):\n        open(f"{REPO}/data/tp.json")\n'
            '        open(f"{REPO}/data/digest/{day}.json")\n':
                [("A", "data/tp.json"), ("A", "data/digest/*.json")],
        }
        for body, want in shapes.items():
            with self.subTest(body=body):
                self.assertEqual(self.found(body), want)

    def test_decorated_hand_and_temporary_paths_pass(self):
        ok = [
            self.DECO + 'class A(unittest.TestCase):\n    def test(self):\n        open(os.path.join(REPO, "data", "status.json"))\n',
            self.DECO + 'class A(unittest.TestCase):\n    pass\nclass B(A):\n    def test(self):\n'
                        '        open(os.path.join(REPO, "data", "status.json"))\n',
            'class A(unittest.TestCase):\n    def test(self):\n        open(os.path.join(REPO, "data", "calendar.json"))\n'
            '        open(os.path.join(REPO, "data", "notes_charts.json"))\n        open(os.path.join(S.DATA, "sources.json"))\n',
            'class A(unittest.TestCase):\n    def test(self):\n        open(os.path.join(self.tmp, "data", "status.json"))\n'
            '        self.assertIn("data/status.json", page)\n        self.assertIn(\'getJson("data/oil.json")\', page)\n',
            'NAME = "README.md"\nclass A(unittest.TestCase):\n    def test(self):\n        open(os.path.join(REPO, NAME))\n'
            '        (REPO / "site" / "korea.js").read_text()\n        k = f"data/digest/{day}.json"\n'
            '        open(f"{self.tmp}/data/x.json")\n',
        ]
        for body in ok:
            with self.subTest(body=body):
                self.assertEqual(self.found(body), [])

    def test_other_decorators_do_not_count(self):
        body = '@unittest.skipUnless(NODE, "node")\nclass A(unittest.TestCase):\n    def test(self):\n' \
               '        open(os.path.join(REPO, "data", "digest.json"))\n'
        self.assertEqual(self.found(body), [("A", "data/digest.json")])

    def test_allow_list_is_per_file_and_scope(self):
        body = 'class DataFileTest(unittest.TestCase):\n    def test(self):\n        open(os.path.join(REPO, "data", "x.json"))\n'
        self.assertEqual(self.found(body, "test_fi_weekly.py"), [])
        self.assertEqual(self.found(body, "test_other.py"), [("DataFileTest", "data/x.json")])

    def test_realdata_command_reader(self):
        wf = ("      - name: 실자료 테스트(커밋 뒤 — 실패하면 메일)\n        id: realdata\n        working-directory: scripts\n"
              "        run: |\n          if ! python -m unittest a.RealDataTest b.PublishedTest; then\n            exit 1\n"
              "          fi\n      - name: 다음\n        run: python -m unittest c.Other;\n")
        self.assertEqual(realdata_command(wf), ("scripts", ["a.RealDataTest", "b.PublishedTest"]))


class ReadmeTest(unittest.TestCase):
    def test_readme_count(self):
        readme = read("README.md")
        m = re.search(r"\*\*아침 쪽 Python 테스트 (\d+)개 \+ node 테스트 (\d+)개\*\*\((.*?)\)와 \*\*저녁판", readme)
        py_part = m.group(3).split(" / node: ")[0]
        mine = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        self.assertRegex(py_part, rf"(^| · )관문 격리 {mine}( · |$)")
        self.assertIn("python -X utf8 scripts/test_gate_isolation.py", readme)


if __name__ == "__main__":
    unittest.main()
