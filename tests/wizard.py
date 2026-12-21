"""Windows-only test fixture. Unique test AppId and shortcut paths, no production install."""

import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
from uuid import uuid4
import winreg
import zlib
import psutil

from pop.config import BASE
from pop.storage import Store
from tests.packaged import main_window, launch
from tests.native import wait
from tests.stats_ui import populate

user = c.windll.user32
gdi = c.windll.gdi32
user.SetProcessDPIAware()
out = BASE / "docs/step10"
out.mkdir(exist_ok=True)
qa = BASE / ".test" / ("setup-" + uuid4().hex[:8])
qa.mkdir(parents=True)
token = qa.name[6:]
key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\BigHeadGDev.POP.Test." + token + "_is1"
home = qa / "가상 사용자"
env = dict(
    os.environ, POP_TEST_HOME=str(home), POP_DEV_HOME=str(qa / "dev"), TEMP=str(qa), TMP=str(qa)
)
candidate = (BASE / "release" / sys.argv[1]).resolve()
assert candidate.parent == BASE / "release" and (candidate / "BUILD.json").is_file()
files = json.loads((candidate / "BUILD.json").read_bytes())["files"]
common = ["/SP-", "/NORESTART", "/SUPPRESSMSGBOXES"]
silent = common + ["/VERYSILENT"]
setup = qa / "POP-Setup-v1.0.0.exe"
old = qa / "POP-Setup-v0.9.0.exe"


def build(v):
    subprocess.run(
        [
            os.environ["ISCC"],
            "/Q",
            f"/DVersion={v}",
            f"/DTestRoot={qa}",
            f"/DTestId={token}",
            f"/DCandidate={qa}",
            f"/DPayload={candidate / 'POP'}",
            f"/DManifest={candidate / 'owned.sha256'}",
            "scripts/installer.iss",
        ],
        env=env,
        check=True,
    )


def windows(parent=0):
    result = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def collect(h, _):
        if user.IsWindowVisible(h):
            pid = w.DWORD()
            user.GetWindowThreadProcessId(h, c.byref(pid))
            if parent or pid.value in pids:
                buf = c.create_unicode_buffer(220)
                user.GetClassNameW(h, buf, 220)
                name = buf.value
                user.GetWindowTextW(h, buf, 220)
                result.append((h, name, buf.value))
        return True

    if parent:
        user.EnumChildWindows(parent, collect, 0)
    else:
        user.EnumWindows(collect, 0)
    return result


def wizard():
    global pids
    pids = {proc.pid, *[p.pid for p in proc.children(recursive=True)]}
    return next((h for h, k, _ in windows() if k == "TWizardForm"), None)


def capture(h, label):
    time.sleep(0.38)
    r = w.RECT()
    user.GetWindowRect(h, c.byref(r))
    x, y = r.right - r.left, r.bottom - r.top
    screen = user.GetDC(0)
    dc = gdi.CreateCompatibleDC(screen)
    bm = gdi.CreateCompatibleBitmap(screen, x, y)
    prev = gdi.SelectObject(dc, bm)
    assert user.PrintWindow(h, dc, 2)
    gdi.SelectObject(dc, prev)
    data = c.create_string_buffer(x * y * 4)
    header = struct.pack("<IiiHHIIiiII", 40, x, -y, 1, 32, 0, x * y * 4, 0, 0, 0, 0)
    assert gdi.GetDIBits(dc, bm, 0, y, data, header, 0) == y
    gdi.DeleteObject(bm)
    gdi.DeleteDC(dc)
    user.ReleaseDC(0, screen)
    src = data.raw
    rgb = bytearray(x * y * 3)
    for j in range(3):
        rgb[j::3] = src[2 - j :: 4]

    def chunk(k, b):
        return struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b))

    raw = b"".join(b"\0" + rgb[i : i + x * 3] for i in range(0, len(rgb), x * 3))
    (out / (label + ".png")).write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", x, y, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def button(h, s):
    return next(
        (
            a
            for a, b, t in windows(h)
            if "Button" in b and t.startswith(s) and user.IsWindowEnabled(a)
        ),
        None,
    )


def press(h, text):
    wait(lambda: button(h, text), 12)
    user.PostMessageW(button(h, text), 0xF5, 0, 0)
    time.sleep(0.55)


def toggle(h):
    box = next(a for a, b, t in windows(h) if b == "TNewCheckListBox")
    for msg in (0x201, 0x202):
        user.SendMessageW(box, msg, int(msg == 0x201), 10 + 10 * 65536)
    time.sleep(0.3)


def visual(target, mode="", do_run=True):
    global proc
    args = [setup, *common]
    if not mode:
        args.append("/DIR=" + str(target))
    proc = psutil.Popen(args, env=env)
    try:
        wait(wizard, 12)
        h = wizard()
        if not mode:
            for label in ["welcome", "directory", "tasks"]:
                wait(lambda: button(h, "다음"))
                if label == "tasks":
                    toggle(h)
                capture(h, label)
                press(h, "다음")
        capture(h, mode or "ready")
        press(h, {"update": "업데이트", "repair": "복구 설치"}.get(mode, "설치"))
        wait(lambda: button(h, "마침"), 35)
        if not do_run:
            toggle(h)
        capture(h, (mode or "setup") + "-done")
        press(h, "마침")
        assert proc.wait(20) == 0
    except Exception:
        if proc.poll() is None:
            print(
                "wizard", [(k, s[:40]) for a, k, s in windows() if k != "TApplication"], flush=True
            )
            if wizard():
                print([t for a, k, t in windows(wizard()) if "Button" in k], flush=True)
                capture(wizard(), "diagnostic")
                user.PostMessageW(wizard(), 0x10, 0, 0)
        raise


