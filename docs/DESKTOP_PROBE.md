# A05 · 데스크톱 실험과 기술 결정 근거

**검사일 2026-12-21**　Windows 11 x64 빌드 26300, WebView2 159.0.4402.55, 화면 2대. 개인용 PC 한 대의 단기 결과다. [시안](../prototype/preview/index.html)은 단일 HTML, [창 실험](../probe/desktop.py)은 자동으로 닫히는 소형 Windows 프로그램이다. 두 결과물을 합친 제품 EXE나 운영 DB는 만들지 않았다.

## 환경부터 확인한 결과

- 현재 PowerShell에서 `node`는 Codex 런타임의 v24.24.0으로 해석됐다. `npm`과 `npm.cmd`는 PATH에서 발견되지 않았고 기본 Program Files의 nodejs 폴더도 확인되지 않았다. 다른 셸이나 다른 위치의 설치 유무까지 판단하지 않는다.
- 전역 PATH와 실행 정책을 바꾸지 않았다. npm 11.6.2를 POP의 `.lab/package`에 풀어 `node .lab/package/bin/npm-cli.js`로 실행했다. 프로젝트 의존성은 `prototype`에 한정했다. React·React DOM 19.3.1, TypeScript 6.0.3, Vite 8.4.4, lucide-react 1.94.0, vite-plugin-singlefile 2.3.4를 사용했다.
- Python 3.12.16을 uv 0.13.7로 격리했다. FastAPI 0.168.3, Uvicorn 0.58.0, pywebview 6.2.1, PyInstaller 6.22.3, psutil 7.2.2, Playwright 1.66.1을 사용했다. SQLite 3.53.1은 메모리 연결과 버전 조회만 확인했다.
- 기존 앱의 루프백, 데이터별 창 식별, 종료 순서와 별도 패키징 환경을 참고했다. 기존 프로그램의 설치, 소스나 데이터는 POP 실행에 필요하지 않다.

## 실측과 제한

| 항목 | 결과 | 확인 범위 |
|---|---|---|
| 주 창과 미니 창 | 통과 | 실제 WebView2 두 개가 한 Python Clock을 공유했다. 주 창에서 시작하고 미니 창에서 정지하니 각각 1차 12.017초, 2차 12.012초로 일치했다. 실행 중 1초마다 표시를 보정하고 창 간 변경은 BroadcastChannel로 조회를 촉발했다. |
| 항상 위·창 복원 | 통과 범위 한정 | WinForms TopMost가 활성 상태였다. 화면 내 위치 (64, 84)를 실험 폴더에 기록하고 EXE 재실행 후 일치했다. 전체 화면 앱과의 우선순위, 사용자 드래그·크기 기억은 미확인이다. |
| 트레이·완전 종료 | 자동 검사 통과 | 최소화 후 주 창이 숨고 NotifyIcon이 활성 상태였다. 메뉴의 실제 복귀·종료 핸들러를 PerformClick으로 호출했다. 두 번 모두 EXE 종료 코드 0, 관측된 잔여 자식 0, 사용 포트 연결 종료를 확인했다. 실제 마우스 클릭·알림 전달은 미확인이다. |
| 단일 실행 | 통과 | 세션 범위의 전용 명명 이벤트 `Local\PersonalOfflinePlanner.A05.lab`로 두 번째 EXE가 기존 창에 활성화 요청 후 종료했다. 실제 제품은 데이터별 구분과 준비 중 요청 처리가 필요하다. |
| 타이머 | 단기 통과 | QueryUnbiasedInterruptTime에서 경과를 계산하고 화면 갱신 수에 의존하지 않았다. 30초 실행 → 2초 정지 → 30초 실행 결과 60.001초, 정지 구간을 뺀 perf_counter 60.000713초와 차이 약 0.29ms였다. 별도 EXE 실험에서 UI 호출을 포함한 12초 비교 차이는 11.21 / 11.02ms였다. 절대 정확도나 장시간 드리프트의 보증은 아니다. |
| 절전·복귀 | 모의만 통과 | 깨어 있던 시간과 GetTickCount64의 차이가 1초를 초과하면 마지막 확인량에서 검토 대기로 전환했다. 12초 집중 + 7초 정지 + 13초 집중 후 3,600초 간격을 주입해 25초가 유지되고 재시작 명령이 무시됨을 확인했다. 실제 절전·최대 절전·시각 변경·강제 종료 후 복구는 미검증이다. |
| 모니터·배율 | 부분 통과 | 두 실제 화면의 작업 영역은 2560×1392와 2560×1032였다. 미니 창을 둘째 화면 (2620, 419)으로 옮기고 원위치로 돌렸다. 두 곳 모두 96 DPI, devicePixelRatio 1이었다. 음수 좌표·150% 크기·화면 제거 후 범위 제한은 함수 입력으로만 확인했다. 실제 혼합 DPI·케이블 탈착은 미검증이다. |
| 최소 패키징 | 통과 | windowed · onedir 구성 71개 파일 37,569,607바이트(35.8 MiB), 그중 EXE 7,167,158바이트. WebView2가 설치된 이 PC에서 두 차례 실행했다. 다른 PC, WebView2 미설치, 서명, 재배포 조건은 미확인이다. |
| Project Planner 동시 실행 | 격리 검사 통과 | 기본 포트 47821을 실험기가 확보할 수 없어 건드리지 않았다. POP는 127.0.0.1의 OS 할당 포트와 별도 프로필·이벤트를 썼다. 별도 빈 PLANNER_HOME에서 Project Planner 1.2.0을 51396, POP를 60560으로 실행했다. POP의 중복 실행 복원과 종료 후에도 참조 테스트 앱이 살아 있고 TCP 연결이 가능했다. 참조 테스트 창만 정상 종료했다(코드 0). 기존 작업 원장과 사용자 프로필은 검증에 쓰지 않았다. |

