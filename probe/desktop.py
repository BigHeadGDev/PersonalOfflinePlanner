"""Step 01 disposable instrument. No user profile or product database."""
import ctypes as ct
import json
import multiprocessing
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import traceback

ROOT = Path(os.environ.get("POP_PROBE_DIR", ".lab/run")).resolve()
kernel = ct.WinDLL("kernel32", use_last_error=True)
kernel.CreateEventW.restype = ct.c_void_p
kernel.CreateEventW.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_wchar_p]
kernel.GetTickCount64.restype = ct.c_ulonglong
report = {}


def clocks():
    awake = ct.c_ulonglong()
    if not kernel.QueryUnbiasedInterruptTime(ct.byref(awake)):
        raise ct.WinError()
    return awake.value / 1e7, kernel.GetTickCount64() / 1000


class Clock:
    def __init__(self):
        self.status, self.total, self.stamp = "idle", 0, None
        self.lock = threading.Lock()

    def step(self, action="", at=None):
        with self.lock:
            now = at or clocks()
            if self.status == "running":
                active = now[0] - self.stamp[0]
                gap = now[1] - self.stamp[1] - active
                if gap > 1:
                    self.status = "review"  # Preserve last confirmed interval
                else:
                    self.total += active
            if action == "pause" and self.status == "running":
                self.status = "paused"
            if action == "start" and self.status != "review":
                self.status = "running"
            self.stamp = now
            return [self.status, round(self.total, 3)]


def clamp(x, y, w, h, screens):
    left, top, right, bottom = min(screens, key=lambda s:
        max(s[0]-x, x+w-s[2], 0)**2 + max(s[1]-y, y+h-s[3], 0)**2)
    return max(left, min(x, right-w)), max(top, min(y, bottom-h))


def simulated():
    clock = Clock()
    clock.step("start", (0, 0))
    clock.step("pause", (12, 12))
    clock.step("start", (19, 19))
    assert clock.step(at=(32, 32)) == ["running", 25]
    assert clock.step(at=(33, 3633)) == ["review", 25]
    assert clock.step("start", (34, 3634)) == ["review", 25]
    screens = [(0, 0, 1920, 1040), (-1920, 0, 0, 1040)]
    assert clamp(-950, 910, 600, 300, screens) == (-950, 740)
    assert clamp(-950, 910, 600, 300, screens[:1]) == (0, 740)
    report["simulated"] = ["pause 12+13=25", "sleep 3600s -> review at 25",
                           "negative origin, 150% size, remove monitor"]


def measure(name, seconds):
    import psutil
    me = psutil.Process()
    def sample():
        stats = {}
        for p in [me, *me.children(recursive=True)]:
            try:
                cpu = p.cpu_times()
                stats[p.pid] = [cpu.user+cpu.system, p.memory_info().rss]
            except psutil.Error:
                pass
        return stats
    start = time.perf_counter()
    before = sample()
    time.sleep(seconds)
    after = sample()
    dt = time.perf_counter()-start
    used = sum(after[k][0] - before[k][0] for k in after.keys() & before.keys())
    report[name] = dict(seconds=round(dt, 2), processes=len(after),
                        cpu_one_core_pct=round(100*used/dt, 2),
                        rss_sum_mib=round(sum(v[1] for v in after.values())/2**20, 1),
                        parent_mib=round(after[me.pid][1]/2**20, 1))


PAGE = """<!doctype html><meta charset="utf-8"><title>POP lab</title>
<style>body{background:#faf9f3;font:16px 'Malgun Gothic';padding:12px;color:#254d44}
button{padding:8px;border-radius:6px;background:#245c50;color:white;border:0}</style>
<b>POP · A05</b><p id="status">대기</p>
<button id="start" onclick="act('start')">시작</button>
<button id="pause" onclick="act('pause')">정지</button>
<script>
const bus=new BroadcastChannel('lab')
let timer
bus.onmessage=()=>act('')
async function act(command){
  clearTimeout(timer)
  let r=await fetch(location.pathname+'/clock',{method:'POST',headers:{'x-probe':'1'},body:command});
  let [s,t]=await r.json(); document.querySelector('#status').textContent=s+' '+t;
  if(command) bus.postMessage(true)
  if(s==='running') timer=setTimeout(()=>act(''),1000)
}
act('')
</script>"""


