/* 해외 채권 — 원문과 대조해 손으로 올리는 자료 (2026-12-26). 그리는 쪽은 global_bonds.js.
   자동 수집이 아니다. 저녁판의 자동 갱신은 data/만 쓰므로 이 파일을 건드리지 않는다.

   더하는 법
     ENTRIES   공식 발표 하나에 항목 하나. 새 항목을 맨 앞에 둔다. 고친 날이 아니라 이 사이트에 처음 올린 날을 posted에 적는다 —
               지난 저녁판 화면에는 그 판 날짜까지 올라온 항목만 보인다(뒤에 나온 정보가 과거판에 섞이지 않게).
               rows는 원문 표의 숫자 그대로(쉼표 없이). 변화량 · 비율은 화면이 셈한다.
     CHECKS    X 글이 던진 질문을 공식 통계로 다시 계산한 것. calc에 식을 적고, 다시 올린 계정이 아니라 원글을 잇는다.
     VIEWS     한 발표를 두 매체가 다르게 읽은 예. 기사 제목을 옮기지 않고 무엇에 주목했는지만 적는다.
     ANALYSTS  저자 소개와 실제 글을 둘 다 열어 대조한 것만. 요지는 우리 말로 쓰고 원문을 옮기지 않는다. 점수 · 순위 · 적중률은 적지 않는다.
   링크는 https만. 원문 복사 · 프로필 사진 · 바깥 화면 끼워 넣기는 하지 않는다. 확인하지 못한 결과는 result를 null로 둔다('관찰 예정'으로 보인다). */
