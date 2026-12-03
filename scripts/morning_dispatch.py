#!/usr/bin/env python3
"""아침 판을 PC가 먼저 건다 — 이번 슬롯의 판이 main에 없으면 daily.yml을 source=pc로 실행한다 (2026-12-04, PC에서만 돈다).

왜:  GitHub의 예약 실행(cron UTC 월~금 22:17 = KST 화~토 07:17)은 몇 시간씩, 많게는 하루 가까이 늦는다(data/status.json의
     run.delay_min — 12-01 슬롯 1,152분, 12-02 슬롯은 23시간 뒤). 수동 실행(workflow_dispatch)은 늦지 않는다. 저녁판은 이미 PC가
     규칙판 실행을 먼저 건다(scripts/evening/picks_push.dispatch) — 아침도 같은 꼴로, PC 예약 작업 MacroMorningDispatch
     (scripts/evening/Evening-Summary.ps1 -ScheduleMorning — KST 화~토 07:25)가 이 스크립트를 부른다. 늦게 온 예약 실행은 check 잡이
     '이번 슬롯의 판 있음'으로 건너뛴다(scripts/ci_gate.py). source=pc 실행은 예약 실행과 같은 알림 규칙을 받는다(메일이 온다).

순서:
  (a) gh api로 main의 data/status.json을 읽어(raw) 이번 슬롯의 판이 이미 있는지 본다 — ci_gate.have_edition(ok이고 last_success ≥
      슬롯이고 data_date ≥ 슬롯 날짜, 슬롯은 ref_health.slot_of)과 같은 규칙. 있으면 code=have로 끝(아무것도 걸지 않는다).
  (b) 없으면 gh workflow run daily.yml --ref main -f source=pc 로 실행을 건다 → code=dispatched. 건 실행의 번호는 gh가 찍은
      실행 주소에서, 없으면 걸기 전후의 gh run list(workflow_dispatch · main, 최근 5개)를 견줘 더 큰 번호 가운데 가장 작은 것
      (RUN_TRIES번 RUN_POLL_S초 간격으로 본다 — 못 찾으면 run=?). 실행이 끝나기를 기다리지 않는다(결과는 GitHub의 알림 메일).
  (c) gh를 부르지 못했거나(없음 · 시간 초과) gh가 실패했으면(로그인 · 네트워크 · 권한) code=gh, 받은 것이 꼴이 아니면(상태 파일이
      JSON 객체가 아님) code=shape. 걸기 전 실행 목록만 못 읽은 것은 실패로 보지 않는다(실행은 걸고 run=?).
로그: 한 실행에 한 줄, 사용자 폴더의 .macro-notes/morning-dispatch.log(표준 출력에도) — 시각 · 코드 · 슬롯 날짜 · 실행 번호만
     (경로 · gh 출력 · 파일의 글은 싣지 않는다). 다른 PC 게시기의 로그 줄(people_push.note)과 같은 꼴이다.
실행:  python -X utf8 scripts/morning_dispatch.py --repo-dir <저장소 작업 폴더> [--log 파일] [--now ISO]
       gh는 그 폴더의 원격(origin)으로 저장소를 고른다 — 예약 작업은 게시 전용 폴더를 준다.
종료코드: 0 have · dispatched / 2 gh · shape / 1 예상하지 못한 실패(code=error kind=<예외 이름>)
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

from ci_gate import have_edition
from ref_health import slot_of

NAME = "morning_dispatch"
WORKFLOW = "daily.yml"
GH_S = 30                                            # gh 명령 하나의 시간 제한(초) — 최악(30 × 3 + 3 × (5 + 30))도 작업 제한 5분 안
RUN_TRIES, RUN_POLL_S = 3, 5                         # 건 실행의 번호를 찾는 횟수 · 간격(초)
STATUS = ("gh", "api", "repos/{owner}/{repo}/contents/data/status.json?ref=main", "-H", "Accept: application/vnd.github.raw+json")
RUNS = ("gh", "run", "list", "--workflow", WORKFLOW, "--event", "workflow_dispatch", "--branch", "main", "--limit", "5",
        "--json", "databaseId")
DISPATCH = ("gh", "workflow", "run", WORKFLOW, "--ref", "main", "-f", "source=pc")
RUN_URL_RE = re.compile(r"/actions/runs/([0-9]{1,20})\b")
WORD_RE = re.compile(r"[a-z]{1,20}|[0-9]{1,20}|[0-9]{4}-[0-9]{2}-[0-9]{2}|\?")
KIND_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,40}")


class Stop(Exception):
    """멈춘 사유 — 코드만 들고 다닌다(gh · shape)."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _call(run, cmd, repo):
    """명령 하나 → 출력(글자). 부르지 못했으면(없는 프로그램 · 시간 초과) 또는 종료코드가 0이 아니면 Stop("gh")."""
    try:
        r = run(list(cmd), cwd=repo, capture_output=True, timeout=GH_S)
    except (OSError, subprocess.SubprocessError):
        raise Stop("gh") from None
    if r.returncode != 0:
        raise Stop("gh")
    return (r.stdout or b"").decode("utf-8", "replace")


