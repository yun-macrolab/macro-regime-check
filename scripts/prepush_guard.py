#!/usr/bin/env python3
"""push 전 가드 — pre-push 훅의 첫 단계. 올라가는 ref와 새 커밋이 AGENTS.md의 세 규칙을 지키는지 본다 (2026-11-28 추가).

무엇을: git이 훅 표준입력으로 주는 '<local_ref> <local_sha> <remote_ref> <remote_sha>' 줄마다
  규칙 1 (ref)        remote_ref가 refs/heads/main이 아니면 막는다(다른 가지·태그·노트 모두). 예외: main 아닌 ref의 지우기
                      (local_sha가 모두 0)는 통과. main 자체를 지우는 push(git push origin :main)는 막는다.
  규칙 2 (생성 자료)  새 커밋마다 — 그 커밋이 바꾼 파일(병합 커밋은 첫 부모 기준, 이름 바꾸기는 옛 이름·새 이름 둘 다) 가운데
                      생성 자료(data/ 아래 전부 — 손으로 쓰는 HAND와 운영자가 만드는 OPERATOR_BUILT만 뺀다. 목록에 없는
                      새 파일도 기본으로 보호한다)가 있으면 커밋 메시지 트레일러
                      'Data-Regenerated-By: <어느 스크립트로 다시 만들었는지>'를 요구한다.
                      예외: 제목이 'data:'로 시작하고 바꾼 파일이 모두 PUBLISHER(PC 게시기 넷이 쓰는 파일) 가운데 있는 커밋.
                      봇(github-actions) 커밋은 CI에서 이 훅 없이 push하므로 예외가 필요 없다 — 'data:' 제목으로
                      data/public.json 같은 다른 생성 자료를 손으로 고치면 트레일러를 요구한다.
  규칙 3 (공유 파일)  새 커밋이 SHARED(비공개 저장소와 해시로 묶인 파일과 그 해시 테스트)를 바꾸면 트레일러 'Shared-Sync: <값>'을 요구한다.
                      'data:' 커밋도 예외가 아니다.
  새 커밋 = remote_sha..local_sha. remote_sha가 모두 0(원격에 없는 ref)이거나 이 저장소에 없는 객체면 origin/main..local_sha,
  origin/main도 없으면 검사 불가(종료코드 2). 트레일러는 git interpret-trailers --parse --no-divider로 읽는다(본문의 '---' 줄을
  패치 구분선으로 보지 않는다. 키는 대소문자 무시, 값은 비어 있으면 안 됨).
왜:  data/의 숫자·성공 표시를 손으로 고쳐 정상처럼 만드는 일을 '표시 없이는' 못 하게 하고(정당한 재생성 — 새 카드 첫 자료,
     고지 형식 변경 뒤 다시 만든 공개본 — 은 트레일러 한 줄로 지나간다), main 말고 다른 가지가 원격에 올라가지 않게 하고,
     해시로 묶인 공유 파일이 몰래 바뀌지 않게 한다. 이 훅은 운영자 PC의 게시 전용 폴더에서도 돈다 — PC 게시기
     (people_push·picks_push·fi_weekly·foreign_push)는 'data: …' 커밋 하나·PUBLISHER 파일 하나를 HEAD:main으로 올리므로 그대로 지나가고,
     git 명령 몇 개(1초 안)라 게시기의 git push 120초 제한에 닿지 않는다.
보호 범위: data/ 아래는 기본 보호다(목록이 낡아도 보호가 풀리지 않고, 봇이 새 파일을 처음 커밋해도 CI 테스트가 깨지지 않는다).
  빼는 것은 HAND(손으로 쓴다 — 만드는 스크립트가 없다)와 OPERATOR_BUILT(운영자가 PC에서 스크립트로 만들어 손으로 커밋한다
  — 자동화가 쓰지 않는다) 둘뿐이다. 새 손 관리 파일을 만들면 첫 push에서 이 훅이 알려 주므로 HAND에 넣는다.
  KNOWN_GENERATED는 자동화가 쓴다고 확인한 목록(판정에는 쓰지 않는다 — 기록용): 두 워크플로(daily.yml·evening.yml)의 봇 커밋은
  'git add data'(폴더 전체)라, 봇(github-actions) 커밋이 실제로 바꾼 data/ 경로(git log로 확인) + 아직 봇 커밋이 없는
  새 카드의 산출물(tic·macro) + 네 게시기의 PATH 상수(PUBLISHER). scripts/test_prepush_guard.py가 워크플로의 git add 줄,
  봇 커밋 기록, 게시기 상수와 대조한다.
출력: 표준오류에 커밋 sha(짧게)·파일 경로·규칙 설명만 싣는다. git 오류 원문은 싣지 않는다.
사용법: .githooks/pre-push가 부른다 — 손으로 확인하려면
          echo "refs/heads/main <local_sha> refs/heads/main <remote_sha>" | python -X utf8 scripts/prepush_guard.py
종료코드: 0 통과 / 1 위반 / 2 검사 불가(표준입력 꼴 오류·git 오류·origin/main 없음) — 2는 통과가 아니다.
"""
import os
import re
import subprocess
import sys

