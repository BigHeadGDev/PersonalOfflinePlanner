# Third-party notices

[POP의 MIT 라이선스](LICENSE)는 BigHeadGDev가 작성한 부분에 적용된다. 외부 구성요소는 각자의 저작권과 라이선스를 유지한다. 이 문서는 v1.0.0 Windows x64 후보의 소스와 배포 파일을 기준으로 한다. 저장소에는 설치된 패키지, 컴파일된 UI, 실행 파일과 WebView2 런타임을 포함하지 않는다.

## 제품 및 시안

| 구성요소 | 확인 버전 | 라이선스와 고지 |
|---|---|---|
| React / React DOM / Scheduler | 19.3.1 / 19.3.1 / 0.28.0 | MIT. 사본과 주요 부분에 저작권 및 허가문 유지 |
| [Lucide React](https://lucide.dev/license) | 1.94.0 | ISC. 아이콘을 사용한 화면도 포함하여 아래 고지를 유지한다. Feather에서 파생된 아이콘은 원본 MIT 고지도 유지한다. |
| FastAPI / pythonnet | 0.168.3 / 3.2.1 | MIT. 저작권 및 허가문 유지 |
| Uvicorn / pywebview | 0.58.0 / 6.2.1 | BSD-3-Clause. 소스와 바이너리 배포 시 저작권·조건·면책문을 보존하고 승인 없는 보증 표현을 피한다. |
| Python / [SQLite](https://www.sqlite.org/copyright.html) | 3.12.16 / 3.53.1 | Python 런타임은 PSF 및 포함 구성요소 조건을 확인한다. SQLite 핵심 코드는 퍼블릭 도메인이다. |
| WebView2 / WinForms | Windows 호스트 | 설치된 환경을 사용한다. Microsoft 구성요소를 묶을 때는 해당 SDK와 런타임의 재배포 조건을 별도 확인한다. |

시스템 글꼴은 CSS에서 이름으로 참조한다. 글꼴 파일은 포함하지 않는다. POP 앱 아이콘은 [생성 스크립트](scripts/icon.ps1), 풍경은 [제품 SVG 코드](ui/src/identity.tsx)를 참조한다.

## 빌드 및 검증 도구

- Vite 8.4.4와 vite-plugin-singlefile 2.3.4는 MIT, psutil 7.2.2는 BSD-3-Clause다. TypeScript 6.0.3과 Playwright 1.66.1은 Apache-2.0이다. 도구 자체를 재배포할 경우 해당 라이선스와 고지문, 변경 표시 등 적용 조건을 확인한다.
- [PyInstaller 6.22.3](https://pyinstaller.org/en/stable/license.html)은 GPL-2.0-or-later와 부트로더 예외를 제공한다. 예외는 결합한 실행 파일에 포함된 부트로더와 관련 파일에 적용된다. 도구 자체나 수정본을 배포할 때는 별도 조건을 확인한다.
- [제품 잠금 파일](ui/package-lock.json)과 [시안 잠금 파일](prototype/package-lock.json)에는 MPL-2.0 등 전이 의존성도 있다. 빌드 도구와 최종 배포물에 실제 포함되는 코드를 구분한다.

## Windows x64 배포 구성

- [라이선스 원문](licenses/)에 별도 고지를 제공한다. [Python](licenses/Python/)은 CPython과 bzip2, Expat, libffi, XZ, mpdecimal, OpenSSL, SQLite, zlib 고지를 포함한다. Python 3.12.16 독립 빌드와 같은 구성의 고지를 사용한다. 빌드 입력만으로 모든 정적 링크의 버전을 보증하지 않는다.
- [Python 패키지](licenses/Python-Packages/) 고지는 배포에 사용하는 고정 버전별 원문이다. ClrLoader와 Python.Runtime은 각각 clr_loader와 pythonnet에 해당한다. proxy_tools 0.1.0은 패키지 표기와 별도로 소스의 BSD 고지를 보존한다. [Rust와 빌드 런타임](licenses/Runtime/)에 pydantic_core 2.50.5의 의존 구성요소와 PyInstaller 원문을 보수적으로 포함한다.
- [프런트엔드](licenses/Frontend/)에는 React, React DOM, Scheduler, Lucide와 Feather, Vite의 모듈 로더, pywebview의 domJSON 0.1.2가 포함된다. domJSON 소스 헤더는 Copyright (c) 2013 Alex Zaslavsky이며 2014 고지도 함께 제공한다.
- [WebView2 SDK 1.0.3856.49](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3856.49)의 Core와 WinForms 및 pywebview가 경로를 확인하는 세 플랫폼 로더에 [BSD 원문](licenses/WebView2/LICENSE.txt)과 [NOTICE](licenses/WebView2/NOTICE.txt)를 제공한다. 실제 앱은 x64 전용이다. WebView2 Evergreen과 Visual C++ v14 런타임은 별도 설치한다.
- 설치 스크립트는 Project Planner v1.4.2의 [MIT 고지](licenses/ProjectPlanner-MIT.txt)를 유지한다. 설치 프로그램은 Inno Setup 6으로 생성한다. Copyright (C) 1997-2026 Jordan Russell. Portions Copyright (C) 2000-2026 Martijn Laan. https://jrsoftware.org/
- 앱과 표준 라이브러리를 묶은 실행 파일에 PyInstaller의 원본 부트로더 예외를 사용한다. 개발용 도구 자체, Node.js, 다른 프로젝트의 실행 파일과 사용자 프로필은 포함하지 않는다.

## 배포 시 확인

1. 최종 onedir 폴더와 UI 번들에서 Python 표준 라이브러리, 전이 패키지, 네이티브 DLL, WebView2 SDK·로더와 런타임 포함 여부를 대조한다.
2. 실제 포함 버전의 라이선스 원문, 저작권, 면책, NOTICE 및 수정 표시를 수집한다. 소스 제공 조건이 있는 파일의 포함 여부와 제공 방법을 검토하고 고지 파일을 배포물에서도 읽을 수 있게 한다.
3. Python.Runtime.dll과 기타 DLL의 출처 및 재배포 조건, 브라우저 다운로드 후 탐색기 압축 해제와 Mark of the Web 환경의 첫 실행을 검증한다. [개발 계획](docs/DEVELOPMENT_PLAN.md)의 J04·J06을 따른다.

## 설치 패키지에서 확인한 라이선스 원문

### React, React DOM, Scheduler

```text
MIT License

Copyright (c) Meta Platforms, Inc. and affiliates.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### Lucide React and Feather

```text
ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### fastapi

```text
The MIT License (MIT)

Copyright (c) 2018 Sebastián Ramírez

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

### pythonnet

```text
MIT License

Copyright (c) 2006-2021 the contributors of the Python.NET project

Permission is hereby granted, free of charge, to any person obtaining a
copy of this software and associated documentation files (the "Software"),
to deal in the Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, sublicense,
and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included
in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS
OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.
```

### uvicorn

```text
Copyright © 2017-present, [Encode OSS Ltd](https://www.encode.io/).
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.

* Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.

* Neither the name of the copyright holder nor the names of its
  contributors may be used to endorse or promote products derived from
  this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

### pywebview

```text
BSD 3-Clause License

Copyright (c) 2014-2017, Roman Sirokov
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.

* Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.

* Neither the name of the copyright holder nor the names of its
  contributors may be used to endorse or promote products derived from
  this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
