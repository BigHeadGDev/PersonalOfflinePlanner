# Step 09 검수 기록 · 백업과 데이터 이동

[실행 안내](../README.md) · [제품 명세](PROJECT_SPEC.md) · [작업 대응표](DEVELOPMENT_PLAN.md) · [Step 08](STEP08.md)

Step 08 H01~H06은 최종 채택됐다. Step 09 I01~I07은 구현과 자체 검증을 마쳤으며 사용자 검토를 기다린다. 검수본은 POP 0.9.0-dev, DB 형식은 v9다. 가상 데이터만 사용했다.

## 직접 확인하기

1. 기존 POP 검수본이 트레이에 있으면 완전히 종료하고 [Review.cmd](../Review.cmd)를 실행한다. 이 PC의 로컬 빌드를 우선 사용한다. 검수 데이터는 저장소의 `.dev`로 분리한다. 첫 실행 시 기존 검수 DB가 있으면 이전 직전 사본을 남기고 이전한다.
2. **설정**에서 데이터 위치와 자동 백업을 확인한다. **백업 및 복원 → 전체 백업**에서 수동 백업을 만든다. **검사 및 복원**으로 버전과 건수만 확인한 뒤 취소할 수 있다.
3. 다른 폴더나 PC의 개인 사본은 **가져오기**로 선택한다. 검사를 통과하면 내부에 별도 사본이 생긴다. 취소해도 이 사본은 보관된다. **확인하고 복원**은 현재 기록과 설정을 교체하므로 복원할 의도가 있을 때만 누른다. 실행 중인 타이머와 다른 창의 입력을 먼저 정리한다.
4. **선택 내보내기**에서 자료 종류, 기간과 항목을 고른다. **AI용 주간 요약**에서 익명 분류와 요일별 수치 포함 여부를 선택한다. 두 화면 모두 **출력 미리보기 → 파일 저장**으로 데이터 폴더 안의 `exports`에 기록한다. 파일을 자동으로 업로드하거나 외부 앱에서 열지 않는다.

## 대표 화면

제품 UI 빌드를 Microsoft Edge에서 촬영했다. 기준일은 가상 날짜인 2026-12-25이고 백업 생성 시각은 로컬 파일 생성 시각이다. 경로를 가린 뒤 PNG의 구조와 CRC를 검사했다. 각 이미지를 누르면 원본을 볼 수 있다.

| 전체 사본과 자동 보관 | 가져온 사본 검사 |
| --- | --- |
| [![백업 현황](images/transfer-main.png)](images/transfer-main.png) | [![복원 전 검사](images/transfer-check.png)](images/transfer-check.png) |
| **세션 CSV** | **메모 Markdown** |
| [![선택 및 CSV 미리보기](images/transfer-csv.png)](images/transfer-csv.png) | [![메모 미리보기](images/transfer-notes.png)](images/transfer-notes.png) |
| **AI용 로컬 요약** | **통계와 목표·회고 기간 비교** |
| [![익명 집계](images/transfer-weekly.png)](images/transfer-weekly.png) | [![일요일과 월요일 시작 구분](images/transfer-period.png)](images/transfer-period.png) |
| **차콜** | **650px 창과 글자 17px** |
| [![차콜](images/transfer-dark.png)](images/transfer-dark.png) | [![좁은 창](images/transfer-narrow.png)](images/transfer-narrow.png) |

## 작업별 결과

| 작업 | 상태 | 결과 |
| --- | --- | --- |
| I01 · LP-09-01 | 완료 | 변경 후 15초 지연 작업과 정상 종료 시 대기 작업 처리를 확인했다. 가상 날짜 15일 동안 변경 당일 중복과 변경 없는 날 생성을 차단했다. 자동 14개에서 7개로 보관량을 낮췄을 때 다음 성공 이후에만 정리했다. 수동·이전·복원 직전 사본은 유지됐다. |
| I02 · LP-09-02 | 완료 | SQLite 온라인 사본을 만들고 파일명·크기·SHA-256, 앱·DB 버전, UTC 시각을 기록한다. 완성 파일을 다시 풀고 DB 상태를 확인한 뒤 확정한다. 기존 v1과 새 v2 형식을 모두 읽었다. |
| I03 · LP-09-03 | 완료 | 절단·변조·다른 형식, DB v99, 상위 폴더 경로 및 잘못된 내부 파일명, 여유 공간 부족을 거부했다. 임시 DB만 검사하고 이전 가능 여부를 확인했다. 손상 파일을 화면에서 가져와도 원본은 유지됐다. |
| I04 · LP-09-04 | 완료 | 검사 후의 파일 바꿔치기와 DB 변경을 거부했다. 교체 실패 시 원본 보존, 교체 직후 재검사 실패 시 직전 사본 복구를 확인했다. 활성 세션 중 교체는 거부하고 실행 중에 만든 사본을 복원하면 확인된 35초만 복구 대기로 열었다. |
| I05 · LP-09-05 | 완료 | 기간·과목·개별 선택과 해제, CSV 한글·쉼표·따옴표·줄바꿈 왕복, 수식 시작 문자 보호를 확인했다. 임의로 민감·공유 제외 메모의 ID를 요청해도 Markdown에서 제외했다. 조건과 원본 변경 후 이전 미리보기로 저장할 수 없었다. |
| I06 · LP-09-06 | 완료 | 월~일 통계에서 순공 130분, 인정 90분, 계획 120분, 이행률 75%, 초과 20분, 계획 외 20분을 확인했다. 입력 자료의 명칭·메모·회고·경로·URL·날짜는 출력에 없었다. 두 CSV와 세 Markdown 모두 미리보기와 파일 바이트가 같았고 Edge의 앱 외부 요청은 0건이었다. |
| I07 · LP-09-07 | 완료 | v1~v8 가상 DB 이전 경로와 이전 전 사본을 확인했다. v7 형식 사본에서 반복 회차 예외와 민감 메모의 원문·연결을 유지했다. v8 이전 실패 시 원본 바이트를 보존했고 재시도 후 회고·기존 설정·기록을 대조했다. |