MAIN = "refs/heads/main"
FALLBACK_BASE = "origin/main"
GIT_TIMEOUT = 30
DATA_PREFIX = "data:"
TRAILER_DATA = "Data-Regenerated-By"
TRAILER_SHARED = "Shared-Sync"

# 자동화(봇 커밋·PC 게시기)가 쓴다고 확인한 data/ 경로 — '/'로 끝나면 그 폴더 아래 전부. 판정은 is_generated(기본 보호)가 한다
KNOWN_GENERATED = (
    # 아침(daily.yml) 봇 커밋
    "data/ai_invest.json", "data/cds.json", "data/cds_days.json", "data/changes.json", "data/charts.json",
    "data/credit.json", "data/fedbs.json", "data/history/", "data/korea-status.json", "data/korea.json",
    "data/ktb.json", "data/ledger.json", "data/liquidity.json", "data/lp.json", "data/oil.json", "data/ois.json",
    "data/ois_days.json", "data/public.json", "data/sec.json", "data/status.json", "data/supply.json",
    "data/timeline.json", "data/tp.json",
    "data/tic.json", "data/macro.json",          # 새 카드(tic_fetch·macro_fetch) — 아직 봇 커밋이 없다
    # 저녁(evening.yml) 봇 커밋
    "data/digest.json", "data/digest/", "data/digest_index.json", "data/digest_state.json", "data/digest_status.json",
    # PC 게시기('data:' 커밋 하나·파일 하나)
    "data/digest_picks.json",                    # scripts/evening/picks_push.py
    "data/people_remarks.json",                  # scripts/people_push.py
    "data/fi_weekly.json",                       # scripts/fi_weekly.py
    "data/foreign_flows.json",                   # scripts/foreign_push.py (2026-12-04 — KRX가 GitHub 러너를 403으로 막아 PC로 옮김)
)
# PC 게시기 넷이 쓰는 파일 — 'data:' 제목으로 이것만 바꾼 커밋이 규칙 2의 유일한 예외다(테스트가 네 게시기의 PATH와 대조)
PUBLISHER = ("data/digest_picks.json", "data/people_remarks.json", "data/fi_weekly.json", "data/foreign_flows.json")
# 기본 보호에서 빼는 data/ 파일 둘(KNOWN_GENERATED와 겹치지 않는다 — 테스트가 본다)
HAND = ("data/calendar.json", "data/sources.json", "data/digest_overrides.json")   # 사람이 손으로 쓴다 — 만드는 스크립트가 없다
OPERATOR_BUILT = ("data/notes.json",           # scripts/notes_build.py(notes/*.md → 손으로 돌림, test_notes_build가 다시 만들어 비교)
                  "data/notes_charts.json")    # scripts/notes_charts.py(손으로 돌림)
