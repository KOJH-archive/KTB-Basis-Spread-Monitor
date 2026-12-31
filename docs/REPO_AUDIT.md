# KTB Lab 2.0 작업 기록

2026-12-31 로컬 검사. 원본 main과 origin/main은 3204c0c255bdc5be1e8200ae322127745021b396. 시작 시 변경 없음. AGENTS.md와 별도 인수인계 MD·배포 ZIP은 발견하지 못했다. 명세서 12월 30일판을 사용했다. 공개 샘플은 읽기 전용으로 열어 9개 시트와 수식 814개를 집계했다. 모든 수식을 독립 재산출하거나 실제 단말로 검증한 결과는 아니다.

| 원본 | 확인한 기능과 경계 |
|---|---|
| Start.cmd, Start_Monitor.bat, build.ps1, test.ps1, AssemblyInfo.cs | 기존 Windows .NET 빌드와 실행. Python은 별도 프로세스 |
| ExcelFeed.cs, Monitor.cs | 열려 있는 Excel 경로 대조, C4:L35 일괄 읽기, 계산 상태, 1초 대기와 재연결, 세션·UI·로그. 미확인 계약 표시에 직전 코드가 남을 수 있으므로 주문 식별자로 사용 불가 |
| Engine.cs, Toast.cs | 옵션·저장·임계값·고저점·잔여 괴리 및 알림 |
| Observation.cs, ObservationJournal.cs, IntradayChart.cs | 분해 및 손익 검증, 무변동 판정, 장애 heartbeat, 날짜별 CSV와 차트·내보내기 |
| tests/CarryTests.cs, ObservationTests.cs | 기존 32개 전후 통과. build.ps1 성공 |
| 별도 curve-reference | research/ktb-microstructure-desk @ 2490ca2da2401ee7d4178bff3136bd0596185f28. 첫 127개 중 benchmark_roll 임시파일 교체 WinError 5 한 건, 재실행과 최종 127개 통과 |

별도 엔진 SPECS에서 3F10F DV01·MINVAR·KALMAN, 두 fly, 현선물 3종, 현물별 dual 4종을 확인했다. 기존 30초 모드와 독립 원장을 유지한다. 새 모드는 basis_engine, single_bond_hedge, curve_lab의 models, advanced, keyrisk, execution을 직접 import한다. 두 Excel 수집기를 동시에 실행하지 않는다.

## 단계별 증거와 남은 수용 조건

모든 신규 검증은 SYNTHETIC이다. P0~P6 전체 인수 완료는 보류한다.

| 단계 | 구현과 검사 | 남은 작업 |
|---|---|---|
| P0 | schema.json, store.py, bars.py, journal.py. CSV/XLSX, SHA 원본, SQLite, 시점 조회, 격리, v1 증분 복구. 최초 2개 통과 | 공급자 매핑, 정식 달력·야간 세션, 원천시각, 실제 지연·누락 계측 |
| P1 | risk.py. BPV, 반기 쿠폰·조달 proxy, zero bootstrap·KRD, 정수 탐색. 누적 4개 | 공식 결제·비정형 이표와 실물 대조, 포트폴리오 총한도·증거금 |
| P2 | daily.py. 252일 이전 표본 PCA, AR(1), 10−3 z, 정적·최소분산, 다음 시가와 정산 VM, 양쪽 롤 비용. 누적 6개 | 실제 캘린더·비용, 독립 holdout, 거래량 롤 대조, 현물 원장 |
| P3 | paper.py. 다음 합성 호가 VWAP, 취소 경합·중복·부분체결·재시작. 누적 8개 | 실제 호가 연결, 미헤지 시간·잔여 주문 자동 대사, 공유 잔량 및 포트폴리오 한도. 합성 전용 |
| P4 | demo.py, __main__.py. 독립 5시트 출력과 JSON. 원본 Excel 무수정 | 실시간 갱신 화면과 현장 사용자 검증 |
| P5 | research.py. 3·5·10 fly, Kalman, NS, 변동성 진단 | D1 현물·RP·수급, 독립 전략 비교 |
| P6 | research.py. 관측 간격과 원천 시각 검사, 5·30·60초 변화량과 일자 분할. 누적 10개 | 실제 수집 후 장중 OOS, 실제 체결 라벨. 현 v1만으로 불가 |

