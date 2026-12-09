#!/usr/bin/env python3
"""push 전 관문 — 바꾼 곳의 CI 관문(daily.yml의 check·tests 잡, evening.yml의 verify 잡)을 한 명령으로 이 PC에서 돌린다.

무엇을 (순서대로):
  1. 공개 전 검사(scripts/check_blind.py) — 늘 먼저. 통과하지 못하면 뒤 단계를 돌리지 않는다.
     검사어는 check_blind가 읽는 정상 경로로만 넘긴다: 환경 변수 BLIND_PATTERNS가 있으면 그대로, 없으면 작업 트리 루트의
     .blind_patterns를 check_blind가 직접 읽는다. 둘 다 없고 여기가 git worktree이면 개발 사본(git-common-dir의 상위 폴더)의
     .blind_patterns를 읽어 check_blind 자식 과정의 환경 변수 BLIND_PATTERNS로만 준다 — 화면·로그·파일에 옮기지 않는다.
     어디서도 못 찾으면 종료코드 2.
  2. 바뀐 파일 = <base>...HEAD 차이 + 커밋 안 된 변경(스테이징 포함) + 추적 안 된 새 파일(.gitignore 제외). 이름 바꾸기는
     옛 이름과 새 이름을 둘 다 센다. 이것으로 관문을 고른다(규칙은 gates_for — 보수적으로, 애매하면 둘 다):
       저녁 관문  scripts/evening/ 아래, 또는 저녁 테스트가 읽는 바깥 경로(EVENING_READS — 저녁 테스트를 grep해 정했다)
       아침 관문  scripts/evening/ 밖의 경로 하나라도, 또는 아침 테스트가 훑는 scripts/evening/의 .py·.ps1
       둘 다     README.md, 어느 쪽에도 적지 않은 경로(MORNING_ONLY 밖 — .gitignore 같은 것), base를 찾지 못한 때, --all
     바뀐 것이 없으면 공개 전 검사만 하고 알린다.
  3. 관문 테스트 — CI처럼 MRC_SKIP_REAL_DATA=1(실자료 테스트는 문에서 뺀다), BLIND_PATTERNS는 넘기지 않는다(CI도 이 단계에는 없다).
       아침  python -m unittest discover -s scripts  →  node --test scripts/<이름> (목록은 test_page_parse.node_test_names())
       저녁  python -m unittest discover -s scripts/evening
     node가 PATH에 없으면 관문을 돌리기 전에 종료코드 2(CI에서는 node가 늘 있어, 없이 돌면 node 쪽 검사가 skip으로 지나간다).
     아침 CI는 같은 테스트를 두 잡으로 나눠 돈다(2026-11-29): check = 핵심(update를 막는다) · tests = 나머지 + node(배포만 막는다) —
     목록은 scripts/ci_gate_tests.py. 여기서는 사람이 push 전에 다 보도록 discover 전체를 그대로 돌리고, 결과 표의 아침 Python 줄에
     'CI: check=핵심 N · tests=나머지 M'(파일 수)을 적어 어느 쪽이 깨졌을 때 무엇이 멈추는지 보이게 한다.
  4. 실자료 테스트(봇 커밋 뒤 '경고만' 단계와 같은 것 — 저장소의 data/를 읽는다)를 고른 관문마다 끝에 따로. 실패해도 경고로만
     적고 종료코드에 넣지 않는다. --no-realdata면 건너뛴다.
  5. 끝에 단계별 결과·시간 표.
왜:  CI 관문은 push가 이미 공개된 뒤에 돈다. pre-push 훅(.githooks/pre-push)은 PC 게시기의 git push 제한(PUSH_S 660초 =
     공개 전 검사 600초 + 훅의 나머지 60초) 안에 들어야 해 가벼운 검사 셋만 돌린다 — 이 명령은 훅에 넣지 않고 사람이 push 전에 돌린다.
출력: 자식 과정의 출력은 그대로 보인다. 이 명령 자신은 검사어·비밀값을 싣지 않는다 — 바뀐 파일 이름도 검사어가 든 것은 가린다.
     다만 자식 출력(unittest의 ResourceWarning 등)에는 이 PC의 임시 경로가 실려 검사어에 걸릴 수 있다 — 이 명령의 출력을
     공개 로그·이슈·채팅에 그대로 붙이지 않는다.
실행:  python -X utf8 scripts/run_checks.py [--all] [--base REF(기본 origin/main)] [--no-realdata] [--list]
       --list  돌릴 것만 보여 주고 끝낸다(아무것도 돌리지 않는다. 종료코드 0 — 바뀐 파일을 git에서 읽지 못하면 2)
               검사어를 못 찾아도 계획은 끝까지 보인다(첫 줄에 '검사 불가가 된다'를 적고, 바뀐 파일 이름은 싣지 않는다)
       네트워크 요청을 하지 않는다(base는 받아 둔 원격 추적 가지를 그대로 쓴다 — 새로 받으려면 먼저 git fetch).
종료코드: 0 통과 / 1 실패(공개 전 검사 발견 · 관문 테스트 실패) / 2 검사 불가(검사어 없음 · node 없음 · git 오류) — 2는 통과가 아니다.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check_blind as CB  # noqa: E402 — 바뀐 파일 이름을 가릴 때 같은 비교(fold·Report)를 쓴다

PATTERN_FILE = ".blind_patterns"
ENV = "BLIND_PATTERNS"
SKIP = "MRC_SKIP_REAL_DATA"
MORNING, EVENING = "아침", "저녁"

# 저녁 테스트(scripts/evening/test_*.py)가 scripts/evening/ 밖에서 읽는 것 — grep으로 확인(2026-11-28):
#   site/ 전체(test_site_gate가 test_site_origin·test_study_site를 싣는다, test_evening_site는 evening.js·css·index.html)
#   data/ (sources·calendar·digest*·overrides·picks, test_preview가 옮기는 아침 자료, test_site_origin의 data/ 검사)
#   .github/ (evening.yml·daily.yml·ISSUE_TEMPLATE/takedown.md) · README.md(test_digest_near 등)
#   scripts/test_site_origin.py · scripts/test_study_site.py · scripts/study_*(공부 화면 자료·가짜) · scripts/check_blind.py(워크플로 대조)
#   scripts/test_digest_*(test_evening_workflow가 아침 폴더에 저녁 테스트가 없는지 본다)
#   scripts/ci_gate_tests.py(test_evening_workflow가 아침 CI 목록에 저녁 테스트 이름이 없는지 본다 — 2026-11-29)
EVENING_READS = ("site/", "data/", ".github/", "README.md", "scripts/test_site_origin.py", "scripts/test_study_site.py",
                 "scripts/study_", "scripts/test_study_", "scripts/check_blind.py", "scripts/test_digest_",
                 "scripts/ci_gate_tests.py")
# 아침 관문만으로 판단이 서는 바깥 경로 — 이 밖(그리고 EVENING_READS 밖)은 판단이 서지 않는 것으로 보고 둘 다 돌린다
MORNING_ONLY = ("scripts/", "notes/", ".githooks/", "requirements.txt")
BOTH = ("README.md",)

# CI 명령과 같은 것 — test_run_checks.py가 워크플로 원문에 이 글자가 그대로 있는지 대조한다
MORNING_UNIT = ("-m", "unittest", "discover", "-s", "scripts")
EVENING_UNIT = ("-m", "unittest", "discover", "-s", "scripts/evening")
# 관문에서 뺀(MRC_SKIP_REAL_DATA skip 장식) 클래스 전부 — test_gate_isolation.py가 장식 붙은 클래스와 이 목록·워크플로를 대조한다
REALDATA = {MORNING: ("scripts", ("test_ledger_build.RealDataTest", "test_timeline_build.RealDataTest",
                                  "test_tic_fetch.RealDataTest")),
            EVENING: ("scripts/evening", ("test_digest_more.PublishedTest", "test_digest_picks.PublishedFileTest",
                                          "test_evening_site_more.PublishedTest"))}

PASS, FAIL, UNABLE, WARN, SKIPPED = "통과", "실패", "검사 불가", "경고", "건너뜀"


class Unable(Exception):
    """검사 불가(종료코드 2) — 메시지에 검사어·경로·git 오류 원문을 넣지 않는다."""


# ---------- 바깥과 닿는 곳(테스트가 바꿔 끼운다) ----------

class Runner:
    """자식 과정 실행기. run은 출력을 가로채지 않고 그대로 흘리며 종료코드만 돌려준다. git은 출력을 바이트로 받는다."""

    def __init__(self, repo=REPO):
        self.repo = repo

    def run(self, argv, cwd, env):
        sys.stdout.flush()
        sys.stderr.flush()
        return subprocess.call(list(argv), cwd=cwd, env=env)

    def git(self, *args):
        """(종료코드, stdout 바이트). stderr는 버린다 — git 오류 원문에 경로가 실릴 수 있다."""
        r = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=self.repo, capture_output=True)
        return r.returncode, r.stdout

    def read_bytes(self, path):
        """파일이 없으면 None."""
        if not os.path.isfile(path):
            return None
        with open(path, "rb") as f:
            return f.read()


def _git_out(runner, *args):
    rc, out = runner.git(*args)
    if rc != 0:
        raise Unable(f"git {args[0]} 실패(rc={rc})")
    return out


def _names(out):
    return [CB.decode_path(n) for n in out.split(b"\x00") if n]


# ---------- 1. 검사어 위치 ----------

def find_patterns(runner, environ):
    """(어디서 — 사람이 읽는 이름, check_blind 자식에게 더할 환경 변수 dict, 이름 가리기에 쓸 검사어 글자 또는 None).
    글자는 이 과정 안에서만 쓴다(출력·파일 금지). 못 찾으면 Unable."""
    if environ.get(ENV):
        return "환경 변수 BLIND_PATTERNS", {}, environ[ENV]
    top = CB.decode_path(_git_out(runner, "rev-parse", "--show-toplevel")).strip()
    here = runner.read_bytes(os.path.join(top, PATTERN_FILE))
    if here is not None:
        return "작업 트리의 .blind_patterns", {}, CB.as_text(here)
    common = CB.decode_path(_git_out(runner, "rev-parse", "--git-common-dir")).strip()
    common = os.path.join(runner.repo, common)        # 상대 경로(개발 사본에서는 '.git')면 실행 폴더 기준, 절대 경로면 그대로
    dev = os.path.dirname(os.path.normpath(common))
    if os.path.normcase(os.path.normpath(dev)) != os.path.normcase(os.path.normpath(top)):
        data = runner.read_bytes(os.path.join(dev, PATTERN_FILE))
        if data is not None:
            text = CB.as_text(data)
            if text is None:
                raise Unable("개발 사본의 검사어 파일을 UTF-8 텍스트로 읽을 수 없다 — UTF-8로 다시 저장할 것")
            return "개발 사본의 .blind_patterns(이 worktree에는 없어 환경 변수로 넘긴다)", {ENV: text}, text
    raise Unable("검사어 없음: 작업 트리·개발 사본의 .blind_patterns 또는 환경 변수 BLIND_PATTERNS가 필요하다")


def masker(text):
    """바뀐 파일 이름을 화면에 낼 때 쓰는 함수 — 검사어가 든 이름은 check_blind와 같은 방식으로 가린다.
    검사어를 모르면(None) 이름을 아예 싣지 않는다."""
    if text is None:
        return None
    pats = set()
    for line in text.removeprefix(CB.BOM).splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            pats.add(CB.fold(line))
    rep = CB.Report(sorted(pats))
    return rep.name


# ---------- 2. 바뀐 파일과 관문 ----------

def changed_files(runner, base):
    """(정렬한 경로 목록, base를 찾았는가). base를 못 찾으면 커밋 안 된 것·새 파일만 모으고 False."""
    paths = set()
    rc, _ = runner.git("rev-parse", "--verify", "-q", base + "^{commit}")
    base_ok = rc == 0
    if base_ok:
        paths.update(_names(_git_out(runner, "diff", "-z", "--name-only", "--no-renames", base + "...HEAD")))
    paths.update(_names(_git_out(runner, "diff", "-z", "--name-only", "--no-renames", "HEAD")))
    paths.update(_names(_git_out(runner, "ls-files", "-z", "--others", "--exclude-standard")))
    return sorted(paths), base_ok


def _under(path, prefixes):
    return any(path == p or path.startswith(p) for p in prefixes)


def gates_for(path):
    """경로 하나가 부르는 관문 집합. 보수적으로 — 애매하면 둘 다."""
    path = path.replace("\\", "/")
    if path.startswith("scripts/evening/"):
        rest = path[len("scripts/evening/"):]
        # 아침 테스트가 scripts/evening/의 .py(import 검사)와 Evening-Summary.ps1을 읽는다(test_fi_weekly·test_people_push)
        if "/" not in rest and rest.endswith((".py", ".ps1")):
            return {MORNING, EVENING}
        return {EVENING}
    if path.endswith(".jsonl"):                     # 화면 폴더 검사(저녁 묶음에도 실린다)가 저장소 어디의 .jsonl이든 막는다
        return {MORNING, EVENING}
    if _under(path, BOTH) or _under(path, EVENING_READS):
        return {MORNING, EVENING}
    if _under(path, MORNING_ONLY):
        return {MORNING}
    return {MORNING, EVENING}                       # 판단이 서지 않는 경로


def pick_gates(paths, base_ok, all_):
    """(관문 집합, 관문별 이유 경로 목록 dict, 사람이 읽는 이유 줄 목록)."""
    if all_:
        return {MORNING, EVENING}, {}, ["--all — 두 관문을 모두 돌린다"]
    why = {MORNING: [], EVENING: []}
    for p in paths:
        for g in gates_for(p):
            why[g].append(p)
    gates = {g for g, ps in why.items() if ps}
    notes = []
    if not base_ok:
        gates = {MORNING, EVENING}
        notes.append("base를 찾지 못했다 — 무엇이 바뀌었는지 다 알 수 없어 두 관문을 모두 돌린다(git fetch 뒤 다시 돌리면 좁혀진다)")
    return gates, why, notes


# ---------- 3·4. 돌릴 단계 ----------

class Step:
    def __init__(self, name, cmds, cwd, env, warn_only=False, kind="gate", note=""):
        self.name, self.cmds, self.cwd, self.env, self.warn_only, self.kind = name, cmds, cwd, env, warn_only, kind
        self.note = note                            # 결과 표의 덧말(아침 Python — CI의 두 잡 나누기)


def gate_env(environ):
    env = {k: v for k, v in environ.items() if k != ENV}
    env[SKIP] = "1"
    return env


def realdata_env(environ):
    return {k: v for k, v in environ.items() if k not in (ENV, SKIP)}


def node_names():
    import test_page_parse                         # 손 목록 금지 — CI 대조 테스트와 같은 규칙
    return test_page_parse.node_test_names()


def ci_split_note():
    """아침 Python 줄의 덧말 — CI는 같은 테스트를 check(핵심) · tests(나머지)로 나눠 돈다(ci_gate_tests.py, 파일 수)."""
    import ci_gate_tests as CG
    return f"CI: check=핵심 {len(CG.CORE)} · tests=나머지 {len(CG.REST)}(파일 수 — scripts/ci_gate_tests.py)"


def plan(gates, realdata, environ, python, node, repo=REPO, names=None):
    """돌릴 단계 목록(공개 전 검사는 빼고). 아침이 먼저, 실자료는 맨 끝."""
    py = (python, "-X", "utf8")
    steps = []
    if MORNING in gates:
        steps.append(Step("아침 Python 단위 테스트", [py + MORNING_UNIT], repo, gate_env(environ), note=ci_split_note()))
        names = node_names() if names is None else names
        steps.append(Step(f"아침 node 테스트 {len(names)}개", [(node, "--test", "scripts/" + n) for n in names], repo, gate_env(environ)))
    if EVENING in gates:
        steps.append(Step("저녁 테스트", [py + EVENING_UNIT], repo, gate_env(environ)))
    for g in (MORNING, EVENING):
        if g in gates and realdata:
            cwd, tests = REALDATA[g]
            steps.append(Step(f"{g} 실자료 테스트(경고만)", [py + ("-m", "unittest") + tests],
                              os.path.join(repo, *cwd.split("/")), realdata_env(environ), warn_only=True, kind="realdata"))
    return steps


# ---------- 5. 결과 ----------

def combine(results):
    """[(이름, 결과, 초)] → 종료코드. 경고·건너뜀은 넣지 않는다. 실패가 있으면 1, 없고 검사 불가가 있으면 2."""
    states = [r[1] for r in results]
    if FAIL in states:
        return 1
    if UNABLE in states:
        return 2
    return 0


def _cols(s):
    """고정폭 화면에서 차지하는 칸 수 — 한글 같은 넓은 글자는 두 칸."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def _pad(s, n):
    return s + " " * max(0, n - _cols(s))


