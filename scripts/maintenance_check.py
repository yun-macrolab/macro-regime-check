#!/usr/bin/env python3
"""잡무 달력 점검 — docs/maintenance.json(사람이 손으로 해야 하는 반복 작업)에서 기한이 지난 것과 14일 안에 다가온 것을 표로 (2026-11-29).

왜:  사람이 해야 하는 일(새 해 FOMC 칸 · 일정표의 다음 해 일정 · 국고채 연간 한도 · claude 로그인 · PC 밖 사본 …)이 코드 주석과
     README에 흩어져 있었고 마감 달력도 알림도 없었다(2026-11-29 감사 manual-1). 잊으면 화면이 조용히 '미반영'으로 남거나
     (일정표가 끝난 낱말 · 회의 칸 없는 해) 한 단계가 통째로 멈춘다(로그인 만료). 작업 목록은 docs/maintenance.json 하나에 두고,
     이 스크립트가 읽어서 알린다. 짧게 지난 것은 실행 요약 표로만, 오래 지난 것만 '한 번' 메일로(참고 카드 점검 ref_health와 같은 규칙).
요청 0회 · 쓰기 0회(data/에 아무것도 쓰지 않는다). 읽는 것: docs/maintenance.json과 탐지기가 보는 손 관리 파일
     (site/people-data.js · data/calendar.json · scripts/korea_issuance.py의 ANNUAL_LIMITS).

작업 하나 = {id, name, files, every, due, if_missed, how[, detector][, note]}
  every      once(한 번) · monthly · quarterly · yearly · per_meeting(회의마다) · reactive(일이 생기면 — 기한 없음, due는 null)
  due        다음 기한(YYYY-MM-DD). 끝낸 반복 작업은 운영자가 다음 기한으로 옮긴다. 탐지기가 있는 작업은 탐지기가 계산한 기한을
             따르고(아래), 적어 둔 due는 탐지기가 실패한 날의 대신 값이다.
  detector   코드에서 직접 기한을 계산할 수 있는 작업 — 결과는 끝남(done · 표에서 빠진다) · 기한(due) · 오류(error — 적어 둔 due로)
    people_meetings   site/people-data.js — 올해(UTC 날짜의 해) 회의 장부 meetings_<올해>에서 결정일이 지났는데 decision이
                      '예정'인 첫 회의 → 그 결정일 + 7일. 없고 다음 해 칸 meetings_<다음 해>가 없으면 → 올해 마지막 회의 + 7일
                      (12월 회의 결과와 다음 해 칸을 함께 넣는다 — people.js는 해를 읽어 칸 이름을 고른다). 올해 칸이 없으면 지난해
                      마지막 회의 + 7일(없으면 올해 1월 1일). 그 밖은 끝남
    people_voters     site/people-data.js — 올해 · 다음 해 투표권자(voter_<해> = true) 가운데 review가 approved가 아닌 사람이 있으면
                      그해 1월 15일, 다음 해 voter_<해> 칸이 한 사람에게도 없으면 그해 1월 1일. 그 밖은 끝남
    annual_limits     scripts/korea_issuance.py의 ANNUAL_LIMITS — 올해 키가 없으면 올해 1월 15일, 다음 해 키가 없으면 다음 해 1월 15일
    calendar:<낱말>   data/calendar.json — 그 낱말의 마지막 일정 날짜(그날로 일정표가 끝난다). 저녁 실행의 경고(evening_run.
                      calendar_warnings — 주기 CAL_CYCLE 안으로 다가오면 한 줄)를 같은 날짜로 다시 불러 표의 비고에 '저녁 경고 중'을 붙인다
  기한이 지나지 않아도 끝남이 되는 탐지기 작업(일을 먼저 한 때)은 표에서 빠진다 — 다음 주기는 탐지기가 스스로 다시 센다.

알림(ref_health와 같은 꼴 — 매일 같은 메일 금지):
  날짜는 UTC(실행 날짜 — 표의 '지난 일수'), 메일 판정은 이번 실행이 속한 예약 슬롯(ref_health.slot_of — 지금 이전의 마지막 UTC 월~금
  22:17)의 날짜로 한다. ref_health.judge를 그대로 쓴다: 문턱 = 기한 + GRACE_DAYS(14)일, 슬롯 나이 = 슬롯 날짜 − 기한.
    (a) 기한 + 14일을 처음 넘은 예약 슬롯 한 번   14 ≤ 슬롯 나이 < 14 + 간격(평일 1 · 월요일 3)
    (b) 월요일 예약                               슬롯 나이 ≥ 14인 작업 모두를 한 번 더
  (a)·(b)의 작업이 하나라도 있으면 maint_alert=1, maint_summary=<id>:<지난 일수>d 목록. 메일은 daily.yml의 alert 잡이 예약 실행에서만
  낸다(::error::). --event가 schedule이 아니면(수동 실행 · 로컬) 올릴 작업마다 ::warning:: 한 줄 — 메일 없음.
출력(공개 Actions 로그 · 실행 요약에 남는다 — 작업 id · 이름 · 날짜 · 일수 · 고칠 파일 경로(저장소 안)만):
  --github-output  maint_alert=1 또는 0, maint_summary=…(SUMMARY_MAX개까지, 넘으면 +<남은 수>)
  --step-summary   기한이 지난 작업과 SOON_DAYS(14)일 안 작업의 표. 주지 않으면(로컬) 같은 표를 표준 출력에 찍는다
  표준 출력        한 줄 요약. 달력 파일을 읽지 못하면 ::warning:: 한 줄(올리지 않는다 — 파일은 test_maintenance_check가 관문에서 본다)

사용법: python -X utf8 scripts/maintenance_check.py [--file docs/maintenance.json] [--now ISO] [--event schedule]
                                                    [--github-output 파일(기본 $GITHUB_OUTPUT)] [--step-summary 파일(기본 $GITHUB_STEP_SUMMARY)]
        로컬에서는 인자 없이 — 표를 화면에 찍는다(운영자가 가끔 본다)
종료코드: 0 (늘 — 점검이 갱신·커밋을 막지 않는다) / 2 인자 오류
"""
import argparse
import datetime
import importlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ref_health as H  # noqa: E402 — 예약 슬롯 · 문턱 첫 예약 · 월요일 요약 규칙은 참고 카드 점검의 것 하나만 쓴다

