#!/usr/bin/env python3
"""갱신 상태 기록 — data/status.json. 사이트 첫 화면의 '마지막 성공 시각'과 실패 배너가 이 파일을 읽는다.

실행:  python scripts/write_status.py --fetch <결과> --render <결과> [--out data] [--step-summary 파일] [--github-output 파일]
  <결과>는 GitHub Actions 단계 결과(steps.<id>.outcome): success / failure / cancelled / skipped.
실패한 날에도 쓴다 — 공개본(public.json)은 직전 것이 남고 상태만 실패로 바뀐다.
  마지막 성공 시각(last_success)과 공개본 날짜(data_date)는 직전 값을 지킨다.
문구는 MESSAGES의 것만 — 오류 원문(경로·URL·예외 문자열)은 공개 페이지에 싣지 않는다. 원인은 run_url의 실행 로그에서.
종료코드: 0 기록함(실패를 기록한 경우 포함) / 1 기록 못 함.

단계 결과·지연 장부 (2026-11-29 — 참고 단계의 실패는 continue-on-error로 끝나 어디에도 모이지 않았고, 예약이 몇 시간 늦는지도
아무도 재지 않았다. 이 파일은 실행마다 커밋되므로 칸을 더하면 git log가 영구 장부가 된다 — 새 공개 파일 없이):
  refs  {단계 id: 결과} — 환경 변수 MRC_STEP_OUTCOMES("ktb=success supply=failure …", daily.yml '상태 기록' 단계가 이 단계보다 앞의
        참고 단계 결과를 넘긴다). 결과는 OUTCOMES 넷만, 그 밖의 값은 '?'. id 꼴(STEP_RE)이 아닌 토막은 버린다. 없으면 빈 표.
  run   {event, scheduled_for, started_at, delay_min}
        event          GITHUB_EVENT_NAME(꼴이 아니면 '?', 없으면 null)
        started_at     실행 시작(MRC_RUN_STARTED — check 잡 첫 단계가 적은 UTC 시각, 꼴이 아니면 지금)
        scheduled_for  예약 실행일 때만 — 시작 시각 이전의 마지막 예약 슬롯(UTC 월~금 22:17, ref_health.slot_of).
                       PC가 건 실행(workflow_dispatch의 source=pc — 환경 변수 MRC_SCHEDULED=true, 2026-12-04)도 예약 실행으로 센다
                       (event는 workflow_dispatch 그대로 — 둘은 event로 가른다)
        delay_min      예약 실행일 때만 — 시작 − 슬롯(분, 정수)
  기존 칸과 꼴은 그대로다(화면 site/index.html은 정해 둔 칸만 읽는다). 같은 내용을 --step-summary 파일(워크플로는
  $GITHUB_STEP_SUMMARY)에 표로 덧붙인다 — 단계 id · 결과 · 시각 · 분만(원문 · 경로 없음).

예약 지연 알림 (2026-12-04 — 12-01 슬롯이 1,152분, 12-02 슬롯이 23시간 늦게 돌았다):
  --github-output(워크플로는 $GITHUB_OUTPUT)에 ok · delay_min(정수, 없으면 빈 값) · late(delay_min ≥ LATE_MIN이면 1, 아니면 0)를
  덧붙인다. daily.yml alert가 예약 실행(또는 PC가 건 실행)의 late=1에 ::error:: 한 줄 — 슬롯마다 update까지 가는 실행은 하나라
  (같은 슬롯의 뒤 실행은 check가 '이번 슬롯 판 있음'으로 건너뛴다) 그 슬롯에서 한 번이다.
"""
import argparse, datetime, json, os, re, sys

from ref_health import slot_of

SCHEMA = 1
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = os.path.join(REPO, "data")
MESSAGES = {
    "ok": "정상 갱신",
    "fetch": "자료 수신 실패 — 직전 공개본을 유지한다",
    "render": "공개본 생성 실패 — 직전 공개본을 유지한다",
}
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
TS_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+00:00")
REPO_RE = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")
RUN_ID_RE = re.compile(r"[0-9]+")
OUTCOMES = ("success", "failure", "skipped", "cancelled")
STEP_RE = re.compile(r"[a-z][a-z0-9_]{0,39}")
EVENT_RE = re.compile(r"[a-z_]{1,40}")
LATE_MIN = 1080                                       # 예약 지연 알림의 문턱(분) — 18시간
STARTED_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|\+00:00)")


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            js = json.load(f)
    except (OSError, ValueError):
        return {}
    return js if isinstance(js, dict) else {}


def _match(regex, value):
    return value if isinstance(value, str) and regex.fullmatch(value) else None


def run_url(env):
    """GitHub Actions 실행 로그 주소 — 환경 변수가 형식에 맞을 때만."""
    server = env.get("GITHUB_SERVER_URL")
    repo, run_id = env.get("GITHUB_REPOSITORY", ""), env.get("GITHUB_RUN_ID", "")
    if server != "https://github.com" or not REPO_RE.fullmatch(repo) or not RUN_ID_RE.fullmatch(run_id):
        return None
    return f"{server}/{repo}/actions/runs/{run_id}"


def stage_of(fetch, render, data_date):
    """어느 단계에서 멈췄나. 'success'가 아닌 결과(failure·cancelled·skipped·빈 값)는 모두 실패로 본다."""
    if fetch != "success":
        return "fetch"
    if render != "success" or data_date is None:
        return "render"
    return "ok"


