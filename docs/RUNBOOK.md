# 운영 안내서(RUNBOOK)

알림 메일이나 실행 요약의 경고를 받았을 때, 운영자가 자리를 비울 때, PC를 다시 꾸리거나 잃었을 때 보는 문서입니다(2026-11-29 감사 runbook-1).
README의 해당 절, 두 워크플로(`.github/workflows/daily.yml` · `evening.yml`)의 알림 문구, `scripts/evening/Evening-Summary.ps1`의 오류 안내문,
`evening_llm.py` · `people_push.py` · `fi_weekly.py` · `foreign_push.py` · `picks_push.py` · `prepush_guard.py` · `claude_guard.py` 머리말을 읽고 지금 코드에 맞춰 적었습니다.
코드에서 확인하지 못한 것은 **확인 필요**로 남깁니다. 두 워크플로의 `::error::` · `::warning::` 문구와 오류 안내문의 `code=` · `why=` 낱말이
아래 표에 모두 있는지는 `scripts/test_runbook.py`가 봅니다 — 문구를 바꾸면 이 표도 같은 커밋에서 고칩니다.

- **메일** = 실행이 실패로 끝나 GitHub가 알림 메일을 보낸다(`::error::`는 alert 잡이 내고 그 잡이 `exit 1`). **경고** = 실행 요약에만 남고 실행은 성공(메일 없음).
- 일시 장애가 풀리면 Actions에서 그 워크플로를 **Run workflow → main**으로 다시 돌립니다. 출처 형식이 바뀐 것이면 파서를 고칩니다 —
  `data/`의 숫자 · 성공 표시를 손으로 고쳐 정상처럼 만들지 않습니다(AGENTS.md). 고친 뒤 push 전에는 `python -X utf8 scripts/run_checks.py`.
- 사람이 해야 하는 반복 작업(마감 달력)은 이 문서가 아니라 `docs/maintenance.json` — `python -X utf8 scripts/maintenance_check.py`로 표를 봅니다(README '잡무 달력').

## 1. 알림 문구 → 원인 → 손볼 파일 → 확인 방법

### 1-1. 아침(`daily.yml`)

