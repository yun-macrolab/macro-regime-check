#!/usr/bin/env python3
"""참고 카드 수신 상태 점검 — data/<카드>.json의 칸마다 failed_since를 훑어, 오래가는 실패만 운영자에게 한 번 올린다 (2026-11-29).

왜:  참고 카드(수급 · TIC · AI 투자 · SEC · 신용 · 지준 · 연준 재무상태표 · 기간 프리미엄 · CDS · 국채–OIS · 유가 · 달러·성장)는
     못 받은 칸을 직전 값 + '받지 못함(날짜부터)'으로 이어 싣고 실행은 성공으로 끝난다 — 매일 실패 메일이 오지 않게. 그 대신
     아무도 모른 채 오래 갈 수 있다(SEC 연락처 비밀값이 빠진 '연락처 미설정'이 2026-10-31~11-09 열흘 동안 그랬다).
     짧은 실패는 화면에만 두고, 오래가는 실패만 '한 번' 메일로 올린다(운영자 결정 — 매일 같은 메일 금지).
요청 0회 · 쓰기 0회(공개 data/에 아무것도 쓰지 않는다). 읽는 것은 data/*.json뿐이다.

올리는 것(셋 가운데 하나라도 — 칸마다):
  판정은 실행 날짜가 아니라 이번 실행이 속한 예약 시각(슬롯 — 지금 이전의 마지막 UTC 월~금 22:17, daily.yml check의
  '오늘 판' 셈과 같다)의 날짜로 한다. 예약은 2~5시간 늦게 돌아 UTC 자정을 넘나들기 때문이다 — 실행 날짜로 세면 같은 날짜에
  두 예약이 떨어져 같은 칸이 두 번 올라가거나, 날짜가 하루 건너뛰어(주말에도) 문턱인 날이 아예 없을 수 있다(2026-11-29 검토 반영).
  슬롯 나이 = 슬롯 날짜 − failed_since, 간격 = 슬롯 날짜 − 앞 슬롯 날짜(평일 1일 · 월요일 3일).
  (a) 문턱에 처음 닿은 예약  문턱 ≤ 슬롯 나이 < 문턱 + 간격인 슬롯. 문턱은 칸의 시리즈 빈도로 정한다(FREQ 표 — 일간·주간 7일,
                            월간·분기 40일). 슬롯들이 날짜를 겹치지 않게 나누므로 한 연속 실패에서 문턱마다 정확히 한 슬롯뿐이고,
                            주말에 떨어진 문턱은 그다음 월요일 슬롯이 맡는다.
  (b) 설정·비밀값 사유의 첫 예약  사유가 CONFIG(스스로 풀리지 않는 설정 사유 — 수집기들의 REASONS를 grep해 정했다:
                            sec_fetch의 no_ua(연락처 비밀값 없음) · leak(연락처 비밀값의 꼴이 틀려 글에 섞임))이고 0 ≤ 슬롯 나이 < 간격.
                            늦게 돈 실행이 이튿날 날짜로 적은 failed_since는 다음 슬롯이 한 번 맡는다.
  (c) 월요일 요약           이번 슬롯이 월요일(UTC 월 22:17 — 몇 시간 늦게 돌아도 그 예약)이면, 문턱을 넘은 칸과 CONFIG 사유 칸을 모두.
  화면·출력의 일수(age)는 실행 날짜(UTC — 수집기가 failed_since를 적는 날짜와 같다) 기준 나이다.

출력(공개 Actions 로그 · 실행 요약에 남는다 — 카드 키 · 칸 키 · 사유 코드 · 일수만. 출처 오류 원문 · 주소 · 경로는 싣지 않는다):
  --github-output  ref_alert=1(올릴 칸이 있다) 또는 0, ref_summary=<카드>.<칸>:<사유>:<일수>d 를 빈칸으로 이은 짧은 목록
                   (SUMMARY_MAX개까지, 넘으면 +<남은 수>)
  --step-summary   받지 못한 칸 모두의 표(카드 · 칸 · 사유 · 일수 · 문턱 · 올림) + 읽지 못한 카드 파일
  표준 출력        한 줄 요약. --event가 schedule이 아니면(수동 실행 등) 올릴 칸마다 ::warning:: — 메일은 alert 잡이
                   예약 실행에서만 낸다(daily.yml).
  사유 코드는 칸의 error 문구를 그 카드 수집기(scripts/<카드>_fetch.py)의 REASONS에서 거꾸로 찾은 것이다. 못 찾으면 other.
  깨진 카드 파일은 ::warning:: 한 줄과 표의 한 줄로만 남긴다(올리지 않는다 — 다음 수집이 다시 쓴다).

사용법: python scripts/ref_health.py [--data data] [--now ISO] [--event schedule]
                                     [--github-output 파일(기본 $GITHUB_OUTPUT)] [--step-summary 파일(기본 $GITHUB_STEP_SUMMARY)]
종료코드: 0 (늘 — 점검이 갱신·커밋을 막지 않는다) / 2 인자 오류
"""
import argparse
import datetime
import glob
import importlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LIMIT = {"d": 7, "w": 7, "m": 40, "q": 40}           # 빈도별 문턱(일) — 일간·주간 7일, 월간·분기 40일
WHOLE = "all"                                        # 파일 전체가 한 칸인 카드(tic)의 칸 키
SUMMARY_MAX = 20
SLOT = (22, 17)                                      # 아침 예약 시각(UTC 월~금) — daily.yml의 cron · check의 '오늘 판' 셈과 같다
# 칸마다 시리즈 빈도 — 칸의 date가 움직이는 주기(d 일간 · w 주간 · m 월간 · q 분기). 표에 없는 칸은 d로 본다(일찍 알리는 쪽).
# 수집기의 칸 목록과 같은지는 test_ref_health가 본다(칸을 더하면 여기에도 더한다).
FREQ = {
    "ai_invest": {"ict_share": "q", "tech_orders": "m", "office_cons": "m", "financing": "q", "hq_spread": "m",
                  "private_credit": "q", "power": "m", "curve_30_10": "d", "corr60": "d", "corr20": "d", "partial60": "d",
                  "ai_b2": "d", "sb_long": "d"},
    "cds": {"quotes": "d", "trades": "d"},
    "credit": {"stage": "w", "ebp": "m", "cmdi": "w", "cell": "q", "gap": "q", "drawdown": "d", "bond_flow": "q", "sec": "q"},
    "fedbs": {"reserves": "w", "dec": "w", "rmp_view": "w", "spread": "d", "srf": "d", "rrp": "d", "week": "w"},
    "liquidity": {"reserves": "w", "rule": "w", "fiscal": "m", "maturity": "w", "holdings": "m"},
    "macro": {"dollar": "d", "market": "d", "model": "m", "wei": "w", "indpro": "m", "cfnai": "m", "nfci": "w"},
    "oil": {"crude": "d", "base": "d", "products": "w", "cracks": "d", "spread": "d", "cpi": "m", "i4": "m", "bei": "d",
            "state": "m", "supply": "m", "korea": "m", "dubai": "m"},
    "ois": {"level": "d", "ten": "d"},
    "sec": {"funding": "q", "flow": "q", "bal": "q"},
    "supply": {"dealer": "w", "custody": "w", "dealer_7_11": "w"},
    "tic": {WHOLE: "m", "history": "m"},             # history — 연도별 과거 표(월간 발표, 표 5와 따로 실패한다)
    "tp": {"weekly": "w", "models": "m"},
}
# 설정·비밀값 사유 — 운영자가 설정을 고치기 전에는 풀리지 않는다(첫날에 올린다)
CONFIG = {"sec": ("no_ua", "leak")}
CARD_RE = re.compile(r"[a-z0-9_]{1,40}")
KEY_RE = re.compile(r"[A-Za-z0-9_]{1,40}")
CODE_RE = re.compile(r"[a-z_]{1,20}")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _is_item(v):
    return isinstance(v, dict) and "failed_since" in v and "ok" in v


