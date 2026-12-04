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

PC 층 나이 (2026-11-29 — PC에서만 도는 세 층은 멈춰도 공개 · CI 어디서도 알 수 없었다. 비공개 파이프라인이 11-21~28 멈췄을 때
  연준 인물 띠의 날짜는 '내용 바뀐 날'이라 그대로였다). 층 이름은 일반화한 것이다(PC 작업 이름 · 경로는 싣지 않는다 — 공개 원칙):
  remarks   data/people_remarks.json의 asof — 게시기(people_push)가 내용이 같아도 5~7일마다 새로 적는다. 나이 ≥ 10일이면 멈춤(stale)
  fiweekly  data/fi_weekly.json의 asof — 새 호를 실은 날(주 한 번, 게시기가 파일을 통째로 쓴 날 · 호의 게시일 이후).
            호가 하나도 없으면(두 출처 모두 내림) 보지 않는다. 나이 ≥ 21일이면 stale
  foreign   data/foreign_flows.json의 asof — 외국인 국채선물 순매수(2026-12-04 KRX가 GitHub 러너를 403으로 막아 PC로 옮김). 게시기
            (foreign_push)가 KRX에서 받아 올린 날이고, 받은 값이 같아도 3일(TOUCH_DAYS)마다 새로 적는다. 나이 ≥ 7일이면 stale
            (korea_market의 외국인 묶음 신선도와 같은 7일 — 그쪽은 마지막 행 날짜로 korea 묶음 실패를 낸다)
  picks     data/digest_picks.json의 date가 data/digest.json의 date보다 평일 판 PICKS_LAG(2)개 넘게 뒤(behind). '문턱에 닿은 날' =
            AI 판 다음의 PICKS_LAG + 1번째 평일 — 그날을 since로, 문턱 0일로 같은 규칙(judge)에 넣는다. 일수는 AI 판부터 센다
  remarks의 수집 출처(2026-12-05 — 'people-remarks/2'의 sources. 11-30부터 텔레그램 미리보기가 꺼져 발언 수집기가 매일 '돌지만 빈손'이었는데
            asof는 새로 적혀 위 stale로는 알 수 없었다): 수집기가 하나 이상 있고 모두 code가 ok가 아니면 remarks:blind 한 줄 — since = 마지막으로
            끊긴 수집기의 since(그때부터 모두 끊김)의 날짜(UTC), 문턱 0. 같은 규칙(judge)이라 끊긴 뒤 첫 예약에 한 번, 그 뒤 월요일마다(CONFIG 사유와
            같은 꼴). sources가 없거나(schema 1) 하나라도 ok이거나 꼴이 어긋나면 보지 않는다(꼴은 게시기 · CI의 check가 본다)
  넷 다 파일이 없으면 보지 않는다(그 층을 내린 것). 꼴이 어긋나면 읽지 못한 파일로 표에만 남긴다. 판정 규칙(문턱 첫 예약 · 월요일 요약)은
  참고 카드와 같고, 출력도 같은 칸(ref_alert · ref_summary)에 <층>:<코드>:<일수>d 로 합친다(새 출력 칸 없음).

한국 시장 묶음 (2026-12-04 — 외국인 순매수 3·10년이 11-28부터 KRX의 403으로 못 받는 동안, 묶음 하나의 실패가 예약마다 같은 메일을
  냈다. 운영 원칙 '짧은 실패는 화면에만, 오래가는 실패는 한 번 + 월요일 요약'에 맞춰 이 점검으로 옮겼다 — daily.yml alert는 묶음 전체
  실패(korea-status의 failure)만 그날 메일로 남긴다). data/korea.json의 feeds마다(ok가 true가 아닌 것만) reason과 last_success를 읽는다
  (failed_since 칸이 없다 — korea_market.build가 실패한 묶음에 직전 last_success를 그대로 둔다).
  나이는 실패한 예약의 수로 센다: 기준 = last_success가 속한 슬롯의 날짜, 슬롯 나이 = 그 뒤 이번 슬롯까지의 평일 수(1 = 처음 실패한
  슬롯). 달력 날수로 세면 금요일에 성공하고 월요일에 처음 실패한 묶음이 첫 실패에 3일 문턱을 넘는다. 문턱 KOREA_LIMIT(3) = 세 번째로
  실패한 예약에 한 번. 사유가 형식 종류(KOREA_FORMAT — 스스로 풀리지 않는다)면 CONFIG처럼 처음 실패한 슬롯에 바로 올린다.
  KOREA_FORMAT은 korea_market의 FeedError 코드에서 골랐다: unreadable_notices(공고를 한 건도 못 읽음 — 양식) · regressed(과거 자료로
  되돌아옴) · empty_or_duplicate(빈 자료 · 중복 행). 나머지 unavailable(접속 · HTTP 오류 — 다만 FeedError가 아닌 예외는 파싱 오류도
  모두 이 코드라 여기서 형식과 가를 수 없다) · timeout · stale(출처가 새 값을 내지 않음) · calendar_month(달이 바뀐 날 일정표가 늦음)는
  문턱 쪽이다. 꼴이 아닌 사유는 other(문턱 쪽). last_success가 없는 묶음(한 번도 받지 못함)은 보지 않는다(화면이 '자료 없음').
  토큰은 korea.<묶음>:<사유>:<일수>d — 일수는 다른 칸과 같이 실행 날짜 − last_success 날짜(UTC).