| 문구(머리 구절) | 알림 | 어디서 | 뜻 · 원인 | 손볼 파일 | 확인 방법 |
|---|---|---|---|---|---|
| 오늘 갱신 실패 | 메일 | alert 잡 | `data/status.json`의 `ok`가 true가 아니다 — 수집·판정(`regime_check.py`) 또는 공개본(`render_public.py`)이 실패. 페이지는 직전 공개본 + 실패 배너. FRED는 2개 시리즈까지 비워도 되고 3개 이상 못 받으면 그날 기록이 없다 | `scripts/regime_check.py` · `scripts/render_public.py`(판정 코드 `fred_fetch.py` · `regime_rules.py`는 해시로 묶여 운영자만) | update 잡 '수집·판정' · '공개본 만들기' 단계 로그 → 풀린 뒤 Run workflow → `data/status.json`의 `ok: true` |
| 그래프 자료 생성 실패 | 메일 | alert 잡 | `render_charts.py` 실패. 직전 그래프와 기준일 안내가 남는다(판정은 멀쩡) | `scripts/render_charts.py` | update 잡 '그래프 자료 만들기' 로그 · `python -X utf8 scripts/test_render_charts.py` |
| 국고채 참고 자료 수신 실패 | 메일 | alert 잡 | 텔레그램 공개 채널의 일일동향 글을 못 읽었다(채널 글 형식이 바뀌었을 수 있다). 직전 값과 그 날짜가 남는다 | `scripts/ktb_fetch.py` | update 잡 '국고채 참고 자료 받기' 로그 · `python -X utf8 scripts/test_ktb_fetch.py` |
| 한국 시장 자료 수신 실패 | 메일 | alert 잡 | `data/korea-status.json`의 `state`가 `failure` — 12개 묶음이 모두 실패했거나, 수집이 시간 초과 · 오류로 끝나 이번 실행의 새 스냅샷이 아니다(2026-12-04부터 이것만 그날 메일 — 일부 묶음 실패는 아래 경고 줄과 '참고 카드가 오래 받지 못했거나…'). 화면은 마지막 성공 자료와 날짜 | `scripts/korea_market.py` · `korea_issuance.py` · `korea_msb.py` · `korea_status.py` | `korea-status.json`의 `state` · `last_success`, '한국 시장 학습 자료 받기' 로그 · `python -X utf8 scripts/test_korea_market.py` |
| 한국 시장 묶음 일부 수신 실패 | 경고 | update 잡 '한국 시장 갱신 종료 기록' 단계 | `state`가 `partial` — 일부 묶음만 실패(실패 묶음에만 화면 경고). 짧은 실패는 이것뿐이고, 오래가면 참고 카드 점검이 `korea.<묶음>:<사유>:<일수>d`로 메일(실패한 예약 3번째 · 형식 사유는 첫 실패 · 월요일 요약). 외국인 순매수 3·10년(`foreign3` · `foreign10`)은 2026-12-04부터 GitHub가 KRX를 부르지 않고(러너 IP에 403) PC 층이 올린 `data/foreign_flows.json`만 읽는다 — 파일이 없거나 꼴이 어긋나면 `unavailable`, PC가 멈춰 마지막 행이 7일 넘게 묵으면 `stale`(PC 쪽은 `foreign-push.log`, 1-4) | 형식 사유(`unreadable_notices` · `regressed` · `empty_or_duplicate`)면 그 묶음의 파서(`korea_market.py` · `korea_issuance.py` · `korea_msb.py`). `unavailable` · `timeout`은 대개 출처 쪽 | `data/korea.json`의 묶음별 `reason` · `last_success` · 실행 요약의 '참고 카드 · PC 층 수신 상태' 표 |
| 봇 커밋 뒤 실자료 테스트 실패 | 메일 | alert 잡 | 커밋·배포는 이미 끝났다. 새 `data/`가 `RealDataTest`(장부 · 연표 · TIC)의 기대와 어긋남 — 테스트의 기대가 낡은 경우가 먼저다(2026-11-20 사례는 오탐) | 테스트(`scripts/test_ledger_build.py` · `test_timeline_build.py` · `test_tic_fetch.py`)나, 정말 틀렸으면 그 자료를 만든 수집기 | update 잡 '실자료 테스트' 로그 · `cd scripts && python -m unittest test_ledger_build.RealDataTest test_timeline_build.RealDataTest test_tic_fetch.RealDataTest` |
| 참고 카드가 오래 받지 못했거나 PC 층이 멈춤 | 메일(예약 실행 · PC가 건 실행만 — 문턱 첫 예약 · 설정 사유 첫 예약 · 월요일 요약) | alert 잡 | `카드.칸:사유:일수d` = 참고 카드 칸이 일간·주간 7일 · 월간·분기 40일 넘게 못 받음. `korea.<묶음>:<사유>:<일수>d` = 한국 시장 묶음이 실패한 예약 3번째(형식 사유는 첫 실패 — 일수는 마지막 성공부터). `층:코드:일수d` = PC 층 멈춤: `remarks` 10일 · `fiweekly` 21일 · `foreign` 7일 · `picks` 평일 2판 넘게 뒤. `no_ua` = SEC 연락처 비밀값 없음 | 카드는 `scripts/<카드>_fetch.py`(짝 모듈이면 운영자가 비공개 쪽과 함께), 한국 묶음은 위 줄, `no_ua`는 Secret `SEC_USER_AGENT`, 층은 PC(1-4) | update 잡 실행 요약의 '참고 카드 · PC 층 수신 상태' 표 · 그 카드 단계 로그. 층은 PC의 `people-push.log` · `fi-weekly.log` · `foreign-push.log` · `evening-summary.log`와 예약 작업 |
| 연준 인물 수집 출처가 모두 끊김(2026-12-05) | 메일(예약 실행 · PC가 건 실행만 — 끊긴 뒤 첫 예약 · 월요일 요약), 수동 실행은 경고 줄 | alert 잡 | `remarks:blind:<일수>d` = `data/people_remarks.json`의 `sources`에서 수집기(`wb` 텔레그램 미리보기 · `rss` 연준 RSS)가 모두 `ok`가 아니다 — 파일의 기준일은 새로워도 새 발언을 볼 수 없었다(화면 띠는 '출처 수집 중단'). 일수는 마지막으로 끊긴 수집기의 `since`부터 | 운영자 PC의 원본 파이프라인 수집기(이 저장소 밖 — 그쪽 실행 로그의 수집기 줄) | update 잡 실행 요약 '참고 카드 · PC 층 수신 상태' 표 · people.html 머리 띠 |
| 잡무 달력의 작업이 기한을 14일 넘김 | 메일(예약 실행 · PC가 건 실행만 — 기한 + 14일 첫 예약 · 월요일) | alert 잡 | `docs/maintenance.json`의 작업이 기한을 14일 넘게 지났다(`작업id:일수d`) | 작업의 `files` | update 잡 실행 요약 '잡무 달력' 표 · `python -X utf8 scripts/maintenance_check.py`. 끝낸 반복 작업은 `due`를 다음 기한으로 |
| 예약 실행이 18시간 넘게 늦었다 | 메일(예약 실행 · PC가 건 실행만 — 그 슬롯에 한 번) | alert 잡 | `data/status.json`의 `run.delay_min` ≥ 1,080(`write_status.LATE_MIN`) — 이 실행이 슬롯(UTC 월~금 22:17)보다 18시간 넘게 늦게 시작했다. 판은 이 실행이 냈다. PC의 아침 실행이 먼저 걸었으면 늦은 예약 실행은 check에서 건너뛰어 이 메일이 없다 | 대개 없음(GitHub 쪽). PC 아침 작업(`MacroMorningDispatch`)이 돌았는지 | PC의 `morning-dispatch.log`(1-4) · `git log -p data/status.json`의 `run` |
| 나머지 테스트 | 메일 | alert 잡 | tests 잡(화면 · README · 인물 · 운영 문서 · node 그리기) 실패 → 배포만 건너뜀(사이트는 직전 판). 예약·수동 실행이면 판정 · 상태 · `data/` 봇 커밋은 그대로 됐다 | 깨진 테스트가 가리키는 곳 | tests 잡 로그 · `python -X utf8 scripts/run_checks.py` → 고쳐 push하면 그 push 실행이 배포 |
| Pages 배포 실패 | 메일 | alert 잡 | pages_build(올리기) 또는 deploy(배포, 30초 뒤 한 번 재시도 포함) 실패 — 사이트는 직전 판. main의 자료는 그대로 | 대개 없음(GitHub 쪽). Pages 설정은 5절 | pages_build · deploy 잡 로그 → Run workflow 또는 다음 push |
| 실자료 테스트 실패 | 경고(뒤따라 위 '봇 커밋 뒤 실자료 테스트 실패' 메일) | update 잡 실자료 테스트 단계 | 같은 사건의 단계 쪽 줄 | 위와 같다 | 위와 같다 |
| 봇 커밋 push가 밀렸다 | 경고 | update 잡 봇 커밋 단계 | pull과 push 사이에 main에 새 커밋 — 5초 뒤 한 번 더 rebase · 공개 전 검사 · push. 그것도 실패하면 단계가 실패해 update 잡 실패(실행 실패 — 메일, 배포 없음) | 없음 | 두 번째도 실패했으면 Run workflow → main |
| main의 끝을 받지 못했다 | 경고 | pages_build 잡(push 실행만) | 앞서 나갔는지 볼 main 끝을 못 받아 이 커밋을 그대로 배포했다 | 없음 | 저녁판이 사라졌으면 22:41 감시가 다시 배포한다 · 아니면 Run workflow |
| 첫 배포가 실패했다 | 경고 | deploy 잡 | 30초 쉬고 한 번만 다시 배포. 재시도도 실패하면 'Pages 배포 실패' 메일 | 없음 | deploy 잡의 재시도 단계 |