"use strict";
window.GLOBAL_BONDS = {
  entries: [{
    id: "boj-2027q1",
    market: "일본 국채",
    title: "일본은행 1~3월 매입 예정, 25년 초과 구간은 줄이지 않았다",
    lead: "월 매입 예정액 합계가 2조 3,000억 엔에서 2조 1,000억 엔으로 줄어든다. 합계는 6월에 이미 발표된 경로 그대로이고, " +
      "이번에 새로 볼 것은 어느 만기에서 줄였는지다.",
    published: "2026-12-25",
    posted: "2026-12-26",
    target: "2027년 1~3월",
    base: "2026년 10~12월",
    measure: "월간 매입 예정액",
    unit: "억 엔",
    rows: [
      { name: "전체", from: 23000, to: 21000, total: true, brief: true },
      { name: "1년 이하", from: 1000, to: 1000 },
      { name: "1년 초과 3년 이하", from: 6600, to: 5900 },
      { name: "3년 초과 5년 이하", from: 5800, to: 5300 },
      { name: "5년 초과 10년 이하", from: 6100, to: 5500, brief: true },
      { name: "10년 초과 25년 이하", from: 1700, to: 1500, brief: true },
      { name: "25년 초과", from: 1500, to: 1500, brief: true },
      { name: "물가연동국채", from: 300, to: 300 }
    ],
    note: "예정액은 어림값이고 실제 매입액은 매입 때마다 따로 통지된다. 시장 상황에 따라 횟수가 바뀔 수 있다.",
    proof: [
      { text: "1~3월 예정표 (12-25 공표)", by: "일본은행 PDF", url: "https://www.boj.or.jp/mopo/mpmdeci/mpr_2026/mpr261225a.pdf" },
      { text: "10~12월 예정표 (11-30 일정 갱신)", by: "일본은행 PDF", url: "https://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/mpr261130a.pdf" },
      { text: "발표 알림 (제목과 링크만 있어 숫자는 PDF로 확인)", by: "X @Bank_of_Japan_e", url: "https://x.com/Bank_of_Japan_e/status/2136382718640349599" }
    ],
    readings: [
      { claim: "“매입을 줄이니 초장기까지 똑같이 줄어든다”",
        reply: "표와 맞지 않는다. 줄어든 2,000억 엔 가운데 1,800억 엔은 1년 초과 10년 이하에서 나왔다. 10년 초과 25년 이하는 200억 엔 줄었고, 25년 초과는 1,500억 엔 그대로다." },
      { claim: "“예상에 없던 추가 긴축이다”",
        reply: "합계만으로는 그렇게 볼 근거가 없다. 분기마다 2,000억 엔쯤 줄여 1~3월에 2조 1,000억 엔으로 간다는 계획은 2026년 6월 16일에 나왔다.",
        by: "6월 16일 계획 · 일본은행 PDF 2쪽", url: "https://www.boj.or.jp/mopo/mpmdeci/mpr_2026/k260616b.pdf#page=2" },
      { claim: "“25년 초과를 지켰으니 초장기 금리는 안정된다”",
        reply: "이 표만으로는 알 수 없다. 유지된 것은 매입 예정액이다. 금리는 발행량과 입찰 수요에도 움직이므로 아래 일정에서 확인한다." }
    ],
    next: [
      { date: "2027-01-07", text: "일본 30년물 입찰. 응찰배율과 테일(평균 낙찰가와 최저 낙찰가의 차이), 입찰 전후 30년−10년 금리차",
        by: "일본 재무성 1월 입찰 일정", url: "https://www.mof.go.jp/english/policy/jgbs/auction/calendar/2701e.htm" },
      { date: "2027-01-14", text: "25년 초과 매입일(1월은 14일과 20일). 실제 통지 금액이 예정한 1회 750억 엔 안팎인지",
        by: "1~3월 예정표", url: "https://www.boj.or.jp/mopo/mpmdeci/mpr_2026/mpr261225a.pdf" },
      { date: "2027-01-29", text: "2월 매입 일정 공표(오후 5시 예정)",
        by: "1~3월 예정표 주 4", url: "https://www.boj.or.jp/mopo/mpmdeci/mpr_2026/mpr261225a.pdf" }
    ],
    korea: {
      question: "일본 30년물 입찰 전후로 일본과 한국의 30년−10년 금리차가 같은 방향으로 움직였나?",
      test: "입찰일에 일본 30년−10년 금리차가 4bp 이상 벌어지면, 다음 한국 거래일에 국고채 30년−10년 금리차가 어떻게 변했는지 적는다.",
      caveat: "4bp는 관찰을 시작하려고 미리 정한 기준이다. 맞는지 검증된 신호가 아니고, 함께 움직여도 원인을 뜻하지 않는다.",
      due: "2027-01-07",
      result: null
    }
  }],
  checks: [
    { id: "shinkin-repo", market: "일본", posted: "2026-12-26",
      question: "일본 신용금고가 초장기 국채를 13조 엔 팔았다는 숫자에서 환매조건부 거래를 빼면?",
      answer: "2026년 4~9월 매도액 13조 3,234억 엔 가운데 94.0%가 환매조건부 거래다. 되사기로 하고 넘긴 몫이라 보유 채권을 처분한 것과 다르다. 일반 매도는 7,948억 엔이고, 일반 매수까지 빼면 순매도는 4,073억 엔이다.",
      figures: [["전체 매도", "133,234"], ["일반 매도", "7,948"], ["일반 순매도", "4,073"]], unit: "억 엔",
      calc: ["환매조건부 비중: 125,286 ÷ 133,234 = 94.0%", "일반 순매도: 매도 7,948 − 매수 3,875 = 4,073억 엔. 이 사이트의 계산이다.",
        "일본증권업협회 표의 D~I 시트(전체 협회원)에서 신용금고 · 초장기 이자부 국채의 4~9월을 더했다. 액면 기준이고 달마다 억 엔으로 반올림된 값이다."],
      x: { handle: "leveredmansion", url: "https://x.com/leveredmansion/status/2135207662078083116", date: "2026-12-22", what: "원글" },
      sources: [{ by: "일본증권업협회 공사채 점두매매고", url: "https://www.jsda.or.jp/shiryoshitsu/toukei/tentoubaibai/index.html" }] },
    { id: "jgb-liquidity", market: "일본", posted: "2026-12-26",
      question: "12월 22일 유동성공급 입찰의 응찰은 낙찰액의 몇 배였나?",
      answer: "3.60배다. 10월 27일 입찰은 3.98배였다. 두 날짜만 견준 것이라 수요가 약해지는 흐름이라고 볼 수는 없다. 이미 발행한 국채를 더 파는 입찰이고 30년물 하나의 입찰이 아니다.",
      figures: [["10월 27일", "3.98"], ["12월 22일", "3.60"]], unit: "배",
      calc: ["10월 27일: 응찰 9,903 ÷ 낙찰 2,489 = 3.98배(억 엔)", "12월 22일: 응찰 8,990 ÷ 낙찰 2,494 = 3.60배(억 엔)", "2,500억 엔은 발행 예정액이라 나누는 값으로 쓰지 않았다."],
      x: { handle: "Pyamatrade", url: "https://x.com/Pyamatrade/status/2135293546684879174", date: "2026-12-22", what: "12월 22일 입찰을 다룬 글" },
      sources: [{ by: "일본 재무성 10월 27일 결과", url: "https://www.mof.go.jp/jgbs/auction/calendar/nyusatsu/resul20261027.htm" },
        { by: "일본 재무성 12월 22일 결과", url: "https://www.mof.go.jp/jgbs/auction/calendar/nyusatsu/resul20261222.htm" }] },
    { id: "ust-dealers", market: "미국", posted: "2026-12-26",
      question: "미 국채 입찰에서 프라이머리딜러가 떠안은 몫은 얼마였나?",
      answer: "경쟁 낙찰액 기준으로 12월 22일 20년물은 6.27%, 12월 23일 5년 TIPS는 4.68%다. 서로 다른 상품이라 둘을 이어 줄었다고 읽지 않는다.",
      figures: [["20년물", "6.27"], ["5년 TIPS", "4.68"]], unit: "%",
      calc: ["20년물(12월 22일, 현지): 810,391,000 ÷ 12,928,047,000달러 = 6.27%", "5년 TIPS(12월 23일, 현지): 1,115,000,000 ÷ 23,848,118,300달러 = 4.68%", "둘 다 추가 발행이다. 나누는 값은 비경쟁 낙찰을 뺀 경쟁 낙찰액이다."],
      x: { handle: "TraderAlpha_", url: "https://x.com/TraderAlpha_/status/2135439974015144016", date: "2026-12-23", what: "20년물 글" },
      sources: [{ by: "X @TraderAlpha_ TIPS 글", url: "https://x.com/TraderAlpha_/status/2135806592779976784" },
        { by: "미 재무부 20년물 결과", url: "https://www.treasurydirect.gov/instit/annceresult/press/preanre/2026/R_20261222_3.pdf" },
        { by: "미 재무부 5년 TIPS 결과", url: "https://www.treasurydirect.gov/instit/annceresult/press/preanre/2026/R_20261223_3.pdf" }] }
  ],
  views: [
    { id: "jgb-plan-fy2027", title: "같은 발표, 두 시각: 일본 2027회계연도 국채 발행 계획",
      lead: "일본 재무성이 12월 25일에 낸 계획을 두 외신은 다른 곳에서 읽었다. 위의 일본은행 매입과는 별개로, 이쪽은 정부가 발행하는 물량이다.",
      sides: [
        { who: "로이터 일본어판", focus: "평균 만기가 짧아진다는 점", at: "2026-12-25 09:35", url: "https://x.com/ReutersJapan/status/2136259379833835802",
          check: "정례 시중 발행분의 평균 상환연한은 6년 8개월로 추정됐다. 잔액 기준이 아니다.",
          by: "재무성 요약 PDF 7쪽", src: "https://www.mof.go.jp/jgbs/issuance_plan/fy2027/highlight261225.pdf#page=7" },
        { who: "블룸버그", focus: "2년물을 줄이고 개인 판매를 늘린다는 점", at: "2026-12-25 13:06", url: "https://x.com/business/status/2136312491676160498",
          check: "당초 계획끼리 견주면 2년물은 33.6조 엔에서 31.2조 엔으로 줄고, 별도 경로인 개인 판매는 5.9조 엔에서 15.5조 엔으로 는다.",
          by: "재무성 발행 예정액 PDF", src: "https://www.mof.go.jp/jgbs/issuance_plan/fy2027/issuanceplan261225.pdf" }
      ],
      both: "정례 시중 발행 합계는 전년도 당초와 같은 168.5조 엔이다. 이 합계가 그대로인 채 만기 구성과 개인 판매가 바뀐 것이어서, 두 시각은 서로 어긋나지 않는다.",
      note: "두 회사의 공식 X 글에 나온 소개만 보고 정리했다. 기사 전문은 읽지 않았고, 시장이 어느 쪽으로 볼지를 말하지 않는다. 시각은 한국시간이다." }
  ],
  analysts: [
    { name: "핫토리 다카히로 (服部孝洋)",
      who: "도쿄대 특임준교수. 노무라증권과 일본 재무성 재무종합정책연구소를 거쳤고 『日本国債入門』을 썼다.",
      whoBy: "게이오 마루노우치 시티캠퍼스 강사 소개", whoUrl: "https://www.sekigaku.net/sg/lecturer/1335",
      topic: "일본 국채 입찰이 강했는지 약했는지 읽는 법",
      gist: "보는 자리에 따라 잣대가 다르다고 설명한다. 호가를 볼 수 없는 분석가는 응찰배율과 테일을 과거와 견주고, 시장 안의 참가자는 입찰 직전 거래 수준으로 세운 예상과 결과를 견준다.",
      use: "1월 7일 30년물 입찰 결과를 볼 때 응찰배율 하나로 강약을 정하지 않는 데 쓴다.",
      date: "2025-08-30", by: "note 글 (일본어)", url: "https://note.com/hattori0819/n/nce13626c1691",
      x: "hattori0819", checked: "2026-12-26" },
    { name: "데이비드 에나 (David Enna)",
      who: "미국 물가연동국채(TIPS)를 다루는 Tipswatch 운영자. 스스로를 투자 자문가가 아닌 금융 저널리스트로 소개한다.",
      whoBy: "Tipswatch 2023년 글의 저자 소개", whoUrl: "https://tipswatch.com/2023/07/15/my-schedule-and-whats-coming-up-2/",
      topic: "TIPS 입찰이 달마다 무엇인지",
      gist: "월별로 신규 발행인지 추가 발행인지 정리해 둔 쪽이다. 1월은 10년물 신규 발행, 2월은 30년물 신규 발행 차례로 적혀 있다.",
      use: "미국 실질금리 입찰이 언제 어느 만기인지 찾을 때 쓴다. 확정 날짜와 금액은 미 재무부 공고로 확인한다.",
      date: "2026-12-18", by: "TIPS auctions (영어, 갱신일 기준)", url: "https://tipswatch.com/upcoming-tips-auctions/",
      x: "Tipswatch", checked: "2026-12-26" }
  ]
};