def table(results):
    width = max([_cols("단계")] + [_cols(r[0]) for r in results])
    sw = max([_cols("결과")] + [_cols(r[1]) for r in results])
    lines = ["", "── 결과 " + "─" * 40, f"{_pad('단계', width)}  {_pad('결과', sw)}  시간"]
    for name, state, secs, *extra in results:
        t = "-" if secs is None else f"{secs:.1f}초"
        line = f"{_pad(name, width)}  {_pad(state, sw)}  {t}"
        if extra and extra[0]:
            line += "  — " + extra[0]
        lines.append(line)
    return lines


def blind_state(rc):
    """check_blind 종료코드 → 결과. 0 통과 · 1 발견(실패) · 그 밖(2 검사 불가, 비정상 종료 코드)은 검사 불가 —
    check_blind.main이 예기치 못한 오류를 2로 돌리는 것과 같은 뜻."""
    return PASS if rc == 0 else FAIL if rc == 1 else UNABLE


def main(argv=None, runner=None, environ=None, which=shutil.which, out=print, clock=time.monotonic, python=sys.executable,
         names=None):
    ap = argparse.ArgumentParser(description="push 전에 바꾼 곳의 CI 관문을 한 명령으로")
    ap.add_argument("--all", action="store_true", help="바뀐 곳과 상관없이 아침·저녁 관문을 모두")
    ap.add_argument("--base", default="origin/main", help="바뀐 파일을 셀 기준(기본 origin/main, <base>...HEAD)")
    ap.add_argument("--no-realdata", action="store_true", help="실자료 테스트(경고만)를 건너뛴다")
    ap.add_argument("--list", action="store_true", help="돌릴 것만 보여 주고 끝낸다")
    a = ap.parse_args(argv)
    runner = runner or Runner()
    environ = dict(os.environ if environ is None else environ)
    results = []

    def finish(rc):
        for line in table(results):
            out(line)
        out({0: "통과", 1: "실패", 2: "검사 불가 — 통과가 아니다"}[rc] + f" (종료코드 {rc})")
        return rc

    # 1. 검사어 위치
    try:
        source, extra, text = find_patterns(runner, environ)
    except Unable as e:
        if not a.list:
            out(f"검사 불가: {e}")
            results.append(("공개 전 검사", UNABLE, None, "검사어를 찾지 못했다"))
            return finish(2)
        # --list는 계획만 보인다 — 계획은 검사어와 상관없으니 끝까지 보여 주되, 이름을 가릴 수 없어 파일 이름은 싣지 않는다
        out(f"공개 전 검사: 검사 불가가 된다 — {e}")
        source, extra, text = None, {}, None
    name = masker(text)

    # 2. 바뀐 파일·관문
    try:
        paths, base_ok = changed_files(runner, a.base)
    except Unable as e:
        out(f"검사 불가: {e}")
        return 2 if a.list else finish(2)
    gates, why, notes = pick_gates(paths, base_ok, a.all)
    if source:
        out(f"공개 전 검사: 검사어는 {source}")
    out(f"바뀐 파일 {len(paths)}개(기준 {a.base}...HEAD + 커밋 안 된 변경 + 새 파일)" + ("" if base_ok else " — base 없음"))
    for n in notes:
        out("  " + n)
    for g in (MORNING, EVENING):
        if why.get(g):
            shown = ", ".join(name(p) for p in why[g][:5]) if name else "(이름은 싣지 않는다)"
            more = f" 외 {len(why[g]) - 5}개" if len(why[g]) > 5 else ""
            out(f"  {g} 관문 — {shown}{more}")
    if not gates:
        out("  바뀐 것이 없다 — 공개 전 검사만 돌린다")

    node = which("node")
    steps = plan(gates, not a.no_realdata, environ, python, node or "node", names=names)
    if a.list:
        out("돌릴 것:")
        out("  1. 공개 전 검사  python -X utf8 scripts/check_blind.py")
        for i, s in enumerate(steps, 2):
            shown = f"({len(s.cmds)}개 명령 — node --test scripts/<이름>)" if len(s.cmds) > 1 else " ".join(("python",) + tuple(s.cmds[0][1:]))
            out(f"  {i}. {s.name}  {shown}" + (f"  [폴더 {os.path.relpath(s.cwd, runner.repo).replace(os.sep, '/')}]" if s.kind == "realdata" else "")
                + (f"  — {s.note}" if s.note else ""))
        if gates and not node:
            out("  node가 PATH에 없다 — 실제로 돌리면 검사 불가(2)로 멈춘다")
        return 0

    # 1. 공개 전 검사(늘 먼저 — 통과하지 못하면 멈춘다)
    out("\n== 공개 전 검사 ==")
    env = dict(environ, **extra)                    # 검사어는 이 자식에게만 — 관문 단계의 환경에는 싣지 않는다
    t0 = clock()
    rc = runner.run((python, "-X", "utf8", os.path.join("scripts", "check_blind.py")), runner.repo, env)
    results.append(("공개 전 검사", blind_state(rc), clock() - t0, ""))
    if rc != 0:
        for s in steps:
            results.append((s.name, SKIPPED, None, "공개 전 검사를 먼저 통과해야 한다"))
        return finish(1 if blind_state(rc) == FAIL else 2)
    if not gates:
        return finish(0)
    if not node:
        out("검사 불가: node가 PATH에 없다 — CI의 node 테스트를 이 PC에서 돌릴 수 없다")
        results.append(("node 찾기", UNABLE, None, "node 없음"))
        return finish(2)

    # 3·4. 관문, 그다음 실자료
    for s in steps:
        out(f"\n== {s.name} ==")
        t0, bad = clock(), []
        for cmd in s.cmds:
            if runner.run(cmd, s.cwd, s.env) != 0:
                bad.append(os.path.basename(cmd[-1]) if len(s.cmds) > 1 else "")
        secs = clock() - t0
        if not bad:
            results.append((s.name, PASS, secs, s.note))
        elif s.warn_only:
            results.append((s.name, WARN, secs, "실패했지만 경고만 — 새 data/와 테스트의 기대가 어긋난다(종료코드에 넣지 않는다)"))
        else:
            results.append((s.name, FAIL, secs, ", ".join(b for b in bad if b) or s.note))
    return finish(combine(results))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