def run(event):
    import webview
    import uvicorn
    from fastapi import FastAPI, Request, Response
    from fastapi.responses import HTMLResponse
    import clr
    clr.AddReference("System.Windows.Forms")
    clr.AddReference("System.Drawing")
    from System import Action
    from System.Drawing import Point, SystemIcons
    from System.Windows.Forms import NotifyIcon, ContextMenuStrip, Screen, Timer, FormWindowState

    simulated()
    with sqlite3.connect(":memory:") as db:
        report["sqlite_memory"] = db.execute("select sqlite_version()").fetchone()[0]
    db.close()
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    sock.bind(("127.0.0.1", 0))
    report["port"] = port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    route = "/" + secrets.token_hex(18)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    clock = Clock()

    @app.get(route)
    async def index():
        return HTMLResponse(PAGE)

    @app.post(route+"/clock")
    async def tick(request: Request):
        if request.headers.get("origin") != origin or request.headers.get("x-probe") != "1":
            return Response(status_code=403)
        return clock.step((await request.body()).decode())

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port,
                            log_config=None, access_log=False, ws="none", loop="asyncio"))
    worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    worker.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(.05)
    assert server.started
    main = webview.create_window("POP · A05", origin+route, width=450, height=240, hidden=True)
    mini = webview.create_window("POP · mini", origin+route, width=330, height=205,
                                 on_top=True, hidden=True)
    restored = threading.Event()
    pos = ROOT / "mini.json"
    screens = [(s.WorkingArea.Left, s.WorkingArea.Top, s.WorkingArea.Right, s.WorkingArea.Bottom)
               for s in Screen.AllScreens]
    report["work_areas"] = screens
    handles = {}

    def setup():
        tray, menu, timer = NotifyIcon(), ContextMenuStrip(), Timer()
        tray.Icon = SystemIcons.Application
        tray.Text = "POP A05 · test"
        def show(*_):
            main.native.Show()
            main.native.WindowState = FormWindowState.Normal
            restored.set()
        def hide(*_):
            if main.native.WindowState == FormWindowState.Minimized:
                main.native.Hide()
        def finish(*_):
            timer.Stop()
            tray.Visible = False
            tray.Dispose()
            mini.native.Close()
            main.native.Close()
        def check(*_):
            if kernel.WaitForSingleObject(event, 0) == 0:
                show()
        main.native.Resize += hide
        tray.DoubleClick += show
        for label, handler in [("복귀", show), ("종료", finish)]:
            item = menu.Items.Add(label)
            item.Click += handler
        tray.ContextMenuStrip = menu
        tray.Visible = True
        timer.Interval = 200
        timer.Tick += check
        timer.Start()
        handles.update(tray=tray, menu=menu, timer=timer)

    main.events.before_show += setup

    def ui(fn):
        main.native.Invoke(Action(fn))

    def test():
        try:
            for win in (main, mini):
                assert win.events.loaded.wait(15), "WebView2 load"
                assert win.evaluate_js("document.title") == "POP lab"
            report["ready_sec"] = round(time.perf_counter()-started, 3)
            def move():
                f = mini.native
                p = json.loads(pos.read_text()) if pos.exists() else [screens[0][0]+64, screens[0][1]+84]
                f.Location = Point(*clamp(*p, f.Width, f.Height, screens))
                f.Show()
                main.native.Show()
                report.update(topmost=bool(f.TopMost), xy=[f.Left, f.Top],
                              restored_from_disk=pos.exists() and p == [f.Left, f.Top],
                              dpi=ct.windll.user32.GetDpiForWindow(ct.c_void_p(f.Handle.ToInt64())))
                pos.write_text(json.dumps([f.Left, f.Top]))
            ui(move)
            assert report["topmost"]
            report["zoom"] = mini.evaluate_js("devicePixelRatio")
            if len(screens) > 1:
                def cross():
                    f = mini.native
                    f.Location = Point(screens[1][0]+60, screens[1][1]+60)
                ui(cross)
                time.sleep(.6)
                report["secondary"] = [mini.native.Left, mini.native.Top,
                    ct.windll.user32.GetDpiForWindow(ct.c_void_p(mini.native.Handle.ToInt64())),
                    mini.evaluate_js("devicePixelRatio")]
                assert screens[1][0] <= mini.native.Left < screens[1][2]
                ui(lambda: setattr(mini.native, "Location", Point(*report["xy"])))
            time.sleep(3)
            measure("idle", 12)
            read = "document.querySelector('#status').textContent"
            assert main.evaluate_js(read).startswith("idle")
            start = time.perf_counter()
            main.evaluate_js("document.querySelector('#start').click()")
            measure("running", 12)
            assert mini.evaluate_js(read).startswith("running")
            mini.evaluate_js("document.querySelector('#pause').click()")
            elapsed = time.perf_counter()-start
            time.sleep(1.2)
            views = [w.evaluate_js(read) for w in (main, mini)]
            report["views"] = views
            assert views[0] == views[1] and views[0].startswith("paused")
            report["abs_diff_ms_incl_ipc"] = round(abs(float(views[0].split()[1])-elapsed)*1000, 2)
            def minimize():
                main.native.WindowState = FormWindowState.Minimized
            ui(minimize)
            time.sleep(.3)
            report["hidden_with_tray"] = bool(not main.native.Visible and handles["tray"].Visible)
            mini.hide()
            measure("tray", 8)
            ui(lambda: handles["menu"].Items[0].PerformClick())
            report["restored_menu"] = bool(main.native.Visible and restored.is_set())
            restored.clear()
            ui(minimize)
            cmd = [sys.executable] + ([] if getattr(sys, "frozen", False) else [__file__])
            second = subprocess.run(cmd+["--second"], timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
            report["second_activation"] = bool(second.returncode == 0 and restored.wait(3) and main.native.Visible)
            assert all(report[k] for k in ("hidden_with_tray", "restored_menu", "second_activation"))
            report["test"] = "ok"
        except BaseException:
            report["failure"] = traceback.format_exc()
        finally:
            save()
            if handles:
                ui(lambda: handles["menu"].Items[1].PerformClick())
            else:
                mini.destroy()
                main.destroy()

    try:
        webview.start(test, gui="edgechromium", private_mode=False, storage_path=str(ROOT/"profile"))
    finally:
        server.should_exit = True
        worker.join(5)
        sock.close()
        report["server_stopped"] = not worker.is_alive()


def save():
    (ROOT/"result.json").write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    started = time.perf_counter()
    ROOT.mkdir(parents=True, exist_ok=True)
    event = ct.c_void_p(kernel.CreateEventW(None, False, False, r"Local\PersonalOfflinePlanner.A05.lab"))
    if not event.value:
        raise ct.WinError()
    if ct.get_last_error() == 183:
        kernel.SetEvent(event)
        kernel.CloseHandle(event)
        sys.exit(0)
    if "--second" in sys.argv:
        sys.exit(2)
    try:
        run(event)
    except BaseException:
        report["failure"] = traceback.format_exc()
    finally:
        save()
        kernel.CloseHandle(event)