출력(공개 Actions 로그 · 실행 요약에 남는다 — 카드 키 · 칸 키 · 사유 코드 · 일수만. 출처 오류 원문 · 주소 · 경로는 싣지 않는다):
  --github-output  ref_alert=1(올릴 칸이 있다) 또는 0, ref_summary=<카드>.<칸>:<사유>:<일수>d · <층>:<코드>:<일수>d 를 빈칸으로 이은
                   짧은 목록(SUMMARY_MAX개까지, 넘으면 +<남은 수>)
  --step-summary   받지 못한 칸 모두의 표(카드 · 칸 · 사유 · 일수 · 문턱 · 올림) + 읽지 못한 카드 파일
  표준 출력        한 줄 요약. --event가 schedule이 아니면(운영자가 누른 수동 실행 등) 올릴 칸마다 ::warning:: — 메일은 alert 잡이
                   예약 실행과 PC가 건 실행(workflow_dispatch의 source=pc — 2026-12-04)에서만 낸다. daily.yml은 그 둘에 --event
                   schedule을 넘긴다(scripts/ci_gate.py가 가른 check 잡 출력 scheduled).
  사유 코드는 칸의 error 문구를 그 카드 수집기(scripts/<카드>_fetch.py)의 REASONS에서 거꾸로 찾은 것이다. 못 찾으면 other.
  한국 시장 묶음은 korea.json의 reason 코드를 그대로(꼴이 아니면 other).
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
# 한국 시장 묶음(머리말) — 문턱은 실패한 예약의 수, 형식 사유는 첫 실패에 바로(CONFIG에 함께 둔다)
KOREA = "korea"
KOREA_LIMIT = 3
KOREA_FORMAT = ("unreadable_notices", "regressed", "empty_or_duplicate")
KOREA_WAIT = ("unavailable", "timeout", "stale", "calendar_month")     # 문턱 쪽 — 둘을 합치면 korea_market의 사유 코드 전부(테스트가 본다)
CONFIG = {"sec": ("no_ua", "leak"), KOREA: KOREA_FORMAT}
CARD_RE = re.compile(r"[a-z0-9_]{1,40}")
KEY_RE = re.compile(r"[A-Za-z0-9_]{1,40}")
CODE_RE = re.compile(r"[a-z_]{1,20}")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# PC 층(머리말) — 층 이름: (파일, 문턱 일수). picks는 평일 판 수로 센다(PICKS_LAG)
LAYERS = {"remarks": ("people_remarks.json", 10), "fiweekly": ("fi_weekly.json", 21), "foreign": ("foreign_flows.json", 7),
          "picks": ("digest_picks.json", 0)}
PICKS_LAG = 2                                        # AI 요약 층이 규칙판보다 이만큼(평일 판)까지 뒤처지는 것은 둔다
BLIND = "blind"                                      # remarks의 수집 출처가 모두 끊김(머리말) — 문턱 0, 첫 예약 + 월요일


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


