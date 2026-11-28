# macro-regime-check 작업 지침

미국 공개 통계로 규칙 13개를 판정하는 정적 점검 페이지(GitHub Pages)다. 운영자 한 명이 AI 도구(Claude Code·Codex)와 함께 쓴다.
이 파일은 짧게 둔다. 자세한 내용은 아래 '더 읽을 곳'을 필요할 때만 연다.

## 하지 말 것
- data/의 숫자·성공 표시를 손으로 고쳐 정상처럼 만들지 않는다. 출처 형식이 바뀌었으면 파서를 고친다
- 평일 17:30~18:00 KST에는 push하지 않는다(대기 중인 배포가 취소된다)
- main 말고 다른 가지를 원격에 올리지 않는다(PR 포함). 작업은 로컬 가지에서 하고, main에 합친 뒤 PC에서 pre-push 훅을 거쳐 올린다
- 커밋 신원을 바꾸지 않는다: user.email·--author를 건드리지 않고, 트레일러 주소는 noreply만 쓴다. 훅을 건너뛰지 않는다(--no-verify 금지). 공개 전 검사가 막으면 우회하지 말고 멈추고 알린다
- 비공개 저장소와 묶인 코드는 고치지 않는다. 고쳐야 하면 멈추고 운영자에게 알린다
  - 해시로 묶인 파일: scripts/fred_fetch.py, scripts/regime_rules.py (scripts/test_shared_files.py의 해시를 바꿔 통과시키지 않는다)
  - 산식·약속 상수가 짝인 모듈: scripts/cds_fetch.py, scripts/credit_fetch.py, scripts/fedbs_fetch.py, scripts/liquidity_fetch.py, scripts/lp_fetch.py, scripts/ois_fetch.py, scripts/sec_fetch.py, scripts/tp_fetch.py, scripts/people_push.py
- .blind_patterns의 내용(검사어)을 출력하거나 다른 파일로 옮기지 않는다

## push 전
- python -X utf8 scripts/run_checks.py 로 바꾼 곳의 CI 관문(아침·저녁)과 공개 전 검사를 CI와 같은 조건으로 돌린다
- 실패하면 push하지 않는다. 테스트 기대값을 바꿔 통과시켜야 한다면 먼저 이유를 적는다
- pre-push 훅(.githooks/pre-push)이 공개 전 검사·화면 검사를 돌린다. 건너뛰지 않는다

## 더 읽을 곳 (필요할 때만 연다)
- 공개 범위·재배포가 걸린 변경: README「공개 원칙」「공개 범위와 안전장치」, scripts/render_public.py의 RESTRICTED
- 참고 카드 하나를 고칠 때: 그 수집기(scripts/<이름>_fetch.py) 머리말 → README「참고: <카드>」절
- 규칙·판정: README「규칙 13개」
- 저녁판: README「저녁판(시범)」, scripts/evening/digest_rules.py
- 장애·복구: README「매일 갱신할 때의 주의사항과 복구」
- 검증 기준: README「검증」
