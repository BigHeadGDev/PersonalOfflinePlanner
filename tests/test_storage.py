import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from pop.config import BASE, UI, fit, profile
from pop.recover import recover
from pop.server import Listener
from pop.storage import (
    Store,
    InvalidData,
    Conflict,
    connection,
    initialize,
    unpack,
    verify,
    log_failure,
)


class StoreTests(unittest.TestCase):
    def setUp(self):
        (BASE / ".test").mkdir(exist_ok=True)
        folder = tempfile.TemporaryDirectory(dir=BASE / ".test", prefix="시험 자료 ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = Store(self.root)

    def write(self, text, event=None):
        d = self.db.state()
        self.db.change(d["epoch"], d["memo"]["revision"], text=text, event=event or str(uuid4()))

    def restore(self, name):
        s = self.db.state()
        self.db.restore(
            name, s["epoch"], s["memo"]["revision"], s["prefs"]["revision"], s["serial"]
        )

    def test_profiles(self):
        env = {"LOCALAPPDATA": str(self.root), "PLANNER_HOME": "ignored", "PLANNER_PORT": "1"}
        with patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", ["POP.exe"]):
            self.assertEqual(profile().name, "dev")
            with patch.object(sys, "frozen", True, create=True):
                self.assertEqual(profile().root, self.root / "POP")
                os.environ["POP_TEST_HOME"] = str(self.root / "POP")
                with self.assertRaises(ValueError):
                    profile()

    def test_restart_one_memo_and_preferences(self):
        self.db.open()
        mid = self.db.state()["memo"]["id"]
        self.write("한글 한 건\n두 번째 줄")
        self.db.change(self.db.epoch, 0, prefs=("dark", "exit"))
        self.db.close()
        new = Store(self.root)
        new.open()
        self.assertFalse(new.warning)
        self.assertEqual(new.state()["memo"]["id"], mid)
        self.assertEqual(new.state()["memo"]["body"], "한글 한 건\n두 번째 줄")
        self.assertEqual(new.state()["prefs"]["close_action"], "exit")
        with connection(new.live, readonly=True) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM memo").fetchone()[0], 1)
        new.close()

    def test_same_revision_race_and_replay(self):
        self.db.open()
        first = self.db.epoch

        def save(t):
            try:
                self.db.change(first, 0, text=t, event=t)
                return True
            except Conflict:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(save, ["A", "B"])), 1)
        winner = self.db.state()["memo"]["body"]
        self.assertTrue(save(winner))
        self.assertEqual(self.db.state()["memo"]["revision"], 1)
        self.write("newer")
        self.assertFalse(save(winner))
        self.assertEqual(self.db.state()["memo"]["body"], "newer")
        self.db.close()

    def v1(self):
        with connection(self.db.live, create=True) as db, db:
            initialize(db)
            db.execute("UPDATE memo SET body='기존 버전'")

    def test_migration_rollback_and_reopen(self):
        self.v1()
        before = self.db.live.read_bytes()
        with patch("pop.storage.upgrade", side_effect=sqlite3.OperationalError("fake")):
            with self.assertRaises(sqlite3.OperationalError):
                self.db.open()
        self.assertEqual(before, self.db.live.read_bytes())
        prior = self.db.backups / self.db.list_backups()[0]
        unpack(prior, self.root / "previous")
        self.assertEqual(verify(self.root / "previous", allow_old=True), 1)
        self.db.open()
        self.assertEqual(verify(self.db.live), 3)
        self.assertEqual(self.db.state()["memo"]["body"], "기존 버전")
        self.write("바꾼 내용")
        self.restore(prior.name)
        self.assertEqual(self.db.state()["memo"]["body"], "기존 버전")
        self.db.close()

    def test_unknown_version_is_not_changed(self):
        self.v1()
        with connection(self.db.live) as db:
            db.execute("PRAGMA user_version=99")
        before = self.db.live.read_bytes()
        with self.assertRaises(InvalidData):
            self.db.open()
        self.assertEqual(before, self.db.live.read_bytes())

    def test_restore_safety_and_stale_window(self):
        self.db.open()
        self.write("버전 A")
        stale = self.db.state()
        backup = self.db.backup()
        self.write("버전 B")
        self.restore(backup)
        self.assertEqual(self.db.state()["memo"]["body"], "버전 A")
        with self.assertRaises(Conflict):
            self.db.change(stale["epoch"], 1, text="stale", event="bad")
        safe = next(s for s in self.db.list_backups() if "restore" in s)
        self.restore(safe)
        self.assertEqual(self.db.state()["memo"]["body"], "버전 B")
        self.db.close()

    def test_offline_copy_if_live_db_unreadable(self):
        self.db.open()
        self.write("복구 대상")
        archive = self.db.backups / self.db.backup()
        self.db.close()
        self.db.live.write_bytes(b"broken test database")
        with self.assertRaises(sqlite3.DatabaseError):
            Store(self.root).open()
        output = self.root / "새 폴더"
        recover(archive, output)
        restored = Store(output)
        restored.open()
        self.assertEqual(restored.state()["memo"]["body"], "복구 대상")
        restored.close()
        with self.assertRaises(FileExistsError):
            recover(archive, self.root)
        self.assertEqual(self.db.live.read_bytes(), b"broken test database")
        archive.write_bytes(b"corrupted backup")
        with self.assertRaises(InvalidData):
            recover(archive, self.root / "unused")
        self.assertFalse((self.root / "unused").exists())

    def test_corrupt_path_and_failed_replacement(self):
        self.db.open()
        self.write("보존")
        name = self.db.backup()
        self.write("현재")
        before = self.db.live.read_bytes()
        with patch("pop.storage.promote", side_effect=PermissionError("read-only")):
            with self.assertRaises(PermissionError):
                self.restore(name)
        self.assertEqual(self.db.live.read_bytes(), before)
        with self.assertRaises(InvalidData):
            self.restore("../" + name)
        archive = self.db.backups / name
        content = bytearray(archive.read_bytes())
        content[-1] ^= 1
        archive.write_bytes(content)
        with self.assertRaises(InvalidData):
            self.restore(name)
        self.assertEqual(self.db.live.read_bytes(), before)
        self.db.close()

    def test_snapshot_while_writing(self):
        self.db.open()

        def edit():
            for i in range(20):
                self.write(str(i))

        with ThreadPoolExecutor(2) as pool:
            job = pool.submit(edit)
            names = [self.db.backup() for _ in range(3)]
            job.result()
        for i, name in enumerate(names):
            copy = self.root / str(i)
            unpack(self.db.backups / name, copy)
            self.assertEqual(verify(copy), 3)
            with connection(copy, readonly=True) as db:
                text, rev = db.execute("SELECT body,revision FROM memo").fetchone()
                self.assertTrue((rev == 0 and text == "") or (rev == int(text) + 1))
        self.db.close()

    def test_killed_process_recovery(self):
        child = """from pop.storage import Store, Path
import sys,os
db=Store(Path(sys.argv[1]))
db.open()
db.change(db.epoch,0,text='저장 완료',event='event')
db.checkpoint(32)
os._exit(17)
"""
        result = subprocess.run([sys.executable, "-c", child, str(self.root)], cwd=BASE)
        self.assertEqual(result.returncode, 17)
        self.db.open()
        d = self.db.state()
        self.assertTrue(d["warning"])
        self.assertEqual(d["memo"]["body"], "저장 완료")
        self.assertEqual(d["timer"]["phase"], "review")
        self.assertEqual(d["timer"]["confirmed"], 32)
        with self.assertRaises(Conflict):
            self.db.checkpoint(800)
        self.db.close()

    def test_interrupted_checkpoint_and_restore(self):
        self.db.open()
        self.db.checkpoint(17)
        snap = self.db.backup()
        self.db.interrupt()
        self.db.interrupt()
        self.assertEqual(self.db.state()["timer"]["phase"], "review")
        self.restore(snap)
        self.assertEqual(self.db.state()["timer"], dict(id=1, phase="review", confirmed=17))
        self.db.close()

    def test_loopback_auth_and_shutdown(self):
        self.db.open()
        with Listener(self.db, UI, "test", lambda _: True) as api:
            for headers, method in [
                ({}, "GET"),
                ({"X-POP": api.token, "Origin": "https://example.invalid"}, "POST"),
                ({"X-POP": api.token, "Host": "example.invalid"}, "GET"),
            ]:
                req = urllib.request.Request(
                    api.origin + "/api/state", headers=headers, method=method
                )
                with self.assertRaises(urllib.error.HTTPError) as e:
                    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req)
                self.assertEqual(e.exception.code, 403)
        self.assertFalse(api.thread.is_alive())
        with socket.socket() as sock:
            self.assertNotEqual(sock.connect_ex(("127.0.0.1", api.port)), 0)
        self.db.close()

    def test_log_does_not_contain_private_text(self):
        log_failure(self.root, "test", PermissionError("개인메모 " + str(self.root)))
        data = (self.root / "errors.log").read_text()
        self.assertIn("PermissionError", data)
        self.assertNotIn("개인메모", data)
        self.assertNotIn(self.root.name, data)

    def test_offscreen_bounds(self):
        self.assertEqual(fit((-1440, 200, 1300, 820), [(0, 0, 1280, 720)]), (0, 0, 1280, 720))
        self.assertEqual(
            fit((-1140, 100, 800, 600), [(-1280, 0, 0, 768), (0, 0, 1920, 1080)]),
            (-1140, 100, 800, 600),
        )