def items_of(doc):
    """[(칸 키, 칸)] — 파일 자체가 칸인 것(tic) · items 아래 칸 · 맨 위의 칸(supply처럼)."""
    if not isinstance(doc, dict):
        return []
    out = [(WHOLE, doc)] if _is_item(doc) else []
    if isinstance(doc.get("items"), dict):
        out += [(k, v) for k, v in doc["items"].items() if _is_item(v)]
    out += [(k, v) for k, v in doc.items() if k != "items" and _is_item(v)]
    return out


_CODES = {}


# 다른 카드의 실패 문구를 그대로 옮겨 싣는 카드 — credit의 sec 칸은 sec.json의 error(sec_fetch.REASONS)를 옮긴다
BORROWS = {"credit": ("sec",)}


def _reasons(card):
    try:
        reasons = importlib.import_module(f"{card}_fetch").REASONS
    except Exception:                                # 수집기를 못 읽어도 점검은 돈다 — 사유는 other로
        return {}
    return {text: code for code, text in reasons.items() if CODE_RE.fullmatch(code)}


def codes_of(card):
    """{실패 문구: 사유 코드} — 그 카드 수집기의 REASONS를 거꾸로(BORROWS의 카드 것도 — 같은 문구는 그 카드 자신의 코드가 이긴다).
    표에 없는 카드이거나 읽지 못하면 빈 표."""
    if card not in _CODES:
        table = {}
        if card in FREQ:
            for other in BORROWS.get(card, ()):
                table.update(_reasons(other))
            table.update(_reasons(card))
        _CODES[card] = table
    return _CODES[card]


