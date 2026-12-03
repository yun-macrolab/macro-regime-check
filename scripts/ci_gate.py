#!/usr/bin/env python3
"""아침 실행 관문 — daily.yml check 잡이 부른다 (2026-12-04, 감사 ci-7 · PC가 아침 실행을 먼저 거는 것과 함께).

daily-skip  두 가지를 정해 잡 출력으로 낸다.
  scheduled  이 실행이 예약 실행과 같은 알림 규칙을 받는가 = 예약 실행(schedule) 또는 PC가 건 실행(workflow_dispatch의
             source=pc — scripts/morning_dispatch.py). 운영자가 Actions 화면에서 누른 수동 실행(source=manual — 기본값) · push는
             아니다. daily.yml은 이 값 하나로 알림을 가른다: ref_health · maintenance_check의 --event, 상태 기록의 예약 지연,
             alert의 참고 카드 · 잡무 달력 · 예약 지연 메일(식을 여러 곳에 되풀이하지 않게 — 규칙은 여기 하나).
  skip       이번 슬롯의 판이 이미 main에 있어 update · 배포를 건너뛸 것인가 = scheduled이고 data/status.json(그 실행이 받은 main의
             끝)이 ok이고, last_success(시간대 있는 시각) ≥ 슬롯이고, data_date ≥ 슬롯 날짜. 슬롯 = 지금 이전의 마지막 UTC 월~금
             22:17(ref_health.slot_of — 상태 기록 · 참고 카드 점검과 같은 규칙). 운영자가 누른 수동 실행은 건너뛰지 않는다(다시 돌리려고
             누른 것이다).
  전에는 예약 실행만, 인라인 파이썬이 data_date == 오늘(UTC 실행 날짜)을 요구했다 — 22:17~23:59 UTC에 수동 실행으로 낸 판을 자정을
  넘겨 돈 예약 실행이 다시 냈다(감사 ci-7). 금요일 슬롯이 토요일(UTC)에 돌아도, 몇 시간 늦어도 같은 슬롯으로 본다.
  파일을 읽지 못하거나 칸이 모자라거나 꼴이 틀리면 skip=false — 지금처럼 돈다(애매하면 낸다).
  have_edition은 PC 쪽 scripts/morning_dispatch.py도 같은 규칙으로 쓴다(이미 있으면 실행을 걸지 않는다).

출력: --github-output 파일(기본 $GITHUB_OUTPUT)에 scheduled=true|false, skip=true|false. 건너뛰면 ::notice:: 한 줄(슬롯 · 날짜만).
사용법: python scripts/ci_gate.py daily-skip --event <GITHUB_EVENT_NAME> [--source manual|pc] [--status data/status.json] [--now ISO]
                                             [--github-output 파일]
종료코드: 0 (늘 — 관문 판단이 check 잡을 실패시키지 않는다) / 2 인자 오류
"""
import argparse
import datetime
import json
import os
import re
import sys

from ref_health import slot_of

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCES = ("manual", "pc")                           # workflow_dispatch의 source 입력(daily.yml) — 기본 manual
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def is_scheduled(event, source):
    """예약 실행과 같은 알림 규칙을 받는가 — schedule, 또는 PC가 건 workflow_dispatch(source=pc)."""
    return event == "schedule" or (event == "workflow_dispatch" and source == "pc")


def _stamp(value):
    if not isinstance(value, str):
        return None
    try:
        t = datetime.datetime.fromisoformat(value)
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def have_edition(st, now):
    """status.json(dict)이 지금 속한 슬롯의 판인가 — ok이고 last_success ≥ 슬롯이고 data_date ≥ 슬롯 날짜. 꼴이 틀리면 거짓."""
    if not isinstance(st, dict) or st.get("ok") is not True:
        return False
    last, day = _stamp(st.get("last_success")), st.get("data_date")
    if last is None or not (isinstance(day, str) and DATE_RE.fullmatch(day)):
        return False
    slot = slot_of(now)
    return last >= slot and day >= slot.date().isoformat()


def read_status(path):
    """status.json → dict, 읽지 못하면 None."""
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def daily_skip(event, source, status, now):
    """(scheduled, skip)."""
    scheduled = is_scheduled(event, source)
    return scheduled, scheduled and have_edition(read_status(status), now)


def main(argv=None, environ=None):
    env = os.environ if environ is None else environ
    ap = argparse.ArgumentParser(description="아침 실행 관문 — 예약 · PC 실행인가, 이번 슬롯의 판이 이미 있는가")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("daily-skip", help="scheduled · skip을 잡 출력으로")
    d.add_argument("--event", default=env.get("GITHUB_EVENT_NAME", ""), help="Actions 이벤트 이름")
    d.add_argument("--source", default="", help="workflow_dispatch의 source 입력(manual · pc, push · 예약은 빈 값)")
    d.add_argument("--status", default=os.path.join(REPO, "data", "status.json"), help="읽을 상태 파일(읽기만)")
    d.add_argument("--now", default=None, help="지금(ISO, 시간대 포함 — 기본: 지금 UTC)")
    d.add_argument("--github-output", default=env.get("GITHUB_OUTPUT"), help="scheduled · skip을 덧붙일 파일")
    a = ap.parse_args(argv)
    now = datetime.datetime.fromisoformat(a.now) if a.now else datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        ap.error("--now에는 시간대가 있어야 한다")
    now = now.astimezone(datetime.timezone.utc)
    scheduled, skip = daily_skip(a.event, a.source, a.status, now)
    slot = slot_of(now)
    if skip:
        print(f"::notice::이번 슬롯의 판이 이미 main에 있다(예약 시각 {slot.isoformat()} 뒤의 성공 · 자료 날짜 {slot.date().isoformat()} 이후)"
              " — 수집 · 배포를 건너뛴다")
    print(f"[ci_gate] scheduled={str(scheduled).lower()} skip={str(skip).lower()} slot={slot.isoformat()}")
    if a.github_output:
        with open(a.github_output, "a", encoding="utf-8") as f:
            f.write(f"scheduled={str(scheduled).lower()}\nskip={str(skip).lower()}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
