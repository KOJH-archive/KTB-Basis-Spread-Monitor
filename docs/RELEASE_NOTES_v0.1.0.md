# v0.1.0 — Windows portable preview

국채선물 차익거래 Excel 템플릿과 데스크톱 알림 프로그램의 첫 Windows 실행 패키지입니다.

## 포함 파일

- bin/KTB_Alerts.exe
- templates/KTB_Example.xlsx
- Start.cmd
- 사용법, README, 개발명세서, 개인정보 정리 내역 및 MIT 라이선스
- SHA256SUMS.txt

전체 압축 해제 후 사용법에 따라 Excel을 열고 Start.cmd를 실행하세요.

Windows와 .NET Framework 4.8 권장, Excel 데스크톱이 필요합니다. 실시간 데이터는 사용자의 CheckExpert RTD 연동을 사용합니다.

실제 포지션은 예제 값으로 교체했으며, 사용자 경로와 Excel 저장 시세 캐시를 제거했습니다. 실행파일에는 기본 템플릿의 상대 경로를 사용했습니다.

소스 빌드, 템플릿 Excel 열기와 예제 손익, 배포 폴더의 기본 템플릿 경로 및 프로그램 창 생성, ZIP 무결성을 확인했습니다. 신규 PC와 다양한 Excel·모니터 환경의 실시간 장시간 운용은 아직 검증하지 않았습니다. 코드 서명은 적용하지 않았습니다.
