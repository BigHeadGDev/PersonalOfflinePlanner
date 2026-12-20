"""Check the double-click entry point from a disposable, self-contained review folder."""

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import psutil

from pop.config import BASE
from pop.storage import Store
from tests.packaged import main_window, user, wt


def run():
    (BASE / ".test").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASE / ".test", prefix="검수 시작 ") as folder:
        root = Path(folder)
        shutil.copy2(BASE / "Review.cmd", root / "Review.cmd")
        build = shutil.copytree(BASE / "dist" / "POP", root / "dist" / "POP")
        dev = root / ".dev"
        db = Store(dev)
        db.open()
        db.change(db.epoch, 0, prefs=("light", "exit"))
        db.close()
        sandbox = root / "isolated"
        sandbox.mkdir()
        env = dict(os.environ, LOCALAPPDATA=str(sandbox), TEMP=folder, TMP=folder)
        subprocess.run(
            [os.environ["ComSpec"], "/d", "/c", "Review.cmd"],
            cwd=root,
            env=env,
            timeout=10,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        proc = None
        for _ in range(80):
            for p in psutil.process_iter(["name"]):
                if p.info["name"] == "POP.exe" and Path(p.exe()) == build / "POP.exe":
                    proc = p
            if proc:
                break
            time.sleep(0.1)
        assert proc is not None
        try:
            for _ in range(100):
                if main_window(proc) and db.marker.exists():
                    break
                time.sleep(0.1)
            assert main_window(proc) and db.marker.exists()
            assert not (sandbox / "POP").exists()
            time.sleep(2)
            children = proc.children(recursive=True)
            assert user.PostMessageW(wt.HWND(main_window(proc)), 0x10, 0, 0)
            assert proc.wait(16) in (None, 0)
            assert not psutil.wait_procs(children, timeout=8)[1]
            assert not db.marker.exists()
            print("Review.cmd opened .dev only, exited cleanly.")
        finally:
            if proc.is_running():
                proc.terminate()
                proc.wait(8)


if __name__ == "__main__":
    run()
