# 일별 연구 데이터 계약

[열 정의](../lab/schema.json)와 [빈 입력 파일](../templates/daily.xlsx)이 기준이다. CSV는 UTF-8, 첫 줄 헤더, 구분자는 쉼표다. XLSX는 시트명이 테이블명인 값 전용 파일이다. 빈 시트에는 헤더만 둔다. 본 버전은 제공한 행의 모든 열을 요구한다. 미확보 테이블은 생략한다. 결측은 격리하고 채우지 않는다. 입력 파일별로 같은 출처와 단위를 유지한다.

| 테이블 | 용도와 단위 |
|---|---|
| yields_daily | 2·3·5·10년 공통 날짜. yield_pct 3.25는 3.25%. 대표금리는 reference |
| futures_daily | DAY, 3F 또는 10F, 실제 월물 코드, OHLC와 정산가 pt, 거래량·미결제 계약수 |
| futures_master | 월물별 유효기간과 거래·고시·결제일, 원화 액면, 틱과 규칙 버전 |
| cash_master / cash_daily | ISIN, 만기·쿠폰·이표 기준, 결제일과 액면 100당 clean + AI = dirty |
| benchmark_history / basket_history | 만기별 지표 ISIN과 월물별 구성 종목, 가중치 0~1, 버전 |
| funding_daily | 담보·방향·기간별 금리 %, haircut 0~1, firm 여부. 자동 집행 불가 |
| investor_daily / macro_daily | 참가자별 순매수 계약수, 거시 변수는 unit 명시 |

날짜는 YYYY-MM-DD, published_at 또는 known_at은 UTC 오프셋 포함 ISO 8601 문자열이다. 예시 `2025-01-02T17:00:00+09:00`. 미확인 시각은 제외한다. vintage_id는 수정마다 변경한다. 동일 키 충돌은 quarantine에 보관하고 먼저 수용된 행을 유지한다. 교정 전 audit의 rejected를 확인한다. 자료를 바꿀 때 다른 출처·테스트와 섞이지 않도록 새 --store를 쓴다. 정식 거래소 달력은 외부 입력이며 날짜 누락을 자동 탐지하지 않는다.

## 관측 매핑

| 기존 경로 | 의미 | 사용 제한 |
|---|---|---|
| Dashboard C4:L35 → ObservationJournal v1 | observation_id가 cycle, session_id는 앱 실행 세션, observed_at_utc는 PC 시각 | 거래소 세션과 원천 시각 미확인 |
| market_price / repo_pct / residual_ticks | 관측가 pt, RP %, 잔여 괴리 tick | 관측가 OHLC만 생성. 체결·mid·firm 미확인 |
| 2Y, 현물 ISIN, 3F·10F 실제 코드 및 양방향 5호가 | 공급자 등록 대기 | PENDING |
| source_event_at, RP·대차 확약, 공식 바스켓, 시간외 귀속 | 공급자와 월물 공시 대조 대기 | PENDING |

KST 날짜별로 VALID이고 한 분 안에 모든 초가 관측되며 동일 원천·세션·월물인 종료된 분만 complete다. 1초보다 느린 수집에서는 완전 봉 수가 매우 적을 수 있다. gap은 비거래 시간도 포함한다. 미완료 분은 OHLC가 null이다. 과거 분봉 복원과 원천 시각 추정은 하지 않는다.
