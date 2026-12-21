"""Measure only a disposable POP process tree; do not touch desktop settings."""

import os
import sys
import time
import traceback
from tempfile import TemporaryDirectory
from pathlib import Path

from pop.config import BASE, Profile
from pop.desktop import run
from pop.storage import Store
from tests.native import measure, wait


def exercise(host):
    from System import Action

    w = host.main

    def invoke(fn):
        w.native.Invoke(Action(fn))

    def click(sel):
        w.evaluate_js(f"document.querySelector('{sel}').click()")

    def nav(page):
        w.evaluate_js(
            f"[...document.querySelectorAll('nav button')].find(e=>e.innerText.includes('{page}')||e.title==='{page}').click()"
        )

    def hide():
        invoke(lambda: w.native.Close())
        wait(lambda: not w.native.Visible)

    def restore():
        t = time.perf_counter()
        invoke(host.restore)
        wait(lambda: w.native.Visible and w.evaluate_js("!!window.popRefresh && !window.popHidden"))
        return round((time.perf_counter() - t) * 1000)

    try:
        assert w.events.loaded.wait(20)
        wait(lambda: w.evaluate_js("!!document.querySelector('.quickTimer .primary')"))
        measure("main")
        hide()
        measure("tray")
        invoke(
            lambda: print(
                "suspended", w.native.browser.webview.CoreWebView2.IsSuspended, flush=True
            )
        )
        print("restore ms", restore(), flush=True)
        click(".quickTimer .primary")
        wait(lambda: host.pacer.Enabled)
        measure("focus")
        hide()
        measure("tray-focus")
        print("restore focus ms", restore(), flush=True)
        invoke(host.create_mini)
        wait(lambda: host.mini and host.mini.evaluate_js("!!window.popPrepare"))
        measure("main-mini-focus")
        invoke(lambda: host.mini.native.Close())
        wait(lambda: not host.mini)
        invoke(host.tray_focus)
        wait(lambda: "정지" in str(host.tray.Text))
        nav("통계와 회고")
        wait(lambda: w.evaluate_js("!!document.querySelector('.statNumbers')"))
        measure("stats")
        for i in range(12):
            nav("오늘")
            hide()
            time.sleep(0.25)
            restore()
            nav("통계와 회고")
            time.sleep(0.4)
        measure("cycles")
        hide()
        started = time.perf_counter()
        for i in range(int(sys.argv[1])):
            measure("resident-" + str(i + 1))
        print("actual resident seconds", round(time.perf_counter() - started, 1), flush=True)
        restore()
        # Only our generated profile may be discarded.
        from pop.focus import Command
        from uuid import uuid4

        # Read the active generation from this local instance.
        db.epoch = w.evaluate_js(
            "fetch('/api/state',{headers:{'X-POP':location.hash.slice(1)}}).then(r=>r.json()).then(s=>s.epoch)"
        )
        info = db.state()
        db.control(db.epoch, info["focus"]["revision"], str(uuid4()), Command(action="discard"))
        invoke(host.refresh)
        time.sleep(1)
        invoke(host.exit)
    except Exception:
        traceback.print_exc()
        os._exit(2)


if __name__ == "__main__":
    from tests.stats_ui import populate, enrich

    (BASE / ".test").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=BASE / ".test") as tmp:
        db = Store(Path(tmp))
        db.open()
        print("logs", enrich(db, populate(db)), flush=True)
        db.close()
        run(Profile(Path(tmp), "test"), exercise)
        from tests.reminders import locked

        wait(lambda: not locked(Path(tmp)))
        assert not (Path(tmp) / "errors.log").exists()
