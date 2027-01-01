# Windows 연구 모드

## Windows x64 한 번에 실행하기

1. GitHub에서 feature/ktb-quant-trading-lab-2.0 브랜치를 선택하고 Code → Download ZIP을 누른다. 쓰기 가능한 폴더에 ZIP을 완전히 푼다. Git을 사용하는 경우 [명세서](QUANT_LAB_2_SPEC.md)의 단일 clone 명령을 사용한다.
2. ECOS_API_KEY가 포함된 UTF-8 `.env` 또는 `.env.txt`를 Start-Lab.bat 옆에 두고 배치를 더블클릭한다. 첫 설치와 새 공공자료 수집에 인터넷이 필요하다. [자료원과 재실행 옵션](MARKET_DATA.md)을 확인한다.
3. 기본 브라우저에서 일별 분석 결과가 열린다. data/auto/run-*/snapshot.html을 직접 열어도 된다. 설정이 없거나 show-demo를 실행한 경우에는 3초마다 갱신되는 합성 화면이 열린다. 시연은 Ctrl+C로 종료한다. demo, scenario, kit, preview의 출력은 새 경로로 지정한다. 실제 자료는 별도 --store를 쓴다.

배치 파일은 Windows PowerShell 5.1에서 Setup-Lab.ps1을 통해 공식 Python 임베디드 배포본과 NumPy, openpyxl, et_xmlfile을 설치한다. 관리자 권한과 전역 PATH 변경은 필요 없다. Python 경로는 .ktb-runtime 내부의 잠금 파일 해시별 폴더다. 저장소에 포함한 [계산 엔진](../lab/engine/README.md)은 외부 저장소에 접근하지 않는다.

~~~powershell
.\Start-Lab.bat setup
.\Start-Lab.bat test
.\Start-Lab.bat demo data\demo01
.\Start-Lab.bat scenario data\study01
.\Start-Lab.bat preview data\screen01 --interval 3 --cycles 4
~~~

아래 Run-Lab.ps1 예시는 Start-Lab.bat으로 바꾸어 실행할 수 있다. test에는 .NET Framework의 C# 컴파일러가 필요하다. 기존 Start_Monitor.bat은 Excel과 RTD용이다. 실제 단말과 권한은 따로 준비한다.

### 네트워크 제한 환경과 복구

- 다운로드 도메인은 www.python.org와 files.pythonhosted.org다. 인터넷을 쓸 수 없는 PC에서는 동일 버전으로 설치한 PC에서 .ktb-runtime\downloads의 파일 4개를 복사해 같은 상대 경로에 둔 다음 배치를 실행한다. runtime-lock.json의 파일별 SHA-256과 일치해야 한다.
- 해시 불일치 또는 다운로드 실패 시 설치를 중단한다. 승인된 파일이나 네트워크 상태를 확인하고 재실행한다. 손상된 설치본은 실행을 종료하고 .ktb-runtime 폴더를 다른 이름으로 백업한 다음 다시 설치한다. 데이터는 data 아래에 별도로 저장된다.
- 임베디드 Python을 실행할 수 없으면 Windows x64 및 Microsoft Visual C++ x64 런타임, 사내 프로그램 실행 정책을 확인한다. 조직 정책이 차단하는 경우 승인된 경로에서 실행한다.
- 개발자가 별도 Python 환경을 쓰는 경우 requirements-lab.txt를 설치하고 python -m lab 명령을 쓴다. 배치 실행은 전용 런타임을 사용한다.

## 일별 자료

[데이터 사전](DATA_DICTIONARY.md)에 따라 새 양식에 값을 채운다. 아래 XLSX와 CSV는 대체 입력 경로다. 다른 열 이름은 --mapping으로 원래 열 이름에서 표준 열 이름으로 매핑한 JSON을 지정한다.

```powershell
.\Run-Lab.ps1 import data\inputs\daily.xlsx
.\Run-Lab.ps1 import data\inputs\yields_daily.csv
.\Run-Lab.ps1 daily data\calendar.json
```

calendar.json은 거래일순 배열이다. 각 항목은 {"date":"2025-01-02"} 형식이다. 기본 연구는 254일 이상, 2·3·5·10년 공통 표본과 KST 18시까지 공표된 자료를 요구한다. 휴장일과 만기 예외는 승인 달력으로 작성한다. 결측 시 중단한다. 결과는 data/local 아래의 daily-해시.json이다. 수수료를 생략하면 손익은 null이다.

비용 시나리오는 futures_daily와 futures_master를 추가하고 달력 각 항목에 codes 배열(3F·10F 순 실제 코드)과 그 선택을 알 수 있었던 known_at을 넣는다. 전 거래일 18시 이후 알려진 선택은 차단한다. demo의 calendar.json은 형식 예시다. --fee는 계약당 편도 원화이고 --strategy minimum_variance로 비교할 수 있다. 실거래 수익률과 공식 최종정산은 제공하지 않는다.