SCHEMA = "maintenance/1"
FILE = os.path.join("docs", "maintenance.json")
PEOPLE = os.path.join("site", "people-data.js")
CALENDAR = os.path.join("data", "calendar.json")
SOON_DAYS = 14                                       # 이만큼 안에 다가온 작업은 표에
GRACE_DAYS = 14                                      # 기한 + 이만큼을 처음 넘은 예약 슬롯 · 그 뒤 월요일 예약에만 메일
RESULT_DAYS = 7                                      # FOMC 결정일 뒤 회의 장부에 결과를 적는 여유
VOTER_DAY = (1, 15)                                  # 투표권자 기준선 확인 · 국고채 연간 한도의 기한(그해 1월 15일)
SUMMARY_MAX = 20
CARD = "maint"                                       # ref_health.judge에 넘기는 줄의 카드 이름(설정 사유 CONFIG에 없다)
EVERY = ("once", "monthly", "quarterly", "yearly", "per_meeting", "reactive")
EVERY_TEXT = {"once": "한 번", "monthly": "월 1회", "quarterly": "분기 1회", "yearly": "연 1회", "per_meeting": "회의마다",
              "reactive": "일이 생기면"}
KEYS = ("id", "name", "files", "every", "due", "if_missed", "how")
OPTIONAL = ("detector", "note")
DETECTORS = ("people_meetings", "people_voters", "annual_limits")
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{1,40}", re.ASCII)
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
PENDING = "예정"                                     # 회의 장부의 결정 칸 — 아직 결과를 적지 않은 회의


# ---------- 달력 파일 ----------

def _date(value, where):
    if type(value) is not str or not DATE_RE.fullmatch(value):
        raise ValueError(f"{where}: 날짜 꼴이 아니다")
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{where}: 없는 날짜") from None


