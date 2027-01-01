#!/usr/bin/env python3
"""아침 CI 테스트 나누기 — daily.yml의 check(핵심) · tests(나머지) 잡이 돌릴 아침 테스트 목록과 그 실행기 (2026-11-29).

무엇을:
  CORE  update 잡을 막는 핵심 Python 테스트(check 잡, 공개 전 검사 다음). 규칙: 그 테스트가 import하는 제품 모듈(scripts/의
        test_ 아닌 .py) 가운데 update 잡이 실제로 돌리는 모듈이 있는 것 — update 잡 명령(daily.yml의 'python scripts/<이름>.py')과
        그 명령들이 import하는 scripts/ 모듈 전부(닫힘, update_modules). 그 밖에 일부러 핵심에 두는 것은 CORE_WHY에 까닭과 함께.
  REST  나머지 Python 테스트(tests 잡) — 화면 · README · 연준 인물 · 공부 · 용어 · 노트 화면 · PC 층 게시기 · 운영 문서(RUNBOOK). update는 기다리지
        않고, 배포(pages_build)만 이 잡의 성공을 요구한다(검사 안 된 site/는 내보내지 않는다).
  node  scripts/test_*.cjs(test_study_*는 빼고 — test_study_site.py가 부른다). 목록은 test_page_parse.node_test_names()를 그대로 쓴다
        (손 목록 금지). 모두 화면 그리기 테스트라 tests 잡에서 돈다.
  두 목록은 파일 이름이다. 모든 scripts/test*.py(= python -m unittest discover -s scripts가 찾는 것)가 둘 가운데 정확히 하나에
  있어야 하고, 분류 규칙과 맞는지는 scripts/test_ci_gate_tests.py가 본다 — 새 테스트 파일을 만들면 여기에 적지 않고는 지나가지 못한다.
왜:  전에는 check 잡이 공개 전 검사 → 아침 Python 전부 → node 전부를 통과해야 update가 돌았다. README 숫자 · 화면 문구 · 인물 페이지
     테스트 하나만 깨져도 그날 FRED 판정 · 상태 기록 · data/history가 모두 빠졌다(그날 기록은 나중에 만들 수 없다 — 2026-11-29 감사
     ci-2). check 소요도 7주 사이 17초 → 94초로 늘어 10분 제한에 다가갔다.
한계:  나누기는 파일 단위다. 핵심 파일(참고 카드 · 장부 · 연표 · 가드 · 관문 테스트 등) 안의 README 숫자 단언('아침 쪽 Python 테스트
     N개')과 site/index.html 배선 단언(카드 StaticTest)은 아직 check에 남아 update를 막는다 — 이번에 빠진 것은 화면 · README ·
     인물 '전용' 파일뿐이다. 그런 단언 하나로 update가 막히는 일이 생기면 파일이 아니라 클래스 단위 나누기(StaticTest · README
     클래스를 tests 잡으로)를 검토한다.
실행:  python scripts/ci_gate_tests.py core|rest [--summary 파일]   — 그 목록을 unittest로(종료코드 0 통과 / 1 실패)
       python scripts/ci_gate_tests.py node [--summary 파일]        — node --test scripts/<이름>을 하나씩(0 / 1 실패 / 2 node 없음)
       python scripts/ci_gate_tests.py list                         — 분류와 개수만(아무것도 돌리지 않는다)
       --summary를 주면(워크플로: $GITHUB_STEP_SUMMARY) 개수 · 소요 · 결과 한 줄을 덧붙인다(이름 · 숫자뿐).
       MRC_SKIP_REAL_DATA는 건드리지 않는다 — 워크플로의 잡 환경 그대로(실자료 테스트는 봇 커밋 뒤에 따로 돈다).
"""
import argparse
import ast
import os
import re
import shutil
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
WORKFLOW = os.path.join(REPO, ".github", "workflows", "daily.yml")
UPDATE_JOB = "update"