def _day(value):
    if isinstance(value, str) and DATE_RE.fullmatch(value):
        try:
            return datetime.date.fromisoformat(value)
        except ValueError:
            return None
    return None


def slot_of(now):
    """이번 실행이 속한 예약 시각(지금 이전의 마지막 UTC 월~금 22:17 — 그 시각 정각도 그 예약)."""
    now = now.astimezone(datetime.timezone.utc)
    slot = now.replace(hour=SLOT[0], minute=SLOT[1], second=0, microsecond=0)
    while slot > now or slot.weekday() >= 5:
        slot -= datetime.timedelta(days=1)
    return slot


def monday_slot(now):
    """이번 실행이 속한 예약 시각이 월요일인가."""
    return slot_of(now).weekday() == 0


def scan(data):
    """(rows, broken) — rows: 받지 못한 칸마다 {card, item, code, since, limit}, broken: 있는데 읽지 못한 카드 파일의 키.
    파일이 없는 카드는 건너뛴다(아직 한 번도 받지 않은 카드 — 화면이 '자료 없음'으로 보인다)."""
    rows, broken = [], []
    names = {os.path.splitext(os.path.basename(p))[0]: p for p in glob.glob(os.path.join(data, "*.json"))}
    for card in sorted(names):
        if not CARD_RE.fullmatch(card):
            continue
        try:
            with open(names[card], encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, ValueError):
            if card in FREQ:
                broken.append(card)
            continue
        found = items_of(doc)
        if card in FREQ and not found:
            broken.append(card)                      # 꼴이 다르다(칸이 없다)
        for key, it in found:
            since = _day(it.get("failed_since"))
            if since is None:
                continue
            code = codes_of(card).get(it.get("error"), "other")
            freq = FREQ.get(card, {}).get(key, "d")
            rows.append({"card": card, "item": key if KEY_RE.fullmatch(key) else "?", "code": code,
                         "since": since, "limit": LIMIT[freq]})
    return rows, broken