### 1-2. 저녁(`evening.yml`)

| 문구(머리 구절) | 알림 | 어디서 | 뜻 · 원인 | 손볼 파일 | 확인 방법 |
|---|---|---|---|---|---|
| 판을 게시하지 못했다 | 메일 | alert 잡 | publish 잡 실패(원문 없이 다시 검사 · `data/`로 옮기기 · 공개 전 검사 · 봇 커밋 가운데 하나) — 사이트는 직전 판 | publish 잡 로그가 가리키는 곳(`scripts/evening/digest_check.py` · `digest_publish.py` 등) | 고친 뒤 오늘 안에 Run workflow(main) |
| 수집 부족 | 메일 | alert 잡 | 채권 3곳 미만 또는 전체 16곳 미만만 읽혔다 — 꼭 볼 것을 비운 판이 나갔다 | 대개 없음(일시). 채널이 죽었으면 `data/sources.json` | `data/digest_status.json`의 채널별 숫자 · 오늘 판을 채우려면 오늘 안에 Run workflow |
| 미리보기 형식이 바뀐 것으로 보인다 | 메일 | alert 잡 | 본문 비율이 절반 아래 — 판을 내지 않았다(페이지는 직전 판) | `scripts/evening/tg_collect.py`(미리보기 파서) | collect 잡 로그 · `python -X utf8 -m unittest discover -s scripts/evening` |
| 저녁판 실행 실패 | 메일 | alert 잡 | 그 밖의 사유 — 실패한 단계(`collect` · `cluster` · `score` · `build` · `check`)가 문구의 '단계'에. 페이지는 직전 판과 실패 표시 | 그 단계의 `scripts/evening/digest_*.py` · `evening_run.py` | collect 잡 로그 |
| 오래 안 읽힌 채널이 문턱에 처음 닿았다 | 메일(그 판에 한 번) | alert 잡 | `채널:코드:판 수` — 채권 그룹 4판 · 어느 채널이든 10판 · 제목 바뀜(title)·글 번호 거꾸로(rewind) 5판(`evening_run.py`의 `MAIL_AT`, 정확히 그 판에만) | `data/sources.json` | title이면 collect 로그의 `title_sha=` 값을 옮긴다 · rewind면 한 판 동안 빼거나 `off`로 뒀다가 되돌린다 · 미리보기가 꺼졌으면 뺀다 |
| 봇 커밋 뒤 실자료 테스트 실패 | 메일 | alert 잡 | 판은 이미 나갔다. `PublishedTest` · `PublishedFileTest`의 기대와 어긋남 — 테스트의 기대가 낡았는지 먼저 | 테스트(`scripts/evening/test_digest_more.py` · `test_digest_picks.py` · `test_evening_site_more.py`)나 판을 만든 코드 | publish 잡 '실자료 테스트' 로그 |
| Pages 배포 실패 | 메일 | alert 잡 | 올리기·배포 실패(재시도 포함). main에는 판이 있다 | 없음 | 22:41 감시가 다시 배포하거나 Run workflow |
| 내리기는 main 가지에서만 돈다 | 메일(그 실행 실패) | check 잡 | 다른 가지를 골라 '내리기'를 눌렀다 — 아무것도 내리지 않았다 | 없음 | 가지를 main으로 골라 다시 실행 |
| 꼭 볼 것 0건이 3판 연속 | 경고 | alert 잡 | 판은 정상. 아래 채널 경고가 함께 있으면 그 채널부터 | `scripts/evening/digest_rules.py`(게이트 숫자) | 판의 `funnel.shadow`(문턱 후보별 묶음 수 — `near_s3` · `bond2_ab` 등. 문턱이 4.0이 된 2026-12-14 뒤로 `near_s4`는 늘 0) |
| 채널 제목 해시가 목록과 다르다 | 경고 | alert 잡 | 그 채널을 읽지 않는다(5판째에 메일 한 번) | `data/sources.json`의 `title_sha` | 제목만 바뀐 것이면 collect 로그의 `title_sha=` 값을 옮긴다 · 다른 채널로 넘어갔으면 뺀다 |
| 글 번호가 거꾸로 갔다 | 경고 | alert 잡 | 이름이 다른 채널로 넘어갔을 수 있다 — 스스로 풀리지 않는다 | `data/sources.json` | 채널 확인 뒤 한 판 동안 빼거나 `off` → 되돌리면 새로 읽는다 |
| 채널 확인 필요 | 경고 | alert 잡 | 채널 코드 사유(title · rewind · 채권 채널 3판 연속 안 읽힘) | `data/sources.json` | `data/digest_status.json`의 `code` · `fail_streak` |
| 이어서 안 읽힌 채널 | 경고 | alert 잡 | 3판 이상 이어서 안 읽힘(`digest_rules.py`의 `fail_streak_alert`) — 문턱 판이 아닌 날 | `data/sources.json` | `data/digest_status.json`의 `code` |
| 실자료 테스트 실패 | 경고(뒤따라 메일) | publish 잡 | 위 '봇 커밋 뒤 실자료 테스트 실패'의 단계 쪽 줄 | 위와 같다 | 위와 같다 |
| 봇 커밋 push가 밀렸다 | 경고 | publish · takedown 잡 | 아침과 같다(한 번만 다시) | 없음 | 두 번째도 실패하면 Run workflow |
| 빈 판을 만들지 못해 저녁판 파일을 지웠다 | 경고 | takedown 잡 | 저녁 코드가 깨져 빈 판조차 못 만들었다 — 저녁판 파일을 지워 화면은 '판 없음' | `scripts/evening/digest_build.py`(`--blank`) | 내리기 실행이 초록 · 화면 '판 없음' |
| 첫 배포가 실패했다 | 경고 | deploy 잡 | 30초 뒤 한 번 더 | 없음 | deploy 잡 |
| (문구 없음) watch 잡 실패 | 메일 | watch 잡 '나왔어야 할 판이 main과 공개 페이지에 있는지' | 22:41 감시: main에도 나왔어야 할 판(22:41이 지난 마지막 평일)이 없다. main에만 있으면 실패가 아니라 다시 배포 | 그날 collect · publish 로그 | Run workflow(main) |

