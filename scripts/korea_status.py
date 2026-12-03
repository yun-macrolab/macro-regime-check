"""Record collector start/end separately so a timeout cannot leave an old green status.

잡 출력(GITHUB_OUTPUT): ok=true|false 와 state=<최종 상태>(running · success · partial · failure). daily.yml update 잡의 출력
korea가 이 state를 받는다(2026-12-04). alert는 failure(이번 실행의 새 스냅샷이 아님 — 수집이 시간 초과로 끊기거나 죽었거나 스냅샷을
바꾸지 못함 — 또는 12개 묶음이 모두 실패)만 그날 메일로 올리고, partial(일부 묶음만 실패)은 '한국 시장 갱신 종료 기록' 단계의
경고 줄뿐이다. 오래가는 묶음 실패는 ref_health.py의 한국 시장 묶음 층이 문턱 첫 예약 · 월요일 요약으로 한 번씩 올린다.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path

from korea_market import UTC, atomic_json
from write_status import run_url

FEEDS = {"credit", "money", "rates", "foreign3", "foreign10", "calendar", "auctions", "offerings", "ktb_plans", "ktb_ops", "msb", "msb_plans"}


def read(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def timestamp(value):
    try:
        date = dt.datetime.fromisoformat(value)
        return date if date.tzinfo is not None else None
    except (TypeError, ValueError):
        return None


def update(out, state, now=None, env=None):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    now = (now or dt.datetime.now(UTC)).astimezone(UTC).replace(microsecond=0)
    env = os.environ if env is None else env
    path = out/"korea-status.json"; prev = read(path)
    start = now if state == "started" else timestamp(prev.get("started_at"))
    ok, failed = False, None
    if state in ("success", "failure"):
        # 수집기 종료코드는 묶음 하나만 실패해도 1이다. 이번 실행이 새 스냅샷을 썼는지는 자료로 판정한다:
        # 새 스냅샷 + 12개 묶음 모두 성공 = success, 새 스냅샷 + 일부 실패 = partial(ok는 False — 실패 묶음만 표시),
        # 새 스냅샷이 아니거나(시간 초과·스냅샷 미교체) 모든 묶음이 실패하면 failure.
        data = read(out/"korea.json"); checked = timestamp(data.get("checked_at"))
        feeds = data.get("feeds")
        fresh = bool(prev.get("state") == "running" and data.get("schema") == 1 and
                     start and checked and start <= checked <= now and isinstance(feeds, dict) and
                     FEEDS.issubset(feeds) and all(isinstance(feeds[k], dict) for k in FEEDS))
        if fresh:
            failed = sorted(k for k in FEEDS if feeds[k].get("ok") is not True)
            ok = not failed
    last = now if ok else timestamp(prev.get("last_success"))
    partial = bool(failed) and len(failed) < len(FEEDS)     # 한 묶음도 못 받았으면 partial이 아니라 failure
    final = "running" if state == "started" else "success" if ok else "partial" if partial else "failure"
    result = {"schema": 1, "state": final, "ok": ok, "started_at": start.isoformat() if start else None, "checked_at": now.isoformat(),
              "last_success": last.isoformat() if last else None, "run_url": run_url(env)}
    if failed:
        result["failed"] = failed
    atomic_json(path, result)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1]/"data"))
    ap.add_argument("--state", required=True, choices=["started", "success", "failure", "cancelled", "skipped"])
    args = ap.parse_args()
    try:
        result = update(args.out, args.state)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                f.write("ok=" + str(result["ok"]).lower() + "\n" + "state=" + result["state"] + "\n")
        print("[korea_status] " + result["state"])
        return 0
    except Exception as exc:
        print(f"[korea_status] status not replaced: {type(exc).__name__}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
