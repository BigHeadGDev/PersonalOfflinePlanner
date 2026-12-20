# Personal Offline Planner · POP

Windows에서 공부와 생활 계획, 실제 수행 기록을 로컬에 관리하는 개인용 앱입니다. **Step 02 · 앱 기반과 로컬 저장**을 구현했습니다. 현재 제품에서는 메모 한 건으로 저장·다중 창·백업·복구를 검수합니다. 일정, 실제 집중 타이머와 공부 진도는 후속 단계에 추가합니다.

[검수 실행](Review.cmd) · [검증 결과와 실측](docs/STEP02.md) · [제품 명세](docs/PROJECT_SPEC.md) · [개발 계획과 69개 작업](docs/DEVELOPMENT_PLAN.md) · [채택한 UI 시안](prototype/preview/index.html)

## Windows에서 검수하기

파일 탐색기에서 루트의 **`Review.cmd`** 를 더블클릭하세요. Microsoft Edge WebView2가 설치된 Windows x64 환경에서 동작합니다. 이 작업 공간에는 검수용 실행본이 준비돼 있습니다. 서버나 npm을 따로 실행할 필요가 없습니다.

1. 제목 옆에 **개발용**이 표시되는지 확인하고 메모를 입력합니다. 약 0.5초 후 ‘저장됨’으로 바뀝니다. Ctrl+S로 즉시 저장할 수도 있습니다.
2. ‘미니 창 열기’를 누르고 같은 메모를 편집합니다. 미니 창에서 변경한 내용은 메인 창에도 반영됩니다. 저장 실패 시 초안을 유지한 상태로 재시도합니다. 충돌 시 최신본과 내 초안을 확인하고 선택합니다.
3. ‘수동 백업’을 누르고 메모를 바꾼 뒤 ‘백업 및 복원’에서 이전 시점을 선택합니다. 확인 후 복원하며 바꾸기 직전 상태도 사본으로 남깁니다.
4. X를 누르면 기본적으로 트레이로 숨습니다. 트레이 아이콘 더블클릭 또는 `Review.cmd` 재실행으로 복귀합니다. 최소화는 작업 표시줄로 보냅니다. **설정 → 완전 종료** 또는 트레이 메뉴로 종료하고 다시 열어 확인합니다.

![Step 02 제품 화면](docs/step02/home.png)

[차콜](docs/step02/dark.png) · [좁은 창](docs/step02/narrow.png) · [미니 창](docs/step02/mini.png) · [설정](docs/step02/settings.png) · [백업](docs/step02/backups.png) · [저장 실패](docs/step02/retry.png) · [편집 충돌](docs/step02/conflict.png)

### 실행 경로와 데이터 분리

| 구분 | 진입점 | 데이터 위치 |
|---|---|---|
| 권장 검수 | `Review.cmd`가 `dist\POP\POP.exe --dev` 실행. EXE가 없으면 전용 Python과 빌드된 UI 사용 | 프로젝트 루트의 `.dev\` |
| 소스 개발 | `.\.venv\Scripts\python.exe desktop.py` | 기본 `.dev\`, 별도 `POP_DEV_HOME`으로 변경 가능 |
| 격리 테스트 | `tests/`의 전용 실행 모듈 | `.test\` 아래 생성한 임시 폴더. 실행 파일 검사에는 절대 경로의 `POP_TEST_HOME` 사용 |
| 사용자 기본값 | 인수 없이 패키지 EXE를 직접 실행 | `%LOCALAPPDATA%\POP` |

이번 검수에서는 `Review.cmd`를 사용하세요. 설정에서 현재 경로를 확인하고 열 수 있습니다. 데이터 폴더의 `pop.sqlite3`, `backups\*.popbak`, `windows.json`, `.running`, `WebView2\`, `errors.log`는 UI 파일과 별도입니다. 전체 앱을 옮길 때는 onedir의 EXE와 `_internal`을 함께 유지하세요. 백업에는 메모와 설정이 포함됩니다. 같은 드라이브의 로컬 사본만으로 디스크 손실에는 대비할 수 없습니다.

## 개발 환경

- `ui/`에 제품 React·TypeScript·Vite, `pop/`에 Python·FastAPI·SQLite·Windows 창 관리, `desktop.py`에 진입점이 있습니다.
- `assets/`는 네이티브 아이콘, `scripts/`는 로컬 빌드, `tests/`는 격리 검사, `docs/`는 명세·계획·검증 기록입니다.
- `prototype/`, `probe/`와 Step 01 캡처는 비교 기준입니다. 제품 빌드·실행에서 불러오지 않습니다.
- WebView2가 설치된 Windows와 Python 3.12, Node.js 및 npm을 준비합니다. 실행에는 인터넷이 필요 없습니다. 새 환경에서 의존성을 구할 때만 다운로드가 필요합니다.

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements-dev.txt
npm ci --prefix ui --ignore-scripts
npm run build --prefix ui
.\.venv\Scripts\python.exe desktop.py
```

