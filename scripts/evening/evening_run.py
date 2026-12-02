#!/usr/bin/env python3
"""저녁판 실행 묶음 — 수집 잡의 다섯 단계를 차례로 돌리고(pipeline), 22:41 감시가 main과 공개 페이지를 견준다(watch) (2026-10-08).

evening.yml과 PC의 시범 실행이 같은 순서·같은 판단을 쓰게 하려는 얇은 묶음이다. 규칙은 여기에 없다 — 단계 스크립트를
계약(digest_schema.py 머리말)의 인자로 부르고 종료코드만 읽는다.

pipeline   tg_collect → digest_cluster → digest_score → digest_build → digest_check(--raw)
  - <out>에는 공개해도 되는 JSON만 생긴다(원문은 <work>에만). 시작할 때 <out>에 남은 저녁판 파일을 지운다.
    검사는 --strict로 돈다 — <out>에 저녁판 파일 말고 다른 것이 있으면 판을 내지 않는다(아티팩트로 올라가는 폴더라서).
  - 조립의 종료코드 2(수집 부족 · 0건 연속 · 채널 바뀜)와 3(형식 바뀜 — 상태만 씀)은 '게시는 하되 실행은 실패로 끝낼 것'이다.
  - 어느 단계든 실패하면(검사에 걸린 판 포함) <out>을 비우고, 판 없이 '실행 실패' 상태만 만들어 그것을 게시하게 한다
    (digest_build --error → digest_check). 화면은 직전 판과 실패 표시를 보여 준다. 그것마저 안 되면 종료코드 1.
  - 결과는 한 줄로 찍고, --github-output을 주면 그 파일에도 쓴다:
      publish  true면 <out>을 게시한다          alert  true면 워크플로가 마지막에 실행을 실패로 끝낸다(메일)
      reason   ok · short · empty_streak · broken · withdrawn · channel(채널 바뀜) · error · late(늦은 예약 실행 — 건너뜀)
      stage    done · 실패한 단계 · skip(건너뜀)
  - --event schedule(예약 실행)이 판의 저녁(평일 17:30 ~ 이튿날 06:00 KST — S.in_evening, PC의 evening_llm.due와 같은 규칙) 밖에
    시작하면 아무 단계도 돌리지 않는다(채널 요청 0회): publish=false · alert=false · reason=late · stage=skip, 종료코드 0.
    몇 시간씩 늦게 온 예약 실행이 이튿날 아침이나 토요일에 새 날짜의 판을 내어 그날 저녁 PC의 실행을 막지 않게.
    수동 실행(workflow_dispatch — PC가 시작한 것 포함)은 이 규칙을 따르지 않는다(PC 쪽은 due가 먼저 거른다).
  - 일정표(<data>/calendar.json)를 낱말(term)마다 따로 보고, 그 낱말의 마지막 일정이 주기(CAL_CYCLE — 월간 45일 · 연 8회 회의 60일 ·
    분기 100일, 표에 없는 낱말은 CAL_DEFAULT)일 안이면 낱말 이름과 함께 Actions 경고 한 줄(날짜와 남은 날수, 지났으면 지난 날수)을
    찍는다 — 일정표가 끝나면 그 낱말의 '발표일 일치'·A급 낱말 점수·'다가오는 일정'의 달력 줄이 조용히 사라지므로. 실행은 막지 않는다
    (실패로 두지 않는다 — CI 문도 막지 않는다). 2026-11-29 감사 cal-1: 전엔 일정표 전체의 마지막 날짜 하나만 봐서, 한국 CPI ·
    GDP처럼 다른 낱말보다 먼저 끝나는 낱말(2027-01부터 빠진다)을 알리지 못했다.
  종료코드: 0 <out>에 게시할 것이 있다(publish=true) 또는 늦은 예약 실행이라 건너뛰었다(publish=false) / 1 게시할 것이 없다(실패)

why        알림 사유 모으기(evening.yml collect의 같은 이름 단계 — 2026-11-29 워크플로의 인라인 코드를 옮겼다). 게시할 상태 파일
           (<out>/digest_status.json, 공개되는 것)과 출처 목록(<data>/sources.json)만 읽는다(요청 0회). 알림이 사유를 하나로 덮지
           않게(2026-11-13~23 jk_bond가 제목 바뀜으로 10판 안 읽혔는데 사유는 empty_streak만 찍혔다) 모두 모은다:
      reasons  short · broken · empty_streak · error · withdrawn 가운데 상태의 사유 + 채널 바뀜이 있으면 title · rewind
      changed  제목 바뀜·글 번호 거꾸로인 채널(채널:코드)
      stale    fail_streak_alert판(digest_rules.TH, 지금 3) 이상 이어서 안 읽힌 채널(채널:판 수 — 채권 채널이 아니어도)
      mail     오래가는 실패가 문턱에 '처음 닿은' 채널(채널:코드:판 수) — 이 판에만 실행을 실패로 끝내 메일을 한 번 받는다(MAIL_AT):
               채권 그룹(bond) 채널이 정확히 4판(평일 4판 — 주말을 끼면 달력 6일까지) · 어느 채널이든 정확히 10판(약 2주) · 스스로 풀리지 않는 코드
               (title · rewind)가 정확히 5판. '정확히 같을 때'만이라 다음 판(5 · 11 · 6판)부터는 다시 경고만 남는다.
               --previous(main에 이미 올라가 있는 data/digest_status.json)에 그 채널이 같은 판 수로 있으면 싣지 않는다 — 같은 판을
               다시 돌린 실행(PC의 재실행)이 같은 메일을 또 내지 않게. 그 파일이 없거나 못 읽으면 견주지 않는다.
    내보내는 것은 정해 둔 낱말 · 출처 목록에 있는 채널 이름(공개 data/sources.json의 handle) · 판 수뿐이다.
    상태 파일이 없거나 못 읽으면 아무것도 쓰지 않고 종료코드 1(단계는 continue-on-error — alert는 collect의 reason 하나로 알린다).

watch      수집하지 않는다(텔레그램 요청 0회). main의 data/digest_status.json이 나왔어야 할 판을 낸 상태인지 보고,
           공개 페이지의 같은 파일과 견준다 — 요청은 공개 페이지에 한 번뿐이다.
  - 나왔어야 할 판 = 마감 시각(late_kst, 22:41 KST)이 지난 마지막 평일의 판(due_edition — 화면 site/evening.js의 dueEdition과
    같은 규칙). 22:41 감시가 몇 시간 늦게 이튿날 아침에 돌아도 전날 판과 견준다(2026-11-10 08:08 KST에 늦게 돈 감시가 멀쩡한
    11-09 판을 '없다'고 알렸다). 그보다 새 판이 main에 있으면 그것으로 된다.
  - main에 그 판(또는 더 새 판)이 없으면 missing=true, 종료코드 1(실행을 실패로 끝낸다).
  - main에는 있는데 페이지가 다르거나 읽히지 않으면 redeploy=true(배포만 다시), 같으면 false. 종료코드 0.
  - AI 요약 층(main의 data/digest_picks.json — PC에서만 만든다)의 date가 나왔어야 할 판보다 앞이거나 파일이 없거나 날짜를 못 읽으면
    ::warning:: 한 줄과 실행 요약(--step-summary) 한 줄만 남긴다 — 실행을 실패로 올리지 않는다(규칙판은 멀쩡하고, 오래가면 아침
    점검 ref_health의 picks가 메일로 한 번 올린다. 2026-11-29 — PC가 그 판에 AI 층을 못 올린 날을 아무도 몰랐다). 날짜만 찍는다.
    다만 그 판의 이튿날 PICKS_UNTIL(08:00 KST) 전이면 경고 대신 ::notice::와 '아직 올라올 수 있음' 줄 — PC의 예약 작업이 23:30 ·
    이튿날 07:30에도 돌아 규칙판 수집이 늦은 날은 22:41 감시 뒤에 AI 층이 정상으로 올라온다(검토 2026-11-29).

출력은 공개 Actions 로그에 남는다 — 정해 둔 낱말(true·false·사유·단계 이름)만 찍는다.
사용법: python scripts/evening/evening_run.py pipeline [--work .work/evening] [--out 폴더] [--data data] [--replay] [--now ISO]
                                                      [--event schedule]
        python scripts/evening/evening_run.py why --status _evening/digest_status.json [--previous data/digest_status.json]
                                                 [--data data] [--github-output 파일]
        python scripts/evening/evening_run.py watch --page-url https://<소유자>.github.io/<저장소> [--data data] [--now ISO]
                                                   [--step-summary 파일]
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

import digest_check as C
import digest_rules as R
import digest_schema as S

HERE = os.path.dirname(os.path.abspath(__file__))
REASONS = (*S.REASONS, "channel", "late")   # channel = 판은 정상인데 조립이 채널 바뀜으로 실패를 알린 날 · late = 늦은 예약 실행
STAGES = ("collect", "cluster", "score", "build", "check", "done", "skip")
SAME = ("edition", "checked_at", "published")       # 페이지와 main의 상태 파일에서 견주는 칸
TIMEOUT = 20
MAX_BYTES = 200_000
# 일정표 낱말별 주기(일) — 그 낱말의 마지막 일정까지 이 날수가 안 남으면 경고(실행은 그대로). 다음 일정이 공표되기 전에 한 번은
# 알리도록 '발표 간격 + 여유'로 잡았다. 낱말은 calendar.json에 실제로 있는 것(test_calendar가 빠짐없이 표에 있는지 본다)과
# 사전에 있고 아직 일정표에 없는 월간 둘(미 CPI · 미 고용 — bls.gov를 읽으면 넣는다)
CAL_CYCLE = {
    "미 PCE": 45, "한국 CPI": 45, "미 CPI": 45, "미 고용": 45,   # 월간 — 발표 간격 약 30일(28~35일) + 보름
    "FOMC": 60, "금통위": 60,                                    # 한 해 8번 회의 — 간격 6~9주(일정표에 63일도 있다). 마지막 회의 두 달 전부터 알린다
    "한국 GDP": 100, "미 국채 발행계획": 100,                    # 분기 — 간격 약 90일+ 열흘(한국 GDP는 분기마다 속보 · 잠정 두 번이지만 주기는 분기)
}
CAL_DEFAULT = 45                                     # 표에 없는 낱말 — 가장 잦은 주기(월간)로 본다(일찍 알리는 쪽)
STUCK = ("title", "rewind")                          # 스스로 풀리지 않는 채널 코드(제목 바뀜 · 글 번호 거꾸로)
# 오래가는 실패를 메일로 한 번 올리는 판 수(이어서 안 읽힌 판 — fail_streak가 '정확히' 이 값인 판에만, 운영자 결정 2026-11-29)
MAIL_AT = {"bond": 4,                                # 채권 그룹 채널 — 평일 4판(판 = 평일 저녁 하루, 주말 끼면 달력 6일)
           "any": 10,                                # 어느 채널이든 — 약 2주
           "stuck": 5}                               # 코드가 STUCK인 채널 — 약 1주


def _emit(path, name, **facts):
    """결과 한 줄. 값은 참·거짓과 정해 둔 낱말뿐이다 — 그 밖의 것이 오면 멈춘다(출력 파일에 다른 줄이 끼어들지 않게)."""
    words = {}
    for k, v in facts.items():
        if type(v) is not bool and v not in REASONS + STAGES:
            raise ValueError("정해 두지 않은 출력 값")
        words[k] = str(v).lower() if type(v) is bool else v
    print(f"[evening_run] {name} " + " ".join(f"{k}={v}" for k, v in words.items()))
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write("".join(f"{k}={v}\n" for k, v in words.items()))


# ---------- pipeline ----------

def _commands(a):
    """(단계 이름, 스크립트, 인자) — 계약의 CLI 그대로."""
    src, state = os.path.join(a.data, "sources.json"), os.path.join(a.data, "digest_state.json")
    collect = ["--sources", src, "--state", state, "--work", a.work] + (["--replay"] if a.replay else []) + _now(a)
    return (("collect", "tg_collect.py", collect),
            ("cluster", "digest_cluster.py", ["--work", a.work, "--overrides", os.path.join(a.data, "digest_overrides.json")]),
            ("score", "digest_score.py", ["--work", a.work, "--calendar", os.path.join(a.data, "calendar.json"),
                                          "--korea", os.path.join(a.data, "korea.json"), "--state", state]),
            ("build", "digest_build.py", ["--work", a.work, "--out", a.out, "--data", a.data]),
            ("check", "digest_check.py", ["--public", a.out, "--raw", a.work, "--sources", src, "--strict"]))


def _now(a):
    return ["--now", a.now] if a.now else []


def _clock(a):
    return S.parse_iso(a.now) if a.now else datetime.datetime.now(S.KST)


def _call(script, args, run):
    return run([sys.executable, "-X", "utf8", os.path.join(HERE, script), *args]).returncode


def _clear(out):
    """<out>의 저녁판 파일만 지운다(다른 것은 두고, 폴더가 없으면 아무것도 하지 않는다)."""
    for name in S.PUBLIC_FILES:
        if os.path.isfile(os.path.join(out, name)):
            os.remove(os.path.join(out, name))
    sub = os.path.join(out, "digest")
    for n in sorted(os.listdir(sub)) if os.path.isdir(sub) else []:
        if C.DAY_FILE.fullmatch(n):
            os.remove(os.path.join(sub, n))


def _reason(out, alert):
    """게시할 상태 파일의 사유. 판은 정상(ok)인데 조립이 실패를 알렸으면 채널 바뀜이다."""
    reason = S.validate_status(S.read_json(os.path.join(out, "digest_status.json")))["reason"]
    return "channel" if alert and reason == "ok" else reason


def _fallback(a, run, stage):
    """어느 단계가 실패한 날 — 반쯤 만든 것을 지우고 '실행 실패' 상태만 만들어 검사한다. 그것도 안 되면 게시할 것이 없다."""
    _clear(a.out)
    ok = _call("digest_build.py", ["--error", "--work", a.work, "--out", a.out, "--data", a.data] + _now(a), run) == 0 \
        and _call("digest_check.py", ["--public", a.out, "--sources", os.path.join(a.data, "sources.json"), "--strict"], run) == 0
    if not ok:
        _clear(a.out)
    _emit(a.github_output, "pipeline", publish=ok, alert=True, reason="error", stage=stage)
    return 0 if ok else 1


CAL_FIX = ("공식 일정 쪽에서 다음 일정을 읽어 calendar.json과 scripts/evening/test_calendar.py의 LEDGER·CHECKED를 같은 커밋에서 "
           "고친다")


def calendar_warnings(cal, today):
    """검증한 일정표와 판 날짜(date) → 경고 줄 목록. 낱말마다 마지막 일정을 구해, 그날까지 남은 날수가 그 낱말의 주기
    (CAL_CYCLE, 표에 없으면 CAL_DEFAULT)보다 적으면 한 줄 — 먼저 끝나는 낱말부터(같은 날이면 낱말 이름순). 일정이 하나도
    없으면 '비어 있다' 한 줄. 날짜를 받아서 셈하므로 테스트가 오늘에 기대지 않는다."""
    last = {}
    for e in cal["events"]:
        last[e["term"]] = max(last.get(e["term"], e["date"]), e["date"])
    if not last:
        return [f"::warning::일정표(data/calendar.json)가 비어 있다 — 그동안 '발표일 일치'와 '다가오는 일정'의 달력 줄이 비고 "
                f"A급 낱말이 B급으로 센다. {CAL_FIX}"]
    out = []
    for term, end in sorted(last.items(), key=lambda kv: (kv[1], kv[0])):
        cycle = CAL_CYCLE.get(term, CAL_DEFAULT)
        left = (datetime.date.fromisoformat(end) - today).days
        if left >= cycle:
            continue
        when = f"{end}에서 끝났다({-left}일 지남)" if left < 0 else f"{end}에서 끝난다({left}일 남음)"
        out.append(f"::warning::일정표(data/calendar.json)의 {term} 일정이 {when} — 주기 {cycle}일 안. 그 뒤로는 {term}의 "
                   f"'발표일 일치'와 '다가오는 일정'의 달력 줄이 비고 A급 낱말이 B급으로 센다. {CAL_FIX}")
    return out


def _calendar_warning(a):
    """일정표의 낱말마다 끝이 가까우면 Actions 경고 한 줄씩 찍고 그 줄 목록을 돌려준다(없으면 빈 목록). 일정표를 못 읽으면 조용히
    넘긴다 — 그때는 점수 단계가 실패로 알린다. 날짜는 판 날짜로 센다(자정을 넘긴 재실행도 그 판의 날). 실행은 막지 않는다."""
    try:
        cal = S.validate_calendar(S.read_json(os.path.join(a.data, "calendar.json")))
        today = datetime.date.fromisoformat(S.edition_date(S.parse_iso(a.now) if a.now else datetime.datetime.now(S.KST)))
    except (OSError, ValueError, TypeError, KeyError):
        return []
    msgs = calendar_warnings(cal, today)
    for msg in msgs:
        print(msg)
    return msgs


def pipeline(a, run=subprocess.run):
    if os.path.abspath(a.out) == os.path.abspath(a.data):
        raise ValueError("--out은 data 폴더와 달라야 한다(data/로 옮기는 일은 digest_publish가 한다)")
    if a.event == "schedule" and not S.in_evening(_clock(a)):
        print("::notice::예약 실행이 판의 저녁(평일 17:30 ~ 이튿날 06:00 KST) 밖에 시작해 수집하지 않았다 — 새 날짜의 판을 내지 않는다")
        _emit(a.github_output, "pipeline", publish=False, alert=False, reason="late", stage="skip")
        return 0
    _calendar_warning(a)
    _clear(a.out)
    alert = False
    for stage, script, args in _commands(a):
        code = _call(script, args, run)
        if stage == "build" and code in (2, 3):
            alert = True                         # 게시는 하되 실행은 실패로 끝낼 것
        elif code != 0:
            return _fallback(a, run, stage)
    _emit(a.github_output, "pipeline", publish=True, alert=alert, reason=_reason(a.out, alert), stage="done")
    return 0


# ---------- why ----------

def mail_due(chan, group):
    """이 판에서 그 채널의 실패가 문턱에 처음 닿았는가(MAIL_AT — 정확히 같을 때만 참이라 메일은 한 번이다)."""
    n = chan["fail_streak"]
    return ((group == "bond" and n == MAIL_AT["bond"]) or n == MAIL_AT["any"]
            or (chan["code"] in STUCK and n == MAIL_AT["stuck"]))


def gather(status, sources, previous=None):
    """(reasons, changed, stale, mail) — 낱말 목록 넷. 출처 목록에 없는 채널은 싣지 않는다.
    previous = main에 이미 있는 상태(없으면 None) — 그 채널이 같은 판 수로 있으면 이미 알린 것이라 mail에 싣지 않는다."""
    group = {c["handle"]: c["group"] for c in sources["channels"]}
    told = {c["ch"]: c["fail_streak"] for c in (previous or {"channels": []})["channels"]}
    chans = [c for c in status["channels"] if c["ch"] in group]
    changed = [f"{c['ch']}:{c['code']}" for c in chans if c["code"] in STUCK]
    stale = [f"{c['ch']}:{c['fail_streak']}" for c in chans if c["fail_streak"] >= R.TH["fail_streak_alert"]]
    mail = [f"{c['ch']}:{c['code']}:{c['fail_streak']}" for c in chans
            if mail_due(c, group[c["ch"]]) and told.get(c["ch"]) != c["fail_streak"]]
    reasons = [] if status["reason"] == "ok" else [status["reason"]]
    reasons += sorted({c.split(":")[1] for c in changed})
    return reasons, changed, stale, mail


def why(a):
    try:
        st = S.validate_status(S.read_json(a.status))
    except (OSError, ValueError, TypeError, KeyError):
        st = None                                        # 수집을 건너뛴 날 — 상태 파일이 없다. alert는 collect의 reason 하나로
    src = S.validate_sources(S.read_json(os.path.join(a.data, "sources.json")))
    prev = None
    if a.previous:
        try:
            prev = S.validate_status(S.read_json(a.previous))
        except (OSError, ValueError, TypeError, KeyError):
            prev = None                                  # 견줄 것이 없다 — 문턱 규칙만으로
    if st is None:
        print("::notice::상태 파일 없음 — 사유 없이 끝남")
        reasons, changed, stale, mail = [], [], [], []
    else:
        reasons, changed, stale, mail = gather(st, src, prev)
    facts = {"reasons": reasons, "changed": changed, "stale": stale, "mail": mail}
    print("[evening_run] why " + " ".join(f"{k}={len(v)}" for k, v in facts.items()))
    if a.github_output:
        with open(a.github_output, "a", encoding="utf-8") as f:
            f.write("".join(f"{k}={' '.join(v)}\n" for k, v in facts.items()))
    return 0


# ---------- watch ----------

def _status(doc):
    """상태 파일의 자료 — 계약의 형식이 아니면 None."""
    try:
        return S.validate_status(doc)
    except ValueError:
        return None


def _page_address(page_url, stamp):
    """공개 페이지의 상태 파일 주소. 페이지 주소는 꾸밈없는 https여야 한다(설정이 틀리면 조용히 넘기지 않고 멈춘다)."""
    u = urllib.parse.urlsplit(page_url)
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment:
        raise ValueError("공개 페이지 주소 꼴이 아님")
    return f"{page_url.rstrip('/')}/data/digest_status.json?t={stamp}"       # 꼬리표는 CDN의 묵은 사본을 피하려는 것


def _fetch(url, opener=None):
    """공개 페이지의 상태 파일 — 못 받거나 못 읽으면 None(그때는 다시 배포한다)."""
    try:
        with (opener or urllib.request.urlopen)(url, timeout=TIMEOUT) as r:
            raw = r.read(MAX_BYTES + 1)
        return json.loads(raw.decode("utf-8")) if len(raw) <= MAX_BYTES else None
    except (OSError, ValueError):
        return None


def due_edition(now, late=None):
    """지금까지 나왔어야 하는 가장 최근 판 날짜 — 마감 시각 late(HH:MM KST, 기본 late_kst 22:41)가 지난 마지막 평일.
    화면(site/evening.js)의 dueEdition과 같다. 주말판은 없고 한국 휴일에는 돈다."""
    h, m = map(int, (late or S.TH["late_kst"]).split(":"))
    now = S.parse_iso(S.iso(now))
    for back in range(8):
        day = now.date() - datetime.timedelta(days=back)
        if day.weekday() < 5 and now >= datetime.datetime(day.year, day.month, day.day, h, m, tzinfo=S.KST):
            return day.isoformat()
    return None


def picks_date(data):
    """main의 AI 요약 층 날짜(digest_picks.json의 date) — 없거나 못 읽으면 None."""
    try:
        doc = S.read_json(os.path.join(data, "digest_picks.json"), None)
        day = doc.get("date") if isinstance(doc, dict) else None
        return datetime.date.fromisoformat(day).isoformat() if isinstance(day, str) and len(day) == 10 else None
    except (OSError, ValueError, TypeError):
        return None


PICKS_UNTIL = "08:00"                               # 판의 이튿날 이 시각(KST) 전에는 AI 층이 아직 올라올 수 있다(PC 07:30 실행)


def _picks_check(a, due, now):
    """나왔어야 할 판에 AI 요약 층이 없으면 경고 한 줄 · 실행 요약 한 줄(실패로 올리지 않는다). 있으면 아무것도 찍지 않는다.
    판의 이튿날 PICKS_UNTIL(KST) 전이면 PC의 뒤 실행이 아직 올릴 수 있어 ::notice::로 낮춘다."""
    have = picks_date(a.data)
    if have is not None and have >= due:
        return False
    last = have or "없음"
    h, m = map(int, PICKS_UNTIL.split(":"))
    day = datetime.date.fromisoformat(due) + datetime.timedelta(days=1)
    if S.parse_iso(S.iso(now)) < datetime.datetime(day.year, day.month, day.day, h, m, tzinfo=S.KST):
        print(f"::notice::나왔어야 할 판({due})의 AI 요약 층이 아직 없다(마지막 AI 판 {last}) — PC의 23:30 · 이튿날 07:30 실행이 "
              f"아직 올릴 수 있다(이튿날 {PICKS_UNTIL} KST 뒤에 돈 감시만 경고한다)")
        if a.step_summary:
            with open(a.step_summary, "a", encoding="utf-8") as f:
                f.write(f"- AI 요약 층 아직 없음(이튿날 {PICKS_UNTIL} KST까지 올라올 수 있음): 나왔어야 할 판 {due} · 마지막 AI 판 {last}\n")
        return True
    print(f"::warning::나왔어야 할 판({due})에 AI 요약 층이 없다(마지막 AI 판 {last}) — 규칙판은 그대로다. "
          "PC의 저녁 예약 작업과 그 로그를 본다(오래가면 아침 점검이 메일로 한 번 올린다)")
    if a.step_summary:
        with open(a.step_summary, "a", encoding="utf-8") as f:
            f.write(f"- AI 요약 층 없음: 나왔어야 할 판 {due} · 마지막 AI 판 {last}\n")
    return True


def watch(a, opener=None):
    now = _clock(a)
    url = _page_address(a.page_url, int(now.timestamp()))
    main_st = _status(S.read_json(os.path.join(a.data, "digest_status.json"), None))
    due = due_edition(now, main_st["expect"]["late_kst"]) if main_st else None
    if due:
        _picks_check(a, due, now)
    if not (main_st and due and main_st["edition"] >= due and main_st["published"]):
        _emit(a.github_output, "watch", redeploy=False, missing=True)
        return 1
    page = _status(_fetch(url, opener))
    same = page is not None and all(page[k] == main_st[k] for k in SAME)
    _emit(a.github_output, "watch", redeploy=not same, missing=False)
    return 0


def main(argv=None, run=subprocess.run, opener=None):
    ap = argparse.ArgumentParser(description="저녁판 실행 묶음 — pipeline(수집 잡의 다섯 단계) · watch(22:41 감시)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pipeline", help="수집 → 묶기 → 점수 → 조립 → 검사")
    p.add_argument("--work", default=S.WORK, help="작업 폴더 — 원문은 여기에만 (기본: .work/evening, git 제외)")
    p.add_argument("--out", default=os.path.join(S.WORK, "public"),
                   help="공개해도 되는 JSON만 쓰는 폴더 (기본: .work/evening/public — 워크플로는 아티팩트로 올릴 _evening을 준다)")
    p.add_argument("--replay", action="store_true", help="네트워크 없이 <work>/pages/의 저장분으로 (tg_collect --replay)")
    p.add_argument("--event", default=None,
                   help="Actions의 이벤트 이름($GITHUB_EVENT_NAME) — schedule이면 판의 저녁(평일 17:30 ~ 이튿날 06:00 KST) 밖에서는 건너뛴다")
    w = sub.add_parser("watch", help="main과 공개 페이지의 판 견주기")
    w.add_argument("--page-url", required=True, help="공개 페이지 주소 (https://<소유자>.github.io/<저장소>)")
    y = sub.add_parser("why", help="알림 사유 모으기(게시할 상태 파일에서)")
    y.add_argument("--status", required=True, help="게시할 상태 파일 (워크플로: _evening/digest_status.json)")
    y.add_argument("--previous", default=None, help="main에 이미 있는 상태 파일 (워크플로: data/digest_status.json) — 같은 판 수면 다시 알리지 않는다")
    for x in (p, w, y):
        x.add_argument("--data", default=S.DATA, help="저장소의 data/ 폴더")
        x.add_argument("--github-output", default=None, help="결과를 덧붙여 쓸 파일(Actions의 $GITHUB_OUTPUT)")
    for x in (p, w):
        x.add_argument("--now", default=None, help="실행 시각(ISO +09:00, 기본: 지금)")
    w.add_argument("--step-summary", default=None, help="AI 요약 층이 빠진 날 한 줄을 덧붙일 실행 요약 파일(워크플로: $GITHUB_STEP_SUMMARY)")
    a = ap.parse_args(argv)
    if a.cmd == "why":
        return why(a)
    return pipeline(a, run) if a.cmd == "pipeline" else watch(a, opener)


if __name__ == "__main__":
    sys.exit(S.run_cli("evening_run", main))