추가 통합·복구 포함 lab.test_lab 14개 통과. 최종 합계 173개. 합성 2024-01-01~2025-03-17 평일 316일, 금리 1,264행·선물 632행·마스터 2행, 거부 0, 평가 63일. 동일 입력 두 번 재생 일치. 보고서 SHA-256 ce7d62c75715a3b4e5102564012b6c08f69597e4442f435104f9dd3ab13651d3. 두 모형이 이 fixture에서 같은 수량으로 반올림됐다. 호가 두 건은 테스트 이벤트이며 과거 장중 이력이 아니다. 실제 RTD 실행·실제 데이터 성과 검증 미실시. LIVE_UNVERIFIED / NOT_BACKTESTED.

## 2차 개발 검증 기록

기존 14개 회귀에서 출발해 P0 16개, P1 18개, P2 20개, P3 21개, P4~P6 23개, 관측 연결·준비 양식·미헤지 대사·전일 거래량 롤 포함 27개 통과. C# 32개와 별도 연구 저장소 127개 재실행 통과. 합계 186개. Windows 빌드 성공. 1차 해시는 당시 산출물에만 적용된다. 새 합성 보고서 해시는 83d5208b70f9b6a4cb70611098285686d343363bb2c98c44cfc168e5252d855e.

| 구간 | 추가된 구현 및 검증 | 수용 한계 |
|---|---|---|
| P0 quality, intake, benchmark | 거래일 누락·공표시각, 조기 종료·야간 귀속, 전일 거래량 또는 OI 롤. 합성 120회 CSV 증분 저장 2분 봉, 누락 0, sync p50 8.79ms p95 10.74ms 최대 23.50ms | COM 읽기·네트워크 지연 측정 제외. 실제 달력과 필드 검증 필요 |
| P1 portfolio | 명시 이표·재투자·대차·자금·비용 원장, 보유·미체결·목표 수량과 한도 검사 | 공급자별 이표 예외, 정산 규칙 및 실계좌 연동 제외 |
| P2 evaluate | 합성 380일, 검증 66일, 경계 1일, 최종 60일. 정적·최소분산·Kalman, 5일 블록 재표집, 비용·꼬리손실, 해시별 원본 | 표본 분리는 코드 검증용. 실제 성과·모델 승격 없음 |
| P3 paper, bridge | 신호 재학습 없이 v1 관찰, 시세 지연·시각 차이·비용·증거금·손실·잔량 재사용 검사, 체결 상태 재구성, 미헤지 HALT | v1은 집행 불가. 호가 기반 자동 부분 배분, 미체결 후 재계획, 승인 UI는 미완료. 모의 체결은 합성 한정 |
| P4 desk | 일반 입력 5탭 독립 Excel 보고서 및 실행 명령 | 실시간 자동 갱신 GUI 미포함 |
| P5 research | 월물·버전·구성종목·종목별 RP 확인 후 proxy와 참가자별 수급 조회 | 수급·체제별 독립 전략 비교 및 실증 미완료 |
| P6 research | 연속성·firm·시간 검사, 5/30/60초 날짜 분할 및 변화량 요약 | 실측 주문 및 집행 타이밍 비교 미검증 |

실제 자료 준비는 DATA_REQUEST.md를 참조한다. 프로그램은 현재 자동 승인·자동 주문·실거래 수익률을 제공하지 않는다.

### 2차 추가 검증