def validate(doc):
    """달력 문서 → 작업 목록(due는 date 또는 None). 꼴이 어긋나면 ValueError(무엇이 어긋났는지 — 작업 id · 칸 이름만)."""
    if type(doc) is not dict or set(doc) != {"schema", "updated", "tasks"}:
        raise ValueError("문서 칸은 schema · updated · tasks")
    if doc["schema"] != SCHEMA:
        raise ValueError("schema가 다르다")
    _date(doc["updated"], "updated")
    if type(doc["tasks"]) is not list or not doc["tasks"]:
        raise ValueError("tasks는 비지 않은 목록")
    out, seen = [], set()
    for i, t in enumerate(doc["tasks"]):
        where = f"tasks[{i}]"
        if type(t) is not dict or not set(KEYS) <= set(t) or not set(t) <= set(KEYS + OPTIONAL):
            raise ValueError(f"{where}: 칸이 다르다")
        if type(t["id"]) is not str or not ID_RE.fullmatch(t["id"]) or t["id"] in seen:
            raise ValueError(f"{where}: id 꼴이 아니거나 겹친다")
        seen.add(t["id"])
        where = t["id"]
        for k in ("name", "if_missed", "how") + (("note",) if "note" in t else ()):
            if type(t[k]) is not str or not t[k].strip():
                raise ValueError(f"{where}: {k}는 비지 않은 글")
        if type(t["files"]) is not list or not t["files"] or not all(type(f) is str and f.strip() for f in t["files"]):
            raise ValueError(f"{where}: files는 비지 않은 글 목록")
        if t["every"] not in EVERY:
            raise ValueError(f"{where}: every가 목록에 없다")
        if (t["due"] is None) != (t["every"] == "reactive"):
            raise ValueError(f"{where}: due는 reactive일 때만 null")
        due = None if t["due"] is None else _date(t["due"], f"{where}.due")
        det = t.get("detector")
        if det is not None:
            if type(det) is not str or not (det in DETECTORS or (det.startswith("calendar:") and det[len("calendar:"):].strip())):
                raise ValueError(f"{where}: 모르는 detector")
            if due is None:
                raise ValueError(f"{where}: 탐지기 작업에는 대신 쓸 due가 있어야 한다")
        out.append({**t, "due": due})
    return out


def load(path):
    with open(path, encoding="utf-8") as f:
        return validate(json.load(f))


# ---------- 탐지기 ----------

def _people(repo):
    with open(os.path.join(repo, PEOPLE), encoding="utf-8") as f:
        text = f.read()
    m = re.fullmatch(r"\s*(?:/\*(?:(?!\*/).)*\*/\s*)?window\.PEOPLE_DATA = (\{.*\});\s*", text, re.S)
    if not m:
        raise ValueError("people-data.js 꼴이 아니다")
    return json.loads(m.group(1))


def _meeting_days(doc, year):
    rows = doc.get(f"meetings_{year}")
    if rows is None:
        return None
    return [(_date(r["date"], f"meetings_{year}"), r.get("decision")) for r in rows]


def people_meetings(doc, today):
    """회의 장부 → (state, due, note). 머리말 people_meetings."""
    y = today.year
    rows = _meeting_days(doc, y)
    if rows is None:
        before = _meeting_days(doc, y - 1)
        due = max(d for d, _ in before) + datetime.timedelta(days=RESULT_DAYS) if before else datetime.date(y, 1, 1)
        return "due", due, f"meetings_{y} 칸이 없다"
    late = sorted(d for d, decision in rows if decision == PENDING and d < today)
    if late:
        return "due", late[0] + datetime.timedelta(days=RESULT_DAYS), f"{late[0].isoformat()} 회의 결과가 '{PENDING}'"
    if f"meetings_{y + 1}" not in doc:
        if not rows:
            return "due", datetime.date(y, 1, 1), f"meetings_{y}가 비었다"
        return "due", max(d for d, _ in rows) + datetime.timedelta(days=RESULT_DAYS), f"meetings_{y + 1} 칸이 없다"
    return "done", None, f"meetings_{y + 1} 있음"


def people_voters(doc, today):
    """투표권자 기준선 → (state, due, note). 머리말 people_voters."""
    people = doc["people"]
    for y in (today.year, today.year + 1):
        key = f"voter_{y}"
        if not any(key in p for p in people):
            return "due", datetime.date(y, 1, 1), f"{key} 칸이 없다"
        draft = sorted(p["key"] for p in people if p.get(key) is True and p.get("review") != "approved")
        if draft:
            return "due", datetime.date(y, *VOTER_DAY), f"{y} 투표권자 초안 {len(draft)}명: {' · '.join(draft)}"
    return "done", None, f"{today.year + 1} 투표권자 모두 approved"


def annual_limits(limits, today):
    """ANNUAL_LIMITS의 키 → (state, due, note). 머리말 annual_limits."""
    for y in (today.year, today.year + 1):
        if y not in limits:
            return "due", datetime.date(y, *VOTER_DAY), f"ANNUAL_LIMITS에 {y} 키가 없다"
    return "done", None, f"ANNUAL_LIMITS에 {today.year + 1} 키 있음"


