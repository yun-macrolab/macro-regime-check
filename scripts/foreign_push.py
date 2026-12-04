#!/usr/bin/env python3
"""외국인 국채선물 순매수(3년 · 10년) — PC에서 KRX 공개 통계를 받아 data/foreign_flows.json 하나만 main에 올린다 (2026-12-04, PC에서만 돈다).

왜:  KRX(kasp.krx.co.kr)가 GitHub 러너에서 오는 요청에 403을 낸다(2026-11-28부터). 같은 요청을 운영자 PC(국내 IP)에서 urllib 기본
     머리글로 보내면 200이다(2026-12-02 · 12-03 실측). 식별 UA를 붙이면 PC에서도 403이라 머리글은 넣지 않는다. 운영자 결정(안 A):
     이 두 칸만 PC 층으로 옮긴다. GitHub 쪽(korea_market.py)은 KRX를 부르지 않고 이 파일을 읽기만 한다 — korea.json은 GitHub,
     foreign_flows.json은 PC가 쓰니 서로 덮어쓰지 않는다. 신선도(7일 stale · regressed) · 카드 · 화면은 korea_market 그대로다.

받기 (kasp.krx.co.kr 한 곳, 요청 본문은 옮기기 전 korea_market과 같다 — 오늘−WINDOW_DAYS일 ~ 오늘의 일별, 스프레드 거래 포함)
  요청 전에 올라 있는 파일의 마지막 날짜를 본다. 기대하는 거래일(expected_day — KST READY_HOUR시 전이면 전 평일, 아니면 오늘,
  주말이면 금요일)의 값이 이미 있으면 부르지 않는다(result=same). 공휴일처럼 새 값이 나오지 않는 날을 위해 같은 기대일에는
  TRIES번까지만 묻는다(.work/foreign_push/state.json — 실패해도 센다, result=later). 저녁 작업이 17:45 · 23:30 · 07:30에 도니
  평일 하루에 많아야 두 번이다.
  요청은 실행당 2개(3년 · 10년)다. 5xx · 429 · 접속 오류 · 시간 초과만 RETRY_GAP_S초 뒤 한 번 다시 하고, 403 같은 다른 HTTP 오류는
  바로 멈춘다(code=fetch why=http_403 — 남은 요청도 하지 않는다).
  응답은 korea_market.parse_flows로 읽는다('단위:계약', 행마다 합 0) — 표가 바뀌면 code=format.

파일  {"schema":1,"asof":"YYYY-MM-DD","foreign3":[["YYYY-MM-DD",계약수]…],"foreign10":[…]} — 꼴은 korea_market.check_flows가 정한다
  (GitHub 쪽이 읽을 때와 같은 함수). asof = 이 PC가 KRX에서 받아 올린 날(KST). 받은 창이 그대로면 커밋하지 않지만(same), 올라 있는
  asof가 TOUCH_DAYS일 넘게 묵었으면 asof만 새로 커밋한다(touched — 생존 신호. 아침 점검 ref_health의 PC 층 foreign이 asof로 7일을 본다).
  받은 마지막 날짜가 올라 있는 것보다 앞이면 올리지 않는다(code=regressed).

게시 (people_push · fi_weekly와 같은 꼴 — 그 둘을 import하지 않고 복제했다: 칸을 내릴 때 한쪽 게시기를 지워도 다른 쪽이 깨지지 않게)
  sync      이 파일 · 평가사 주간(data/fi_weekly.json) · 연준 인물(data/people_remarks.json)의 잔재를 먼저 되돌리고 나머지는 저녁판의
            picks_push.sync(저녁판 잔재 → fetch → checkout --detach origin/main). 넷 말고 바뀐 것이 있으면 Stop("dirty").
            저녁 작업(Evening-Summary.ps1)이 이 단계를 맨 먼저 부른다 — 다른 세 게시기의 sync는 이 파일을 모르므로, 이 단계가 멈출
            때마다 이 파일을 되돌리고(tidy), 시간 상한으로 끊기면 ps1이 --tidy를 한 번 더 부른다.
  publish   파일을 쓰고 → 바뀐 것이 그 한 줄뿐인가 → 다시 읽어 검사(쓴 바이트와 같은가 · check_flows) → 공개 전 검사(check_blind.py) →
            작업 폴더가 origin/main의 끝인가 → 커밋('data: YYYY-MM-DD 외국인 국채선물 순매수') → 커밋 1개 · 파일 1개인가 → push(gh 로그인).
            push가 거절됐고 그사이 main이 움직였으면 한 번만 다시(새 main 위에 같은 바이트) — main이 그대로면 Stop("push").
            sync 뒤 main에 이 스크립트가 없으면(칸을 내림) 아무것도 하지 않는다(code=gone).

사용법:  python -X utf8 scripts/foreign_push.py --repo-dir <게시 전용 폴더> [--dry-run] [--no-fetch] [--log 파일]
         python -X utf8 scripts/foreign_push.py --repo-dir <게시 전용 폴더> --tidy      이 파일의 잔재만 되돌린다
  --dry-run   git을 부르지 않는다 — KRX에 묻고(기대일 검사 없이 2개) 검사해 <repo>/.work/foreign_dry/foreign_flows.json에 쓴다.
  --no-fetch  네트워크도 git도 없이 올라 있는 파일만 검사한다(result=checked · 파일이 없으면 result=none).
종료코드: 0 올렸거나 할 일이 없었다 / 2 올리지 않았다(Stop) / 1 예상하지 못한 실패
로그: 한 실행에 한 줄, 사용자 폴더의 .macro-notes/foreign-push.log — 코드 · 개수 · 날짜뿐이다(people-push.log와 같은 꼴).
  code= : ok · fetch(why= http_<코드> · network) · format · regressed · file · dirty · scope · blind · head · commit · commits · push ·
          gone · error(kind=) · 그리고 picks_push.sync의 사유(status · fetch · detach · git)
  result= : pushed · touched · same · later · dry · checked · none · tidy, last= 받은 마지막 날짜, rows= 두 칸의 행 수 합,
  push_s= : push를 했으면 걸린 초(다시 한 것까지 합)
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import korea_market as km                                   # noqa: E402 — parse_flows · check_flows(GitHub 쪽과 같은 규칙)

NAME = "foreign_push"
KST = datetime.timezone(datetime.timedelta(hours=9))

# ── 받기 ────────────────────────────────────────────────────────────────────────────
FLOW_URL = "https://kasp.krx.co.kr/ktbasp/ktb/ktb40302_table.jsp"
CODES = (("foreign3", "KRDRVFUBM3"), ("foreign10", "KRDRVFUBMA"))
WINDOW_DAYS = 100                                           # 요청 창(옮기기 전 korea_market과 같다) — PC가 며칠 꺼져도 한 번에 메운다
READY_HOUR = 17                                             # KST 이 시각부터 그날 값을 기대한다(장 마감 15:45 뒤)
TRIES = 2                                                   # 같은 기대일에 묻는 횟수 상한(공휴일 · 늦은 게시)
TOUCH_DAYS = 3                                              # 내용이 같아도 asof가 이보다 묵으면 asof만 새로(ref_health 문턱 7일보다 앞)
REQ_S = 20                                                  # 요청 하나의 시간 제한(초)
RETRY_GAP_S = 2                                             # 다시 하기 전 쉬는 초
MAX_RESPONSE = 5_000_000

# ── 게시 ────────────────────────────────────────────────────────────────────────────
PATH = "data/foreign_flows.json"
OTHERS = ("data/fi_weekly.json", "data/people_remarks.json")   # 다른 두 PC 게시기의 파일 — sync가 그 잔재도 되돌린다
MESSAGE = "data: {date} 외국인 국채선물 순매수"
PUSH = ("-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential", "push", "origin", "HEAD:main")
STATUS = ("-c", "core.quotePath=false", "status", "--porcelain", "--untracked-files=all")
CHANGED = (f" M {PATH}", f"?? {PATH}")
STAGED = tuple(f"{xy} {PATH}" for xy in ("A ", "M ", "AM", "MM"))
UNSTAGE = ("reset", "--quiet", "--", PATH)
GIT_S, CHECK_S = 120, 600                                   # 명령 하나의 시간 제한(초) — push만 PUSH_S
PUSH_S = CHECK_S + 60                                       # 다른 게시기와 같은 값(pre-push 훅의 전체 기록 검사 + 나머지)
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
WORD_RE = re.compile(r"[a-z0-9_]{1,20}", re.ASCII)
KIND_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,60}", re.ASCII)


class Stop(Exception):
    """게시를 멈춘 사유 — 코드만 들고 다닌다. why = 하위 사유(http_403 등 — 응답의 글이 아니다)."""

    def __init__(self, code, why=None):
        super().__init__(code)
        self.code, self.why = code, why


def dump(doc):
    """공개 파일의 바이트 꼴 — 한 줄 JSON(다른 공개 파일과 같다)."""
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


# ---------- 받기 ----------

def body(code, today):
    """요청 본문 — 옮기기 전 korea_market.build의 것 그대로."""
    return urllib.parse.urlencode({
        "fr_work_dt": (today - datetime.timedelta(days=WINDOW_DAYS)).strftime("%Y%m%d"), "to_work_dt": today.strftime("%Y%m%d"),
        "isu_cd": code, "date_sch_type": "dd", "prt_check": "SUN", "prt_type": "VL", "spread_tp": "1"}).encode()


def _transient(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code == 429 or 500 <= exc.code <= 599
    return isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError))


def _why(exc):
    return f"http_{exc.code}" if isinstance(exc, urllib.error.HTTPError) else "network"


def ask(code, today, open_=urllib.request.urlopen, sleep=time.sleep):
    """한 칸을 KRX에 묻는다 → 응답 바이트. 머리글은 urllib 기본 그대로(Request · 식별 UA를 만들지 않는다 — 붙이면 403).
    5xx · 429 · 접속 오류만 한 번 다시, 나머지는 바로 Stop("fetch", http_<코드>)."""
    data = body(code, today)
    for attempt in range(2):
        try:
            with open_(FLOW_URL, data=data, timeout=REQ_S) as r:
                raw = r.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise Stop("format", "size")
            return raw
        except Stop:
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if isinstance(e, urllib.error.HTTPError):
                e.close()
            if attempt == 1 or not _transient(e):
                raise Stop("fetch", _why(e)) from None
        except OSError:
            if attempt == 1:
                raise Stop("fetch", "network") from None
        sleep(RETRY_GAP_S)
    raise Stop("fetch", "network")                          # 닿지 않는다


def fetch_doc(today, open_=urllib.request.urlopen, sleep=time.sleep):
    """두 칸을 받아 공개 꼴 doc으로 — 한 칸이라도 못 받으면 Stop(남은 요청은 하지 않는다)."""
    doc = {"schema": 1, "asof": today.isoformat()}
    for key, code in CODES:
        raw = ask(code, today, open_, sleep)
        try:
            doc[key] = km.parse_flows(raw, today)
        except (ValueError, UnicodeDecodeError):
            raise Stop("format") from None
    try:
        return km.check_flows(doc, today)
    except ValueError:
        raise Stop("format") from None


def expected_day(now):
    """이번 실행에서 기대하는 마지막 거래일 — KST READY_HOUR시 전이면 전날부터, 주말이면 금요일로(공휴일은 모른다 — TRIES가 맡는다)."""
    t = now.astimezone(KST)
    day = t.date() - datetime.timedelta(days=1 if t.hour < READY_HOUR else 0)
    while day.weekday() >= 5:
        day -= datetime.timedelta(days=1)
    return day


def last_day(doc):
    """두 칸 가운데 더 이른 마지막 날짜(둘 다 있어야 그날 값이 있는 것) — doc이 없으면 None."""
    if not doc:
        return None
    return min(datetime.date.fromisoformat(doc[k][-1][0]) for k, _ in CODES)


def due(doc, state, expect):
    """물을 때인가 → None(묻는다) 또는 건너뛰는 까닭("same" 이미 있음 · "later" 같은 기대일에 TRIES번 물음)."""
    last = last_day(doc)
    if last is not None and last >= expect:
        return "same"
    if state.get("day") == expect.isoformat() and state.get("tries", 0) >= TRIES:
        return "later"
    return None


# ---------- 상태(.work/ — git 제외) ----------

def _state_path(repo):
    return os.path.join(repo, ".work", "foreign_push", "state.json")


def read_state(repo):
    try:
        with open(_state_path(repo), encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        return {}
    ok = type(s) is dict and isinstance(s.get("day"), str) and DATE_RE.fullmatch(s["day"]) and type(s.get("tries")) is int
    return {"day": s["day"], "tries": s["tries"]} if ok else {}


def write_state(repo, state):
    try:
        os.makedirs(os.path.dirname(_state_path(repo)), exist_ok=True)
        with open(_state_path(repo), "w", encoding="utf-8", newline="\n") as f:
            json.dump(state, f)
    except OSError:
        pass                                                # 상태를 못 써도 결과는 그대로다(다음 실행이 한 번 더 물을 뿐)


def count(state, expect):
    """이번 기대일에 물은 횟수를 하나 올린다(실패해도 센다)."""
    n = state.get("tries", 0) if state.get("day") == expect.isoformat() else 0
    state.clear()
    state.update(day=expect.isoformat(), tries=n + 1)


# ---------- git ----------

def _call(run, cmd, repo, limit):
    """명령 하나 → (종료코드, 출력). 실행 자체가 안 되면(없는 프로그램 · 시간 초과) (None, "")."""
    try:
        r = run(list(cmd), cwd=repo, capture_output=True, timeout=limit)
    except (OSError, subprocess.SubprocessError):
        return None, ""
    return r.returncode, (r.stdout or b"").decode("utf-8", "replace")


def _git(run, repo, code, *args):
    rc, out = _call(run, ("git", *args), repo, GIT_S)
    if rc is None:
        raise Stop("git")
    if rc != 0:
        raise Stop(code)
    return out


def _status(run, repo):
    return [x for x in _git(run, repo, "status", *STATUS).split("\n") if x]


def _file(repo, path=PATH):
    return os.path.join(repo, *path.split("/"))


def _lines_of(path):
    return tuple(f"{xy} {path}" for xy in (" M", "??")), tuple(f"{xy} {path}" for xy in ("A ", "M ", "AM", "MM"))


def _undo(run, repo, line, path=PATH):
    """그 파일의 변경을 되돌린다 — 고쳐진 것이면 HEAD의 것으로, 처음 생긴 것이면 지운다."""
    if line.startswith("??"):
        os.remove(_file(repo, path))
    else:
        _git(run, repo, "status", "checkout", "--quiet", "--", path)


def _picks():
    """저녁판 게시기(scripts/evening/picks_push.py) — 부를 때만 싣는다."""
    folder = os.path.join(HERE, "evening")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import picks_push
    return picks_push


def sync(repo, run=subprocess.run):
    """작업 폴더를 origin/main의 끝으로 — 이 파일과 다른 두 PC 게시기 파일(OTHERS)의 잔재를 먼저 되돌리고 나머지는 picks_push.sync.
    네 게시기의 파일 말고 바뀐 것이 있으면 Stop("dirty") — 아무것도 건드리지 않는다."""
    pk = _picks()
    paths = (PATH,) + OTHERS
    pairs = {p: _lines_of(p) for p in paths}
    changed = sum((c for c, _ in pairs.values()), ())
    staged = sum((s for _, s in pairs.values()), ())
    lines = _status(run, repo)
    if any(x not in changed + staged + pk.CHANGED + pk.STAGED for x in lines):
        raise Stop("dirty")
    for p in paths:
        if any(x in pairs[p][1] for x in lines):            # 커밋 직전에 끊긴 실행의 잔재 — 그 한 경로의 스테이징만 푼다
            _git(run, repo, "status", "reset", "--quiet", "--", p)
    lines = _status(run, repo)
    if any(x not in changed + pk.CHANGED + pk.STAGED for x in lines):
        raise Stop("dirty")
    for x in lines:
        for p in paths:
            if x in pairs[p][0]:
                _undo(run, repo, x, p)
    try:
        pk.sync(repo, run)                                  # 저녁판 잔재 · fetch · checkout --detach origin/main
    except pk.Stop as e:
        raise Stop(e.code) from None


def tidy(repo, run=subprocess.run):
    """멈춘 뒤 정리 — 이 파일의 스테이징을 풀고 되돌린다(새 파일이면 지운다). 예외를 내지 않는다. 다른 파일은 건드리지 않는다."""
    try:
        _call(run, ("git", *UNSTAGE), repo, GIT_S)
        rc, out = _call(run, ("git", *STATUS), repo, GIT_S)
        for x in (out.split("\n") if rc == 0 else []):
            if x in CHANGED:
                _undo(run, repo, x)
    except (Stop, OSError):
        pass


def published(repo, today):
    """지금 폴더(= main의 끝)에 올라 있는 파일 → 검사를 지난 dict 또는 None(없거나 읽을 수 없거나 꼴이 어긋남)."""
    try:
        with open(_file(repo), "rb") as f:
            raw = f.read(km.FLOWS_MAX_BYTES + 1)
        if len(raw) > km.FLOWS_MAX_BYTES:
            return None
        return km.check_flows(json.loads(raw.decode("utf-8")), today)
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None


def gone(repo):
    """이 게시기가 main에서 지워졌는가(칸을 내림) — 지운 파일을 옛 코드가 다시 올리지 않게."""
    return not os.path.exists(os.path.join(repo, "scripts", "foreign_push.py"))


def _write(repo, raw):
    """임시 파일(.work/ — git 제외)에 쓰고 바꿔치기한다. 죽어도 data/에 반쯤 쓴 파일이나 .tmp가 남지 않는다."""
    tmp_dir = os.path.join(repo, ".work", "foreign_push")
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(_file(repo)), exist_ok=True)
    tmp = os.path.join(tmp_dir, "foreign_flows.json.tmp")
    with open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, _file(repo))


def _only_ours(run, repo):
    """바뀐 것이 이 파일 한 줄뿐인가 → 그 줄(바뀐 것이 없으면 None). 다른 것이 섞였으면 Stop("scope")."""
    lines = _status(run, repo)
    if not lines:
        return None
    if len(lines) != 1 or lines[0] not in CHANGED:
        raise Stop("scope")
    return lines[0]


def _checked(repo, raw, today):
    """쓴 파일을 다시 읽어 검사한다 — 바이트가 쓰려던 것과 같고 check_flows를 지나는가."""
    try:
        with open(_file(repo), "rb") as f:
            got = f.read(km.FLOWS_MAX_BYTES + 1)
        km.check_flows(json.loads(got.decode("utf-8")), today)
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        raise Stop("file", "written") from None
    if got != raw:
        raise Stop("file", "written")


def _commit(run, repo, date):
    """이 파일만 커밋하고, 올릴 것이 그 커밋 하나 · 그 파일 하나인지 다시 본다. 커밋하지 못했으면 스테이징을 풀고 멈춘다."""
    try:
        _git(run, repo, "commit", "add", "--", PATH)
        _git(run, repo, "commit", "commit", "--quiet", "-m", MESSAGE.format(date=date), "--", PATH)
    except Stop:
        _call(run, ("git", *UNSTAGE), repo, GIT_S)
        raise
    n = _git(run, repo, "commits", "rev-list", "--count", "origin/main..HEAD").strip()
    names = _git(run, repo, "commits", "-c", "core.quotePath=false", "diff", "--name-only", "origin/main", "HEAD").split("\n")
    if n != "1" or [x for x in names if x] != [PATH]:
        raise Stop("commits")


def _push(run, repo, spent=None, clock=time.monotonic):
    t0 = clock()
    rc, _ = _call(run, ("git", *PUSH), repo, PUSH_S)
    if spent is not None:
        spent.append(clock() - t0)
    return rc == 0


def push_facts(spent):
    return {"push_s": round(sum(spent))} if spent else {}


def _series(doc):
    return [doc[k] for k, _ in CODES] if doc else None


def _fresh(old, doc):
    """올릴 까닭 — None(내용이 다르다) · "same"(같다) · "touched"(같지만 올라 있는 asof가 TOUCH_DAYS일 넘게 묵었다)."""
    if old is None or _series(old) != _series(doc):
        return None
    then = datetime.date.fromisoformat(old["asof"])
    return "touched" if (datetime.date.fromisoformat(doc["asof"]) - then).days > TOUCH_DAYS else "same"


def publish(repo, doc, today, run=subprocess.run, python=sys.executable, spent=None, clock=time.monotonic):
    """검사를 지난 doc을 main에 올린다 → "pushed" · "touched" · "same". 멈출 때는 Stop(코드). sync 뒤에만 부른다."""
    km.check_flows(doc, today)
    old = published(repo, today)
    if old is not None and last_day(doc) < last_day(old):
        raise Stop("regressed")                             # 받은 창이 올라 있는 것보다 과거다 — 덮어쓰지 않는다
    why = _fresh(old, doc)
    if why == "same":
        return "same"
    done = why or "pushed"
    had = os.path.exists(_file(repo))
    raw = dump(doc)
    _write(repo, raw)
    if _only_ours(run, repo) is None:
        return "same"
    _checked(repo, raw, today)
    rc, _ = _call(run, (python, "-X", "utf8", os.path.join("scripts", "check_blind.py")), repo, CHECK_S)
    if rc != 0:                                             # 걸렸거나(1) 검사할 수 없거나(2). 어느 쪽도 통과가 아니다
        raise Stop("blind")
    here = _git(run, repo, "commits", "rev-parse", "HEAD", "origin/main").split()
    if len(here) != 2 or here[0] != here[1]:
        raise Stop("head")
    base = here[1]
    _commit(run, repo, doc["asof"])
    if _push(run, repo, spent, clock):
        return done
    _git(run, repo, "fetch", "fetch", "--quiet", "origin", "main")
    if _git(run, repo, "commits", "rev-parse", "origin/main").strip() == base:
        raise Stop("push")                                  # main은 그대로인데 거절됐다(인증 · 훅 · 네트워크) — 다시 해도 같다
    _git(run, repo, "detach", "checkout", "--quiet", "--detach", "origin/main")
    if gone(repo):
        raise Stop("gone")
    if had and not os.path.exists(_file(repo)):
        raise Stop("moved")                                 # 그사이 main에서 파일을 지웠다(내리기) — 다시 올리지 않는다
    old = published(repo, today)
    if old is not None and last_day(doc) < last_day(old):
        raise Stop("regressed")
    why = _fresh(old, doc)
    if why == "same":
        return "same"
    done = why or "pushed"
    _write(repo, raw)
    if _only_ours(run, repo) is None:
        return "same"
    _commit(run, repo, doc["asof"])
    if _push(run, repo, spent, clock):
        return done
    raise Stop("push")


# ---------- 한 번에 돌리기 ----------

def note(log, at, **facts):
    """로그 한 줄(표준 출력에도) — 코드 · 개수 · 날짜뿐이다. 정해 둔 꼴이 아닌 값은 가린다."""
    def show(k, v):
        if type(v) in (int, bool):
            return str(v).lower()
        ok = isinstance(v, str) and (DATE_RE.fullmatch(v) or (KIND_RE if k == "kind" else WORD_RE).fullmatch(v))
        return v if ok else "(hidden)"
    line = f"{at} [{NAME}] run " + " ".join(f"{k}={show(k, v)}" for k, v in facts.items())
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")
    except OSError:
        pass


def log_path(a):
    if a.log:
        return os.path.abspath(a.log)
    if a.dry_run:
        return os.path.join(os.path.abspath(a.repo_dir), ".work", "foreign_dry", "foreign-push.log")
    return os.path.join(os.path.expanduser("~"), ".macro-notes", "foreign-push.log")


def dry_out(repo):
    return os.path.join(os.path.abspath(repo), ".work", "foreign_dry", "foreign_flows.json")


def facts_of(doc):
    if not doc:
        return {}
    return {"last": last_day(doc).isoformat(), "rows": sum(len(doc[k]) for k, _ in CODES)}


def run_all(a, io):
    """(결과, doc). Stop은 그대로 올린다 — sync 뒤에 멈추면 이 파일을 정리한 뒤에."""
    repo, now = os.path.abspath(a.repo_dir), io["now"]
    today = now.astimezone(KST).date()
    if a.tidy:
        tidy(repo, io["run"])
        return "tidy", None
    if a.no_fetch:                                          # 네트워크 · git 없이 — 올라 있는 파일만 본다
        if not os.path.exists(_file(repo)):
            return "none", None
        doc = published(repo, today)
        if doc is None:
            raise Stop("file", "published")
        return "checked", doc
    if a.dry_run:                                           # git 없이 — 받고 검사해 .work/에만 쓴다
        doc = fetch_doc(today, io["open"], io["sleep"])
        out = dry_out(repo)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(dump(doc))
        return "dry", doc
    sync(repo, io["run"])                                   # 먼저 — 앞 실행의 잔재를 치운다(다른 게시기가 dirty로 막히지 않게)
    state = None
    try:
        if gone(repo):
            raise Stop("gone")
        old = published(repo, today)
        state = read_state(repo)
        expect = expected_day(now)
        skip = due(old, state, expect)
        if skip:
            return skip, old
        count(state, expect)
        write_state(repo, state)                            # 묻기 전에 — 강제로 끊겨도 센 것이 남게
        doc = fetch_doc(today, io["open"], io["sleep"])
        return publish(repo, doc, today, io["run"], io["python"], io["spent"], io["clock"]), doc
    except BaseException:
        tidy(repo, io["run"])
        raise


def parse(argv=None):
    ap = argparse.ArgumentParser(description="외국인 국채선물 순매수 — data/foreign_flows.json 하나만 main에 올린다(이 PC에서만)")
    ap.add_argument("--repo-dir", required=True, help="게시 전용 저장소 작업 폴더")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="git을 부르지 않고 받아 검사해 <repo>/.work/foreign_dry/에 쓴다")
    mode.add_argument("--no-fetch", action="store_true", help="네트워크 · git 없이 올라 있는 파일만 검사한다")
    mode.add_argument("--tidy", action="store_true", help="이 파일의 잔재만 되돌린다(받기 · 올리기 없음)")
    ap.add_argument("--log", default=None, help="로그 파일(기본: 사용자 폴더의 .macro-notes/foreign-push.log)")
    return ap.parse_args(argv)


def main(argv=None, run=subprocess.run, python=sys.executable, open_=urllib.request.urlopen, sleep=time.sleep,
         clock=time.monotonic, now=None):
    """run = git · 공개 전 검사를 부르는 실행기, open_ = 받는 함수(테스트가 바꿔 끼운다), now = 지금(시간대 있는 datetime)."""
    a = parse(argv)
    stamp = (now() if now else datetime.datetime.now().astimezone()).replace(microsecond=0)
    spent = []
    io = {"run": run, "python": python, "open": open_, "sleep": sleep, "clock": clock, "spent": spent, "now": stamp}
    log = log_path(a)
    try:
        result, doc = run_all(a, io)
    except Stop as e:
        note(log, stamp.isoformat(), code=e.code, **({"why": e.why} if e.why else {}), **push_facts(spent))
        return 2
    except Exception as e:                                  # 예상하지 못한 실패 — 종류 이름만 남긴다
        note(log, stamp.isoformat(), code="error", kind=type(e).__name__, **push_facts(spent))
        return 1
    if a.dry_run:
        print(dry_out(a.repo_dir), flush=True)
    note(log, stamp.isoformat(), code="ok", result=result, **facts_of(doc), **push_facts(spent))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):                 # 한국어 Windows 콘솔에서도 깨지지 않게
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as e:
        print(f"[{NAME}] 실패: {type(e).__name__}", file=sys.stderr)
        sys.exit(1)
