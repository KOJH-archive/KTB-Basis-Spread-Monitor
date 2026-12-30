# 관측 CSV 스키마와 분석

## 저장 계약

schema_version=1의 UTF-8 CSV입니다. 파일은 %LOCALAPPDATA%/KtbBasisAlerts/observations/YYYYMMDD.csv에 저장하며 날짜는 한국 시각 기준입니다.

앱에서 감시를 시작한 뒤 약 1초마다 Excel 한 범위를 읽습니다. 실제 시장 틱 전체를 저장하는 기능은 아닙니다. Excel 또는 UI가 지연되면 간격이 길어질 수 있습니다. 원천 시세 발생 시각을 받지 않으므로 observed_at은 PC 관측 시각입니다.

저장 기능을 켠 동안 정상 관측은 같은 값도 보존합니다. 장애·시간 외·무변동 상태는 상태 변화와 30초 간격으로 기록합니다. 행마다 쓰기 버퍼를 비우며, 정전까지 포함한 영구 디스크 동기화를 보장하지는 않습니다. 재시작 시 마지막 줄이 불완전하면 해당 줄을 제거한 뒤 이어 씁니다.

## 열 정의

| 열 | 의미 / 단위 |
|---|---|
| schema_version | 현재 1 |
| observed_at_utc | PC 관측 UTC 시각, ISO 8601 |
| observed_at_kst | 같은 시각의 UTC+09:00 표현 |
| observation_id | 감시 세션 ID와 세션 내 순번 |
| session_id | 감시 시작마다 생성하는 ID |
| source_id | 원본 파일 절대 경로의 SHA-256 앞 8바이트, 경로 원문 미저장 |
| contract | KTB3F2703 등 월물 |
| selected_model | Excel C16의 단말기 / RP 자체 선택 |
| alert_model | 앱의 대시보드 / RP 잔여 선택 |
| quality | 아래 품질 상태 |
| reason | 보류 또는 상태 사유 |
| market_price | 선물 시장가, 가격 포인트 |
| selected_fair | 선택된 이론가, 포인트 |
| selected_basis_ticks | 선택 이론가 기준 괴리, 틱 |
| spot_equivalent | 현물수익률 환산가, 포인트 |
| carry_ticks | 캐리 효과, 틱 |
| rp_fair | RP 자체 이론가, 포인트 |
| residual_ticks | 시장가−RP 이론가, 틱 |
| total_basis_ticks | 시장가−현물 환산가, 틱 |
| repo_pct | 연 RP 금리, 3.35는 3.35% |
| contracts | 현재 선물 계약 수 |
| direction | Long Basis / Short Basis |
| selected_pnl_won | 대시보드 선택 기준 수렴 손익, 원 |
| residual_pnl_won | 잔여 괴리 기준 수렴 손익, 원 |

비어 있는 숫자는 미확인 값입니다. 0과 구분해야 합니다. 선택 이론가 검증이 실패하면 selected_fair, selected_basis_ticks, selected_pnl_won을 비웁니다. 손익도 괴리·계약 수·방향과 대조하여 일치하는 값만 기록합니다.

VALID는 캐리 분해가 검증됐다는 뜻입니다. 계약 수나 선택 이론가처럼 선택적인 열은 VALID 행에서도 비어 있을 수 있습니다.

## 상태

| quality | 의미 |
|---|---|
| VALID | 세 가격과 캐리·잔여·총 괴리 관계를 검증한 관측 |
| DECOMPOSITION_UNAVAILABLE | 캐리 분해 입력이 없거나 불일치 |
| EXCEL_UNAVAILABLE | Excel 미연결·계산·편집 등으로 수신 불가 |
| TIMEOUT | UI에서 마지막 수신 후 7초 초과 |
| OUTSIDE_SESSION | 사용자 설정 시간 밖 |
| UNCHANGED | 시장가와 RP 이론가가 설정 시간 이상 무변동 |
| STOPPED | 사용자 감시 중지 |

시간 밖에서 발생한 상태는 OUTSIDE_SESSION으로 표현할 수 있습니다. UNCHANGED는 시세 지연을 확정하는 상태가 아닙니다. 실제 가격이 움직이지 않은 경우도 포함합니다.

## 차트와 재조회

파일 식별자와 월물을 분리해 표시합니다. 다른 감시 세션, 비정상 행, 5초 초과 공백, 시간이 역행한 지점은 선을 잇지 않습니다. 각 축의 같은 화면 픽셀에 여러 관측이 겹치면 최소·최대 범위를 남깁니다.

관측은 한국 날짜별로 다시 읽으며, 손상되거나 형식이 다른 행은 제외한 개수를 화면에 표시합니다. 지원하지 않는 파일 헤더에는 추가 기록을 쓰지 않습니다. 내보내기는 선택한 구간의 상태 행도 포함합니다.

실행 중 차트 메모리는 현재 한국 날짜의 최근 100,000행까지 유지합니다. 디스크 CSV는 이 메모리 한도와 별개로 보존합니다. 재시작 이후 차트에 표시할 수 있는 값은 저장된 CSV에 한정됩니다.

## pandas 예제

Python과 pandas가 있는 분석 환경에서 내보낸 파일을 읽는 예제입니다. 앱 실행에는 Python이 필요하지 않습니다.

```python
import pandas as pd

rows = pd.read_csv("KTB_observations.csv")
rows["observed_at_utc"] = pd.to_datetime(rows["observed_at_utc"], utc=True)
valid = rows.loc[rows["quality"].eq("VALID")].copy()

summary = (
    valid.groupby(["source_id", "contract", "session_id"])[
        ["carry_ticks", "residual_ticks", "total_basis_ticks"]
    ]
    .agg(["count", "mean", "min", "max", "std"])
)
summary.to_csv("KTB_summary.csv")

minute = (
    valid.set_index("observed_at_utc")
    .groupby(["source_id", "contract", "session_id"])[
        ["carry_ticks", "residual_ticks"]
    ]
    .resample("1min")
    .agg(["last", "mean", "min", "max"])
)
minute.to_csv("KTB_minute.csv")
```

평균은 관측 횟수 기준이며 공백을 채우지 않습니다. 장중 수익률이나 실행 가능한 차익을 추정할 때 거래비용·호가·조달조건과 미관측 구간을 별도로 반영해야 합니다.

## 공유

원본 경로는 CSV에 넣지 않지만 실제 포지션·손익은 포함할 수 있습니다. 기록과 내보내기 CSV를 공개 저장소에 넣기 전에 내용을 확인하세요. 이 프로젝트는 관측·로그·CSV를 Git 추적에서 제외합니다.