### 대기·실행 부하

EXE 두 번의 결과를 순서대로 표시했다. 앱 내부 계측 시작부터 두 WebView의 시험 페이지 확인까지 각각 2.343초, 1.544초였다. 이 값은 사용자 클릭부터의 전체 시작 시간과 다를 수 있다.

| 상태 | 구간 | CPU 한 코어 기준 | 부모 RSS(MiB) | 프로세스 8개 RSS 합(MiB) |
|---|---|---|---|---|
| 두 창 대기 | 각 12초 | 0.65% / 0.78% | 129.6 / 129.4 | 514.3 / 516.7 |
| 집중 중 | 각 12초 | 2.60% / 3.12% | 130.7 / 130.5 | 518.1 / 522.2 |
| 두 창 숨김·트레이 | 각 8초 | 4.67% / 1.17% | 131.3 / 131.1 | 532.5 / 536.1 |

CPU는 시작·종료 양쪽에서 잡힌 프로세스의 사용자·커널 시간 증가분을 경과 시간으로 나눴다. 브라우저 자식과 공유 페이지를 포함하므로 RSS 합은 전용 물리 메모리와 다르다. 트레이 첫 구간의 편차가 크고 창 숨김만으로 메모리가 줄지 않았다. 실제 공부 환경에서 수 시간 반복 후 전용 메모리·전력과 누수를 따로 측정해야 한다.

초기 소스 실험은 두 창이 정지 중에도 0.5초마다 요청했다. 5초 표본에서 한 코어 기준 11.82%가 나와 정지 중 조회를 없앴다. 이후 EXE 측정은 실행 형식·안정화 시간·구간도 달라졌으므로 개선 폭 전체를 조회 주기 차이로 단정하지 않는다.

### 실패와 수정

- 일반 셸에서 npm 부재, 격리 환경의 기본 캐시 쓰기·외부 DNS·Vite 경로 확인 제한이 있었다. 도구·캐시 위치를 POP 내부로 정하고 필요한 명령만 승인된 실행 환경에서 진행했다.
- 첫 동시 실행 시 숨긴 참조 창을 일반 MainWindowHandle로 찾을 수 없었다. 임시 폴더 아래 WebView2 프로필이 일치하는 자식과 테스트 PID를 대조해 해당 창만 정상 종료했다. 재검사는 전용 폴더 생성, 프로세스 생존과 TCP 연결을 기준으로 통과했다.
- 빌드에서 Lucide의 use client 지시문 경고와 PyInstaller의 pycparser 렉서·파서 테이블 및 tzdata 탐색 경고가 있었다. 실험 앱의 실행 경로는 통과했다. 시간대를 다룰 제품 빌드에서 시간대 자료 포함과 깨끗한 PC를 별도로 검증해야 한다.
- 브라우저 시안에서 짧은 주간 블록의 제목이 잘리고 현재 시각선이 글자를 가렸다. 내부 간격과 표시선을 조정하고 Enter 키 표기도 한 줄로 고쳤다.