## 기존 관측 기록

기존 Start_Monitor.bat에서 자동 계산, 지정 파일 경로, 감시 시간과 관측 CSV 저장을 확인한다. 장중 연결·단절·복구, 계약 표시, PC 시각과 공급자 원천 시각, 호가 방향과 수량을 별도 확인한다. 아래 날짜는 실제 관측일로 바꾼다.

```powershell
.\Run-Lab.ps1 sync "$env:LOCALAPPDATA\KtbBasisAlerts\observations\20261231.csv" --date 2026-12-31
```

sync는 호출할 때마다 완결된 새 행만 SQLite로 옮기고 해당 KST 날짜의 품질과 봉을 JSON으로 쓴다. 상주 프로세스가 아니다. --cutoff에 오프셋 포함 시각을 지정하면 그 시점까지 재생한다. 원본 절단·스키마 변경·ID 충돌 시 원본을 보존하고 새 --store에 다시 적재해 대조한다. 작업 종료 후 로컬 DB와 원본 CSV, 달력·설정 및 보고서를 승인 저장소에 함께 백업한다. 복원은 새 폴더에서 수행한다.

## 2차 개발 이후 실행법

[자료 준비 안내](DATA_REQUEST.md)를 먼저 확인한다. 이전 절의 target.json 고정 파일명은 폐기했다. daily는 daily-해시.json과 해시.xlsx를 data/local 아래에 쓴다. 다른 연구와 분리하려면 모든 명령에 같은 --store 경로를 지정한다.

```powershell
.\Run-Lab.ps1 kit data\inputs02
# daily.xlsx와 calendar.csv를 채운 뒤 실행
.\Run-Lab.ps1 calendar data\inputs02\calendar.csv
.\Run-Lab.ps1 import data\inputs02\daily.xlsx
.\Run-Lab.ps1 audit data\inputs02\calendar.json
.\Run-Lab.ps1 daily data\inputs02\calendar.json
```

calendar 명령은 기존 JSON을 덮어쓰지 않는다. 현재 DB의 격리 행이 남으면 해당 원본을 정정해 새 --store로 다시 시작한다. 과거와 실제 데이터는 합성 데모 폴더와 분리한다.

- roll은 calendar.json과 --rule expiry, volume 또는 oi를 받는다. --lead 기본 3이며 마지막 3개 거래일은 만기 확인용이다. 출력된 roll-해시.json을 daily 또는 evaluate의 달력으로 사용한다. 전일 관측값만 사용한다.
- evaluate는 실제 월물 선택을 담은 달력, --fee 편도원화, --holdout YYYY-MM-DD를 요구한다. 3개 전략의 원본과 설정을 registry에 해시로 저장한다. 비교 보고서는 evaluate-해시.json이다. 마지막 구간으로 모형을 재조정하지 않는다. 5거래일 블록 재표집은 고정된 합성 시나리오 비교 절차다.
- observe는 sync와 동일한 DB에서 calendar.json, --report daily-해시.json, --cutoff 오프셋포함시각을 받는다. 금리 전용 daily에는 관찰 대상 거래일을 달력 끝에 포함한다. 비용 미입력 시 마지막 날짜는 관찰일로 예약하고 그 전날까지 감사·학습한다. 기존 관측 CSV에는 firm 호가가 없어 모든 결과가 OBSERVE다.
- basis는 date, contract, version, capital, reinvest를 넣은 JSON을 받는다. 두 금리는 %다. 반기 이표 가정의 참고가격이며 공식 결제가격으로 사용하지 않는다.
- holding과 risk의 JSON 필드명은 lab/portfolio.py의 동명 계산 함수 holding 및 exposure 인자와 일치한다. 담보와 비정형 현금흐름은 별도 대조한다.
- markouts는 observed, source_event_at, session, code, firm, bid, ask를 담은 JSON 행 배열을 읽는다. 같은 세션의 연속된 1초 기록만 계산한다. v1 CSV를 이 입력으로 변환하지 않는다.

통합 검증은 `.\Start-Lab.bat test`로 수행한다. 별도 개발 환경에서는 `python -m lab.benchmark`를 사용한다.


### 합성 부분체결 재생

새 demo 폴더의 review.html에서 모의 티켓을 검토하고 승인값을 표시한다. 아래 예시에서 승인값을 같은 보고서의 값으로 바꾼다. 기존 전체 체결 데모와 별도 저장소를 쓴다. slice1과 slice2는 실제 역사 시세가 없는 독립 테스트 입력이다.

```powershell
.\Run-Lab.ps1 slice data\review2\slice1.json --report data\review2\report.json --approval 승인값 --store data\review2\partial
.\Run-Lab.ps1 slice data\review2\slice2.json --report data\review2\report.json --approval 승인값 --store data\review2\partial
```
