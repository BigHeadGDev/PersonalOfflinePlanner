"""Preflight before profile initialization. Never change attachment policy."""

import ctypes as ct
import sys
import re
from .config import BASE, UI


class LaunchError(RuntimeError):
    pass


def claim():
    k = ct.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes = [ct.c_void_p, ct.c_int, ct.c_wchar_p]
    k.CreateMutexW.restype = ct.c_void_p
    k.OpenMutexW.argtypes = [ct.c_uint, ct.c_int, ct.c_wchar_p]
    k.OpenMutexW.restype = ct.c_void_p
    # The kernel releases this process-lifetime handle on exit, even after a crash.
    if not k.CreateMutexW(None, False, "BigHeadGDev.POP.Running"):
        raise LaunchError("POP 실행 상태를 등록하지 못했습니다.")
    # The wizard may still be closing when its "Run now" action starts POP.
    import time

    for _ in range(40):
        handle = k.OpenMutexW(0x100000, False, "BigHeadGDev.POP.Setup")
        if not handle:
            return
        k.CloseHandle(ct.c_void_p(handle))
        time.sleep(0.1)
    raise LaunchError("POP 설치가 진행 중입니다. 설치를 마치고 다시 실행하세요.")


def marked(path):
    try:
        with open(str(path) + ":Zone.Identifier", "rb") as f:
            for line in f.read(8192).decode("utf-8-sig", "ignore").splitlines():
                k, _, v = line.partition("=")
                if k.strip().lower() == "zoneid":
                    return v.strip() in {"3", "4"}
    except OSError:
        pass
    return False


def prepare():
    if not getattr(sys, "frozen", False):
        return
    managed = [
        BASE / "pythonnet/runtime/Python.Runtime.dll",
        BASE / "webview/lib/Microsoft.Web.WebView2.Core.dll",
        BASE / "webview/lib/Microsoft.Web.WebView2.WinForms.dll",
    ]
    required = [
        UI / "index.html",
        BASE / "assets/pop.ico",
        BASE / "clr_loader/ffi/dlls/amd64/ClrLoader.dll",
        BASE / "webview/lib/runtimes/win-x64/native/WebView2Loader.dll",
        *managed,
    ]
    if required[0].is_file():
        required.extend(
            UI / "assets" / n
            for n in re.findall(
                r"assets/([\w.-]+\.(?:js|css))", required[0].read_text(encoding="utf8")
            )
        )
    if any(not p.is_file() for p in required):
        raise LaunchError(
            "POP 구성 파일이 누락됐습니다. 설치 파일로 복구하거나 공식 ZIP 전체를 새 폴더에 풀어 주세요."
        )
    try:
        from webview.platforms import winforms
    except Exception as exc:
        if any(marked(p) for p in managed):
            raise LaunchError(
                "Windows가 인터넷 출처의 Python.Runtime.dll 또는 WebView2 DLL을 차단했을 수 있습니다. 공식 SHA256SUMS와 원본 해시를 대조하고 설치형 EXE를 사용하세요. 보안 설정과 기존 데이터는 그대로 두세요."
            ) from exc
        raise LaunchError(
            "Windows .NET Framework 4.8과 Visual C++ v14 x64 런타임을 확인하고 POP를 복구 설치하세요."
        ) from exc
    if not winforms.is_chromium:
        raise LaunchError(
            "Microsoft Edge WebView2 Evergreen Runtime(x64) 및 .NET Framework 4.8 설치 후 다시 실행하세요. https://developer.microsoft.com/microsoft-edge/webview2/"
        )
