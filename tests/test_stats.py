"""Isolated v7 recovery, reflection concurrency and daily selection checks."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from pop import review, schedule, planner, focus, study, notes
from pop.config import BASE
from pop.storage import Store, connection, Conflict, verify, initialize, upgrade, utc, unpack
from tests.test_schedule import new, event


def uid():
    return str(uuid4())


class ReviewTests(TestCase):
    def setUp(self):
        (BASE / ".test").mkdir(exist_ok=True)
        tmp = TemporaryDirectory(dir=BASE / ".test")
        self.addCleanup(tmp.cleanup)
        self.db = Store(Path(tmp.name))

    def test_migration(self):
        db = self.db
        with connection(db.live, create=True) as sql, sql:
            initialize(sql)
            upgrade(sql)
            planner.install(sql)
            schedule.install(sql, utc())
            focus.install(sql)
            study.install(sql)
            notes.install(sql)
            n = new(
                kind="note", body="공유 제외", note=planner.NoteInfo(sensitive=True, excluded=True)
            )
            notes.save(sql, n, 0, uid(), utc(), Conflict)
            sql.execute("UPDATE display SET body='{}'")
        before = db.live.read_bytes()
        with patch("pop.review.install", side_effect=OSError), self.assertRaises(OSError):
            db.open()
        self.assertEqual(before, db.live.read_bytes())
        db.open()
        path = db.root / "v7"
        unpack(db.backups / db.list_backups()[0], path)
        self.assertEqual(verify(path, allow_old=True), 7)
        self.assertEqual(verify(db.live), 8)
        self.assertEqual(db.state()["display"]["weekStart"], 1)
        self.assertIn(n.model_dump(), [e["value"] for e in db.state()["items"]])
        self.assertEqual(db.state()["reviews"], {})

    def test_weeks(self):
        db = self.db
        db.open()
        r = review.Reflection(week="2026-12-21", good="집중")
        request = uid()
        for _ in range(2):
            db.reflect(db.epoch, 0, request, r)
        with self.assertRaises(Conflict):
            db.reflect(db.epoch, 0, uid(), r)
        with self.assertRaises(ValueError):
            review.Reflection(week="2026-12-22")
        backup = db.backup()
        epoch = db.epoch
        db.reflect(epoch, 1, uid(), r.model_copy(update={"adjust": "오전"}))
        db.reflect(epoch, 0, uid(), review.Reflection(week="2026-12-28"))
        db.close()
        db = Store(db.root)
        db.open()
        s = db.state()
        self.assertEqual(len(s["reviews"]), 2)
        self.assertEqual(s["reviews"][r.week]["value"]["adjust"], "오전")
        db.restore(backup, db.epoch, s["memo"]["revision"], s["prefs"]["revision"], s["serial"])
        self.assertEqual(db.state()["reviews"], {r.week: dict(value=r.model_dump(), revision=1)})
        with self.assertRaises(Conflict):
            db.reflect(epoch, 1, uid(), r)

    def test_original_budget(self):
        db = self.db
        db.open()
        i = event("2026-12-21")
        db.plan(db.epoch, 0, item=i, request=uid())
        db.plan(db.epoch, 1, item=i.model_copy(update={"fixed": True}), request=uid())
        self.assertTrue(db.state()["history"][i.id][0]["budget"])
        fixed = event("2026-12-22", fixed=True)
        db.plan(db.epoch, 0, item=fixed, request=uid())
        db.plan(
            db.epoch, 1, item=fixed.model_copy(update={"fixed": False}), unlock=True, request=uid()
        )
        self.assertFalse(db.state()["history"][fixed.id][0]["budget"])

    def test_selected(self):
        db = self.db
        db.open()
        day = "2026-12-21"
        task = new(kind="task", start=day)
        solo = new(kind="task", start=day)
        first = event(day, link=task.id)
        second = event(day, "11:00", "12:00", link=task.id)
        third = event(day, "16:00", "17:00", link=task.id)
        fixed = event("2026-12-22", fixed=True)
        for i in (task, solo, first, second, third, fixed):
            db.plan(db.epoch, 0, item=i, request=uid())

        def rows():
            return {e["value"]["id"]: e for e in db.state()["items"]}

        initial = rows()
        serial = db.state()["serial"]
        args = dict(kind="close", ids=[first.id], defer=[second.id, solo.id])
        for bad in (task, fixed, first):
            with self.assertRaises(schedule.InvalidPlan):
                db.batch(
                    db.epoch, serial, schedule.Batch(**(args | dict(defer=[bad.id]))), uid(), False
                )
        cmd = schedule.Batch(**args)
        preview = db.batch(db.epoch, serial, cmd, uid(), True)
        self.assertEqual(preview[0]["overlaps"], [fixed.title])
        self.assertEqual(initial, rows())
        key = uid()
        for _ in range(2):
            db.batch(db.epoch, serial, cmd, key, False)
        self.assertEqual(rows()[first.id]["value"]["start"], "2026-12-22T09:00")
        self.assertEqual(rows()[third.id], initial[third.id])
        self.assertTrue(rows()[second.id]["value"]["parked"])
        self.assertEqual(rows()[solo.id]["value"]["status"], "hold")
        with self.assertRaises(Conflict):
            db.batch(db.epoch, serial, cmd, uid(), False)
        db.batch(
            db.epoch, db.state()["serial"], schedule.Batch(kind="undo", undo=key), uid(), False
        )
        for k, v in rows().items():
            self.assertEqual(initial[k]["value"], v["value"])
        self.assertEqual(len(db.state()["history"][first.id]), 3)