### 1-3. 스크립트가 찍는 경고 줄(참고 — 실행은 성공)

| 문구(머리 구절) | 어디서 | 뜻 | 볼 곳 |
|---|---|---|---|
| 일정표(data/calendar.json)의 <낱말> 일정이 · 일정표(data/calendar.json)가 비어 있다 | 저녁 collect(`evening_run.py`) | 그 낱말의 마지막 일정이 주기(`CAL_CYCLE`) 안 — 공식 일정을 읽어 `data/calendar.json`과 `scripts/evening/test_calendar.py`의 LEDGER · CHECKED를 같은 커밋에서 | 잡무 달력 `calendar-*` 작업 |
| 나왔어야 할 판(…)에 AI 요약 층이 없다 | 저녁 watch | PC의 AI 요약이 아직 안 올라왔다(이튿날 08:00 전에는 notice로 낮춤) | PC `evening-summary.log`(1-4) |
| 참고 카드가 오래 받지 못함 · 한국 시장 묶음이 오래 받지 못함 · PC 층이 멈춤(수동 실행 — 메일 없음) · 파일을 읽지 못함 | 아침 '참고 카드 수신 상태 점검'(`ref_health.py`) | 예약 · PC 실행이면 메일이 될 것의 수동 실행(운영자가 누른 것) 쪽 줄 · 깨진 카드 파일 | 실행 요약 표 |
| 잡무 달력의 작업이 기한을 14일 넘김(수동 실행 — 메일 없음) · 잡무 달력(docs/maintenance.json)을 읽지 못함 | 아침 '잡무 달력 점검'(`maintenance_check.py`) | 위 메일의 수동 실행 쪽 줄 · 달력 파일이 깨짐(관문의 `test_maintenance_check.py`가 먼저 막는다) | `docs/maintenance.json` |
| [ledger_build] · [timeline_build] · [lp_fetch] … | 아침 각 단계 | 그 카드만 직전 파일 그대로(알림 없음) | 그 단계 로그 · 수집기 머리말 |
| node가 PATH에 없다 · node 테스트 실패 | tests 잡(`ci_gate_tests.py node`) | 'node 테스트' 단계 실패 → '나머지 테스트' 메일 | tests 잡 로그 |

### 1-4. PC 예약 작업(`MacroEveningSummary` · `MacroMorningDispatch`)의 로그와 오류 파일

아침 작업 `MacroMorningDispatch`(2026-12-04 — KST 화~토 07:25, 5분 제한)는 `scripts/morning_dispatch.py`를 돌려 이번 슬롯의 판이 main에 없을 때만
`daily.yml`을 `source=pc`로 건다(예약 실행과 같은 알림 규칙 · 늦게 온 예약 실행은 check에서 건너뜀). 한 실행에 한 줄 `morning-dispatch.log`,
종료코드가 0이 아니면 `morning-dispatch-error.txt`(성공하면 지워진다) — 종료코드 0 have · dispatched / 2 gh · shape / 1 예상하지 못한 실패.