# 핵심 — update 잡이 돌리는 모듈을 import하는 테스트(규칙) + CORE_WHY
CORE = (
    "test_agents_md.py", "test_ai_invest_fetch.py", "test_cds_fetch.py", "test_check_blind.py", "test_ci_gate.py", "test_ci_gate_tests.py",
    "test_claude_guard.py", "test_credit_fetch.py", "test_fedbs_fetch.py", "test_foreign_push.py", "test_gate_isolation.py", "test_korea_issuance.py",
    "test_korea_market.py", "test_korea_msb.py", "test_korea_reliability.py", "test_ktb_fetch.py", "test_ledger_build.py",
    "test_liquidity_fetch.py", "test_lp_fetch.py", "test_macro_fetch.py", "test_maintenance_check.py", "test_notes_build.py",
    "test_oil_fetch.py", "test_ois_fetch.py", "test_prepush_guard.py", "test_ref_health.py", "test_regime.py",
    "test_render_charts.py", "test_render_public.py", "test_run_checks.py", "test_sec_fetch.py", "test_shared_files.py",
    "test_supply_fetch.py", "test_tic_fetch.py", "test_timeline_build.py", "test_tp_fetch.py", "test_write_status.py",
)
# 나머지 — update 잡의 모듈을 import하지 않는 테스트
REST = (
    "test_fed_map_site.py", "test_fi_weekly.py", "test_glossary_site.py", "test_morning_dispatch.py", "test_notes_charts.py", "test_notes_site.py", "test_page_parse.py",
    "test_people_push.py", "test_people_site.py", "test_runbook.py", "test_site_origin.py", "test_site_static.py",
    "test_study_site.py",
)
# update 잡의 모듈을 import하지 않지만 핵심에 두는 것 — 까닭. 쓰이지 않는 줄(이미 규칙으로 핵심인 테스트)은 테스트가 막는다
CORE_WHY = {
    "test_check_blind.py": "공개 전 검사(check_blind.py)를 자식 과정으로 돌린다 — update가 새 산출물과 봇 커밋 rebase 뒤에 같은 검사를 돈다",
    "test_shared_files.py": "fred_fetch.py · regime_rules.py(수집·판정이 import)의 해시 고정 — 비공개 저장소와 어긋난 판정 코드로 갱신하지 않게",
    "test_gate_isolation.py": "관문 격리 — 봇 자료를 읽는 테스트가 관문에 끼어 다음 예약 실행의 문을 막지 않는지, 실자료 명령(update 잡)과 맞는지",
    "test_run_checks.py": "push 전 관문 — 이 PC의 관문 명령이 CI(check · tests 잡)와 같은지",
    "test_prepush_guard.py": "push 가드 — 봇 커밋의 생성 파일 목록을 워크플로의 git add와 대조한다(update의 봇 커밋)",
    "test_claude_guard.py": "AI 도구 가드 — 해시 고정 파일 · 워크플로를 AI가 고치지 못하게 하는 장치의 테스트",
    "test_agents_md.py": "작업 지침 — 짝 모듈 · 해시 고정 파일 목록이 저장소와 맞는지(AI 도구가 지키는 금지 목록)",
    "test_ci_gate_tests.py": "이 분류 자체 — 새 테스트가 분류되지 않은 채 지나가거나 update 모듈 테스트가 tests 잡으로 새지 않게",
}
SUBCOMMANDS = ("core", "rest", "node", "list")
LABEL = {"core": "핵심 Python 테스트(check)", "rest": "나머지 Python 테스트(tests)", "node": "node 테스트(tests)"}


# ---------- 분류 재료 ----------

def test_file_names(folder=HERE):
    """discover(-s scripts, 기본 무늬 test*.py)가 찾는 파일 이름 — 하위 폴더는 꾸러미(__init__.py)가 아니라 찾지 않는다."""
    return sorted(n for n in os.listdir(folder) if n.startswith("test") and n.endswith(".py")
                  and os.path.isfile(os.path.join(folder, n)))


def product_modules(folder=HERE):
    """scripts/의 제품 모듈 이름(test로 시작하지 않는 .py)."""
    return {n[:-3] for n in os.listdir(folder) if n.endswith(".py") and not n.startswith("test")}