## UI 검증

Edge 임시 브라우저 컨텍스트에서 네트워크를 끄고 단일 파일을 열었다. 페이지 스크립트 오류와 HTTP(S) 요청은 0건이었다. 타입 검사와 빌드, NCS 14+6, 외출 이동과 취소, 빠른 메모·종료 후 상세·검색, 메모 재시도, 긴 제목·겹침 두 건, 빈 화면·연속 Enter, 별도 팝업의 정지·재개·만료·마치기까지 확인했다. 타이머 만료는 시안 전용 건너뛰기로 재현했다.

1440×960의 두 테마, 620×900과 330×205 등 [16개 렌더링](GALLERY.html)을 저장했다. 1280×720, 980×760, 800×720, 620×800, 420×780에서 각 7개 화면의 본문 가로 넘침 검사 35건을 통과했다. 주·월간 그리드 안쪽은 가로 스크롤을 허용한다. 자동 검사는 실제 IME·스크린리더·장시간 가독성까지 보장하지 않는다.

## 재현

루트에서 실행한다. UI를 보기만 할 때는 아래 도구가 필요 없다. UI 빌드는 [README](../README.md)를 따른다. 이 PC의 npm을 다시 쓸 때는 아래처럼 자식 셸 범위에서만 캐시를 지정한다.

```powershell
$env:npm_config_cache = "$PWD\.lab\npm-cache"
node .lab/package/bin/npm-cli.js run build --prefix prototype
```

새 환경에서는 Python 3.12, uv, WebView2와 Edge가 필요하다. 아래 첫 두 uv 명령은 실험용 가상 환경을 새로 준비할 때만 쓴다.

```powershell
$env:UV_CACHE_DIR = "$PWD\.lab\uv-cache"
uv venv --python 3.12 .lab/venv
uv pip install --python .lab/venv/Scripts/python.exe -r probe/requirements.txt
$py = ".\.lab\venv\Scripts\python.exe"
& $py probe/ui_check.py
& $py probe/clock_check.py
& $py probe/desktop.py
```

패키징은 새 빌드 경로에서 아래 옵션을 사용했다. 실험 중에만 검색 경로를 Windows 시스템 폴더와 전용 가상 환경으로 제한했다. 동일 이름의 기존 출력이 있다면 별도로 보존한다. EXE는 주 창과 미니 창을 잠시 보여 준 뒤 스스로 닫힌다. 파일 하나만 떼어 실행하지 않는다.

```powershell
$env:PYINSTALLER_CONFIG_DIR = "$PWD\.lab\pyi"
& $py -m PyInstaller --windowed --onedir --name POP-A05 --workpath .lab/work --specpath .lab --distpath .lab/bin --log-level WARN --hidden-import uvicorn.loops.asyncio --hidden-import uvicorn.protocols.http.h11_impl --hidden-import uvicorn.lifespan.on probe/desktop.py
& $py probe/check_package.py
```

`.lab/packaged/run-1.json`과 `run-2.json`에 계측값을 남긴다. [동시 실행 도구](../probe/coexist.ps1)는 전용 데이터 경로와 종료 옵션을 지원하는 별도 참조 EXE를 명시할 때만 사용한다. POP의 기본 검증에 필수인 도구가 아니다.

## A06 권고

시안과 실험을 바탕으로 **React + TypeScript + Vite / Python 3.12 + FastAPI + Uvicorn + SQLite / pywebview + WebView2 + WinForms / PyInstaller onedir**를 한 구성으로 채택할 것을 권한다. FastAPI는 단일 프로세스 안에서 동작하고 루프백 소켓을 먼저 확보한다. 실험의 임의 경로·Origin 검사·전용 헤더는 최소 실험 설계다. 제품의 요청 검증과 접근 범위, 데이터별 잠금 및 종료 시 저장 대기 처리는 B04~B07에서 설계·검증한다.

미니 창은 필요할 때 생성하고 대기 중 폴링을 피한다. 실제 환경의 절전 복구, 혼합 배율, 장시간 트레이 자원 사용에서 해결되지 않는 문제가 확인될 때만 관련 부분의 대안을 검토한다. 이번 단계에서 전체 앱을 두 스택으로 만들지 않았다.
