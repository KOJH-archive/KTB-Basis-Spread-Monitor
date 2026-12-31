# 운영 화면과 독립 전략 비교

저장소 루트 PowerShell에서 실행한다. demo, preview, scenario는 매번 새 폴더를 쓴다. 결과는 로컬 data 아래에만 둔다.

## 1. 자동 갱신

```powershell
.\Run-Lab.ps1 preview data\preview01 --interval 3
```

출력 경로의 monitor.html을 브라우저로 연다. Ctrl+C로 중지한다. preview는 두 가지 테스트 가격을 번갈아 보여주는 합성 모드다. --cycles 2를 추가하면 두 번 갱신한 후 정지하고 snapshot.html에 정적 예시를 남긴다.

기존 관측 CSV가 있는 환경에서는 아래처럼 실행한다. 파일명은 해당 달력과 daily가 생성한 보고서로 맞춘다.

```powershell
.\Run-Lab.ps1 watch data\inputs\calendar.json --report data\local\daily-해시.json --journal "$env:LOCALAPPDATA\KtbBasisAlerts\observations" --store data\monitor-local --interval 3
```

- 일별 학습은 먼저 한 번 실행한다. watch는 Excel을 열지 않는다. 기존 모니터의 CSV 저장이 필요하다. 폴더를 주면 KST 기준 YYYYMMDD.csv로 전환한다. 한 파일도 지정할 수 있다. 모니터 전용 DB 하나에 한 원천만 연결한다.
- 1~60초 간격으로 새 행을 동기화한다. 달력 및 모델 변경 시 파일을 다시 읽고 달력 해시, 세션, 전일 모델, 월물을 대조한다. 휴장·입력 오류 또는 3초 초과 관측에서 이전 가격을 표시하지 않는다. 화면 파일 갱신 중단 시 브라우저는 갱신 간격 3회분 + 2초 뒤 다음 새로고침에서 값을 숨긴다. 자바스크립트가 필요하다.
- 일별 방향은 기존 모델의 10−3 평균회귀 방향이다. DV01은 표준채 근사치다. v1 원천 및 firm 호가 미확인으로 주문은 항상 차단한다.

## 2. 부분체결 사이의 한도 검사

기존 slice 명령에 선택적으로 --limits data\limits-tight.json을 붙인다. 예시 파일 내용은 아래와 같다.

```json
{"available":450000,"loss_limit":50000,"max_seconds":2,"kill":false}
```

기존 승인 정책을 완화할 수 없다. 금액은 원화, gross·net·unhedged는 원/bp, lots는 절대 계약 수 합, max_seconds는 초다. loss_today는 기존 모의 원장 외부에서 발생한 손실의 양수 금액이다. 별도 파일은 그 호출에만 적용되므로 매번 최신 파일을 지정한다.

동일 SQLite의 slices 전체에서 수량과 현금흐름, 수수료, 결정가 대비 비용을 복원한다. 현재 양방향 중간가격으로 재평가해 일손실과 증거금, 체결 전·후·잔량 포함 위험, 미헤지 시간을 검사한다. 다른 미완료 티켓이 있으면 차단한다. 한도 위반 시 해당 배치의 소비 호가와 체결 기입을 함께 롤백한다. 동일 배치 재생은 저장된 결과만 반환한다. risk 항목에서 before, current, including_remaining을 확인한다.

하나의 저장소는 한 거래일·한 월물 쌍의 합성 포트폴리오다. 월물 또는 날짜 전환은 자동 이월하지 않는다. 별도 전체 체결 실험(events)과 합산하지 않는다. 티켓 수량은 추가 주문량이다. 실제 보유·청산·증거금과 연결되지 않는다.

## 3. 비교 연구

```powershell
.\Run-Lab.ps1 scenario data\study01
.\Run-Lab.ps1 evaluate data\inputs\calendar.json --fee 500 --holdout 2025-01-02 --participant 외국인
```

첫 명령은 독립 합성 예시다. 두 번째 명령의 날짜·비용·참가자명은 예시이며 실제 자료에서 사전 지정한다. 참가자명을 빼면 기본 3개와 regime만 평가한다. 산출물은 비교 Excel, 요약 JSON, 전략별 registry JSON이다. 비용은 편도 계약당 원화다.

| 전략 | 고정한 연구 가설 |
|---|---|
| target / minimum_variance / kalman | 동일 일별 평균회귀 방향과 각각의 헤지 수량 |
| flow | 10F와 3F 각각 당일 순매수 ÷ 전일 미결제약정. 10F 비율이 더 크면 10F 매수·3F 매도, 작으면 반대 |
| flow_filter | 수급과 평균회귀 방향이 일치할 때만 target 보유 |
| regime | 최근 20일 스프레드 변화의 표준편차가 이전 창들의 75분위수를 넘으면 목표 0 |
| combined | 수급 일치와 고변동 제외를 동시에 적용 |

수급은 DAY·contract 범위로 제한하고 18시까지 공개된 버전을 쓴다. 월물 전환, 미공표, 전일 OI 누락·0이면 해당 수급 전략은 목표 0으로 전환하며 기존 포지션 청산 비용도 반영한다. 검증 또는 최종 평가에 유효 수급이 전혀 없으면 비교에서 차단한다. 일부만 있으면 PARTIAL_COVERAGE로 표시한다. 표본이 적으면 전략 우열을 판정할 수 없다.

합성 예시는 380일 중 검증 66일, 경계 제외 1일, 최종 평가 60일이다. 각각 독립 포지션과 원장을 쓰고, 평가일 직전 판단에 따라 국면을 구분한다. 경계일은 점수에서 제외하며 포지션은 이어진다. 국면별 손익은 원장 귀속 분석이고 국면별 낙폭은 해당 국면 일자만 연결한 수치다. vs_target은 동일 구간의 기준 전략 대비 순손익 차이다. 실전 성과는 NOT_BACKTESTED다.

## 4. 실제 일별 금리로 화면 재생

```powershell
.\Run-Lab.ps1 history data\browser-check\ECOS-817Y002.csv --store data\browser-check --cycles 8 --interval 5
```

실행 중 출력 폴더의 monitor.html을 연다. 종료 후에는 snapshot.html에서 마지막 기준일을 조회한다. 원본 입력은 Git 제외 로컬 파일로 UTF-8 CSV의 date,2Y,3Y,5Y,10Y 열이며 날짜 오름차순·중복 없음·금리 % 단위다. 이전 공통 관측 252개와 재생할 일수만큼 행이 필요하다. 이 경로는 일별 입력의 공표시각을 추론하지 않는다. 표시 전용이며 실시간 관측 원장, 주문 및 성과 평가에 편입하지 않는다.

2027-01-01 브라우저 검수 기록. 로컬 ECOS 817Y002 캐시의 공통 만기 1,286행 중 끝 260행 사용. 2026-05-20~06-01의 8개 관측을 5초 간격으로 재생했다. 05-20 43.8bp, 05-22 39.2bp, 06-01 38.4bp와 직전 대비 +4.7bp를 확인했다. 중단 후 수치 숨김, 유효 세션 부재 시 시세 공란과 주문 차단, 2열 카드 배치 및 정적 화면을 브라우저로 확인했다. 실제 RTD 세션과 실시간 원천 자료는 없어 LIVE_UNVERIFIED다. 테스트는 Lab 35개, Windows 32개, 별도 엔진 127개 통과.