이 PC에는 npm 전역 명령이 없어 `node .lab/package/bin/npm-cli.js run build --prefix ui`로 빌드했습니다. 기존 검수용 EXE가 있으면 `Review.cmd`는 EXE를 우선합니다. UI를 수정했다면 소스 진입점에서 먼저 확인합니다. 로컬 묶음은 UI 빌드 후 `.\scripts\package.ps1`로 생성합니다. 이전 출력이 있다면 별도 보관한 뒤 진행합니다. [검사 명령과 오프라인 복구](docs/STEP02.md)를 참고하세요.

## Step 01 비교 기준

아래 조작은 보존한 시안에서만 동작합니다. [단일 HTML](prototype/preview/index.html) · [화면 갤러리](docs/GALLERY.html) · [당시 기술 실험](docs/DESKTOP_PROBE.md)

파일 탐색기에서 `prototype/preview/index.html`을 Edge 또는 Chrome으로 엽니다. 파일 하나에 화면, 아이콘, 스타일과 예시가 포함돼 있어 서버나 설치가 필요 없습니다. 가상 기준일은 **2026년 12월 16일 수요일 09:15**입니다. 날짜와 약속까지 남은 시간은 예시 시각에 고정되며, 집중 타이머는 실제로 흐릅니다. 모든 입력은 메모리에만 남습니다. 새로고침과 시나리오 전환은 입력을 초기화합니다. 개인 기록은 넣지 마세요.

![오늘 화면의 아이보리와 차콜 테마](docs/screens/comparison.png)

### 시안 3분 체험

왼쪽 아래 **시안 둘러보기** 또는 입력창 밖에서 **?**를 누릅니다. 좁은 창에서는 왼쪽 위 메뉴를 먼저 엽니다. 처음 열리는 오늘 화면은 이미 계획한 하루를 보여 줍니다.

1. **NCS 20문제**를 고릅니다. 미리 채운 제목으로 ‘추가하고 배치 → 시간표에 배치 → 집중 시작’을 누릅니다. 일찍 마치거나 ‘시안에서 25분 경과’를 눌러 만료를 재현합니다. ‘마치기’에서 14를 입력하고 ‘저장하고 내일 이어서’를 선택합니다. 다음 날 09시의 15번부터 이어서 6문제를 기록하면 할 일 한 개가 완료됩니다.
2. **오후 외출**에서 14시 치과 약속과 15~17시 외출을 확인합니다. ‘외출 추가 및 적용’을 누르면 영어와 전공이 각각 17시와 18시로 이동합니다. ‘재배치 취소’로 돌아갑니다.
3. **계획 없이 집중**을 고르고 ‘바로 집중 → 빠른 메모 → 메모 저장 → 마치기’를 누릅니다. 과목과 기록 제목을 정해 저장하고 기록 행을 열면 메모도 보입니다. 메모 화면에서 본문을 검색해 보세요.

**미니 창**을 누르면 앱 안에 작은 조작창이 뜹니다. 오른쪽 위 ‘별도 창으로 분리’ 아이콘을 누르면 브라우저 팝업에서도 동일한 시간을 제어할 수 있습니다. 팝업이 차단되면 앱 안의 창을 계속 사용합니다. 항상 위, 트레이, 절전 처리는 별도 Windows 실험 범위입니다.

**예외 상태**에서 빈 화면, 긴 제목과 일정 겹침, 메모 저장 실패를 재현할 수 있습니다. 저장 실패 시 첫 저장을 누른 다음 초안을 확인하고 다시 시도합니다. 기본 시안으로 돌아가려면 같은 메뉴의 초기화를 선택합니다.

| 키 | 동작 |
|---|---|
| N / A | 할 일 / 일정 추가 |
| F / M | 바로 집중 또는 기존 집중 열기 / 빠른 메모 |
| Enter / Ctrl+Enter | 할 일 빠른 입력 저장 / 메모 저장 |
| Space / Esc | 본문에 포커스가 있을 때 정지·재개 / 대화상자·앱 안 미니 창 닫기 |
| ? | 시안 둘러보기 |