def calendar_end(term, repo, today):
    """일정표의 낱말 하나 → (state, due, note). 검증 · 경고는 저녁 코드(digest_schema · evening_run)의 것을 그대로 쓴다."""
    evening = os.path.join(HERE, "evening")          # 코드는 이 스크립트 옆의 것, 일정표는 repo의 것(테스트는 임시 폴더를 준다)
    if evening not in sys.path:
        sys.path.insert(0, evening)
    er = importlib.import_module("evening_run")
    with open(os.path.join(repo, CALENDAR), encoding="utf-8") as f:
        cal = er.S.validate_calendar(json.load(f))
    days = [e["date"] for e in cal["events"] if e["term"] == term]
    if not days:
        return "due", today, f"일정표에 '{term}' 일정이 없다"
    end = datetime.date.fromisoformat(max(days))
    warned = any(f"의 {term} 일정이 " in w for w in er.calendar_warnings(cal, today))
    return "due", end, f"마지막 일정 {end.isoformat()}" + (" · 저녁 경고 중" if warned else "")


def detect(task, repo, today, cache):
    """작업의 탐지기 → (state, due, note). 탐지기가 깨지면 ('error', 적어 둔 due, 예외 종류) — 점검 전체를 멈추지 않는다."""
    det = task.get("detector")
    if det is None:
        return None
    try:
        if det.startswith("calendar:"):
            return calendar_end(det[len("calendar:"):], repo, today)
        if det == "annual_limits":
            if "limits" not in cache:
                cache["limits"] = importlib.import_module("korea_issuance").ANNUAL_LIMITS
            return annual_limits(cache["limits"], today)
        if "people" not in cache:
            cache["people"] = _people(repo)
        return (people_meetings if det == "people_meetings" else people_voters)(cache["people"], today)
    except Exception as e:  # noqa: BLE001 — 어떤 탐지기 오류든 적어 둔 기한으로 이어 간다
        return "error", task["due"], f"탐지기 오류({type(e).__name__}) — 적어 둔 기한"


# ---------- 판정 · 출력 ----------

def evaluate(tasks, repo, now):
    """작업마다 {id, name, files, every, due(실제 쓰는 기한 — 없으면 None), note, age, why}. 메일 판정은 ref_health.judge."""
    now = now.astimezone(datetime.timezone.utc)
    today = now.date()
    cache, rows = {}, []
    for t in tasks:
        got = detect(t, repo, today, cache)
        state, due, note = got if got else ("plain", t["due"], "")
        if state == "done":
            due = None
        if state == "due" and t["due"] and due != t["due"]:
            note += f" (적어 둔 기한 {t['due'].isoformat()}과 다름 — 탐지기를 따른다)"
        rows.append({"id": t["id"], "name": t["name"], "files": t["files"], "every": t["every"], "due": due,
                     "state": state, "note": note.strip(), "how": t["how"], "if_missed": t["if_missed"]})
    judged = H.judge([{"card": CARD, "item": r["id"], "code": "due", "since": r["due"], "limit": GRACE_DAYS}
                      for r in rows if r["due"] is not None], now)
    by_id = {j["item"]: j for j in judged}
    for r in rows:
        j = by_id.get(r["id"])
        r["age"] = j["age"] if j else None              # 기한에서 지난 날수(음수면 남은 날수)
        r["why"] = j["why"] if j else []
    return rows


def shown(rows):
    """표에 실을 작업 — 기한이 지났거나 SOON_DAYS일 안. 오래 지난 것부터."""
    return sorted((r for r in rows if r["age"] is not None and r["age"] >= -SOON_DAYS), key=lambda r: (-r["age"], r["id"]))


def token(r):
    return f"{r['id']}:{r['age']}d"


def summary_line(picked):
    toks = [token(r) for r in picked[:SUMMARY_MAX]]
    if len(picked) > SUMMARY_MAX:
        toks.append(f"+{len(picked) - SUMMARY_MAX}")
    return " ".join(toks)


WHY_TEXT = {"limit": "기한+14일 첫 예약", "monday": "월요일 요약"}


def _cell(text):
    return str(text).replace("|", "/").replace("\n", " ")