def read_status(run, repo):
    """main의 data/status.json → dict. gh가 실패하면 Stop("gh"), JSON 객체가 아니면 Stop("shape")."""
    out = _call(run, STATUS, repo)
    try:
        doc = json.loads(out)
    except ValueError:
        raise Stop("shape") from None
    if not isinstance(doc, dict):
        raise Stop("shape")
    return doc


def _runs(run, repo):
    """수동으로 건 daily 실행들(최근 5개)의 번호 → [int]. gh가 실패하면 Stop("gh"), 꼴이 틀리면 Stop("shape")."""
    out = _call(run, RUNS, repo)
    try:
        rows = json.loads(out)
    except ValueError:
        raise Stop("shape") from None
    if type(rows) is not list or not all(type(r) is dict and type(r.get("databaseId")) is int for r in rows):
        raise Stop("shape")
    return [r["databaseId"] for r in rows]


def dispatch(run, repo, sleep=time.sleep):
    """daily.yml을 source=pc로 건다 → 실행 번호(int) 또는 None(찾지 못함). 걸지 못했으면 Stop("gh")."""
    try:
        before = _runs(run, repo)
    except Stop:
        before = None                                # 목록을 못 읽어도 실행은 건다 — 번호만 모른다
    out = _call(run, DISPATCH, repo)
    m = RUN_URL_RE.search(out)
    if m:
        return int(m.group(1))
    if before is None:
        return None
    last = max(before, default=0)
    for _ in range(RUN_TRIES):
        sleep(RUN_POLL_S)
        try:
            mine = sorted(n for n in _runs(run, repo) if n > last)
        except Stop:
            continue
        if mine:
            return mine[0]
    return None


def run_once(repo, now, run=subprocess.run, sleep=time.sleep):
    """(code, slot 날짜, 실행 번호 | None). code = have · dispatched. 멈추면 Stop(gh · shape)."""
    day = slot_of(now).date().isoformat()
    if have_edition(read_status(run, repo), now):
        return "have", day, None
    return "dispatched", day, dispatch(run, repo, sleep)


def note(log, at, **facts):
    """로그 한 줄(표준 출력에도) — 코드 · 날짜 · 번호뿐이다. 정해 둔 꼴이 아닌 값은 가린다."""
    def show(k, v):
        ok = isinstance(v, str) and (KIND_RE if k == "kind" else WORD_RE).fullmatch(v)
        return v if ok else "(hidden)"
    line = f"{at} [{NAME}] run " + " ".join(f"{k}={show(k, v)}" for k, v in facts.items())
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")
    except OSError:
        pass                                         # 로그를 못 써도 결과는 그대로다


def log_path(a):
    if a.log:
        return os.path.abspath(a.log)
    return os.path.join(os.path.expanduser("~"), ".macro-notes", "morning-dispatch.log")


def parse(argv=None):
    ap = argparse.ArgumentParser(description="아침 판 — 이번 슬롯의 판이 main에 없으면 daily.yml을 source=pc로 건다(이 PC에서만)")
    ap.add_argument("--repo-dir", required=True, help="저장소 작업 폴더(gh가 그 원격으로 저장소를 고른다 — 읽기만)")
    ap.add_argument("--log", default=None, help="로그 파일(기본: 사용자 폴더의 .macro-notes/morning-dispatch.log)")
    ap.add_argument("--now", default=None, help="지금(ISO, 시간대 포함 — 기본: 지금). 시험용")
    return ap.parse_args(argv)


def main(argv=None, run=subprocess.run, sleep=time.sleep, clock=None):
    a = parse(argv)
    if a.now:
        now = datetime.datetime.fromisoformat(a.now)
        if now.tzinfo is None:
            print("--now에는 시간대가 있어야 한다", file=sys.stderr)
            return 2
    else:
        now = clock() if clock else datetime.datetime.now().astimezone()
    at = now.replace(microsecond=0).isoformat()      # 이 PC의 시각(오프셋 포함)
    log, day = log_path(a), slot_of(now).date().isoformat()
    try:
        code, day, number = run_once(os.path.abspath(a.repo_dir), now, run, sleep)
    except Stop as e:
        note(log, at, code=e.code, slot=day)
        return 2
    except Exception as e:                           # 예상하지 못한 실패 — 종류 이름만 남긴다
        note(log, at, code="error", slot=day, kind=type(e).__name__)
        return 1
    note(log, at, code=code, slot=day, **({"run": "?" if number is None else str(number)} if code == "dispatched" else {}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