def imported(path, names):
    """파일이 import하는 최상위 모듈 가운데 names에 든 것(구문 트리 — import · from … import · importlib.import_module("…"))."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=path)
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            out.add(node.module.split(".")[0])
        elif (isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", None)) in ("import_module", "__import__")
              and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            out.add(node.args[0].value.split(".")[0])
    return out & set(names)


def workflow_jobs(text):
    """{잡 이름: 그 잡의 글} — jobs: 아래 두 칸 들여쓴 이름으로 가른다(test_oil_fetch.workflow_jobs와 같은 방식)."""
    out, name = {}, None
    for line in text.split("\njobs:\n", 1)[1].split("\n"):
        m = re.fullmatch(r"  ([a-z_]+):", line)
        if m:
            name = m.group(1)
            out[name] = []
        elif name:
            out[name].append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def update_commands(text):
    """update 잡이 'python scripts/<이름>.py'로 돌리는 모듈 이름(주석 줄은 뺀다)."""
    job = workflow_jobs(text)[UPDATE_JOB]
    code = "\n".join(x for x in job.split("\n") if not x.lstrip().startswith("#"))
    return set(re.findall(r"\bpython scripts/(\w+)\.py\b", code))


def update_modules(text, folder=HERE):
    """update 잡이 실제로 돌리는 모듈 — 명령의 모듈과 그것들이 import하는 scripts/ 제품 모듈 전부(닫힘)."""
    names = product_modules(folder)
    seen, todo = set(), sorted(update_commands(text) & names)
    while todo:
        m = todo.pop()
        if m not in seen:
            seen.add(m)
            todo.extend(imported(os.path.join(folder, m + ".py"), names) - seen)
    return seen


def classify(text, folder=HERE):
    """{파일 이름: (CORE 또는 REST가 맞는 쪽 'core'·'rest', 그 테스트가 import하는 update 모듈 목록)} — 규칙만(CORE_WHY 전)."""
    upd, names = update_modules(text, folder), product_modules(folder)
    out = {}
    for n in test_file_names(folder):
        hit = sorted(imported(os.path.join(folder, n), names) & upd)
        out[n] = ("core" if hit else "rest", hit)
    return out


def node_names():
    import test_page_parse                         # 손 목록 금지 — 화면 안전망 테스트와 같은 규칙
    return test_page_parse.node_test_names()


# ---------- 실행 ----------

def summary_line(path, label, count, secs, ok):
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"- {label}: {count}개 · {secs:.1f}초 · {'통과' if ok else '실패'}\n")


def run_unittest(files, stream=None):
    """(성공했는가, 돌린 테스트 수)."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    argv, sys.argv = sys.argv, sys.argv[:1]         # 이 명령의 인자가 테스트 안의 argparse(argv=None)에 새지 않게
    try:
        suite = unittest.TestLoader().loadTestsFromNames([n[:-3] for n in files])
        result = unittest.TextTestRunner(stream=stream or sys.stderr).run(suite)
    finally:
        sys.argv = argv
    return result.wasSuccessful(), result.testsRun


def run_node(names, node, run=subprocess.call):
    """(실패한 이름 목록)."""
    bad = []
    for n in names:
        sys.stdout.flush()
        if run([node, "--test", "scripts/" + n], cwd=REPO) != 0:
            bad.append(n)
    return bad


def main(argv=None, which=shutil.which, clock=time.monotonic, out=print):
    ap = argparse.ArgumentParser(description="아침 CI 테스트 나누기(check=핵심 · tests=나머지)")
    ap.add_argument("what", choices=SUBCOMMANDS)
    ap.add_argument("--summary", default=None, help="개수 · 소요 · 결과 한 줄을 덧붙일 파일(워크플로: $GITHUB_STEP_SUMMARY)")
    a = ap.parse_args(argv)
    if a.what == "list":
        out(f"핵심(check) {len(CORE)}개 파일 · 나머지(tests) {len(REST)}개 파일 · node(tests) {len(node_names())}개")
        for group, files in (("core", CORE), ("rest", REST), ("node", node_names())):
            for n in files:
                why = CORE_WHY.get(n)
                out(f"  {group:4}  {n}" + (f"  — {why}" if why else ""))
        return 0
    t0 = clock()
    if a.what == "node":
        node = which("node")
        if not node:
            out("::error::node가 PATH에 없다 — node 테스트를 돌릴 수 없다")
            return 2
        names = node_names()
        bad = run_node(names, node)
        if bad:
            out("::error::node 테스트 실패: " + ", ".join(bad))
        summary_line(a.summary, LABEL["node"], len(names), clock() - t0, not bad)
        return 1 if bad else 0
    ok, count = run_unittest(CORE if a.what == "core" else REST)
    summary_line(a.summary, LABEL[a.what], count, clock() - t0, ok)
    return 0 if ok else 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