def table(rows, today, broken=None):
    out = ["### 잡무 달력 (docs/maintenance.json)", ""]
    if broken:
        return "\n".join(out + [f"달력 파일을 읽지 못함 — {broken}", ""])
    rows_shown = shown(rows)
    reactive = [r for r in rows if r["every"] == "reactive"]
    later = [r for r in rows if r["due"] is not None and r["age"] < -SOON_DAYS]
    done = [r for r in rows if r["state"] == "done"]
    out.append(f"기준일 {today.isoformat()}(UTC) · 표는 기한이 지났거나 {SOON_DAYS}일 안인 작업 · 메일은 기한 + {GRACE_DAYS}일을 처음 넘은 "
               "예약 실행과 월요일 예약만")
    out.append("")
    if rows_shown:
        out += ["| 작업 | 기한 | 지난 일수 | 주기 | 고칠 파일 | 비고 | 올림 |", "|---|---|---|---|---|---|---|"]
        for r in rows_shown:
            age = f"{r['age']}일 지남" if r["age"] > 0 else ("오늘" if r["age"] == 0 else f"{-r['age']}일 남음")
            out.append(f"| {_cell(r['id'])} — {_cell(r['name'])} | {r['due'].isoformat()} | {age} | {EVERY_TEXT[r['every']]} | "
                       f"{_cell(' · '.join(r['files']))} | {_cell(r['note']) or '—'} | "
                       f"{' · '.join(WHY_TEXT[w] for w in r['why']) or '—'} |")
    else:
        out.append(f"기한이 지났거나 {SOON_DAYS}일 안인 작업 없음")
    out.append("")
    if later:
        out.append("그 뒤: " + " · ".join(f"{r['id']} {r['due'].isoformat()}" for r in sorted(later, key=lambda r: (r["due"], r["id"]))))
    if done:
        out.append("탐지기가 끝났다고 본 작업: " + " · ".join(f"{r['id']}({_cell(r['note'])})" for r in done))
    if reactive:
        out.append("일이 생기면: " + " · ".join(r["id"] for r in reactive))
    out.append("하는 법 · 잊으면 생기는 일은 docs/maintenance.json의 how · if_missed. 끝낸 반복 작업은 due를 다음 기한으로 옮긴다.")
    return "\n".join(out + [""])


def _append(path, text):
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)


def main(argv=None, environ=None, repo=REPO):
    env = os.environ if environ is None else environ
    ap = argparse.ArgumentParser(description="잡무 달력 점검 — 기한이 지났거나 다가온 손 작업을 표로, 오래 지난 것만 한 번 올린다")
    ap.add_argument("--file", default=os.path.join(repo, FILE), help="잡무 달력 파일")
    ap.add_argument("--now", default=None, help="지금(ISO, 시간대 포함 — 기본: 지금 UTC)")
    ap.add_argument("--event", default=env.get("GITHUB_EVENT_NAME", ""), help="Actions 이벤트 이름 — schedule이 아니면 경고만")
    ap.add_argument("--github-output", default=env.get("GITHUB_OUTPUT"), help="maint_alert · maint_summary를 덧붙일 파일")
    ap.add_argument("--step-summary", default=env.get("GITHUB_STEP_SUMMARY"), help="표를 덧붙일 실행 요약 파일(없으면 표준 출력)")
    a = ap.parse_args(argv)
    now = datetime.datetime.fromisoformat(a.now) if a.now else datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        ap.error("--now에는 시간대가 있어야 한다")
    now = now.astimezone(datetime.timezone.utc)
    broken, rows = None, []
    try:
        rows = evaluate(load(a.file), repo, now)
    except (OSError, ValueError, RecursionError) as e:
        broken = "파일이 없다" if isinstance(e, OSError) else f"꼴이 어긋남({e})" if isinstance(e, ValueError) else "꼴이 어긋남"
    picked = sorted((r for r in rows if r["why"]), key=lambda r: r["id"])
    line = summary_line(picked)
    overdue = sum(1 for r in rows if r["age"] is not None and r["age"] > 0)
    soon = sum(1 for r in rows if r["age"] is not None and -SOON_DAYS <= r["age"] <= 0)
    if broken:
        print(f"::warning::잡무 달력(docs/maintenance.json)을 읽지 못함 — {broken}")
    print(f"[maintenance_check] 작업 {len(rows)} · 기한 지남 {overdue} · {SOON_DAYS}일 안 {soon} · 올릴 작업 {len(picked)}"
          + (f" — {line}" if line else ""))
    if a.event != "schedule":
        for r in picked:
            print(f"::warning::잡무 달력의 작업이 기한을 {GRACE_DAYS}일 넘김(수동 실행 — 메일 없음): {token(r)}")
    _append(a.github_output, f"maint_alert={1 if picked else 0}\nmaint_summary={line}\n")
    text = table(rows, now.date(), broken)
    if a.step_summary:
        _append(a.step_summary, text)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