위 P3·P4 미완료 항목 중 합성 호가 잔량 배분, 잔여량 재계산, 버전 확인과 로컬 HTML 검토를 추가했다. lab/partial.py와 lab/screen.py를 연결하고 첫 모의 배치에서 3F 2계약·10F 1계약, 다음 배치에서 잔여 3F 1계약을 처리했다. 별도 SQLite slices 테이블로 재생 중복을 차단한다. HTML에서 보여주는 값은 티켓 해시이며 사용자 인증이나 실주문 승인 수단이 아니다. 기존 events 원장과 slices는 서로 다른 모의 실험이다. 여러 번의 배치 간 한도 재평가와 실제 운영 GUI는 추가 작업 대상이다.

최종 28 + 32 + 127 = 187개 통과. 최신 합성 데모 bd4fa3117bbf57e70a9f5571d795a17024e1a6a3229a13472cabddfa7d264739. HTML 생성·승인값 추출·두 배치 실행을 확인했다. 브라우저 시각 검수는 미실시.

### 3차 운영·연구 확장

- lab/monitor.py와 watch, preview를 추가했다. 합성 CSV 증분·오래된 값·모델 오류·2회 갱신·정적 출력 확인. HTML 파일과 갱신 스크립트 생성까지 검사했으며 실제 Excel 연결과 브라우저 화면 검수는 미실시.
- lab/limits.py에서 slices의 누적 포지션과 비용을 복구한다. 재시작, 한도 8종, 잔량 예약, 거부 시 롤백, 서로 다른 티켓 간 손실·증거금 누적과 한도 완화 차단을 검사했다.
- lab/overlays.py와 lab/scenario.py를 추가했다. 380일 합성 자료, 7개 독립 전략, 검증·최종 평가와 3개 국면, 수급 입력 127일. 미래 수급 변경·공표 지연·월물 전환·분위수 시점·국면별 손익 합계 확인. Excel 5개 시트 재조회 성공.
- 연구 모듈 34 + 기존 C# 32 + 기존 연구 엔진 127 = 193개 통과. Windows 빌드 성공. git diff --check에서 기존 줄바꿈 변환 경고만 확인. 실제 주문 및 실측 성과 검증 범위는 이전과 같다.

[실행법과 가정](OPERATIONS.md)

## 단일 브랜치 배포 검증 (2027-01-01)

커밋 17c3a60부터 Lab 실행에 필요한 6개 모듈의 계산 루틴을 lab/engine에 포함한다. 이전 기록의 외부 체크아웃과 127개 검사는 과거 비교 자료다. 현재 이 브랜치의 독립 검사 범위는 Python 36개와 C# 32개다.

- 같은 Windows x64 PC에서 한글과 공백이 포함된 경로에 git clone --no-local --single-branch로 복제했다. 최초 실행 전에 .ktb-runtime, .venv, 이웃 curve-reference 폴더가 없는지 검사하고 PATH를 Windows 시스템 경로로 제한하고 PYTHONPATH를 비웠다.
- Start-Lab.bat preview로 첫 설치, SHA-256 대조, 패키지 import와 2회 관측 갱신을 실행했다. monitor.html 및 snapshot.html 생성을 확인했다. 기본 실행 시 첫 파일 생성 이후 한 번만 브라우저 열기를 요청하는 동작은 OS 호출을 대체해 테스트했다.
- 동일 복제본에서 Start-Lab.bat test가 68개 검사를 통과하고 KTB_Alerts.exe를 빌드했다. scenario로 비교 Excel을 생성하고 setup 재실행 시 설치된 Python을 재사용했다.
- 두 번째 새 복제본에 다운로드 캐시 4개만 복사한 뒤 네트워크 제한 환경에서 Start-Lab.bat demo로 설치와 합성 실행을 확인했다.
- 다른 물리 PC의 보안 정책, 기본 브라우저 연결, Excel 및 실제 단말 연동은 검증 대상에 포함하지 않았다.
