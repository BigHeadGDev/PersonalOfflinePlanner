"""Close only the hidden test window whose child uses the exact scratch profile."""
import ctypes as ct
from ctypes import wintypes as wt
from pathlib import Path
import sys
import psutil

app = psutil.Process(int(sys.argv[1]))
scratch = Path(sys.argv[2]).resolve()
assert scratch.parent == Path(__file__).resolve().parents[1]/".lab"
assert scratch.name.startswith("side-") and (scratch/"planner.sqlite3").is_file()
assert app.name().lower() == "projectplanner.exe"
profile = str(scratch/"WebView2").lower()
assert any(profile in " ".join(p.cmdline()).lower() for p in app.children()
           if p.name().lower()=="msedgewebview2.exe")
user = ct.windll.user32
found = []
@ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
def locate(hwnd, _):
    pid = wt.DWORD()
    user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
    if pid.value == app.pid:
        title = ct.create_unicode_buffer(256)
        user.GetWindowTextW(hwnd, title, 256)
        if title.value == "Project Planner":
            found.append(hwnd)
    return True
user.EnumWindows(locate, 0)
assert len(found) == 1, len(found)
assert user.PostMessageW(wt.HWND(found[0]), 0x0010, 0, 0)
print("Reference test exit:",app.wait(30))
