"""Check the double-click entry point from a disposable, self-contained review folder."""

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import psutil

from pop.config import BASE
from pop import planner, schedule, focus, study, notes, review
from pop.storage import Store, connection, initialize, upgrade, verify
from tests.packaged import main_window, user, wt


def run():
    (BASE / ".test").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASE / ".test", prefix="검수 시작 ") as folder:
        root = Path(folder)
        shutil.copy2(BASE / "Review.cmd", root / "Review.cmd")
        build = shutil.copytree(BASE / "dist" / "POP", root / "dist" / "POP")
        dev = root / ".dev"
        db = Store(dev)
        dev.mkdir()
        with connection(db.live, create=True) as sql, sql:
            initialize(sql)
            upgrade(sql)
            planner.install(sql)
            schedule.install(sql, "2026-12-20")
            focus.install(sql)
            study.install(sql)
            sql.execute("UPDATE preferences SET close_action='exit'")
            sql.execute("UPDATE memo SET body='Step 08 가상 메모',revision=4")
            notes.install(sql)
            schedule.install_origins(sql)
            review.install(sql)
            sql.execute("UPDATE display SET body='{}'")
            old = dict(sql.execute("SELECT * FROM memo").fetchone())
        assert verify(db.live, allow_old=True) == 8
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
            assert verify(db.live) == 9
            assert db.state()["memo"] == old
            (migrated,) = db.state()["items"]
            assert migrated["value"]["id"] == old["id"] and migrated["value"]["body"] == old["body"]
            (name,) = db.list_backups()
            assert name.endswith("-migration.popbak")
            assert db.preflight(name)["schema"] == 8
            assert db.state()["display"]["autoKeep"] == 14
            assert not (dev / "errors.log").exists()
            print(
                "Review.cmd opened .dev only, backed up v8 and migrated to v9, preserved memo, exited cleanly."
            )
        finally:
            if proc.is_running():
                proc.terminate()
                proc.wait(8)


if __name__ == "__main__":
    run()