### 이동과 기간 경계

- v8 원본을 v9로 이전하고 만든 전체 사본을 빈 프로필로 가져왔다. 할 일 3건, 일정 3건, 집중 기록 4건, 메모 2건, 회고 1건을 확인했다. 교체 후 항목과 연결·학습 분류·계획 변경 이력·설정·회고·집중 기록을 원본과 비교했다. 재실행 후 메모와 변경한 자동 보관량을 다시 확인했다.
- 일요일 시작 통계는 12월 20~26일, 목표와 회고는 월요일인 12월 21~27일이었다. 이전 주 40분, 현재 주 및 선택일 2시간 10분, 이행률 75%, 300쪽 교재의 고유 완료 60쪽과 다음 61쪽을 확인했다. 기존 집계 모듈과 히트맵은 변경하지 않았다.
- 집중 CSV는 시작일 기준으로 자정 통과 세션을 원본 한 건으로 싣고 삭제·일반 카운트다운을 뺀다. 할 일은 마감일과 배치일을 확인하고 마감이 없으면 생성일도 사용한다. 메모는 수정일, 주간 회고는 선택 기간과 겹치는 주 기준이다. 과목 연결이 없는 회고에는 과목 필터를 적용하지 않는다.

## 검증 재현

Windows 11, Python 3.12.16, PyInstaller 6.22.3 환경에서 [개발 환경](../README.md)을 사용했다. 이전에 통과한 전체 제품 검사는 반복하지 않았다. 관련 Python 검사 **39개**, Ruff, TypeScript와 Vite 제품 빌드, Edge 검사를 통과했다.

```powershell
npm run build --prefix ui
$checks = @(
  'tests.test_transfer'
  'tests.test_storage'
  'tests.test_focus.FocusTests.test_backup_during_run'
  'tests.test_planner.PlannerTests.test_restore_rev_and_idempotency'
  'tests.test_schedule.ScheduleTests.test_restore_occurrences_and_undo'
  'tests.test_study.StudyTests.test_backup_and_goals'
  'tests.test_notes.NoteTests.test_backup_privacy'
  'tests.test_stats.ReviewTests.test_weeks'
  'tests.test_stats.ReviewTests.test_migration'
  'tests.test_focus.FocusTests.test_migration'
  'tests.test_schedule.ScheduleTests.test_v3'
  'tests.test_notes.NoteTests.test_v6'
  'tests.test_study.StudyTests.test_migration'
  'tests.test_planner.PlannerTests.test_previous_version'
  'tests.test_planner.PlannerTests.test_linked_cancellation_and_restore'
  'tests.test_notes.NoteTests.test_conversion_and_replay'
  'tests.test_schedule.ScheduleTests.test_occurrences'
  'tests.test_study.StudyTests.test_conflicts_and_ranges'
)
.\.venv\Scripts\python.exe -m unittest @checks
.\.venv\Scripts\python.exe -m tests.transfer_ui
```

[패키지 빌드](../scripts/package.ps1)로 로컬 실행본을 갱신했다. HTML·CSS·JS 세 파일의 해시가 새 빌드와 일치했다. `.\.venv\Scripts\python.exe -m tests.launcher`로 한글과 공백이 있는 임시 폴더에서 Review.cmd를 실행했다. 가상 v8의 이전 직전 사본 생성, v9 이전, 기존 메모 ID·본문 보존, 실사용 경로 미생성, 메인 창 표시와 하위 프로세스 종료를 확인했다.

## 보호 범위와 남은 검토

- 백업과 내보내기는 암호화되지 않는다. 전체 백업에는 민감한 메모가 포함된다. 체크섬으로 손상 여부를 확인해도 파일 출처까지 검증할 수는 없다. 신뢰하는 사본만 사용하고 디스크 고장에 대비해 다른 드라이브에도 별도로 보관한다.
- 자동 백업은 변경된 날 첫 사본을 보관한다. 이후 같은 날의 변경은 수동 백업으로 추가 보관할 수 있다. 원문을 담은 개인용 Markdown은 다른 뷰어에서 링크가 동작할 수 있다. 익명 요약도 공유 전 내용을 확인한다.
- 권한 부족·공간 부족·교체 실패·재검사 실패는 오류 주입으로 확인했다. 별도 물리 PC 간 이동, 실제 디스크 고장과 전원 차단, 외부 스프레드시트 제품별 열기 동작은 미검증이다. Edge 화면 검증과 WebView2 실행본 기동 검사는 별도로 수행했다.
- Vite의 lucide-react 모듈 지시문과 PyInstaller의 pycparser.lextab, pycparser.yacctab, tzdata 경고가 있었다. 이번 실행 검사에서 관련 오류는 없었다.
- 첫 실사용, 실제 절전 복귀, 혼합 배율·모니터 분리, 장시간 상주·트레이 메모리와 최적화 판단, 설치·업데이트·MOTW 및 배포 검증은 남아 있다. Step 10은 별도 요청 후 시작한다.