def refs_of(text):
    """MRC_STEP_OUTCOMES → {단계 id: 결과}(적힌 차례). 결과가 OUTCOMES가 아니면 '?', 꼴이 아닌 토막은 버린다(같은 id는 처음 것)."""
    out = {}
    for tok in (text or "").split():
        step, eq, outcome = tok.partition("=")
        if eq and STEP_RE.fullmatch(step) and step not in out:
            out[step] = outcome if outcome in OUTCOMES else "?"
    return out


def _iso(t):
    return t.astimezone(datetime.timezone.utc).replace(microsecond=0).isoformat()


def run_of(env, now):
    """{event, scheduled_for, started_at, delay_min} — 예약 실행(과 PC가 건 실행 — MRC_SCHEDULED=true)만 슬롯과 지연(분)을 적는다."""
    raw = env.get("GITHUB_EVENT_NAME")
    event = None if not raw else raw if EVENT_RE.fullmatch(raw) else "?"
    stamp = env.get("MRC_RUN_STARTED", "")
    started = None
    if isinstance(stamp, str) and STARTED_RE.fullmatch(stamp):
        try:
            started = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            started = None
    started = started or now
    run = {"event": event, "scheduled_for": None, "started_at": _iso(started), "delay_min": None}
    if event == "schedule" or (event == "workflow_dispatch" and env.get("MRC_SCHEDULED") == "true"):
        slot = slot_of(started)
        run["scheduled_for"] = _iso(slot)
        run["delay_min"] = int((started - slot).total_seconds() // 60)
    return run


def summary_md(st):
    """실행 요약에 덧붙일 표 — 단계 id · 결과 · 시각 · 분만."""
    run = st["run"]
    out = ["### 상태 기록", "", f"- 판정: {st['stage']} · 공개본 {st['data_date'] or '없음'}",
           f"- 실행: {run['event'] or '—'} · 시작 {run['started_at']}"
           + (f" · 예약 {run['scheduled_for']} · 지연 {run['delay_min']}분" if run["scheduled_for"] else ""), ""]
    if not st["refs"]:
        return "\n".join(out + ["참고 단계 결과 없음", ""])
    out += ["| 단계 | 결과 |", "|---|---|"] + [f"| {k} | {v} |" for k, v in st["refs"].items()]
    bad = [k for k, v in st["refs"].items() if v != "success"]
    return "\n".join(out + ["", f"성공 아님 {len(bad)}개" + (f": {' '.join(bad)}" if bad else ""), ""])


def outputs(st):
    """잡 출력 줄 — ok(true · false) · delay_min(정수 또는 빈 값) · late(1 · 0, 머리말 '예약 지연 알림')."""
    delay = st["run"]["delay_min"]
    late = 1 if isinstance(delay, int) and delay >= LATE_MIN else 0
    return "".join(f"{k}={v}\n" for k, v in (("ok", str(st["ok"]).lower()), ("delay_min", "" if delay is None else delay), ("late", late)))


def update(out, fetch, render, now=None, env=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    env = os.environ if env is None else env
    prev = _read_json(os.path.join(out, "status.json"))
    data_date = _match(DATE_RE, _read_json(os.path.join(out, "public.json")).get("date"))
    stage = stage_of(fetch, render, data_date)
    checked = now.astimezone(datetime.timezone.utc).replace(microsecond=0).isoformat()
    st = {"schema": SCHEMA, "checked_at": checked, "ok": stage == "ok", "stage": stage,
          "message": MESSAGES[stage], "data_date": data_date,
          "last_success": checked if stage == "ok" else _match(TS_RE, prev.get("last_success")),
          "run_url": run_url(env), "refs": refs_of(env.get("MRC_STEP_OUTCOMES")), "run": run_of(env, now)}
    path = os.path.join(out, "status.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(st, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)
    return st


def main():
    ap = argparse.ArgumentParser(description="갱신 상태를 data/status.json에 기록")
    ap.add_argument("--out", default=DEFAULT_OUT, help="공개 산출물 폴더(기본 data/)")
    ap.add_argument("--fetch", required=True, help="수집·판정 단계 결과")
    ap.add_argument("--render", required=True, help="공개본 생성 단계 결과")
    ap.add_argument("--step-summary", default=None, help="표를 덧붙일 실행 요약 파일(워크플로: $GITHUB_STEP_SUMMARY)")
    ap.add_argument("--github-output", default=None, help="ok · delay_min · late를 덧붙일 잡 출력 파일(워크플로: $GITHUB_OUTPUT)")
    a = ap.parse_args()
    try:
        if not os.path.isdir(a.out):
            raise RuntimeError(f"출력 폴더 없음: {a.out}")
        st = update(a.out, a.fetch, a.render)
        if a.step_summary:
            with open(a.step_summary, "a", encoding="utf-8") as f:
                f.write(summary_md(st))
        if a.github_output:
            with open(a.github_output, "a", encoding="utf-8") as f:
                f.write(outputs(st))
    except (OSError, RuntimeError) as e:
        print(f"[write_status] {e}", file=sys.stderr)
        return 1
    print(f"[write_status] {st['checked_at']} — {st['message']} (공개본 {st['data_date'] or '없음'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