def info(name):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
        return winreg.QueryValueEx(k, name)[0]


def installed(loc):
    assert Path(info("InstallLocation")) == loc and info("DisplayVersion") == "1.0.0"
    assert (qa / "Menu/Personal Offline Planner.lnk").is_file()
    for path, digest in files.items():
        assert hashlib.sha256((loc / path).read_bytes()).hexdigest() == digest, path
    assert (loc / "owned.sha256").read_bytes() == (candidate / "owned.sha256").read_bytes()


def uninstall(loc):
    assert loc.is_relative_to(qa) and loc.resolve() == loc and Path(info("InstallLocation")) == loc
    subprocess.run([loc / "unins000.exe", *silent], check=True, env=env, timeout=60)
    wait(lambda: not (loc / "POP.exe").exists())
    assert (
        not (qa / "Menu/Personal Offline Planner.lnk").exists()
        and not (qa / "Desktop/POP.lnk").exists()
    )


def find_app(loc):
    return next(
        (
            p
            for p in psutil.process_iter(["name", "exe"], ad_value=None)
            if p.info["name"] == "POP.exe"
            and p.info["exe"]
            and Path(p.info["exe"]) == loc / "POP.exe"
        ),
        None,
    )


def close(p):
    assert user.PostMessageW(main_window(p), 0x10, 0, 0)
    wait(lambda: not p.is_running(), 20)


def run():
    print("Test ID", token, flush=True)
    build("0.9.0")
    build("1.0.0")
    Path(str(setup) + ":Zone.Identifier").write_bytes(b"[ZoneTransfer]\r\nZoneId=3\r\n")
    db = Store(home)
    db.open()
    populate(db)
    db.change(db.epoch, 0, prefs=("dark", "exit"))
    name = db.backup()
    before = db.state()
    db.close()
    saved = (db.backups / name).read_bytes()
    default = qa / "Programs/POP"
    special = qa / "새 경로" / "나의 플래너 POP"

    def preserved():
        assert (db.backups / name).read_bytes() == saved
        for k in ("records", "items", "study", "prefs", "display"):
            assert before[k] == db.state()[k], k

    try:
        subprocess.run([setup, *silent], check=True, env=env)
        installed(default)
        from pop.startup import marked

        assert marked(setup) and not marked(
            default / "_internal/pythonnet/runtime/Python.Runtime.dll"
        )
        print("marked setup, DLL not marked", flush=True)
        assert not (qa / "Desktop/POP.lnk").exists()
        print("default OK", flush=True)
        uninstall(default)
        preserved()
        visual(special)
        installed(special)
        assert (qa / "Desktop/POP.lnk").is_file()
        wait(lambda: find_app(special), 15)
        p = find_app(special)
        wait(lambda: main_window(p) and db.marker.exists(), 16)
        print("immediate run OK", flush=True)
        time.sleep(1.5)
        close(p)
        preserved()
        (special / "_internal/assets/pop.ico").unlink()
        extra = special / "unrelated.txt"
        extra.write_text("keep")
        visual(special, "repair", False)
        time.sleep(2)
        assert not find_app(special)
        installed(special)
        preserved()
        assert subprocess.run([old, *silent], env=env).returncode != 0
        assert subprocess.run([setup, *silent, "/DIR=" + str(default)], env=env).returncode != 0
        uninstall(special)
        assert extra.is_file()
        preserved()
        print("repair, unchecked, downgrade, relocation block and preservation OK", flush=True)
        subprocess.run(
            [old, *silent, "/DIR=" + str(default), "/TASKS=desktopicon"], check=True, env=env
        )
        assert info("DisplayVersion") == "0.9.0"
        visual(default, "update", False)
        installed(default)
        assert (qa / "Desktop/POP.lnk").is_file()
        preserved()
        # Entirely separate instance, DB and shortcut/installation ID.
        tray = Store(qa / "tray")
        tray.open()
        tray.close()
        bg = psutil.Popen([default / "POP.exe"], env=env | {"POP_TEST_HOME": str(tray.root)})
        try:
            wait(lambda: main_window(bg) and tray.marker.exists(), 20)
            time.sleep(2)
            hwnd = main_window(bg)
            user.PostMessageW(hwnd, 0x10, 0, 0)
            wait(lambda: not user.IsWindowVisible(hwnd))
            assert subprocess.run([setup, *silent], env=env, timeout=16).returncode != 0
            assert bg.is_running()
            print("tray install blocked", flush=True)
            same = psutil.Popen(
                [candidate / "POP/POP.exe"], env=env | {"POP_TEST_HOME": str(tray.root)}
            )
            assert same.wait(8) == 0
            wait(lambda: user.IsWindowVisible(hwnd))
            print("portable activated existing installation", flush=True)
            # A normal preferences update in this synthetic profile lets X close the test.
            tray.change(tray.epoch, 0, prefs=("light", "exit"))
            close(bg)
        finally:
            if bg.is_running():
                bg.terminate()
                bg.wait(8)
        incoming = qa / "export.popbak"
        shutil.copyfile(db.backups / name, incoming)
        from tests.test_transfer import restore

        other = Store(qa / "portable-home")
        other.open()
        restore(other, other.preflight(incoming=incoming))
        other.close()
        launch(candidate / "POP/POP.exe", other.root)
        assert other.state()["records"] == before["records"]
        launch(default / "POP.exe", home)
        preserved()
        print("upgrade, prior folder and shortcut, restart OK", flush=True)
    finally:
        for path in (default, special):
            if (path / "unins000.exe").exists():
                a = find_app(path)
                if a and main_window(a):
                    close(a)
                uninstall(path)
    preserved()
    print("Uninstalled and kept data and backups", flush=True)


if __name__ == "__main__":
    run()