def judge(rows, now):
    """rows에 나이(age — 실행 날짜 기준)와 올리는 까닭(why — limit · config · monday)을 붙인다. 판정은 슬롯 날짜로(머리말)."""
    now = now.astimezone(datetime.timezone.utc)
    slot = slot_of(now)
    day = slot.date()
    gap = (day - slot_of(slot - datetime.timedelta(minutes=1)).date()).days
    monday = slot.weekday() == 0
    for r in rows:
        since = r.pop("since")
        r["age"] = (now.date() - since).days
        age = (day - since).days
        config = r["code"] in CONFIG.get(r["card"], ())
        why = []
        if r["limit"] <= age < r["limit"] + gap:
            why.append("limit")
        if config and 0 <= age < gap:
            why.append("config")
        if monday and age >= 0 and (age >= r["limit"] or config):
            why.append("monday")
        r["why"] = why
    return rows


def token(r):
    return f"{r['card']}.{r['item']}:{r['code']}:{r['age']}d"


def summary_line(picked):
    toks = [token(r) for r in picked[:SUMMARY_MAX]]
    if len(picked) > SUMMARY_MAX:
        toks.append(f"+{len(picked) - SUMMARY_MAX}")
    return " ".join(toks)


WHY_TEXT = {"limit": "문턱 첫날", "config": "설정 사유 첫날", "monday": "월요일 요약"}


def table(rows, broken):
    out = ["### 참고 카드 수신 상태", ""]
    if not rows and not broken:
        return "\n".join(out + ["받지 못한 칸 없음", ""])
    out += ["| 카드 | 칸 | 사유 | 일수 | 문턱 | 올림 |", "|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (-r["age"], r["card"], r["item"])):
        out.append(f"| {r['card']} | {r['item']} | {r['code']} | {r['age']} | {r['limit']} | "
                   f"{' · '.join(WHY_TEXT[w] for w in r['why']) or '—'} |")
    for card in broken:
        out.append(f"| {card} | — | 파일을 읽지 못함 | — | — | — |")
    return "\n".join(out + [""])


def _append(path, text):
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)


def main(argv=None, environ=None):
    env = os.environ if environ is None else environ
    ap = argparse.ArgumentParser(description="참고 카드 수신 상태 점검 — 오래가는 실패만 한 번 올린다")
    ap.add_argument("--data", default=os.path.join(REPO, "data"), help="data/ 폴더(읽기만)")
    ap.add_argument("--now", default=None, help="지금(ISO, 시간대 포함 — 기본: 지금 UTC)")
    ap.add_argument("--event", default=env.get("GITHUB_EVENT_NAME", ""), help="Actions 이벤트 이름 — schedule이 아니면 경고만")
    ap.add_argument("--github-output", default=env.get("GITHUB_OUTPUT"), help="ref_alert · ref_summary를 덧붙일 파일")
    ap.add_argument("--step-summary", default=env.get("GITHUB_STEP_SUMMARY"), help="표를 덧붙일 실행 요약 파일")
    a = ap.parse_args(argv)
    now = datetime.datetime.fromisoformat(a.now) if a.now else datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        ap.error("--now에는 시간대가 있어야 한다")
    now = now.astimezone(datetime.timezone.utc)
    rows, broken = scan(a.data)
    rows = judge(rows, now)
    picked = sorted((r for r in rows if r["why"]), key=lambda r: (r["card"], r["item"]))
    line = summary_line(picked)
    print(f"[ref_health] 받지 못한 칸 {len(rows)} · 올릴 칸 {len(picked)} · 읽지 못한 카드 파일 {len(broken)}"
          + (f" — {line}" if line else ""))
    if a.event != "schedule":
        for r in picked:
            print(f"::warning::참고 카드가 오래 받지 못함(수동 실행 — 메일 없음): {token(r)}")
    for card in broken:
        print(f"::warning::참고 카드 파일을 읽지 못함: {card}")
    _append(a.github_output, f"ref_alert={1 if picked else 0}\nref_summary={line}\n")
    _append(a.step_summary, table(rows, broken))
    return 0


if __name__ == "__main__":
    sys.exit(main())
