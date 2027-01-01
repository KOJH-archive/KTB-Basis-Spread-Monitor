# KTB Basis & Spread Monitor

## KTB Quant Trading Lab 2.0 시작하기

[공공데이터 수집과 선물 일봉·분봉 입력 안내](docs/MARKET_DATA.md) · [자료별 필수 항목](docs/DATA_REQUEST.md)

Windows 10/11 x64에서 [이 브랜치의 ZIP](https://github.com/KOJH-archive/KTB-Basis-Spread-Monitor/archive/refs/heads/feature/ktb-quant-trading-lab-2.0.zip)을 풀고 다음 두 단계를 진행하세요.

1. ECOS 인증키가 있는 UTF-8 `.env` 또는 `.env.txt` 파일을 **Start-Lab.bat 옆**에 둡니다. 한 단계 위 폴더도 인식합니다. 키 파일과 수집 자료는 로컬에만 보관하세요.
2. **Start-Lab.bat**을 더블클릭합니다. Python과 필수 패키지를 프로젝트 안에 설치하고 전날까지의 공공자료를 받아 기본 브라우저에서 ECOS 일별 분석 화면을 엽니다. 최초 설치와 새 데이터 수집에는 인터넷이 필요합니다.

실거래 주문은 차단됩니다. 이 화면은 일별 참고 자료이며 실시간 선물 시세가 아닙니다. 키 파일도 ECOS 환경변수도 없을 때만 합성 시연이 열립니다. 시연 종료는 Ctrl+C입니다.

별도 연구 저장소, 시스템 Python, 관리자 권한은 필요하지 않습니다. 시연은 Excel 없이 실행됩니다. 실제 Excel·CheckExpert 관측은 아래의 기존 모니터를 사용하세요.

| 배치 명령 | 동작 |
|---|---|
| `Start-Lab.bat` | 자동 설치, 설정 감지, 일별 자료 수집 및 화면 열기 |
| `Start-Lab.bat auto --refresh` | 같은 날에도 재수집, ECOS 설정 필수 |
| `Start-Lab.bat auto --no-browser` | 일별 분석 파일만 생성하고 경로 출력 |
| `Start-Lab.bat show-demo` | 설정과 무관하게 합성 시연 실행 |
| `Start-Lab.bat setup` | 설치와 버전 확인만 수행 |
| `Start-Lab.bat test` | Python·C# 검사 및 Windows 모니터 빌드 |
| `Start-Lab.bat scenario data\study01` | 7개 전략의 합성 비교 Excel 생성 |
| `Start-Lab.bat kit data\inputs01` | 실제 자료 준비용 빈 양식 생성 |

**[KTB Quant Trading Lab 2.0 상세 개발 명세서](docs/QUANT_LAB_2_SPEC.md)** · [설치 및 실행](docs/LAB.md) · [운영 화면 및 검증](docs/OPERATIONS.md)

국채선물 RP 이론가, 현물 BPV, 커브 스프레드 및 실시간 알림을 결합한 Windows 트레이딩 분석 도구

공개 배포용 템플릿은 [templates/KTB_Example.xlsx](templates/KTB_Example.xlsx)입니다. 포지션은 예제 값으로 교체했으며, 모든 저장 계산 결과와 RTD 시세 캐시를 비웠습니다. Excel에서 열어 재계산한 뒤 사용하세요.

상세 문서는 [개발명세서](docs/DEVELOPMENT_SPEC.md)와 [개인정보 정리 내역](docs/PRIVACY_REVIEW.md)에 있습니다.

컴파일 없이 실행하려면 [Releases](https://github.com/KOJH-archive/KTB-Basis-Spread-Monitor/releases)에서 Windows ZIP을 내려받으세요. [사용법](docs/USER_GUIDE.md)에 실행 환경과 설정 절차를 정리했습니다. ZIP 전체를 해제한 뒤 Excel 템플릿과 Start.cmd를 실행합니다.

## GitHub 등록 정보

추천 저장소 이름은 `ktb-basis-spread-monitor`입니다.

GitHub About에는 다음 설명을 사용할 수 있습니다.

> Korean Treasury Bond futures analytics with RP-funded fair value, cash-bond BPV, curve hedge sizing, KRX reference-data refresh, and configurable desktop alerts.

권장 Topics는 `fixed-income`, `bond-futures`, `quantitative-finance`, `basis-trading`, `yield-curve`, `excel`, `csharp`, `windows`입니다.

## 프로젝트 개요

한국 국채 현물과 3년 국채선물의 상대가치를 계산하고, 금리 커브 거래의 헤지 수량을 산출하며, 사용자가 정한 시장 조건에 Windows 팝업을 표시합니다.

Excel은 데이터 수신과 계산을 담당하고 C# 프로그램은 열린 통합문서를 주기적으로 읽어 알림을 판단합니다. KRX와 정부 발행공고는 채권 조건을 제공하고, CheckExpert RTD는 시세를 제공합니다.

## 구현 기능

- 단말기 이론가와 RP 반영 자체 이론가 선택
- 현물 환산가, 캐리 효과 틱, 캐리 반영 이론가와 잔여 괴리의 분해 및 잔여 괴리 기준 알림
- 실제 최종결제 기준채권의 선도가격과 선도수익률 계산
- 시장가 대비 고평·저평 및 현재 선물 포지션의 괴리 수렴 손익
- KRX 웹 쿼리를 통한 월물별 기준채권 갱신
- 현물 만기일과 표면금리 조회 및 실제 이표 일정 기반 BPV
- 10−3 선물, 10−20, 10−30, 10−3 현물, 5−3−10 헤지 수량
- 목표 델타, 일드 베타, 현물 주문 단위 및 반올림 잔여 위험
- 종목별 금리 충격의 1차 예상손익
- 시세 누락 시 수기 금리와 채권 조건 입력
- 고평·저평 임계값 및 장중 저점 반등·고점 하락 알림
- 팝업 위치 저장, 소리 선택, 시간 제한, 재알림 대기시간
- 당일 관측 상태와 알림 기록의 로컬 저장
- 캐리 효과·잔여 괴리 장중 차트, 날짜별 재조회와 구간 CSV 내보내기
- 약 1초 관측 CSV와 연결 장애·무변동 상태 기록

## 실행

1. Windows에서 CheckExpert와 Excel을 실행합니다.
2. templates/KTB_Example.xlsx를 열고 계산 옵션을 자동으로 설정합니다.
3. Excel의 데이터 메뉴에서 모두 새로 고침을 실행해 공식 발행정보를 갱신합니다.
4. build.ps1로 빌드한 bin/KTB_Alerts.exe를 실행하고 파일 선택에서 통합문서를 지정합니다.
5. 조건을 설정한 뒤 설정 저장 및 적용을 누릅니다.
6. 팝업 시험 / 위치 지정으로 알림 위치와 소리를 확인하고 감시를 시작합니다.

간편 실행: 저장소 폴더의 `Start_Monitor.bat`을 더블클릭하면 예제 통합문서를 열고 빌드한 뒤 `bin/KTB_Alerts.exe`를 실행합니다.

시세와 종속 수식은 Excel에서 갱신됩니다. 웹 쿼리 갱신은 `Ctrl + Alt + F5`로 수행합니다.

## 빌드

.NET Framework C# 컴파일러가 있는 Windows에서 소스 폴더를 기준으로 실행합니다.

```powershell
.\build.ps1
.\bin\KTB_Alerts.exe
```

Windows PowerShell 또는 PowerShell에서 실행합니다. 바이너리와 사용자 설정은 Git 추적에서 제외합니다.

개발 환경은 .NET Framework 4.x, Windows Forms, Microsoft Excel 데스크톱입니다. 현재 Excel 연결 검증은 Excel 2013 환경에서 수행했습니다. CheckExpert 사용 권한과 RTD 구성은 실행 환경에서 준비해야 합니다.

## 파일 구성

| 파일 | 역할 |
|---|---|
| Engine.cs | 입력 검증, 조건 판단, 장중 상태 및 설정 저장 |
| ExcelFeed.cs | 열린 Excel 탐색과 1초 주기 데이터 수신 |
| Monitor.cs | 설정 창, 감시 상태, 기록과 실행 제어 |
| Toast.cs | 위치 지정 팝업과 시스템 알림음 |
| src/Observation.cs | 관측 스냅샷, 품질 상태와 원본 파일 식별 |
| src/ObservationJournal.cs | 날짜별 CSV 저장, 복구와 재조회 |
| src/IntradayChart.cs | 장중 그래프, 날짜·종목·구간 선택과 내보내기 |
| templates/KTB_Example.xlsx | 공개용 예제 Excel 템플릿 |
| build.ps1 | .NET Framework 빌드 |
| docs/DEVELOPMENT_SPEC.md | 계산식, 셀 계약, 상태 전이, 검증 및 확장 명세 |

설정과 기록은 `%LOCALAPPDATA%\KtbBasisAlerts`에 저장됩니다.

v0.3.0에서는 감시 시작 후 관측 CSV 저장이 기본으로 켜집니다. 장중 차트 / 기록 버튼으로 캐리와 잔여 괴리를 확인하고, 날짜·파일 식별자·월물·시간 구간을 골라 다시 볼 수 있습니다. CSV는 observations/YYYYMMDD.csv에 저장합니다. [CSV 스키마와 분석 예제](docs/OBSERVATION_DATA.md)를 참고하세요.

## 계산과 검증 범위

RP 모형은 ACT/365 단리 조달, 동일 금리 쿠폰 재투자, 전액 조달을 기본 가정으로 사용합니다. 현물 BPV는 금리 ±1bp 재평가의 중앙차분으로 계산합니다. 이표일 전후 5개 결제일의 네 현물 BPV를 독립 계산과 비교했습니다.

알림은 실제 최종 Excel 파일 연결과 임계값, 중복 방지, 재알림, 날짜 및 이론가 기준 변경, 저장 상태 복원을 검증했습니다. 장시간 운용과 환경별 소리 출력, 전체 다중 모니터 구성은 추가 검증 대상입니다.

장중 고저점과 차트는 프로그램이 감시한 구간의 관측값입니다. 시장 전체의 당일 이력과 차이가 있을 수 있습니다. CSV 시각은 PC 관측 시각입니다. 무변동 보류는 가격 변화 기반이며 원천 시세 시각을 검증하는 기능은 후속 개발 대상입니다.

v0.2.0부터 Dashboard C32/F32/H32/J32에서 현물 환산가, 캐리 효과, RP 이론가, 잔여 괴리를 나란히 표시합니다. 알림 기준에서 RP 잔여 괴리를 선택하면 대시보드 이론가 선택과 독립적으로 시장가−RP 자체 이론가를 감시합니다. 캐리는 다시 차감하지 않습니다. 구형 통합문서는 기존 대시보드 기준으로 계속 사용할 수 있고, 잔여 기준에는 새 템플릿이 필요합니다.

변경 검증은 Windows에서 `./test.ps1`로 실행할 수 있습니다.

## 향후 개발

실행 가능한 매수·매도 호가, 종목별 RP와 대차비용, 거래비용을 반영한 진입 구간을 계산하고 주문 전 위험한도, 체결 관리, 잔여 델타 관리를 연결하는 방향을 검토합니다. 현재 구현은 분석과 데스크톱 알림 단계입니다.

## 공개 저장소 준비

이 배포본은 실제 포지션을 예제 값으로 교체하고 사용자 경로와 시세 캐시를 제거했습니다. CheckExpert 공급 파일과 라이브러리의 재배포 권한은 별도로 확인해야 합니다. 소스는 저장소의 기존 MIT 라이선스를 따릅니다.

## KTB Quant Trading Lab 2.0 연구 모드

[설치와 실행](docs/LAB.md) · [검사 결과 및 미완료 항목](docs/REPO_AUDIT.md) · [데이터 사전](docs/DATA_DICTIONARY.md) · [일별 입력 양식](templates/daily.xlsx)

기존 Windows 모니터와 별도로 실행합니다. 실제 시장 검증 상태는 LIVE_UNVERIFIED / NOT_BACKTESTED입니다.

[자동 갱신 화면·모의 체결 한도·수급 및 국면별 전략 비교](docs/OPERATIONS.md)
