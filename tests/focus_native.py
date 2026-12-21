"""Measure the five Step 05 states with the Step 02 process-tree sampler."""

import os
import sys
from uuid import uuid4
from pop.focus import Command, Options
import tempfile
import time
import traceback
from pathlib import Path

from pop.config import BASE, Profile
from pop.desktop import run
from pop.storage import Store
from tests.native import wait, measure
from tests.reminders import locked


def hook(host):
    from System import Action

    def invoke(fn):
        host.main.native.Invoke(Action(fn))

    main = host.main

    def click(win, sel):
        win.evaluate_js(f"document.querySelector('{sel}').click()")

    def shows(win, sel, text):
        wait(
            lambda: win.evaluate_js(
                f"document.querySelector('{sel}')?.innerText.includes('{text}')"
            )
        )

    try:
        assert main.events.loaded.wait(15)
        shows(main, ".quickTimer", "바로 집중")
        assert not host.mini
        measure("main")
        invoke(lambda: main.native.Close())
        wait(lambda: not main.native.Visible)
        measure("tray")
        invoke(host.restore)
        click(main, ".quickTimer .primary")
        shows(main, ".quickTimer", "일시정지")
        wait(lambda: host.pacer.Enabled)
        measure("focus")
        invoke(lambda: main.native.Close())
        wait(lambda: not main.native.Visible)
        wait(lambda: main.evaluate_js("!!window.popHidden"))
        frozen = main.evaluate_js("document.querySelector('.quickClock').innerText")
        measure("tray-focus")
        assert main.evaluate_js("document.querySelector('.quickClock').innerText") == frozen
        invoke(host.tray_focus)
        wait(lambda: "정지" in str(host.tray.Text))
        invoke(host.restore)
        shows(main, ".quickTimer", "재개")
        invoke(host.create_mini)
        wait(lambda: host.mini is not None)
        mini = host.mini
        wait(lambda: mini.evaluate_js("!!window.popPrepare"))
        shows(mini, ".miniClock", "재개")
        assert mini.native.TopMost
        click(mini, ".controls .primary")
        shows(main, ".quickTimer", "일시정지")
        measure("main-mini-focus")
        invoke(host.exit)
        shows(main, ".studio", "일시정지")
        assert not host.quitting
        click(mini, ".controls button:last-child")
        shows(main, ".focusDialog", "기록 저장")
        click(main, ".focusDialog footer button:nth-last-child(2)")
        wait(lambda: not main.evaluate_js("!!document.querySelector('.focusDialog')"))
        time.sleep(0.4)
        invoke(host.exit)
    except Exception:
        traceback.print_exc()
        print(main.evaluate_js("document.body.innerText.slice(0,220)"), flush=True)
        os._exit(2)


def expiry(host):
    from System import Action

    main = host.main

    def invoke(fn):
        main.native.Invoke(Action(fn))

    try:
        assert main.events.loaded.wait(15)
        wait(lambda: main.evaluate_js("!!document.querySelector('.quickTimer .primary')"))
        main.evaluate_js("document.querySelector('.quickTimer .primary').click()")
        wait(lambda: host.pacer.Enabled)
        invoke(lambda: main.native.Close())
        started = time.monotonic()
        wait(lambda: "결과 입력" in str(host.tray.Text), 75)
        assert not main.native.Visible and not host.pacer.Enabled
        print("tray expiry after", round(time.monotonic() - started, 1), "seconds", flush=True)
        invoke(host.restore)
        wait(lambda: main.evaluate_js("!!document.querySelector('.focusDialog')"))
        main.evaluate_js("document.querySelector('.focusDialog footer button:last-child').click()")
        wait(lambda: not main.evaluate_js("!!document.querySelector('.focusDialog')"))
        time.sleep(0.4)
        invoke(host.exit)
    except Exception:
        traceback.print_exc()
        os._exit(2)


if __name__ == "__main__":
    (BASE / ".test").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASE / ".test") as folder:
        path = Path(folder)
        timed = "--expiry" in sys.argv
        if timed:
            setup = Store(path)
            setup.open()
            setup.control(
                setup.epoch,
                0,
                str(uuid4()),
                Command(
                    action="options", options=Options(mode="countdown", countdown=1, muted=True)
                ),
            )
            setup.close()
        run(Profile(path, "test"), expiry if timed else hook)
        wait(lambda: not locked(path))
        assert not (path / "errors.log").exists()
        store = Store(path)
        records = store.state()["records"]
        assert len(records) == 1
        ms = sum(i["ms"] for i in records[0]["spans"])
        assert ms == 60000 if timed else 36000 <= ms < 60000
        print("recorded ms", ms)
        print("single session and interval timing across hidden window, tray, mini and exit OK")
