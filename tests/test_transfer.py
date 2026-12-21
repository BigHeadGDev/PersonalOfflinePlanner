"""Step 09. Only generated profiles and in-process failure injection."""

import csv
import hashlib
import io
import json
from threading import Event
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from pop import VERSION, archive, exports, planner, review, schedule
from pop.config import BASE
from pop.storage import Conflict, Store, connection, verify


def uid():
    return str(uuid4())


def restore(db, proof):
    db.restore(
        *(proof[k] for k in ("name", "epoch", "revision", "prefs_rev", "serial", "fingerprint"))
    )


def legacy(target, payload):
    target.write_bytes(archive.MAGIC + hashlib.sha256(payload).digest() + payload)


class TransferTests(TestCase):
    def setUp(self):
        (BASE / ".test").mkdir(exist_ok=True)
        folder = TemporaryDirectory(dir=BASE / ".test")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = Store(self.root / "source")
        self.db.open()
        self.addCleanup(self.db.close)

    def add(self, title, kind="task", **kw):
        i = planner.Item(id=uid(), kind=kind, title=title, **kw)
        self.db.plan(self.db.epoch, 0, item=i, request=uid())
        return i.id

    def selection(self, kind, keys=(), **kw):
        return exports.Selection(
            epoch=self.db.epoch, serial=self.db.state()["serial"], kind=kind, keys=keys, **kw
        )

    def test_auto(self):
        db = self.db
        db.enable_auto(lambda: None)
        saved = [db.backup(k) for k in ["manual", "restore", "migration"]]
        self.assertFalse(db.automatic("2026-11-01"))
        for i in range(1, 16):
            day = f"2026-11-{i:02d}"
            self.add(day)
            self.assertTrue(db.automatic(day))
            self.add(day + " 오후")
            self.assertFalse(db.automatic(day))
        self.assertEqual(len(db.list_backups()), 17)
        self.assertTrue(set(saved) <= set(db.list_backups()))
        self.assertFalse(db.automatic("2026-11-16"))
        db.plan(db.epoch, db.state()["serial"], display=planner.Display(autoBackup=False))
        self.assertFalse(db.automatic("2026-11-16"))
        db.plan(db.epoch, db.state()["serial"], display=planner.Display(autoKeep=7))
        with patch("pop.archive.pack", side_effect=PermissionError):
            db.automatic("2026-11-16")
        self.assertEqual(archive.Status(db.root).failure, "permission")
        self.assertEqual(len(db.list_backups()), 17)
        self.assertTrue(db.automatic("2026-11-16"))
        self.assertEqual(len(db.list_backups()), 10)
        self.assertEqual(archive.Status(db.root).failure, "")
        self.assertTrue(set(saved) <= set(db.list_backups()))

    def test_delayed_job(self):
        db = self.db
        done = Event()
        db.enable_auto(done.set)
        db.queue_auto()
        self.assertIsNone(db._auto_job)
        self.add("한 번만")
        db.queue_auto()
        self.assertTrue(done.wait(22))
        self.assertIsNone(db._auto_job)
        self.assertEqual(len(db.list_backups()), 1)
        self.add("같은 날")
        db.queue_auto()
        self.assertIsNone(db._auto_job)

    def test_flush_on_exit(self):
        db = self.db
        db.enable_auto(lambda: None)
        self.add("종료 직전")
        db.queue_auto()
        job = db._auto_job
        db.queue_auto()
        self.assertIs(job, db._auto_job)
        db.close()
        self.assertEqual(len(db.list_backups()), 1)
        self.assertEqual(archive.Status(db.root).last, db.list_backups()[0])
        db.open()

    def test_file_errors(self):
        db = self.db
        name = db.backup()
        path = db.backups / name
        blob = path.read_bytes()
        original = db.live.read_bytes()
        header, payload = blob[len(archive.CURRENT) + 32 :].split(b"\n", 1)
        detail = json.loads(header)
        self.assertEqual(detail["app"], VERSION)
        self.assertEqual(
            detail["files"],
            [
                dict(
                    name="pop.sqlite3",
                    size=len(payload),
                    sha256=hashlib.sha256(payload).hexdigest(),
                )
            ],
        )
        with self.assertRaises(archive.InvalidData):
            db.preflight("../" + name)
        with (
            patch("pop.archive.shutil.disk_usage", return_value=SimpleNamespace(free=0)),
            self.assertRaises(OSError) as failure,
        ):
            db.preflight(name)
        self.assertEqual(archive.error_code(failure.exception), "space")
        for bad in (blob[:-1], blob[:-1] + bytes([blob[-1] ^ 1]), b"not POP"):
            path.write_bytes(bad)
            with self.assertRaises(archive.InvalidData):
                db.preflight(name)
        detail["files"][0]["name"] = "../pop.sqlite3"
        raw = json.dumps(detail).encode() + b"\n"
        path.write_bytes(archive.CURRENT + hashlib.sha256(raw).digest() + raw + payload)
        with self.assertRaises(archive.InvalidData):
            db.preflight(name)
        future = self.root / "future"
        future.write_bytes(payload)
        with connection(future) as sql, sql:
            sql.execute("PRAGMA user_version=99")
        legacy(path, future.read_bytes())
        with self.assertRaises(archive.NewerVersion):
            db.preflight(name)
        self.assertEqual(db.live.read_bytes(), original)

    def test_stale_and_rollback(self):
        db = self.db
        proof = db.preflight(db.backup())
        self.add("보존")
        with self.assertRaises(Conflict):
            restore(db, proof)
        new = db.preflight(proof["name"])
        old = db.backups / proof["name"]
        moved = old.read_bytes()
        old.write_bytes((db.backups / db.backup()).read_bytes())
        with self.assertRaises(Conflict):
            restore(db, new)
        old.write_bytes(moved)
        original = db.state()["items"]
        live_checks = []

        def fail_once(p, **kw):
            if p == db.live:
                live_checks.append(p)
                if len(live_checks) == 1:
                    raise OSError("readback")
            return verify(p, **kw)

        with (
            patch("pop.storage.verify", side_effect=fail_once),
            self.assertRaisesRegex(OSError, "readback"),
        ):
            restore(db, new)
        self.assertEqual(len(live_checks), 2)
        self.assertEqual(original, db.state()["items"])
        self.assertTrue(any(n.endswith("-restore.popbak") for n in db.list_backups()))

    def test_v8_settings_and_rollback(self):
        db = self.db
        db.reflect(db.epoch, 0, uid(), review.Reflection(week="2026-12-21", good="기존 회고"))
        self.add("기존 기록")
        db.change(db.epoch, 0, prefs=("dark", "exit"))
        db.close()
        with connection(db.live) as sql, sql:
            sql.execute("PRAGMA user_version=8")
            sql.execute(
                "UPDATE display SET body=?",
                (json.dumps(dict(weekStart=3, timeFormat="clock", compact=True)),),
            )
        original = db.live.read_bytes()
        before = db.state()
        with (
            patch("pop.storage.install_backup_settings", side_effect=OSError),
            self.assertRaises(OSError),
        ):
            db.open()
        self.assertEqual(original, db.live.read_bytes())
        path = db.backups / db.list_backups()[0]
        with (
            self.assertRaises(OSError),
            patch("pop.storage.install_backup_settings", side_effect=OSError),
        ):
            db.preflight(path.name)
        db.open()
        self.assertEqual(verify(db.live), 9)
        self.assertEqual(db.preflight(path.name)["schema"], 8)
        for key in ("items", "history", "reviews", "prefs", "display", "serial"):
            self.assertEqual(before[key], db.state()[key])
        self.assertEqual(db.state()["display"]["weekStart"], 3)
        self.assertTrue(db.state()["display"]["autoBackup"])

    def test_legacy_portability(self):
        db = self.db
        t = planner.Item(id=uid(), kind="task", title="반복", start="2026-12-21")
        db.plan(
            db.epoch,
            0,
            item=t,
            request=uid(),
            scope="create",
            serial=db.state()["serial"],
            pattern=schedule.Pattern(weekdays=[0, 1], until="2026-12-22"),
        )
        db.plan(db.epoch, 1, item=t.model_copy(update={"status": "cancel"}), request=uid())
        self.add(
            "연결",
            "note",
            body="개인 원문",
            note=planner.NoteInfo(
                sensitive=True, excluded=True, refs=[planner.NoteReference(kind="item", id=t.id)]
            ),
        )
        db.close()
        # Downgrade only this generated fixture to the v7 table layout.
        with connection(db.live) as sql, sql:
            sql.execute("DROP TABLE reflection")
            sql.execute("DROP TABLE plan_origin")
            sql.execute("PRAGMA user_version=7")
            sql.execute("""UPDATE display SET body='{"weekStart":0}'""")
        self.assertEqual(verify(db.live, allow_old=True), 7)
        incoming = self.root / "old.popbak"
        legacy(incoming, db.live.read_bytes())
        db.open()
        self.assertTrue(db.list_backups()[0].endswith("-migration.popbak"))
        copy = Store(self.root / "target")
        copy.open()
        self.addCleanup(copy.close)
        proof = copy.preflight(incoming=incoming)
        self.assertEqual((proof["format"], proof["schema"]), (1, 7))
        restore(copy, proof)
        for key in ("items", "occurrences", "display", "study"):
            self.assertEqual(db.state()[key], copy.state()[key])
        self.assertEqual(copy.state()["display"]["weekStart"], 0)
        self.assertEqual(copy.state()["display"]["autoKeep"], 14)
        self.assertTrue(copy.state()["occurrences"])
        self.assertEqual(verify(copy.live), 9)

    def test_selection(self):
        db = self.db
        x = self.add('  =SUM(1,2) "인용"', body="가나다\n두 번째 줄")
        self.add("미선택")
        sel = self.selection("tasks", [x], titles=True, details=True)
        preview = exports.process(db, sel)
        self.assertFalse((db.root / "exports").exists())
        row = list(csv.reader(io.StringIO(preview["text"])))[1]
        self.assertEqual(row[-3], """'  =SUM(1,2) "인용\"""")
        self.assertEqual(row[-1], "가나다\n두 번째 줄")
        for symbol in ("+", "-", "@", "\t", "\n", "＝", "\ufeff=REC"):
            self.assertTrue(exports.cell(symbol + "1").startswith("'"))
        self.assertNotIn("미선택", preview["text"])
        sel.confirm = preview["digest"]
        name = exports.process(db, sel)["name"]
        self.assertEqual(
            (db.root / "exports" / name).read_bytes(), preview["text"].encode("utf-8-sig")
        )
        sel.titles = False
        with self.assertRaises(Conflict):
            exports.process(db, sel)
        self.add("바뀜")
        with self.assertRaises(Conflict):
            exports.process(db, sel)

    def test_privacy(self):
        db = self.db
        ids = [
            self.add(
                "비공개", "note", body="비밀", note=planner.NoteInfo(sensitive=s, excluded=True)
            )
            for s in (True, False)
        ]
        ids.append(self.add("공개", "note", body="한글\n- [ ] 내용"))
        sel = self.selection("notes", ids, titles=True)
        doc = exports.process(db, sel)
        self.assertEqual(doc["count"], 1)
        self.assertIn("한글\n- [ ] 내용", doc["text"])
        self.assertNotIn("비", doc["text"])
        db.reflect(db.epoch, 0, uid(), review.Reflection(week="2026-12-21", good="개인회고"))
        totals = dict(
            plan=7200000,
            credit=5400000,
            focus=7800000,
            study=7800000,
            completed=1,
            tasks=2,
            goal=None,
            extra=1200000,
            outside=1200000,
            groups=[],
            days=[],
        )
        with self.assertRaises(ValueError):
            self.selection("weekly", summary=totals | dict(title="유출"))
        sel = self.selection("weekly", summary=totals, titles=True, details=True, keys=ids)
        result = exports.process(db, sel)["text"]
        for term in ("2026", "비밀", "개인회고", "한글", "https", str(db.root)):
            self.assertNotIn(term, result)
        self.assertIn("130분", result)
        self.assertIn("75%", result)
