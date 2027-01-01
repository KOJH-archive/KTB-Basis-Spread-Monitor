# 국채 연구용 데이터 수집과 검증

프로젝트 폴더에서 PowerShell로 실행한다. 과거 일봉만으로 금리 연구를 시작한다. 이 문서의 경로는 로컬 예시이며 원자료와 키는 Git에서 제외한다. 다른 PC에서는 키 파일을 별도로 놓고 재수집한다. 예시 명령의 출력 디렉터리는 매번 새 이름을 사용한다.

## 다른 PC에서 자동 실행하기

Windows x64에서 브랜치 ZIP을 푼 뒤 **Start-Lab.bat과 같은 폴더에 UTF-8 .env 또는 .env.txt를 넣고 배치를 더블클릭**한다. 프로젝트 폴더의 .env, .env.txt, 상위 폴더의 .env, .env.txt 순서로 처음 찾은 파일 하나를 읽는다. 여러 프로젝트가 섞인 PC라면 프로젝트 안에 전용 파일을 둔다. 파일을 Git에 추가하거나 다른 사람에게 보내지 않는다.

- ECOS_API_KEY는 일별 화면에 필요하다. FRED_API_KEY와 FSC_API_KEY는 선택 사항이다. 자동 실행은 이 세 변수만 읽는다. 파일이 있는데 필수 키가 누락되거나 조회가 실패하면 오류로 멈춘다. 파일과 ECOS 환경변수가 모두 없을 때 더블클릭하면 합성 시연이 열린다.
- 한국 시간 전날까지 ECOS 금리·환율과 지수, FRED는 2012년부터, 미국 국채는 2017년부터 조회한다. 금융위는 호출량을 고려해 최근 7개 달력일을 조회한다. 대량 자료는 수분이 걸릴 수 있다. 다른 기간은 아래 fetch로 지정한다. KRX와 KIS는 월물·권한을 확인한 뒤 개별 실행한다.
- ECOS의 2·3·5·10년 공통 관측일이 최소 253개여야 한다. 가장 최근의 공통 날짜를 평가일로 쓰고 직전 252개 자료로 계산한다. 나머지 자료원의 누락이나 실패는 화면과 report.json에 표시한다. 조회 성공 건수는 금리·지수는 날짜 합집합, 금융위는 전체 행 수다. 기준일이 서로 다를 수 있다.
- data/auto/batches에는 원본, 변환본과 해시가 저장된다. 같은 기간을 다시 실행하면 파일 해시가 일치하는 완료 묶음을 재사용한다. 날짜가 바뀌면 새 기간 전체를 받아 이전 결과와 구분한다. 장기간 사용 시 디스크 사용량과 공급자별 호출 한도를 확인한다.
- data/auto/run-*/snapshot.html은 일별 참고 화면이다. report.json에서 출처별 batch 폴더명과 상태를 찾는다. 수집 단계에서 공개시각과 버전을 추정하지 않는다. 전략 DB 반영은 2절을 따른다. 이 경로는 실시간 모니터와 주문을 시작하지 않는다.

| 명령 | 동작 |
|---|---|
| `Start-Lab.bat auto` | 설정이 없으면 오류로 종료하고 시연 전환을 막는다 |
| `Start-Lab.bat auto --refresh` | 같은 날짜에도 기존 파일을 유지하면서 새로 받는다 |
| `Start-Lab.bat auto --no-browser` | 브라우저 실행 없이 분석 결과와 경로를 만든다 |
| `Start-Lab.bat auto --env-file "D:\Private Files\.env.txt"` | 자동 탐색 대신 지정 파일을 읽는다 |
| `Start-Lab.bat show-demo` | 합성 자료로만 실행한다 |

## 1. 공공자료 수동 수집

`--env-file ../.env.txt`는 사용자가 지정한 파일에서 필요한 서비스의 변수들만 읽는다. 표준 형식은 한 줄에 변수명=값이다. 기존 프로세스 환경변수가 우선한다. ECOS와 FRED는 서비스명 주석 바로 다음 줄에 주석으로 저장된 키도 인식하므로 전용 파일 사용을 권장한다. 터미널에 값 자체를 입력하거나 API 응답 원본을 공유하지 않는다.