def _read(path):
    """JSON dict — 없으면 None, 읽지 못하거나 dict가 아니면 False."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return False
    return doc if isinstance(doc, dict) else False


def weekdays_after(day, n):
    """day 다음의 n번째 평일."""
    while n:
        day += datetime.timedelta(days=1)
        n -= day.weekday() < 5
    return day


def weekdays_between(older, newer):
    """older 다음 날부터 newer까지(newer 포함)의 평일 수."""
    return sum((older + datetime.timedelta(days=i)).weekday() < 5 for i in range(1, (newer - older).days + 1))


def blind_row(doc):
    """연준 인물 발언 파일의 수집 출처(머리말 — remarks의 수집 출처) → 모두 끊겼으면 remarks:blind 줄 하나, 아니면 None."""
    src = doc.get("sources") if isinstance(doc, dict) else None
    if not isinstance(src, dict) or not src:
        return None
    since = []
    for e in src.values():
        if not isinstance(e, dict) or e.get("code") == "ok" or not CODE_RE.fullmatch(str(e.get("code"))):
            return None
        t = _stamp(e.get("since"))
        if t is None:
            return None
        since.append(t)
    return {"card": "remarks", "item": None, "code": BLIND, "since": max(since).date(), "limit": 0}


def layer_rows(data):
    """(rows, broken) — PC 층(LAYERS)마다 멈춘 것으로 볼 줄. rows의 꼴은 scan과 같고 item이 None(층 — 칸이 없다), shown은 일수를 셀 날.
    remarks는 수집 출처가 모두 끊겼으면 blind 줄을 하나 더(blind_row)."""
    rows, broken = [], []
    docs = {name: _read(os.path.join(data, f)) for name, (f, _) in LAYERS.items()}
    for name in ("remarks", "fiweekly", "foreign"):
        doc = docs[name]
        if doc is None or (name == "fiweekly" and doc and doc.get("reports") == []):
            continue                                 # 층을 내렸다(파일 없음 · 두 출처 모두 내림)
        day = _day(doc.get("asof")) if doc else None
        if day is None:
            broken.append(name)
            continue
        rows.append({"card": name, "item": None, "code": "stale", "since": day, "limit": LAYERS[name][1]})
        if name == "remarks" and blind_row(doc):
            rows.append(blind_row(doc))
    picks = docs["picks"]
    if picks is not None:
        rule = _read(os.path.join(data, "digest.json"))
        ai, edition = (_day(picks.get("date")) if picks else None), (_day(rule.get("date")) if rule else None)
        if ai is None or (rule is not None and edition is None):
            broken.append("picks")
        elif edition and weekdays_between(ai, edition) > PICKS_LAG:
            rows.append({"card": "picks", "item": None, "code": "behind", "since": weekdays_after(ai, PICKS_LAG + 1),
                         "limit": LAYERS["picks"][1], "shown": ai})
    return rows, broken


def _stamp(value):
    """시간대가 있는 ISO 시각 → UTC datetime, 아니면 None."""
    if not isinstance(value, str):
        return None
    try:
        t = datetime.datetime.fromisoformat(value)
    except ValueError:
        return None
    return t.astimezone(datetime.timezone.utc) if t.tzinfo is not None else None


def korea_rows(data):
    """(rows, broken) — 한국 시장 묶음(머리말)마다 받지 못한 줄. rows의 꼴은 scan과 같고, slots(나이를 실패한 예약 수로) ·
    shown(일수를 셀 날 — last_success의 날짜)을 더 든다. 파일이 없으면 보지 않는다."""
    doc = _read(os.path.join(data, KOREA + ".json"))
    if doc is None:
        return [], []
    feeds = doc.get("feeds") if doc else None
    if not isinstance(feeds, dict):
        return [], [KOREA]
    rows = []
    for key in sorted(feeds):
        feed = feeds[key]
        if not isinstance(feed, dict) or feed.get("ok") is True:
            continue
        last = _stamp(feed.get("last_success"))
        if last is None:
            continue                                 # 한 번도 받지 못한 묶음 — 화면이 '자료 없음'
        reason = feed.get("reason")
        code = reason if isinstance(reason, str) and CODE_RE.fullmatch(reason) else "other"
        # 기준 = 마지막 성공이 속한 슬롯의 날짜 — 그 뒤 첫 슬롯이 슬롯 나이 1(처음 실패한 예약, 형식 사유는 그날 올린다)
        rows.append({"card": KOREA, "item": key if KEY_RE.fullmatch(key) else "?", "code": code,
                     "since": slot_of(last).date(), "limit": KOREA_LIMIT, "slots": True, "shown": last.date()})
    return rows, []


def judge(rows, now):
    """rows에 나이(age — 실행 날짜 기준)와 올리는 까닭(why — limit · config · monday)을 붙인다. 판정은 슬롯 날짜로(머리말).
    slots가 참인 줄(한국 시장 묶음)은 슬롯 나이를 since 뒤 이번 슬롯까지의 평일 수(= 예약 수)로 세고, 첫 슬롯은 나이 1이다."""
    now = now.astimezone(datetime.timezone.utc)
    slot = slot_of(now)
    day = slot.date()
    gap = (day - slot_of(slot - datetime.timedelta(minutes=1)).date()).days
    monday = slot.weekday() == 0
    for r in rows:
        since = r.pop("since")
        r["age"] = (now.date() - r.pop("shown", since)).days
        if r.pop("slots", False):                    # 예약 수로 — 한 슬롯이 한 칸, 첫 실패가 1
            age, step, first = weekdays_between(since, day), 1, 1
        else:
            age, step, first = (day - since).days, gap, 0
        config = r["code"] in CONFIG.get(r["card"], ())
        why = []
        if r["limit"] <= age < r["limit"] + step:
            why.append("limit")
        if config and first <= age < first + step:
            why.append("config")
        if monday and age >= first and (age >= r["limit"] or config):
            why.append("monday")
        r["why"] = why
    return rows


def token(r):
    if r["item"] is None:                            # PC 층 — 층:코드:일수
        return f"{r['card']}:{r['code']}:{r['age']}d"
    return f"{r['card']}.{r['item']}:{r['code']}:{r['age']}d"


def summary_line(picked):
    toks = [token(r) for r in picked[:SUMMARY_MAX]]
    if len(picked) > SUMMARY_MAX:
        toks.append(f"+{len(picked) - SUMMARY_MAX}")
    return " ".join(toks)


WHY_TEXT = {"limit": "문턱 첫날", "config": "설정 사유 첫날", "monday": "월요일 요약"}


def ages_line(layers):
    """PC 층마다 지금 나이 — 멈추지 않은 날에도 실행 요약에 한 줄(층 이름 · 일수 · 문턱만)."""
    if not layers:
        return None
    return "PC 층 나이: " + " · ".join(f"{r['card']} {r['age']}일" + (f"(문턱 {r['limit']}일)" if r["limit"] else
                                                                    f"(평일 {PICKS_LAG}판 넘게 뒤)") for r in layers)


def table(rows, broken, layers=()):
    out = ["### 참고 카드 · PC 층 수신 상태", ""]
    ages = ages_line(layers)
    if ages:
        out += [ages, ""]
    if not rows and not broken:
        return "\n".join(out + ["받지 못한 칸 없음", ""])
    out += ["| 카드 | 칸 | 사유 | 일수 | 문턱 | 올림 |", "|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (-r["age"], r["card"], r["item"] or "")):
        out.append(f"| {r['card']} | {r['item'] or '(PC 층)'} | {r['code']} | {r['age']} | {r['limit']} | "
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
    more, gone = layer_rows(a.data)
    korea, lost = korea_rows(a.data)
    judged = judge(rows + korea + more, now)
    broken += lost + gone
    layers = [r for r in judged if r["item"] is None and r["code"] != BLIND]       # 나이 줄은 층마다 하나(blind는 표에만)
    # PC 층은 늘 한 줄씩 생긴다 — 문턱을 넘었거나 올릴 때만 '받지 못한 칸'으로 센다(나이는 실행 요약의 한 줄에)
    rows = [r for r in judged if r["item"] is not None or r["why"] or r["age"] >= r["limit"]]
    picked = sorted((r for r in rows if r["why"]), key=lambda r: (r["card"], r["item"] or ""))
    line = summary_line(picked)
    print(f"[ref_health] 받지 못한 칸 {len(rows)} · 올릴 칸 {len(picked)} · 읽지 못한 카드 파일 {len(broken)}"
          + (f" — {line}" if line else ""))
    if a.event != "schedule":
        for r in picked:
            what = ("연준 인물 수집 출처가 모두 끊김" if r["code"] == BLIND else "PC 층이 멈춤" if r["item"] is None
                    else "한국 시장 묶음이 오래 받지 못함" if r["card"] == KOREA else "참고 카드가 오래 받지 못함")
            print(f"::warning::{what}(수동 실행 — 메일 없음): {token(r)}")
    for card in broken:
        print(f"::warning::{'PC 층' if card in LAYERS else '한국 시장' if card == KOREA else '참고 카드'} 파일을 읽지 못함: {card}")
    _append(a.github_output, f"ref_alert={1 if picked else 0}\nref_summary={line}\n")
    _append(a.step_summary, table(rows, broken, layers))
    return 0


if __name__ == "__main__":
    sys.exit(main())
