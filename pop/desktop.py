"""Windows driver. All Forms mutations run on the host UI thread."""

import ctypes as ct
import hashlib
import os
import threading
import time
from uuid import uuid4
from .focus import Command

from .config import Layout, UI, fit
from .server import Listener
from .storage import Store, log_failure

kernel = ct.WinDLL("kernel32", use_last_error=True)
kernel.CreateEventW.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_wchar_p]
kernel.CreateEventW.restype = ct.c_void_p


def chime(volume):
    """Generate a quiet two-note cue locally, without changing system volume."""
    import io
    import math
    import struct
    import wave
    import winsound

    audio = io.BytesIO()
    with wave.open(audio, "wb") as output:
        output.setparams((1, 2, 22050, 0, "NONE", "NONE"))
        for freq in (659, 988):
            output.writeframes(
                b"".join(
                    struct.pack(
                        "<h",
                        int(
                            115
                            * volume
                            * math.sin(2 * math.pi * freq * t / 22050)
                            * math.sin(math.pi * t / 5200) ** 2
                        ),
                    )
                    for t in range(5200)
                )
            )
    try:
        winsound.PlaySound(audio.getvalue(), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
    except RuntimeError:
        pass


class Instance:
    def __init__(self, root):
        name = hashlib.sha256(str(root).casefold().encode()).hexdigest()
        self.handle = ct.c_void_p(
            kernel.CreateEventW(None, False, False, "Local\\POP.Desktop." + name)
        )
        if not self.handle.value:
            raise ct.WinError()
        self.owner = ct.get_last_error() != 183
        self.stop = False
        self.thread = None

    def __enter__(self):
        if not self.owner:
            kernel.SetEvent(self.handle)
        return self

    def listen(self, show):
        def run():
            while kernel.WaitForSingleObject(self.handle, 0xFFFFFFFF) == 0 and not self.stop:
                show()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def __exit__(self, *_):
        if self.thread:
            self.stop = True
            kernel.SetEvent(self.handle)
            self.thread.join()
        kernel.CloseHandle(self.handle)


def run(profile, test_hook=None):
    # Claim before any directory creation, migration or listener.
    with Instance(profile.root) as instance:
        if not instance.owner:
            return
        import webview
        from webview.platforms import winforms

        if not winforms.is_chromium:
            raise RuntimeError("WebView2")
        from System import Action
        from System.Drawing import Rectangle, Icon
        from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as Memory
        from System.Windows.Forms import (
            NotifyIcon,
            ContextMenuStrip,
            Timer,
            FormWindowState,
            FormStartPosition,
            CloseReason,
        )
        from Microsoft.Win32 import SystemEvents

        store = Store(profile.root)
        store.open()
        layout = Layout(store.root)
        ct.windll.shell32.SetCurrentProcessExplicitAppUserModelID("POP.PersonalOfflinePlanner")
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
        webview.settings["ALLOW_DOWNLOADS"] = False

        class Host:
            main = mini = pending = None
            creating = quitting = closing_mini = False
            clean = False

            def post(self, fn):
                if self.quitting:
                    return
                self.main.native.BeginInvoke(Action(fn))

            def schedule(self, *_):
                from datetime import datetime

                if self.quitting:
                    return
                self.alarm.Stop()
                try:
                    today = datetime.now().date()
                    if store.expanded_day != today and store.expand(today):
                        self.refresh()
                    count, due = store.reminders(datetime.now())
                    store.queue_auto()
                    if due is None and store.has_repeats():
                        from datetime import timedelta

                        due = datetime.combine(today + timedelta(days=1), datetime.min.time())
                    if due:
                        self.alarm.Interval = max(
                            100, min(60000, int((due - datetime.now()).total_seconds() * 1000) + 50)
                        )
                        self.alarm.Start()
                    if count:
                        self.refresh()
                        self.tray.ShowBalloonTip(
                            5000,
                            "POP",
                            f"확인할 알림이 {count}건 있습니다.",
                            winforms.WinForms.ToolTipIcon.Info,
                        )
                except Exception as exc:
                    log_failure(store.root, "reminder", exc)
                    self.alarm.Interval = 30000
                    self.alarm.Start()

            def arm(self):
                self.pacer.Stop()
                interval = store.clock.interval()
                if interval and not self.quitting:
                    self.pacer.Interval = interval
                    self.pacer.Start()

            def pace(self, *_):
                self.pacer.Stop()
                try:
                    event = store.pulse()
                    store.queue_auto()
                    if event:
                        self.focus_changed(event)
                    else:
                        self.arm()
                except Exception as exc:
                    log_failure(store.root, "timer", exc)
                    self.pacer.Interval = 10000
                    self.pacer.Start()
                    self.notify_error("집중 시간 저장에 실패했습니다. 잠시 후 다시 시도합니다.")

            def focus_changed(self, event="focus"):
                if self.quitting:
                    return
                self.arm()
                state = store.focused()
                s = state.session
                phase = s.phase if s else "idle"
                label = {
                    "running": "집중 중",
                    "paused": "일시정지",
                    "finish": "결과 입력",
                    "recovery": "복구 대기",
                    "rest": "휴식 중",
                    "restPaused": "휴식 정지",
                    "ready": "다음 세트",
                    "idle": "대기",
                }[phase]
                self.tray.Text = "POP · " + label
                self.focus_item.Text = {
                    "running": "집중 일시정지",
                    "rest": "휴식 일시정지",
                    "paused": "집중 재개",
                    "restPaused": "휴식 재개",
                    "idle": "바로 집중",
                }.get(phase, "집중 화면 열기")
                if event in ("expired", "rested"):
                    self.tray.ShowBalloonTip(
                        4000,
                        "POP",
                        "휴식이 끝났습니다."
                        if event == "rested"
                        else "타이머가 끝났습니다. 기록을 확인하세요.",
                        winforms.WinForms.ToolTipIcon.Info,
                    )
                    if not state.options.muted and state.options.volume:
                        threading.Thread(
                            target=chime, args=(state.options.volume,), daemon=True
                        ).start()
                # Browser-originated changes already use the response and BroadcastChannel.
                if event != "focus":
                    self.refresh()

            def tray_focus(self, *_):
                try:
                    phase, revision = store.tray_state()
                    op = {
                        "idle": "start",
                        "running": "pause",
                        "rest": "pause",
                        "restPaused": "resume",
                        "paused": "resume",
                    }.get(phase)
                    if not op:
                        self.open_focus()
                        return
                    event = store.control(store.epoch, revision, str(uuid4()), Command(action=op))
                    store.queue_auto()
                    self.focus_changed(event)
                except Exception:
                    self.notify_error("현재 집중 상태를 확인하세요.")
                    self.refresh()

            def from_mini(self):
                self.restore()
                self.main.native.browser.webview.ExecuteScriptAsync(
                    "window.dispatchEvent(new Event('pop-result'))"
                )

            def open_focus(self):
                self.restore()
                self.main.native.browser.webview.ExecuteScriptAsync(
                    "window.dispatchEvent(new Event('pop-focus'))"
                )

            def command(self, action):
                if action in ("focus", "expired", "rested", "review"):
                    self.post(lambda: self.focus_changed(action))
                    return True
                if action.startswith("sound:"):
                    threading.Thread(
                        target=chime, args=(int(action.split(":")[1]),), daemon=True
                    ).start()
                    return True
                if action == "backup-changed":
                    self.post(self.refresh)
                    return True
                if action == "reschedule":
                    self.post(self.schedule)
                    return True
                if self.pending or self.quitting:
                    return False
                self.post(
                    {
                        "mini": self.create_mini,
                        "main": self.from_mini,
                        "exit": self.exit,
                        "folder": lambda: os.startfile(store.root),
                        "backups": lambda: os.startfile(store.backups),
                        "exports": lambda: os.startfile(store.root / "exports"),
                    }[action]
                )
                return True

            def windows(self):
                return [w for w in (self.main, self.mini) if w and not w.native.IsDisposed]

            def save_bounds(self, win):
                f = win.native
                rect = f.Bounds if f.WindowState == FormWindowState.Normal else f.RestoreBounds
                try:
                    layout.put(
                        "main" if win is self.main else "mini",
                        rect,
                        f.WindowState == FormWindowState.Maximized,
                    )
                except OSError as exc:
                    log_failure(store.root, "bounds", exc)

            def position(self, win, initial=False):
                from System.Windows.Forms import Screen

                f = win.native
                areas = [
                    (
                        s.WorkingArea.Left,
                        s.WorkingArea.Top,
                        s.WorkingArea.Right,
                        s.WorkingArea.Bottom,
                    )
                    for s in Screen.AllScreens
                ]
                if initial:
                    f.StartPosition = FormStartPosition.Manual
                    area = Screen.PrimaryScreen.WorkingArea
                    default = [
                        area.Left + max(0, (area.Width - f.Width) // 2),
                        area.Top + max(0, (area.Height - f.Height) // 2),
                        f.Width,
                        f.Height,
                    ]
                    if win is self.mini:
                        default[:2] = [area.Right - f.Width - 30, area.Top + 50]
                    bounds, maximize = layout.get("main" if win is self.main else "mini", default)
                else:
                    if f.WindowState != FormWindowState.Normal:
                        return
                    bounds, maximize = [f.Left, f.Top, f.Width, f.Height], False
                f.Bounds = Rectangle(*fit(bounds, areas))
                if maximize:
                    f.WindowState = FormWindowState.Maximized

            def display_changed(self, *_):
                self.post(lambda: [self.position(w) for w in self.windows()])

            def power_changed(self, sender, event):
                if str(event.Mode) == "StatusChange":
                    return
                try:
                    store.interrupt("절전 또는 전원 복귀")
                    self.post(self.focus_changed)
                    self.post(self.schedule)
                    self.post(self.refresh)
                except Exception as exc:
                    log_failure(store.root, "power", exc)

            deferred = False

            def refresh(self):
                for win in self.windows():
                    if win is self.main and not win.native.Visible:
                        self.deferred = True
                        continue
                    win.native.browser.webview.ExecuteScriptAsync("window.popRefresh?.()")

            def restore(self, *_):
                f = self.main.native
                if f.WindowState == FormWindowState.Minimized:
                    f.WindowState = FormWindowState.Normal
                self.position(self.main)
                f.Show()
                if self.deferred:
                    self.deferred = False
                    f.browser.webview.ExecuteScriptAsync("window.popRefresh?.()")
                f.Activate()
                ct.windll.user32.SetForegroundWindow(ct.c_void_p(f.Handle.ToInt64()))

            def create_mini(self, *_):
                if self.pending or self.creating:
                    return
                if self.mini:
                    f = self.mini.native
                    f.WindowState = FormWindowState.Normal
                    self.position(self.mini)
                    f.Show()
                    f.Activate()
                    return
                self.creating = True

                def launch():
                    try:
                        win = webview.create_window(
                            "POP · 미니 창",
                            self.server.url(True),
                            width=355,
                            height=315,
                            min_size=(300, 240),
                            on_top=True,
                            hidden=True,
                            text_select=True,
                            background_color="#fdfcf8",
                        )

                        def attach():
                            self.mini = win
                            self.configure(win)
                            win.native.Show()
                            self.creating = False

                        self.post(attach)
                    except Exception as exc:
                        log_failure(store.root, "mini", exc)
                        self.creating = False
                        self.post(lambda: self.notify_error("미니 창을 열 수 없습니다."))

                threading.Thread(target=launch, daemon=True).start()

            def configure(self, win):
                self.position(win, True)
                win.native.Icon = self.icon

                def closing(sender, event):
                    if self.quitting or (win is self.mini and self.closing_mini):
                        return
                    if event.CloseReason == CloseReason.WindowsShutDown:
                        # Leave the marker for a conservative recovery check.
                        return
                    event.Cancel = True
                    if self.pending:
                        return
                    if win is self.mini:
                        self.prepare(True)
                        return
                    self.save_bounds(win)
                    try:
                        tray_mode = store.tray_mode()
                    except Exception as exc:
                        log_failure(store.root, "close", exc)
                        tray_mode = True
                        self.notify_error("설정을 읽지 못했습니다. 창을 유지합니다.")
                        return
                    if tray_mode:
                        win.native.Hide()
                        if not self.told:
                            self.tray.ShowBalloonTip(
                                2200,
                                "POP",
                                "트레이에서 계속 실행 중입니다. 종료는 트레이 메뉴에서 선택하세요.",
                                winforms.WinForms.ToolTipIcon.Info,
                            )
                            self.told = True
                    else:
                        self.exit()

                win.native.FormClosing += closing
                view = win.native.browser.webview

                def restrict(sender, event):
                    if event.Uri != self.server.url(win is self.mini):
                        event.Cancel = True

                view.NavigationStarting += restrict
                view.AllowExternalDrop = False

                previous_visibility = None
                delay = Timer()
                delay.Interval = 1800
                probe = None

                def suspend(*_):
                    nonlocal probe
                    delay.Stop()
                    if (
                        self.quitting
                        or self.pending
                        or self.mini
                        or win.native.Visible
                        or win.native.IsDisposed
                    ):
                        return
                    try:
                        core = view.CoreWebView2
                        if (
                            core
                            and probe
                            and probe.IsCompleted
                            and not probe.IsFaulted
                            and probe.Result == "true"
                        ):
                            core.TrySuspendAsync()
                    except Exception:
                        # Older WebView2 builds may decline suspension.
                        pass
                    finally:
                        probe = None

                delay.Tick += suspend
                win.native.Disposed += lambda *_: delay.Dispose()

                def memory_mode(*_):
                    nonlocal previous_visibility, probe
                    if win.native.IsDisposed or self.quitting or self.closing_mini:
                        return
                    try:
                        core = view.CoreWebView2
                        if core:
                            hidden = (
                                not win.native.Visible
                                or win.native.WindowState == FormWindowState.Minimized
                            )
                            if hidden == previous_visibility:
                                return
                            delay.Stop()
                            if win is self.main:
                                view.Visible = win.native.Visible
                            if not hidden and core.IsSuspended:
                                core.Resume()
                            core.MemoryUsageTargetLevel = Memory.Low if hidden else Memory.Normal
                            previous_visibility = hidden
                            view.ExecuteScriptAsync(
                                "window.popHidden="
                                + ("true" if hidden else "false")
                                + ";document.dispatchEvent(new Event('visibilitychange'))"
                            )
                            if (
                                hidden
                                and win is self.main
                                and not win.native.Visible
                                and not self.mini
                            ):
                                probe = view.ExecuteScriptAsync("window.popIdle?.() === true")
                                delay.Start()
                    except Exception as exc:
                        log_failure(store.root, "visibility", exc)

                win.native.VisibleChanged += memory_mode
                win.native.Resize += memory_mode

            def setup(self):
                self.told = layout.file.exists()
                self.icon = Icon(str(UI.parents[1] / "assets" / "pop.ico"))
                self.configure(self.main)
                self.tray = NotifyIcon()
                self.tray.Icon = self.icon
                self.tray.Text = "Personal Offline Planner"
                self.tray.DoubleClick += self.restore
                self.menu = ContextMenuStrip()
                for label, callback in (
                    ("POP 열기", self.restore),
                    ("미니 창", self.create_mini),
                    ("바로 집중", self.tray_focus),
                    ("완전 종료", self.exit),
                ):
                    item = self.menu.Items.Add(label)
                    item.Click += callback
                    if label == "바로 집중":
                        self.focus_item = item
                self.tray.ContextMenuStrip = self.menu
                self.tray.Visible = True
                self.tray.BalloonTipClicked += self.restore
                self.alarm = Timer()
                self.alarm.Tick += self.schedule
                self.alarm.Interval = 1200
                self.alarm.Start()
                self.pacer = Timer()
                self.pacer.Tick += self.pace
                self.post(self.focus_changed)
                self.timer = Timer()
                self.timer.Interval = 100
                self.timer.Tick += self.check
                SystemEvents.DisplaySettingsChanged += self.display_changed
                SystemEvents.PowerModeChanged += self.power_changed
                instance.listen(lambda: self.post(self.restore))

            def notify_error(self, message):
                self.restore()
                # Only static UI strings are used here.
                import json

                self.main.native.browser.webview.ExecuteScriptAsync(
                    "window.popMessage?.(" + json.dumps(message) + ")"
                )

            def exit(self, *_):
                if store.focused().session:
                    self.open_focus()
                    self.notify_error(
                        "완전 종료 전에 집중을 마치고 저장하거나 폐기하세요. 휴식은 종료할 수 있습니다."
                    )
                    return
                self.prepare(False)

            def prepare(self, mini_only):
                if self.pending or self.quitting:
                    return
                if self.creating:
                    self.notify_error("미니 창을 연 뒤 종료를 다시 선택하세요.")
                    return
                targets = [self.mini] if mini_only else self.windows()
                self.pending = []
                self.mini_only = mini_only
                self.deadline = time.monotonic() + 12
                for win in targets:
                    self.save_bounds(win)
                    view = win.native.browser.webview
                    if view.CoreWebView2 and view.CoreWebView2.IsSuspended:
                        view.CoreWebView2.Resume()
                    task = view.ExecuteScriptAsync(
                        "window.popReady=null; if(window.popPrepare){"
                        "window.popPrepare().then(ok=>window.popReady=ok).catch(()=>window.popReady=false)"
                        "}else{window.popReady=false} null"
                    )
                    self.pending.append([view, task])
                self.timer.Start()

            def check(self, *_):
                all_done = True
                failed = time.monotonic() > self.deadline
                for pair in self.pending:
                    view, task = pair
                    if not task.IsCompleted:
                        all_done = False
                    elif task.IsFaulted or task.IsCanceled or task.Result == "false":
                        failed = True
                    elif task.Result != "true":
                        all_done = False
                        pair[1] = view.ExecuteScriptAsync("window.popReady")
                if not failed and not all_done:
                    return
                self.timer.Stop()
                pending, self.pending = self.pending, None
                if not self.mini_only and store.focused().session:
                    failed = True
                if failed:
                    for view, _ in pending:
                        view.ExecuteScriptAsync("window.popCancel?.()")
                    self.notify_error("미저장 입력을 확인하세요. 종료를 취소했습니다.")
                    return
                if self.mini_only:
                    self.closing_mini = True
                    self.mini.native.Close()
                    self.mini = None
                    self.closing_mini = False
                    return
                self.quitting = True
                SystemEvents.DisplaySettingsChanged -= self.display_changed
                SystemEvents.PowerModeChanged -= self.power_changed
                self.pacer.Dispose()
                self.alarm.Dispose()
                self.tray.Visible = False
                self.tray.Dispose()
                if self.mini:
                    self.mini.native.Close()
                self.main.native.Close()
                self.clean = True

        host = Host()
        with Listener(store, UI, profile.name, host.command) as host.server:
            host.main = webview.create_window(
                "Personal Offline Planner",
                host.server.url(),
                width=1210,
                height=810,
                min_size=(620, 510),
                text_select=True,
                background_color="#fdfcf8",
            )
            host.main.events.before_show += host.setup
            store.enable_auto(lambda: host.command("backup-changed"))
            webview.start(
                test_hook,
                args=(host,) if test_hook else None,
                gui="edgechromium",
                private_mode=False,
                storage_path=str(store.root / "WebView2"),
            )
        if host.clean:
            store.close()
