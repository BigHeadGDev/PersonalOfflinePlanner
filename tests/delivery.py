"""Only loopback downloads and disposable marked copies. Never unblock files."""

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from uuid import uuid4
from zipfile import ZipFile

import psutil
from playwright.sync_api import sync_playwright
from pop.config import BASE
from pop.startup import marked
from pop.storage import Store
from tests.packaged import main_window, launch, user, wt
from tests.native import wait
from tests.stats_ui import populate
from tests.test_transfer import restore

cand = (BASE / "release" / sys.argv[1]).resolve()
assert cand.parent == BASE / "release" and (cand / "BUILD.json").is_file()
root = BASE / ".test" / ("delivery-" + uuid4().hex[:8])
root.mkdir(parents=True)
setup = "POP-Setup-v1.0.0.exe"
archive = "POP-Portable-v1.0.0.zip"
dll = "_internal/pythonnet/runtime/Python.Runtime.dll"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        name = self.path[1:]
        if not name:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b'<a href="/' + archive.encode() + b'">ZIP</a>')
        elif name == archive:
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="' + name + '"')
            self.send_header("Content-Length", str((cand / name).stat().st_size))
            self.end_headers()
            with (cand / name).open("rb") as f:
                shutil.copyfileobj(f, self.wfile)
        else:
            self.send_error(404)


def download():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True, downloads_path=root)
            page = browser.new_page(accept_downloads=True)
            page.goto("http://127.0.0.1:" + str(server.server_port))
            with page.expect_download(timeout=25000) as event:
                page.get_by_text("ZIP").click()
            f = event.value.path()
            print("Edge original ZIP internet mark", marked(f), flush=True)
            f.rename(root / archive)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    assert digest(root / archive) == digest(cand / archive)


def shell_extract(path, dest):
    dest.mkdir()
    cmd = """$ErrorActionPreference='Stop'
    $s = New-Object -ComObject Shell.Application
    $z=$s.NameSpace($env:POP_QA_ZIP)
    $d=$s.NameSpace($env:POP_QA_DEST)
    if(!$z -or !$d){throw 'Windows ZIP namespace unavailable'}
    $d.CopyHere($z.Items(), 1556)
    for($i=0;$i -lt 240;$i++){
       if((Get-ChildItem -Recurse -File -LiteralPath $env:POP_QA_DEST).Count -ge 114){Start-Sleep -Seconds 1;exit 0}
       Start-Sleep -Milliseconds 250
    }
    throw 'Windows Shell extraction timed out'
    """
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
        env=dict(os.environ, POP_QA_ZIP=str(path), POP_QA_DEST=str(dest)),
        timeout=85,
        check=True,
    )
    for name, h in json.loads((cand / "BUILD.json").read_bytes())["files"].items():
        assert digest(dest / "POP" / name) == h, name


def probe(directory):
    home = directory.parent / "profile"
    home.mkdir()
    env = dict(os.environ, POP_TEST_HOME=str(home), TEMP=str(home), TMP=str(home))
    cmd = """try{[Reflection.Assembly]::LoadFrom($env:POP_QA_CLR) | Out-Null; 'LoadFrom OK'} catch { $e=$_.Exception;while($e.InnerException){$e=$e.InnerException}; 'CLR {0:X8}' -f $e.HResult }"""
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
        env=env | dict(POP_QA_CLR=str(directory / dll)),
    )
    app = psutil.Popen([directory / "POP.exe"], env=env)
    try:
        wait(lambda: app.poll() is not None or main_window(app), 17)
        if app.poll() is not None:
            assert app.returncode != 0 and not (home / "pop.sqlite3").exists()
            print("blocked before profile initialization", flush=True)
        else:
            import ctypes as c

            h = main_window(app)
            title = c.create_unicode_buffer(128)
            user.GetClassNameW(h, title, 128)
            if title.value == "#32770":
                messages = []

                @c.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
                def read(control, _):
                    value = c.create_unicode_buffer(2000)
                    user.GetWindowTextW(control, value, 2000)
                    messages.append(value.value)
                    return True

                user.EnumChildWindows(h, read, 0)
                print("MOTW diagnostic", any("인터넷 출처" in t for t in messages), flush=True)
                user.PostMessageW(h, 0x10, 0, 0)
                assert app.wait(8) == 1 and not (home / "pop.sqlite3").exists()
                assert any("인터넷 출처" in t for t in messages)
                print("Blocked before creating DB", flush=True)
            else:
                wait(lambda: (home / ".running").exists() and (home / "WebView2").is_dir())
                print("WebView2 opened", flush=True)
    finally:
        if app.poll() is None:
            # This fresh profile has no inputs. Verify recovery from a forced close.
            app.kill()
            app.wait(10)


def run():
    print("delivery", root.name, flush=True)
    download()
    shell_extract(root / archive, root / "original")
    app = root / "original/POP"
    print("Shell original marks", marked(root / archive), marked(app / dll), flush=True)
    probe(app)
    if not marked(root / archive):
        copy = root / "zone3.zip"
        shutil.copyfile(root / archive, copy)
        Path(str(copy) + ":Zone.Identifier").write_bytes(b"[ZoneTransfer]\r\nZoneId=3\r\n")
        assert marked(copy)
        shell_extract(copy, root / "marked")
        app = root / "marked/POP"
        print("Shell simulated ZIP mark", marked(copy), "DLL", marked(app / dll), flush=True)
        if not marked(app / dll):
            Path(str(app / dll) + ":Zone.Identifier").write_bytes(b"[ZoneTransfer]\r\nZoneId=3\r\n")
            print("simulated DLL mark")
        probe(app)
    with ZipFile(cand / archive) as z:
        z.extractall(root / "clean")
    fresh = root / "clean/POP"
    db = Store(root / "test-home")
    db.open()
    populate(db)
    db.change(db.epoch, 0, prefs=("dark", "exit"))
    name = db.backup()
    original = db.state()
    db.close()
    launch(fresh / "POP.exe", db.root, True)
    relocated = root / "포터블 위치 변경"
    assert fresh.resolve().is_relative_to(root) and relocated.resolve().is_relative_to(root)
    fresh.rename(relocated)
    launch(relocated / "POP.exe", db.root)
    for k in ("items", "records", "prefs"):
        assert db.state()[k] == original[k]
    portable = Store(root / "restore")
    portable.open()
    home = root / "data.popbak"
    shutil.copyfile(db.backups / name, home)
    restore(portable, portable.preflight(incoming=home))
    portable.close()
    launch(relocated / "POP.exe", portable.root)
    assert portable.state()["records"] == original["records"]
    print("move, duplicate, crash, restore, hashes and offline launch passed", flush=True)


if __name__ == "__main__":
    run()