# 비공개 저장소와 묶인 파일과 그 해시 테스트(AGENTS.md '해시로 묶인 파일')
SHARED = ("scripts/fred_fetch.py", "scripts/regime_rules.py", "scripts/test_shared_files.py")

ZERO = re.compile(r"^0+$")
SHA = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")


class GitError(Exception):
    pass


def git(args, repo, stdin=None):
    """git 명령 → 표준출력(str). 실패하면 GitError(원문은 싣지 않는다)."""
    try:
        r = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=repo, input=stdin,
                           capture_output=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        raise GitError(args[0])
    if r.returncode != 0:
        raise GitError(args[0])
    return r.stdout.decode("utf-8", "replace")


def is_known_generated(path):
    return any(path.startswith(g) if g.endswith("/") else path == g for g in KNOWN_GENERATED)


def is_generated(path):
    """규칙 2의 대상인가 — data/ 아래 전부(HAND·OPERATOR_BUILT 제외). 목록에 없는 새 파일도 보호한다."""
    return path.startswith("data/") and path not in HAND and path not in OPERATOR_BUILT


def has_commit(repo, sha):
    try:
        git(["cat-file", "-e", sha + "^{commit}"], repo)
        return True
    except GitError:
        return False


def commit_range(repo, local_sha, remote_sha):
    """새 커밋을 고를 범위 'A..B'. 고를 수 없으면 GitError."""
    if not ZERO.match(remote_sha) and has_commit(repo, remote_sha):
        return f"{remote_sha}..{local_sha}"
    try:
        base = git(["rev-parse", "--verify", "--quiet", FALLBACK_BASE + "^{commit}"], repo).strip()
    except GitError:
        raise GitError("base")
    return f"{base}..{local_sha}"


def new_commits(repo, rng):
    """범위의 커밋 → [(sha, 제목, [바꾼 파일])]. 병합 커밋은 첫 부모와의 차이, 이름 바꾸기는 지움+더함으로 센다."""
    out = git(["log", "--no-renames", "--diff-merges=first-parent", "--name-only", "--format=%x1e%H%x1f%s", rng, "--"], repo)
    commits = []
    for block in out.split("\x1e")[1:]:
        head, _, rest = block.partition("\n")
        sha, _, subject = head.partition("\x1f")
        files = [ln for ln in rest.splitlines() if ln.strip()]
        commits.append((sha.strip(), subject, files))
    return commits


def trailers(repo, sha):
    """커밋 메시지의 트레일러 → {키(소문자): [값]}."""
    body = git(["log", "-1", "--format=%B", sha], repo)
    # --no-divider: 본문의 '---' 줄(마크다운 가로줄 등) 뒤를 패치로 여겨 버리지 않게
    parsed = git(["interpret-trailers", "--parse", "--no-divider"], repo, stdin=body.encode("utf-8"))
    got = {}
    for ln in parsed.splitlines():
        key, sep, value = ln.partition(":")
        if sep:
            got.setdefault(key.strip().lower(), []).append(value.strip())
    return got


def has_trailer(got, key):
    return any(v for v in got.get(key.lower(), ()))


def check_commit(repo, sha, subject, files):
    """커밋 하나 → 위반 문구 목록."""
    short = sha[:10]
    gen = [f for f in files if is_generated(f)]
    shared = [f for f in files if f in SHARED]
    if subject.startswith(DATA_PREFIX) and files and all(f in PUBLISHER for f in files):
        gen = []                                     # PC 게시기 꼴(봇 커밋은 이 훅을 지나지 않는다)
    if not gen and not shared:
        return []
    got = trailers(repo, sha)
    bad = []
    if gen and not has_trailer(got, TRAILER_DATA):
        bad.append(f"{short}: 생성 자료를 바꿨는데 '{TRAILER_DATA}:' 트레일러가 없다 — " + ", ".join(gen))
    if shared and not has_trailer(got, TRAILER_SHARED):
        bad.append(f"{short}: 공유 파일을 바꿨는데 '{TRAILER_SHARED}:' 트레일러가 없다 — " + ", ".join(shared))
    return bad


