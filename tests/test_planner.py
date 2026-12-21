import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from pop import planner
from pop.config import BASE
from pop.storage import Store, Conflict, connection, initialize, upgrade, verify, unpack


class PlannerTests(unittest.TestCase):
    def setUp(self):
        (BASE / ".test").mkdir(exist_ok=True)
        folder = tempfile.TemporaryDirectory(dir=BASE / ".test")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store(self.root)

    def item(self, kind="task", **kw):
        return planner.Item(kind=kind, id=str(uuid4()), title="가상 항목", **kw)

    def save(self, item, rev=0, **kwargs):
        self.store.plan(
            self.store.epoch, rev, item=item, request=kwargs.pop("request", str(uuid4())), **kwargs
        )

    def test_previous_version(self):
        with connection(self.store.live, create=True) as db, db:
            initialize(db)
            upgrade(db)
            db.execute("UPDATE memo SET body='이전 한글', revision=9")
            db.execute("UPDATE preferences SET theme='dark',close_action='exit'")
            before = dict(db.execute("SELECT * FROM memo").fetchone())
        original = self.store.live.read_bytes()
        with patch("pop.planner.install", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                self.store.open()
        self.assertEqual(original, self.store.live.read_bytes())
        self.store.open()
        name = self.store.list_backups()[0]
        unpack(self.store.backups / name, self.root / "v2")
        self.assertEqual(verify(self.root / "v2", allow_old=True), 2)
        self.assertEqual(self.store.state()["memo"], before)
        self.assertEqual(self.store.state()["prefs"]["theme"], "dark")
        self.assertEqual(self.store.state()["prefs"]["close_action"], "exit")
        self.save(self.item())
        self.store.restore(name, self.store.epoch, 9, 0, 1)
        (migrated,) = self.store.state()["items"]
        self.assertEqual(migrated["value"]["id"], before["id"])
        self.assertEqual(migrated["value"]["body"], before["body"])
        self.assertEqual(self.store.state()["memo"], before)

    def test_restore_rev_and_idempotency(self):
        self.store.open()
        item = self.item(start="2030-12-01", pin=True)
        request = str(uuid4())
        self.save(item, request=request)
        self.save(item, request=request)
        self.assertEqual(self.store.state()["serial"], 1)
        backup = self.store.backup()
        epoch = self.store.epoch
        with self.assertRaises(Conflict):
            self.save(item)
        self.save(item.model_copy(update={"deleted": True}), 1)
        with self.assertRaises(Conflict):
            self.store.restore(backup, epoch, 0, 0, 1)
        self.store.restore(backup, epoch, 0, 0, 2)
        self.assertEqual(self.store.state()["items"][0]["value"], item.model_dump())
        with self.assertRaises(Conflict):
            self.store.plan(epoch, 1, item=item, request=request)

    def test_restore_does_not_repeat_missed_balloon(self):
        self.store.open()
        item = self.item(start="2020-12-01T02:15", remind=0)
        self.save(item)
        backup = self.store.backup()
        self.assertEqual(self.store.reminders(datetime.now())[0], 1)
        self.store.restore(backup, self.store.epoch, 0, 0, 2)
        self.assertEqual(self.store.reminders(datetime.now())[0], 0)
        self.assertEqual(self.store.state()["items"][0]["alarm"], "fired")

    def test_one_shot(self):
        self.store.open()
        item = self.item(start="2024-12-01T08:30", remind=10)
        self.save(item)
        when = datetime(2024, 12, 1, 8, 20)
        self.assertEqual(self.store.reminders(when - timedelta(seconds=1)), (0, when))
        self.assertEqual(self.store.reminders(when), (1, None))
        self.store.close()
        self.store.open()
        self.assertEqual(self.store.reminders(when), (0, None))
        self.save(item, 2, action="snooze")
        now = datetime.now()
        count, due = self.store.reminders(now)
        self.assertEqual(count, 0)
        self.assertAlmostEqual((due - now).total_seconds(), 300, delta=2)
        self.assertEqual(self.store.reminders(due + timedelta(hours=8)), (1, None))
        self.save(item, 4, action="read")
        self.save(item.model_copy(update={"title": "변경"}), 5)
        self.assertEqual(self.store.reminders(due + timedelta(days=1)), (0, None))

    def test_linked_cancellation_and_restore(self):
        self.store.open()
        task = self.item()
        event = self.item(
            "event", link=task.id, start="2039-12-01T23:30", end="2039-12-02T00:30", remind=0
        )
        note = self.item("note", link=task.id)
        for i in [task, event, note]:
            self.save(i)
        now = datetime(2039, 12, 1, 23, 30)
        self.save(task.model_copy(update={"status": "done"}), 1)
        self.assertEqual(self.store.reminders(now), (0, None))
        self.save(task, 2)
        self.save(task.model_copy(update={"deleted": True}), 3)
        self.assertEqual(self.store.reminders(now), (0, None))
        self.save(task, 4)
        self.assertEqual(self.store.reminders(now), (1, None))
        self.assertEqual(len(self.store.state()["items"]), 3)
        self.assertEqual(verify(self.store.live), 8)

    def test_reschedule_cancel_validation(self):
        self.store.open()
        item = self.item(start="2039-12-01T08:30", remind=0)
        self.save(item)
        later = item.model_copy(update={"start": "2039-12-01T10:30"})
        self.save(later, 1)
        now = datetime(2039, 12, 1, 8, 30)
        self.assertEqual(self.store.reminders(now)[0], 0)
        self.save(later.model_copy(update={"status": "cancel"}), 2)
        self.assertEqual(self.store.reminders(now + timedelta(days=1)), (0, None))
        with self.assertRaises(ValueError):
            self.item(start="2039-12-01", remind=0)
        for url in ("file:///test", "javascript:alert()", "https://user:password@example.org"):
            with self.assertRaises(ValueError):
                self.item("event", url=url, start="2039-01-01", end="2039-01-02", allDay=True)