```powershell
.\Start-Lab.bat kit data/input01
.\Start-Lab.bat fetch data/kr01 --kind ecos --env-file ../.env.txt --start 2012-01-01 --end 2026-12-31
.\Start-Lab.bat history data/kr01/history.csv --store data/view01 --cycles 1
.\Start-Lab.bat fetch data/index01 --kind indices --env-file ../.env.txt --start 2012-01-01 --end 2026-12-31
.\Start-Lab.bat fetch data/us01 --kind treasury --start 2017-01-01 --end 2026-12-31
.\Start-Lab.bat fetch data/fred01 --kind fred --env-file ../.env.txt --start 2012-01-01 --end 2026-12-31
foreach ($k in 'fsc-loan','fsc-issue','fsc-pay') {
  .\Start-Lab.bat fetch "data/$k-01" --kind $k --env-file ../.env.txt --start 2026-06-01 --end 2026-06-05
  if ($LASTEXITCODE) { break }
}
```

| 공급처와 변수 | 수집 내용과 해석 |
|---|---|
| [한국은행 ECOS](https://ecos.bok.or.kr/api/) ECOS_API_KEY | 817Y002 국고 1·2·3·5·10·20·30·50년, KOFR, CD91, 콜. 722Y001 기준금리, 731Y001 원/미국달러 매매기준율. 802Y001 주가지수는 indices로 별도 수집. sample은 항목당 최대 10건 점검용 |
| [미 재무부](https://home.treasury.gov/interest-rates-data-csv-archive/) | 인증 없이 미국 국채 2·5·10·30년, 연도별 CSV 원본 |
| [FRED](https://fred.stlouisfed.org/docs/api/fred/series_observations.html) FRED_API_KEY | DFF, SOFR, DEXKOUS. ECOS 환율과 별도 시계열로 유지. 미국 날짜에 한국 장 마감 시각을 붙이지 않는다 |
| [금융위 발행·지급](https://www.data.go.kr/data/15043421/openapi.do) 및 [채권대차](https://www.data.go.kr/data/15124889/openapi.do) FSC_API_KEY | 발행은 basDt, 지급은 piamPayDt, 대차는 basDt 기준. 일자별 페이지를 모두 조회하므로 허용량에 맞춰 기간을 분할한다. all.csv는 전체, candidates.csv는 이름에 국고 또는 국채가 들어간 후보. ISIN과 채권 종류를 확인하고 분리채와 일반 이표채를 구분한다. 대차 체결·상환·잔고는 참고 수급 지표로만 쓴다 |

manifest.json에서 원본별 SHA-256과 UTC 수신 시각, 상태, 결측치를 확인한다. INCOMPLETE는 중단된 요청으로 폐기 대상이다. NO_DATA나 0건은 해당 조회에서 자료가 없었다는 뜻이다. 휴장이나 잔액 0을 뜻하지 않는다. 오류 시 권한, 기간과 페이지별 응답을 확인하고 새 폴더로 다시 실행한다. rates.csv는 전체 날짜 합집합이고 history.csv는 2·3·5·10년이 모두 있는 날만 남긴다. 기준금리는 비거래일을 포함한다. 현물 금리를 선물 정산가로 변환하거나 빈 값을 보간하지 않는다.

## 2. 과거 공개 시각 확인

이번 수집에서 4개 금리 공통 구간은 2021-03-10부터 2026-12-31까지 1,431개 관측일이다. 2년의 이른 구간을 연장하려면 같은 산출 기준의 과거 자료와 출처를 확보한다. 자체 CSV는 date,2Y,3Y,5Y,10Y 순서로 금리 3.25%를 숫자 3.25로 넣는다. `fetch data/vendor01 --kind wide --config data/vendor.csv`로 변환할 수 있다.

원본과 동일 버전이 당시 공개되었다는 증거가 있어야 전략에 사용한다. 스냅샷 수신 시각과 FRED realtime_start만으로 과거 공개 시각을 정할 수 없다. availability-template.csv를 다른 파일로 복사한다. trade_date와 series는 유지한다. 확인된 행에만 published_at(오프셋 포함 실제 사용 가능 시각), vintage_id(버전), evidence(발표 기록 경로·공고 번호 등)를 함께 채운다. 수정치는 새 묶음에 별도 버전으로 보관한다. 미확인 세 칸은 모두 비워 둔다.

```powershell
.\Start-Lab.bat fetch data/review01 --kind release --config data/kr01/rates.csv --availability data/verified.csv --source ECOS
.\Start-Lab.bat import data/review01/yields_daily.csv --store data/research01
.\Start-Lab.bat import data/review01/macro_daily.csv --store data/research01
```

검증된 행이 있는 표만 생성된다. PARTIAL이면 unreleased.csv에 빠진 날짜·항목이 있다. 한국 18시 이후 자료는 당일 의사결정에 쓸 수 없다. 별도로 수집한 거시 변수는 저장만 하며 기존 국면 전략은 10년과 3년 금리 차의 변동성을 사용한다. 각 import 결과의 rejected, errors, duplicate를 확인한다. 다른 평가기관·합성 데이터는 별도 store로 분리한다.


## 3. 선물과 현물 자료를 준비하는 순서

가장 먼저 같은 기간의 달력, 월물 마스터, 월물별 일봉을 요청한다. 가능하면 2021-03-10부터 수집하고 우선 롤이 포함된 한 달로 형식을 확인한다. 252일 학습을 쓰는 독립 평가는 최소 375거래일이 필요하다. [필드별 정의와 기간](DATA_REQUEST.md)을 함께 본다.

1. calendar.csv에 거래일별 3F·10F 실월물 코드, 매핑을 알게 된 시각, DAY와 NIGHT 구간별 개폐 시각, 공지 시각과 버전을 넣는다. 휴장일은 제외하고 단축장과 야간 귀속 거래일을 반영한다. 날짜는 YYYY-MM-DD, 시각은 2025-01-02T09:00:00+09:00 형태다. 합성 예시의 시각을 복사하지 않는다.
2. futures_master.csv에 상품, 월물 코드, 최초·최종 거래일, 최종가격 결정일과 결제일, 액면 원화, 틱 크기와 틱 가치, 규정 버전, 유효기간, 공지 시각, 출처를 넣는다. 종료된 월물도 포함한다. 코드는 Excel에서 텍스트로 보관한다.
3. [KRX 선물 일별매매정보](https://openapi.krx.co.kr/contents/OPP/USES/service/OPPUSES005_S2.cmd?BO_ID=ilaVYOabbaicHbKTsqga) 이용 승인과 KRX_AUTH_KEY가 있으면 아래 명령으로 정규장 자료를 조회한다. calendar.json의 codes 순서는 3F, 10F다. 롤 구간은 해당 날짜에 `"extra_codes":{"3F":["이전월물코드"],"10F":["이전월물코드"]}`를 추가해 양쪽 월물을 확보한다. pending_futures.csv의 ISU_CD 매칭과 정산가, 거래량, 미결제약정을 거래소 원본과 비교한다. availability-template.csv의 series는 개별 월물 코드다. 키가 없다면 HTS나 공급사에서 같은 항목을 내려받아 futures_daily.csv에 작성한다. 연속선물, 정산가 대용 종가, 상품 합계는 제외한다.

```powershell
.\Start-Lab.bat calendar data/input01/calendar.csv
.\Start-Lab.bat import data/input01/futures_master.csv --store data/research01
.\Start-Lab.bat fetch data/krx01 --kind krx --config data/input01/calendar.json --env-file ../.env.txt
.\Start-Lab.bat fetch data/confirmed01 --kind release --source KRX --config data/krx01/pending_futures.csv --availability data/krx-verified.csv
.\Start-Lab.bat import data/confirmed01/futures_daily.csv --store data/research01
.\Start-Lab.bat audit data/input01/calendar.json --store data/research01
```

수동 입력은 완성한 CSV를 각각 import하거나 daily.xlsx에 시트별로 넣고 한 번에 import한다. audit에서 missing_tenors, missing_contract_days, quarantine을 확인한다. 거래일 자체의 누락은 공급사 캘린더와 대조한다.

| 추가 분석 | 필요한 자료 |
|---|---|
| 수급 비교 | investor_daily의 DAY, scope=contract, 실월물별·주체별 매수·매도·순매수 계약 수와 발표 시각. 순매수는 매수에서 매도를 뺀 값. 전일 월물 OI도 필요 |
| 현선물 베이시스 | cash_master의 ISIN·발행일·만기·쿠폰·지급주기·일수 규칙과 지급 일정, cash_daily의 결제일·액면 100당 clean과 경과이자 및 dirty·YTM, benchmark_history의 시기별 지표채와 basket_history의 월물별 구성 종목·가중치·공지 버전 |
| 조달과 비용 | funding_daily의 담보·기간·방향별 레포 및 대차 금리, 헤어컷 비율, 확정 여부와 시각. 계약당 편도 수수료, 호가 잔량, 지연, 실제 체결 기록은 별도로 확보. KOFR나 대차 잔액만으로 실행 가격을 정하지 않는다 |

## 4. 분봉은 선택 사항

[KRX 데이터 상품](https://data.krx.co.kr/contents/MDC/DATA/datasale/index.cmd?prodType=FF&viewNm=dataProdList) 또는 증권사에 국채 3년·10년 실월물의 과거 1분 체결봉, 제공 기간, 주야간 구분, 시간 라벨, 분당 거래량, 정정 이력과 연구 저장 권한을 확인한다. [한국투자증권 공식 예제](https://github.com/koreainvestment/open-trading-api/blob/main/examples_llm/domestic_futureoption/inquire_time_fuopchartprice/inquire_time_fuopchartprice.py)의 국채선물 지원 범위는 별도 확인이 필요하다.

KIS_ACCESS_TOKEN, KIS_APP_KEY, KIS_APP_SECRET이 있고 국채 지원을 확인한 경우에만 kis.example.json을 복사해 ktb_verified를 true로 바꾸고 실제 시장 코드, 상품, 종목, 기준일·시각, 고객 구분을 넣는다. 아래 첫 명령은 단일 페이지를 조회한다. 각 요청에 새 폴더를 쓴다. 일자 전체 수집을 보장하지 않는다.

```powershell
.\Start-Lab.bat fetch data/kis01 --kind kis --config data/kis.json --env-file ../.env.txt
.\Start-Lab.bat minutes data/input01/futures_1m.csv --config data/input01/calendar.json --store data/research01
```

두 명령 사이에 pending_minutes.csv 또는 공급사 파일을 futures_1m.csv 양식으로 변환한다. vendor_time이 봉 시작인지 종료인지 확인해 bar_start 포함, bar_end 미포함의 정확한 60초로 변환한다. vendor_time 열은 제출 양식에서 뺀다. 누적 거래량이면 세션 초기값과 리셋을 검증한 뒤 차분한다. 세션, 거래일, 실제 계약 코드, 포인트 OHLC, 양의 정수 거래량, price_kind=trade, source와 실제 사용 가능 시각 available_at을 기록한다. 시각을 입증할 수 없으면 원본만 보관한다.

한 번에 한 세션 또는 한 달씩 저장한다. 동일 출처·월물·시작 시각에 값이 충돌하면 해당 파일 전체가 롤백된다. DB의 minute_bars와 minutes-*.json에서 파일 단위 중복·미관측 분 수를 확인한다. 파일에 전혀 등장하지 않은 월물은 별도로 대조한다. 무체결과 수신 누락을 자동으로 구분하지 않는다. 이 자료로 호가·체결 순서·슬리피지·실행 손익을 복원하지 않는다.