def parse_lines(text):
    """표준입력 → [(local_ref, local_sha, remote_ref, remote_sha)]. 꼴이 틀리면 ValueError."""
    rows = []
    for ln in text.splitlines():
        if not ln.strip():
            continue
        parts = ln.split()
        if len(parts) != 4 or not SHA.match(parts[1]) or not SHA.match(parts[3]):
            raise ValueError("stdin")
        rows.append(tuple(parts))
    return rows


def run(text, repo, err=sys.stderr):
    try:
        rows = parse_lines(text)
    except ValueError:
        print("push 가드: 표준입력 꼴이 '<local_ref> <local_sha> <remote_ref> <remote_sha>'가 아니다 — 검사 불가", file=err)
        return 2
    bad = []
    for local_ref, local_sha, remote_ref, remote_sha in rows:
        if ZERO.match(local_sha):
            if remote_ref == MAIN:
                bad.append(f"규칙 1: {remote_ref} 지우기 — 원격 main을 지우지 않는다(AGENTS.md)")
            continue                                 # main 아닌 ref 지우기는 통과
        if remote_ref != MAIN:
            bad.append(f"규칙 1: {remote_ref} — main(refs/heads/main) 말고 다른 ref는 원격에 올리지 않는다(AGENTS.md)")
            continue
        try:
            for sha, subject, files in new_commits(repo, commit_range(repo, local_sha, remote_sha)):
                bad.extend(check_commit(repo, sha, subject, files))
        except GitError as e:
            why = "올라가는 커밋의 기준(원격 끝·origin/main)을 찾지 못했다" if str(e) == "base" else "git 명령이 실패했다"
            print(f"push 가드: {why} — 검사 불가 (git fetch origin 뒤 다시)", file=err)
            return 2
    if not bad:
        return 0
    for b in bad:
        print("push 가드: " + b, file=err)
    if any(TRAILER_DATA in b for b in bad):
        print(f"  고치는 법: 스크립트로 다시 만든 것이면 커밋 메시지 끝에 '{TRAILER_DATA}: scripts/<만든 스크립트>.py' 한 줄을 더하고"
              " (git commit --amend, 앞 커밋이면 git rebase로 그 커밋만 고친다), 손으로 고친 값이면 그 변경을 되돌린다"
              " — data/의 숫자·성공 표시는 손으로 고치지 않는다(AGENTS.md)", file=err)
    if any(TRAILER_SHARED in b for b in bad):
        print(f"  고치는 법: 비공개 저장소와 맞춘 변경이면 '{TRAILER_SHARED}: <맞춘 쪽 커밋 또는 날짜>' 한 줄을 더하고(amend),"
              " 아니면 되돌리고 운영자에게 알린다(AGENTS.md '해시로 묶인 파일')", file=err)
    return 1


def main():
    for stream in (sys.stdout, sys.stderr):          # 훅은 -X utf8 없이 부른다 — 한글 문구가 인코딩 오류로 죽지 않게
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        repo = git(["rev-parse", "--show-toplevel"], os.getcwd()).strip()
        data = sys.stdin.buffer.read().decode("utf-8", "replace")
        return run(data, repo)
    except GitError:
        print("push 가드: 저장소 루트를 찾지 못했다 — 검사 불가", file=sys.stderr)
        return 2
    except Exception as e:                           # 예기치 못한 오류도 통과(0)가 아니라 검사 불가(2)
        print(f"push 가드: 예기치 못한 오류({type(e).__name__}) — 검사 불가", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
