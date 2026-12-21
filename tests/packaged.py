"""Run only isolated copies of this checkout's packaged POP. Never address windows by title alone."""

import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
import shutil
import socket
import tempfile
import time
import psutil

from pop.config import BASE
from pop.storage import Store, verify

user = ct.windll.user32
exe = BASE / "dist/POP/POP.exe"


def main_window(proc):
    found = []

    @ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def callback(hwnd, _):
        pid = wt.DWORD()
        user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
        if pid.value == proc.pid:
            title = ct.create_unicode_buffer(160)
            user.GetWindowTextW(hwnd, title, len(title))
            if title.value == "Personal Offline Planner":
                found.append(hwnd)
        return True

    user.EnumWindows(callback, 0)
    return found[0] if found else None


def launch(path, home, crash=False):
    env = dict(os.environ, POP_TEST_HOME=str(home), TEMP=str(home), TMP=str(home))
    proc = psutil.Popen([str(path)], cwd=str(home), env=env)
    try:
        for _ in range(120):
            assert proc.poll() is None, "launch failed"
            hwnd = main_window(proc)
            if hwnd and (home / "WebView2").exists():
                break
            time.sleep(0.1)
        assert hwnd
        time.sleep(2)
        ports = [
            c.laddr.port
            for c in proc.net_connections("tcp")
            if c.status == "LISTEN" and c.laddr.ip == "127.0.0.1"
        ]
        assert len(ports) == 1, ports
        duplicate = psutil.Popen([str(path)], cwd=str(home), env=env)
        assert duplicate.wait(8) == 0
        children = proc.children(recursive=True)
        assert children
        if crash:
            proc.kill()  # Only our just-created synthetic child, to test interrupted shutdown.
            proc.wait(10)
        else:
            assert main_window(proc) == hwnd
            assert user.PostMessageW(wt.HWND(hwnd), 0x10, 0, 0)
            assert proc.wait(18) == 0
        _, alive = psutil.wait_procs(children, timeout=12)
        assert not alive, alive
        assert (home / ".running").exists() == crash
        with socket.socket() as sock:
            sock.settimeout(1)
            assert sock.connect_ex(("127.0.0.1", ports[0])) != 0
        print("packaged", "crash" if crash else "close", "cleaned port", ports[0], flush=True)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(8)


def main():
    (BASE / ".test").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASE / ".test", prefix="버전 교체 ") as temp:
        home = Path(temp) / "격리 자료"
        db = Store(home)
        db.open()
        db.change(db.epoch, 0, text="검수 한 건", event="sample")
        db.change(db.epoch, 0, prefs=("dark", "exit"))
        db.close()
        launch(exe, home, crash=True)
        new = shutil.copytree(exe.parent, Path(temp) / "새 실행 폴더")
        launch(new / exe.name, home)
        assert verify(db.live) == 8
        assert db.state()["memo"]["body"] == "검수 한 건"
        assert db.state()["prefs"]["theme"] == "dark"
        assert not (home / "errors.log").exists()
        print("Relocated EXE retained memo and settings")


if __name__ == "__main__":
    main()