로그는 `%USERPROFILE%\.macro-notes\`의 `evening-summary.log`(저녁 AI 요약 — make 줄) · `people-push.log`(연준 인물 발언) · `fi-weekly.log`(평가사) · `foreign-push.log`(외국인 순매수 — 저녁 작업의 첫 단계).
실패하면 `evening-summary-error.txt`가 남고(성공하면 지워진다) 아래 낱말로 나뉩니다. 종료코드 0 올렸거나 할 일 없음 · 2 요약 층을 못 냄(규칙판은 그대로) · 1 예상하지 못한 실패.

| 낱말 | 어디서 | 뜻 | 손볼 곳 | 확인 방법 |
|---|---|---|---|---|
| `code=exit` · `code=result` · `code=timeout` | make 줄 | claude가 실패 — 바로 뒤 `why=`가 종류 | 아래 `why=` | 다음 예약 실행(23:30 · 07:30)의 make 줄 |
| `why=auth` | make 줄 · fi-weekly `ask=` 뒤 | 로그인 거부 | 터미널에서 claude를 한 번 열고 `/login` | `claude auth status` |
| `why=limit` | 〃 | 요금제 사용량 한도 | claude의 `/usage`로 리셋 시각 — 23:30 · 07:30 실행이 다시 시도 | 다음 실행 |
| `why=billing` | 〃 | 청구 · 크레딧 · 계정 상태 | 요금제 · 사용 크레딧 | 〃 |
| `why=model` | 〃 | 모델을 못 찾음 | `--model`(기본 `claude-opus-5-5`) · 요금제의 모델 접근 | 줄 끝의 `model=` |
| `why=server` | 〃 | API 과부하 · 오류 | 없음 — 다음 예약 실행이 다시 | 다음 실행 |
| `why=start` | 〃 | 첫 사건도 없이 멈춤(로그인 없음 또는 CLI 새 판이 플래그를 거부) | claude를 한 번 열어 보고, 열리면 `claude --version`과 `scripts/evening/evening_llm.py`의 `ARGS` | 줄 끝의 `cli=` |
| `why=other` · why 없음 | 〃 | 알아볼 사유 없음 | claude를 한 번 열어 보고 줄 끝 `cli=` · `effort=` · `model=` | 〃 |
| `code=missing` | make 줄 | claude CLI를 못 찾음(PATH 또는 기본 설치 폴더 `%USERPROFILE%\.local\bin`) | CLI 설치 | `claude --version` |
| `code=stream` | 〃 | 기대한 사건 흐름이 아님(너무 크거나 JSON 아님) — 아무것도 쓰지 않음 | CLI 판 확인 | 다음 실행 |
| `code=tools` · `code=tool_use` | 〃 | CLI가 격리되지 않은 채 시작(도구 · MCP · 스킬 · 플러그인 · 훅) — 보내지 않았거나 답을 버림. CLI를 올린 직후면 내장 플러그인의 훅 사건부터 의심(실제 사건 기록으로는 확인하지 못함) | 사용자 설정 · 플러그인 | 다음 실행 |
| `code=context` | 〃 | 물음 말고 다른 것(CLAUDE.md · rules · 플러그인)이 모델에 실렸거나 입력 셈이 이상 — 글을 보내지 않음 | 사용자 설정 · `digest_rules.py`의 `llm_probe_tokens` | 줄의 `ctx=` |
| `code=account` | 〃 | `MRC_CLAUDE_API_KEY`가 있는데 그 키로 돌지 않음(`key=`가 `api`가 아님) — 글을 보내지 않음 | CLI가 `-p`에서 `ANTHROPIC_API_KEY`를 쓰는지(`claude --version`, 공식 문서 authentication 우선순위) · 관리 설정 · 또는 변수를 지워 로그인으로 | 줄 끝 `key=` |
| `remap=1`(오류 아님) | 〃 | 부른 모델과 다른 모델이 답함 — 요약은 썼다 | 없음 | `model=` |
| `kw=ok` · `kw=none` · `kw=skip` · `kw=same`(오류 아님) | make 줄 | 투자+AI 키워드(2026-12-08 — `claude-sonnet-5-5` 따로 한 번): 실림 · 모두 검사에 걸림(`kwd_<사유>=` 개수) · 건넬 글 없음 · 같은 판이라 다시 묻지 않음. 판에 `invest_ai` 칸이 없으면 `kw=` 자체가 없다. `kw_skip=`은 이 판의 `digest_status.json`에서 창 안 글이 0건이라 요청하지 않은 채널 수(`kw_req=` 곁) | 없음 | 화면의 투자+AI 절 |
| `kw=` 그 밖의 코드(`exit` · `timeout` · `json` · `tools` · `context` · `unread` · `error` …) | 〃 | 키워드 호출만 실패 — 판과 AI 요약은 그대로 나갔고 `digest_picks.json`의 `invest_ai` 칸만 빈다(화면은 '키워드 없음'). 뜻은 위 `code=`와 같다. `kw_why=`는 하위 사유, `kw_kind=`는 예상하지 못한 실패의 종류 | 위 `code=`의 같은 낱말 줄 · 모델 이름은 `--kw-model` | 다음 예약 실행(23:30 · 07:30)이 다시 묻는다 |
| `code=switch` | 〃 | `EVENING_ENABLED`를 읽지 못함(gh 로그인 · 네트워크) — 아무것도 시작 안 함 | `gh auth status` | 다음 실행 |
| `code=unread` | 〃 | 채널 미리보기에서 글을 하나도 못 받음 | 없음(일시) | 다음 실행 |
| `code=blind` | 〃 | 게시 전용 폴더에 `.blind_patterns`가 없거나 문장이 검사어에 걸림 | 그 폴더의 `.blind_patterns`(4절) | 다음 실행 |
| `code=dirty` · `code=scope` · `code=head` | 〃 | 게시 전용 폴더에 다른 변경이 있거나 origin/main 끝이 아님 — 그 폴더는 다른 일에 쓰지 않는다 | 게시 전용 폴더(`git status`) | 다음 실행 |
| `code=moved` | 〃 | 문장을 만드는 사이 판이 바뀌었거나 내려감 — 다음 실행이 다시 | 없음 | 다음 실행 |
| `code=push` | 〃 | push 거절(gh 로그인 · 네트워크 · pre-push 검사) | `gh auth status` · 그 폴더에서 `python -X utf8 scripts/check_blind.py` | 줄 끝 `push_s=` |
| `source` · `file` · `roster` · `dirty` … | `people-push.log` | 원본(`%USERPROFILE%\.macro-notes\people-remarks.json` — 비공개 파이프라인이 씀)이 없음 · 약속 위반(`why=`에 규칙 이름) · 명단(`site/people-data.js`)을 못 읽음 · 그 밖은 위 게시 낱말과 같다 | 비공개 파이프라인의 결론 런 · 게시 전용 폴더 | 아침 점검의 `remarks:stale`이 사라지는지 |
| `code=have` · `code=dispatched`(오류 아님) | `morning-dispatch.log` | 이번 슬롯의 판이 이미 main에 있다 · `daily.yml`을 `source=pc`로 걸었다(`run=` 실행 번호, `?`는 못 찾음) | 없음 | Actions의 그 실행 · 늦은 예약 실행은 check의 notice로 건너뜀 |
| `code=gh` | 〃 | gh를 못 찾았거나 실패(로그인 · 네트워크 · 권한) — 아무것도 걸지 않았다(예약 실행이 늦게라도 낸다) | `gh auth status` | `Evening-Summary.ps1 -MorningDispatch -RepoDir <폴더>`를 한 번 |
| `code=shape` · `code=error` | 〃 | main의 `data/status.json`이나 실행 목록이 기대한 JSON이 아님 · 예상하지 못한 실패(`kind=`) | `scripts/morning_dispatch.py` | `python -X utf8 scripts/test_morning_dispatch.py` |
| `kis=` · `kap=` · `sum=` · `code=` | `fi-weekly.log` | `fetch` · `timeout` · `budget` · `format` · `cover` · `pypdf` · `pdf`(받기) · `sum=model`(+`ask=` · `why=`) · `code=switch`(`FI_WEEKLY_OFF`를 못 읽음) · `code=gone`(main에 스크립트 없음) | `fi_weekly.py` 머리말의 로그 칸 · `pypdf`는 같은 Python에 `requirements.txt` | 다음 주 새 호 |
| `code=fetch` · `code=format` · `code=regressed` · `result=later` | `foreign-push.log` | KRX 요청 실패(`why=http_403`이면 PC IP도 막힘 — 바로 멈추고 다시 하지 않는다 · `why=network`) · 표 꼴이 바뀜 · 받은 창이 올라 있는 것보다 과거 · 같은 기대 거래일에 이미 두 번 물음(공휴일 — 오류 아님). 나머지 게시 낱말(`dirty` · `blind` · `push` …)은 위와 같다 | `scripts/foreign_push.py`(받기) · `korea_market.parse_flows`(표 꼴) | `python -X utf8 scripts/foreign_push.py --repo-dir <폴더> --no-fetch`(파일 검사만) · 아침 점검의 `foreign` 층 |

## 2. 운영자가 자리를 비울 때 — 끄는 순서와 부작용

PC가 켜져 있고 claude · gh 로그인이 살아 있으면 끌 필요는 없습니다. 끌 때는 위에서부터 하나씩, 필요한 만큼만:

1. **저녁판 끄기** — 저장소 변수 `EVENING_ENABLED`를 `true`가 아닌 값으로(또는 지움). 부작용: **규칙판(evening.yml의 예약 수집 · 게시 · 감시)까지 꺼진다** — AI 요약만 끄는 스위치가 아니다. PC 쪽 `evening_llm.py`도 규칙판 실행을 시작하지 않고, 올라가 있는 문장은 빈 층으로 바꾼다. 수동 실행(시험 수집)과 '내리기'는 꺼 둔 동안에도 된다. 연준 인물 발언 · 평가사 단계는 이 스위치와 무관하게 계속 돈다.
2. **평가사 주간 보고서 끄기** — 변수 `FI_WEEKLY_OFF` = `all`(또는 `kis` · `kap`). 지금은 변수가 없다(= 둘 다 싣기). 다음 PC 실행이 그 출처를 파일에서 뺀다. 두 출처를 다 내리면 아침 점검의 `fiweekly` 층도 보지 않는다. 변수를 읽지 못한 날은 받지도 올리지도 않는다(`code=switch`). 칸을 아예 없애려면 변수를 먼저, 그다음 main에서 `data/fi_weekly.json`과 `scripts/fi_weekly.py`를 함께 지운다.
3. **PC 예약 작업 멈추기** — `Disable-ScheduledTask -TaskName MacroEveningSummary`(되돌리기 `Enable-ScheduledTask`). 아침 작업 `MacroMorningDispatch`는 따로다 — 멈추면 아침 판은 GitHub 예약 실행(몇 시간 늦게)이 그대로 낸다(18시간 넘게 늦으면 메일). `-Unschedule`(등록 삭제)보다 안전하다 — 다시 켤 때 `-RepoDir`를 다시 줄 필요가 없다. 부작용은 둘이 같다: 한 작업이 평가사 → **연준 인물 발언 게시** → 저녁 AI 요약을 차례로 돌리므로 셋 다 멈춘다. 인물 게시가 멈추면 **내리기(비공개 평가 로그의 agree=N)도 반영되지 않아** 내린 발언이 people.html에 남는다. 아침 점검은 10일 뒤 `remarks:stale`, 21일 뒤 `fiweekly:stale`, 평일 2판 넘게 뒤 `picks:behind`를 메일로 한 번씩, 그 뒤 월요일마다 보낸다. 둘 다 영구히 멈추려면 `Evening-Summary.ps1` 안내대로 먼저 main에서 `data/people_remarks.json`과 `scripts/people_push.py`를 지우고(층 파일이 없으면 점검도 건너뛴다) `-Unschedule`.
4. **아침(daily.yml)은 그대로 둔다** — 사람 없이 돈다. 실패 메일이 와도 페이지는 직전 판 + 실패 배너로 스스로 알린다. 잡무 달력의 기한(`docs/maintenance.json`)은 부재 기간에 걸리는 것을 미리 끝낸다.
   GitHub은 공개 저장소에서 60일 동안 저장소 활동이 없으면 예약 워크플로를 끈다고 문서에 적는다 — 봇 커밋이 그 '활동'에 드는지는 **확인 필요**(꺼지면 Actions 화면에서 다시 켠다).

## 3. 공개 전 검사가 과거 기록에서 걸렸을 때

공개 전 검사(`scripts/check_blind.py`)는 작업 트리와 **과거 커밋 전체**(지운 파일 · 작성자 정보 · notes 포함)를 봅니다. 새 검사어가 옛 커밋에 걸리면 그 뒤 모든 실행의 check 잡이 멈춰 **아침 갱신이 매일 빠집니다.**

- **검사어를 더할 때는 로컬에서 먼저** — 개발 사본 루트의 `.blind_patterns`에 한 줄을 더하고 `python -X utf8 scripts/check_blind.py`(전체 기록)를 돌린다. 통과한 뒤에만 그 파일 내용 전체를 Secret `BLIND_PATTERNS`에 붙여 넣고(Update secret), 게시 전용 폴더의 `.blind_patterns`도 같게 한다 — 세 곳이 같은 내용이어야 한다(README '비밀값·저장소 변수 넣는 법').
- **걸렸다면 먼저 낱말을 본다** — 검사어가 너무 넓어 남의 글자에 걸린 것이면 검사어를 좁힌다(가장 흔하고 기록을 건드리지 않는다). Secret만 바꿨다면 Secret을 직전 내용으로 되돌리면 다음 실행이 돈다.
- **정말 옛 커밋에 새면 기록을 다시 써야 한다(개요 — 운영자가 직접, 하나씩 확인하며)**:
  1. 그 값이 토큰 · 비밀번호면 먼저 폐기 · 교체한다(기록을 지워도 이미 받아 간 사본은 남는다).
  2. 저녁판 스위치와 PC 예약 작업을 멈춘다(2절 1 · 3) — 다시 쓰는 동안 봇 · 게시기가 push하지 않게. 지금 기록을 `git bundle create <파일> --all`로 PC 밖에 남긴다.
  3. 새로 받은 사본에서 기록을 다시 쓴다(도구 — 예: git filter-repo — 는 표준 라이브러리 밖이라 운영자가 고른다 · **확인 필요**). refs/notes도 같이 본다. 다시 쓴 사본에서 `check_blind.py`가 통과하는지 확인.
  4. GitHub의 규칙 세트 **'main 보호 — 강제 push·삭제 차단'**을 잠시 끈다(Settings → Rules → Rulesets → Enforcement). 강제 push 뒤 바로 다시 켠다.
  5. pre-push 가드(`scripts/prepush_guard.py`)는 다시 쓴 커밋을 모두 새 커밋으로 보고 `data/`를 바꾼 커밋마다 `Data-Regenerated-By` 트레일러를 요구하므로 이 push는 훅을 통과하지 못할 가능성이 크다. `--no-verify`는 금지(AGENTS.md)라, 이때의 push 방법은 운영자가 정한다 — **확인 필요**.
  6. 두 PC 폴더(개발 사본 · 게시 전용 폴더)는 옛 기록을 가진 채라 **다시 클론**한다 → 각각 `git config core.hooksPath .githooks` → git 밖에 둔 `.blind_patterns`를 루트에 복원(다시 클론하면 없어진다 — 미리 따로 둔다). 게시 전용 폴더 경로가 바뀌었으면 `Evening-Summary.ps1 -Schedule -RepoDir <새 폴더>`와 `-ScheduleMorning -RepoDir <새 폴더>`로 다시 등록. 그다음 스위치 · 예약 작업을 되돌린다.
  7. GitHub에 남은 옛 커밋 보기(캐시 · SHA 주소)는 GitHub 문서 'Removing sensitive data from a repository'대로 지원 요청이 필요할 수 있다 — **확인 필요**.

## 4. PC를 다시 꾸릴 때

1. **Python 3.13** — 예약 작업은 이 순서로 찾는다: `%LOCALAPPDATA%\Programs\Python\Python313\python.exe` → `%ProgramFiles%\Python313\python.exe` → `C:\Python313\python.exe`(이 PC의 기본 `python`은 더 옛 판이다). 같은 Python에 `python -m pip install -r requirements.txt`(평가사 단계의 pypdf). 예약 작업이 PATH 앞에 더하는 곳: 그 Python 폴더 · `%USERPROFILE%\.local\bin`(claude) · `%ProgramFiles%\GitHub CLI` · `%ProgramFiles%\Git\cmd`.
2. **node** — `run_checks.py`가 필요로 한다(없으면 종료코드 2).
3. **로그인** — `claude`를 한 번 열어 `/login`(`claude auth status`로 확인) 또는 API 키 경로(README '저녁판 · 평가사 호출만 API 키로 돌리기' — `MRC_CLAUDE_API_KEY`), `gh auth login`(`gh auth status`) — 스위치 읽기 · push 인증(gh credential helper) · 규칙판 실행 시작에 쓴다. 필요한 최소 권한 범위는 **확인 필요**.
4. **개발 사본** — 저장소를 클론 → `git config core.hooksPath .githooks` → 루트에 `.blind_patterns`(5절의 암호화 사본에서).
5. **게시 전용 폴더** — 같은 저장소를 따로 하나 더 클론(이 일에만 쓴다 — 게시기가 origin/main 끝으로 옮긴다) → `git config core.hooksPath .githooks` → 루트에 `.blind_patterns`(없으면 올리기가 `code=blind`로 멈춘다). 새 게시기 코드는 따로 넣지 않는다 — 저녁 작업의 게시기가 실행마다 이 폴더를 origin/main 끝으로 옮기므로, main에 들어간 뒤 한 번 돈 다음 실행부터 새 단계가 돈다(예: 외국인 순매수 단계는 스크립트가 아직 없으면 조용히 건너뛴다).
6. **`%USERPROFILE%\.macro-notes`** — 폴더만 있으면 로그는 다시 생긴다. `people-remarks.json`은 비공개 파이프라인의 결론 런이 쓴다.
7. **예약 작업** — 게시 전용 폴더 **안의** 사본으로: `powershell -File <게시 전용 폴더>\scripts\evening\Evening-Summary.ps1 -Schedule -RepoDir <게시 전용 폴더>`(평일 17:45 · 23:30, 화~토 07:30, 40분 제한). 아침 작업은 따로 한 줄: `powershell -File <게시 전용 폴더>\scripts\evening\Evening-Summary.ps1 -ScheduleMorning -RepoDir <게시 전용 폴더>`(화~토 07:25, 5분 제한 — 저녁 작업은 그대로, 다시 등록할 필요 없음). 지우기는 `-UnscheduleMorning`. 비공개 파이프라인의 예약 작업 둘은 그 저장소 쪽 절차 — **확인 필요**.
8. **확인** — `Evening-Summary.ps1 -Yes -RepoDir <폴더>`로 한 번 돌리고 `evening-summary.log` · `people-push.log` · `fi-weekly.log` · `foreign-push.log`의 마지막 줄을 본다.

## 5. 재해 복구 목록 — 어디에만 있는가

**GitHub에만 있는 것**(저장소 파일에 없다 — 저장소를 새로 만들면 다시 넣는다):

| 무엇 | 지금 값 · 상태(2026-11-29 gh로 읽음) | 다시 넣는 법 |
|---|---|---|
| Secret `BLIND_PATTERNS` | 있음 | 암호화 사본의 `.blind_patterns` 내용 전체 — 다시 읽을 수 없는 값이라 PC 밖 사본이 원본 |
| Secret `SEC_USER_AGENT` | 있음 | `<이름 또는 프로젝트 이름> <연락 이메일>` 한 줄(README 표) — 같은 이메일이 검사어에도 있어야 한다 |
| 변수 `EVENING_ENABLED` | `true` | Variables 탭 |
| 변수 `FI_WEEKLY_OFF` | 없음(= 둘 다 싣기) | 내릴 때만 |
| 규칙 세트 'main 외 가지 생성 차단' | 켜짐 — main 말고 모든 가지 생성 금지 | Settings → Rules → Rulesets |
| 규칙 세트 'main 보호 — 강제 push·삭제 차단' | 켜짐 — 기본 가지의 강제 push(non-fast-forward) · 삭제 금지 | 〃 |
| Dependabot 알림 | 켜짐(자동 보안 수정 PR은 꺼짐) | Settings → Code security |
| Pages | 원천 = GitHub Actions(워크플로), HTTPS 강제, 환경 `github-pages`는 main 가지만 배포 | Settings → Pages · Environments |
| Actions 기본 권한 | 읽기(워크플로 잡마다 필요한 쓰기만 따로 연다) | Settings → Actions → General |

**PC에만 있는 것** — 예약 작업 `MacroWeeklyBackup`이 일요일마다 암호화해 PC 밖에 한 벌 둔다(2027-01-02부터, 되었는지는 달 1회 본다 — 잡무 달력 `offsite-copy`). 손으로 만들 때는 아래대로:

| 무엇 | 어디 | 사본 만드는 법 |
|---|---|---|
| 세 저장소의 기록 | 이 저장소 · macro-notes-automation · 비공개 원본 파이프라인 | 저장소마다 `git bundle create <이름>.bundle --all`(notes 포함 모든 ref) — 비공개 것은 암호화해 보관 |
| `.blind_patterns` | 두 PC 폴더의 루트(git 밖) | **암호화해서**(7-Zip AES-256) — Secret은 다시 읽을 수 없어 이것이 유일한 원본 |
| `%USERPROFILE%\.macro-notes` | `people-remarks.json` · `publish.json`(이 저장소 코드는 읽지 않는다 — 비공개 쪽 파일, **확인 필요**) · `*.log` | 폴더째 복사 |
| 주간 판정 원본 폴더 | 바탕화면(정확한 경로와 무엇을 담는지는 이 저장소 코드로 확인하지 못함 — **확인 필요**) — 비공개 파이프라인 쪽 | 폴더째 복사 |
| 예약 작업 4개 | `MacroEveningSummary` · `MacroMorningDispatch`(이 저장소) + 비공개 파이프라인의 둘(이름 **확인 필요**) | `Export-ScheduledTask -TaskName <이름> \| Out-File <이름>.xml` — 되살리기 `Register-ScheduledTask -Xml (Get-Content <이름>.xml -Raw) -TaskName <이름>`(이 저장소의 둘은 `-Schedule` · `-ScheduleMorning`이 더 간단) |
| 로그인 · API 키 | claude · gh 로그인, 사용자 변수 `MRC_CLAUDE_API_KEY`(둔 경우) | 사본을 두지 않는다 — 다시 로그인 · Console에서 새 키 |
