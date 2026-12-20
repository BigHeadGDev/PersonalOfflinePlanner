"""Exercise missed reminders in the actual Windows host with a disposable profile."""

import os
import sys
import psutil
import tempfile
import traceback
from pathlib import Path
from uuid import uuid4

from pop.config import BASE, Profile
from pop.desktop import run
from pop.planner import Item
from pop.storage import Store
from tests.native import wait


def locked(path):
    lock = path / "WebView2" / "EBWebView" / "lockfile"
    try:
        if lock.exists():
            with lock.open("rb"):
                pass
    except PermissionError:
        return True
    return False


def inspect_window(host):
    try:
        main = host.main
        assert main.events.loaded.wait(15)
        wait(lambda: main.evaluate_js("document.querySelectorAll('.alarms .row').length===2"))
        assert host.tray.Visible
        main.evaluate_js("document.querySelector('.alarms .row button:last-child').click()")
        wait(lambda: main.evaluate_js("document.querySelectorAll('.alarms .row').length===1"))
        main.evaluate_js("document.querySelector('.alarms .row button:nth-child(2)').click()")
        wait(lambda: main.evaluate_js("!document.querySelector('.alarms')"))
        wait(lambda: host.alarm.Enabled)
        host.post(host.exit)
    except BaseException:
        traceback.print_exc()
        os._exit(2)


if __name__ == "__main__" and len(sys.argv) == 1:
    (BASE / ".test").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASE / ".test") as folder:
        path = Path(folder)
        db = Store(path)
        db.open()
        for n in range(2):
            item = Item(
                id=str(uuid4()),
                kind="task",
                title=f"가상 알림 {n}",
                start="2020-01-01T12:00",
                remind=0,
            )
            db.plan(db.epoch, 0, item=item, request=str(uuid4()))
        db.close()
        proc = psutil.Popen([sys.executable, "-m", "tests.reminders", str(path)])
        try:
            assert proc.wait(timeout=35) == 0
        except psutil.TimeoutExpired:
            proc.terminate()
            proc.wait(10)
            raise
        wait(lambda: not locked(path))
        assert not db.marker.exists()
        assert sorted(i["alarm"] for i in db.state()["items"]) == ["pending", "read"]
        assert not (path / "errors.log").exists()
        print("WebView2 + WinForms reminders, acknowledge, snooze and shutdown OK")
elif __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    assert path.parent == (BASE / ".test").resolve()
    run(Profile(path, "test"), inspect_window)
