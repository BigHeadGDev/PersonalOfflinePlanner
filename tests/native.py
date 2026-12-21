"""Windows integration test, wired only into this non-packaged test entry point."""

import json
import os
import stat
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback

import psutil

from pop.config import BASE, Profile
from pop.desktop import run

results = {}
parent = psutil.Process()


def sample():
    values = {}
    for proc in [parent, *parent.children(recursive=True)]:
        try:
            mem = proc.memory_full_info()
            cpu = proc.cpu_times()
            values[proc.pid] = [cpu.user + cpu.system, mem.private, mem.rss, mem.uss]
        except psutil.NoSuchProcess:
            continue
    return values


def measure(name):
    time.sleep(3)
    before = sample()
    t = time.perf_counter()
    time.sleep(10)
    end = sample()
    dt = time.perf_counter() - t
    cpu = sum(end[pid][0] - before[pid][0] for pid in before.keys() & end.keys())

    def mib(col):
        return round(sum(row[col] for row in end.values()) / 1048576, 1)

    results[name] = dict(
        procs=len(end),
        seconds=round(dt, 2),
        one_core=round(cpu * 100 / dt, 2),
        private=mib(1),
        rss=mib(2),
        uss=mib(3),
        shared_rss_sum=round(mib(2) - mib(3), 1),
    )
    print(name, results[name], flush=True)


def wait(predicate, timeout=10):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError(str(predicate))
        time.sleep(0.1)


def hook(host):
    from System import Action
    from System.Windows.Forms import FormWindowState
    from System.Drawing import Rectangle

    main = host.main

    def invoke(fn):
        main.native.Invoke(Action(fn))

    def click(win, selector):
        assert win.evaluate_js(f"!!document.querySelector('{selector}')"), selector
        win.evaluate_js(f"document.querySelector('{selector}').click()")

    def edit(win, text):
        win.evaluate_js(
            "var t=document.querySelector('textarea');"
            "Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(t,"
            + json.dumps(text)
            + ");t.dispatchEvent(new Event('input',{bubbles:true}));true"
        )

    try:
        assert main.events.loaded.wait(15)
        wait(lambda: main.evaluate_js("!!window.popPrepare"))
        wait(lambda: main.evaluate_js("!!document.querySelector('nav')"))
        click(main, "nav button[aria-label=메모]")
        wait(lambda: main.evaluate_js("!!document.querySelector('textarea')"))
        print("loaded", flush=True)
        assert host.mini is None
        if full:
            measure("main")
        else:
            assert main.evaluate_js("document.querySelector('textarea').value") == "마지막 입력"
            results["geometry"] = [
                main.native.Left,
                main.native.Top,
                main.native.Width,
                main.native.Height,
            ]
            assert results["geometry"] == [85, 95, 960, 660]
            click(main, "nav button[aria-label=설정]")
            main.evaluate_js(
                "var s=document.querySelector('select[aria-label=\"메인 창 닫기\"]');s.value='exit';"
                "s.dispatchEvent(new Event('change',{bubbles:true}));true"
            )
            wait(
                lambda: main.evaluate_js(
                    "!document.querySelector('select[aria-label=\"메인 창 닫기\"]').disabled && document.querySelector('select[aria-label=\"메인 창 닫기\"]').value==='exit'"
                )
            )
            time.sleep(0.35)
            invoke(lambda: main.native.Close())
            return

        invoke(lambda: setattr(main.native, "Bounds", Rectangle(85, 95, 960, 660)))
        invoke(lambda: setattr(main.native, "WindowState", FormWindowState.Minimized))
        time.sleep(0.5)
        assert main.native.Visible and main.native.WindowState == FormWindowState.Minimized
        invoke(host.restore)
        invoke(lambda: main.native.Close())
        wait(lambda: not main.native.Visible)
        assert host.tray.Visible
        invoke(
            lambda: print(
                "hidden mode",
                main.native.browser.webview.CoreWebView2.MemoryUsageTargetLevel,
                flush=True,
            )
        )
        measure("tray")
        invoke(lambda: host.menu.Items[0].PerformClick())
        wait(lambda: main.native.Visible)
        invoke(lambda: main.native.Close())
        wait(lambda: not main.native.Visible)
        again = subprocess.run(
            [sys.executable, str(BASE / "desktop.py")],
            env=dict(os.environ, POP_TEST_HOME=str(home)),
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        assert again.returncode == 0
        wait(lambda: main.native.Visible)
        results["duplicate"] = True
        click(main, '.noteTools button[title="미니 창 열기"]')
        wait(lambda: host.mini is not None)
        mini = host.mini
        wait(lambda: mini.evaluate_js("!!window.popPrepare"))
        assert mini.native.TopMost
        edit(mini, "창 간 검증")
        wait(lambda: main.evaluate_js("document.querySelector('textarea').value") == "창 간 검증")
        measure("two")
        live = home / "pop.sqlite3"
        live.chmod(stat.S_IREAD)
        try:
            edit(mini, "저장되지 않은 글")
            wait(lambda: mini.evaluate_js("!!document.querySelector('.failed')"))
            invoke(lambda: host.menu.Items[3].PerformClick())
            wait(lambda: host.pending is None)
            assert not host.quitting and mini.native.Visible
            assert (
                mini.evaluate_js("document.querySelector('textarea').value") == "저장되지 않은 글"
            )
        finally:
            live.chmod(stat.S_IWRITE | stat.S_IREAD)
        click(mini, ".problem button")
        wait(
            lambda: main.evaluate_js("document.querySelector('textarea').value")
            == "저장되지 않은 글"
        )
        results["failed_exit_cancelled"] = True
        invoke(lambda: mini.native.Close())
        wait(lambda: host.mini is None)
        click(main, '.noteTools button[title="미니 창 열기"]')
        wait(lambda: host.mini is not None)
        wait(lambda: host.mini.evaluate_js("!!window.popPrepare"))
        edit(main, "마지막 입력")
        invoke(lambda: host.menu.Items[3].PerformClick())
    except BaseException:
        results["failure"] = traceback.format_exc()
        print(results["failure"], flush=True)
        try:
            print("DOM", main.evaluate_js("document.body.innerText.slice(0,180)"), flush=True)
        except Exception:
            pass
        # Only this isolated test child, never an existing process.
        os._exit(3)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        (BASE / ".test").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BASE / ".test", prefix="창 확인 ") as temp:
            for mode in ["full", "reopen"]:
                proc = psutil.Popen([sys.executable, "-m", "tests.native", mode, temp])
                children = set()
                start = time.monotonic()
                while proc.poll() is None:
                    try:
                        children.update(proc.children(recursive=True))
                    except psutil.NoSuchProcess:
                        pass
                    if time.monotonic() - start > 95:
                        proc.terminate()
                        raise TimeoutError("native test")
                    time.sleep(0.4)
                _, alive = psutil.wait_procs(list(children), timeout=10)
                assert proc.wait() == 0 and not alive, (mode, alive)
                assert not (Path(temp) / ".running").exists()
        print("Native smoke OK, no child processes left")
    else:
        home = Path(sys.argv[2])
        full = sys.argv[1] == "full"
        run(Profile(home, "test"), hook)
        print(results, flush=True)
        (BASE / ".test" / (sys.argv[1] + ".json")).write_text(json.dumps(results, indent=2))
