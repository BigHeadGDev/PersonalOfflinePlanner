"""D01–D07 persistence checks. No desktop profile is opened."""

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

from pop import planner, schedule
from pop.config import BASE
from pop.storage import Store, Conflict, connection, initialize, upgrade, unpack, verify, utc


def new(title="가상 계획", kind="event", **kw):
    return planner.Item(id=str(uuid4()), title=title, kind=kind, **kw)


def event(day, start="09:00", end="10:00", **kw):
    return new(start=day + "T" + start, end=day + "T" + end, **kw)


def changed(item, **kw):
    return planner.Item.model_validate(item.model_dump() | kw)


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        base = BASE / ".test"
        base.mkdir(exist_ok=True)
        f = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(f.cleanup)
        self.store = Store(Path(f.name))
        self.monday = date.today() + timedelta(days=7 - date.today().weekday())
        if self._testMethodName != "test_v3":
            self.store.open()

    def d(self, n=0):
        return (self.monday + timedelta(days=n)).isoformat()

    def rows(self):
        return {r["value"]["id"]: r for r in self.store.state()["items"]}

    def value(self, key):
        return planner.Item(**self.rows()[key]["value"])

    def edit(self, item, **kw):
        self.store.plan(
            self.store.epoch,
            self.rows().get(item.id, {}).get("revision", 0),
            item=item,
            request=str(uuid4()),
            serial=self.store.state()["serial"],
            **kw,
        )

    def group(self, kind, ids=(), preview=False, **kw):
        s = self.store.state()
        return self.store.batch(
            s["epoch"],
            s["serial"],
            schedule.Batch(kind=kind, ids=list(ids), **kw),
            str(uuid4()),
            preview,
        )

    def test_v3(self):
        task = new(kind="task", status="done")
        slot = event(self.d(), link=task.id)
        alarm = event(self.d(), remind=5)
        with connection(self.store.live, create=True) as db, db:
            initialize(db)
            upgrade(db)
            planner.install(db)
            for item in (task, slot, alarm):
                # Exact Step 03 JSON, without the Step 04 field.
                db.execute(
                    "INSERT INTO item VALUES(?,7,'',?,?,?,'off','')",
                    (item.id, utc(), utc(), item.model_dump_json(exclude={"parked"})),
                )
            db.execute(
                "UPDATE item SET alarm='fired',due=? WHERE id=?", (alarm.alarm_time(), alarm.id)
            )
            db.execute("UPDATE display SET body=?", ('{"system":true,"size":17}',))
            db.execute("UPDATE memo SET body='가상 메모',revision=3")
        original = self.store.live.read_bytes()
        with patch("pop.schedule.install", side_effect=OSError):
            with self.assertRaises(OSError):
                self.store.open()
        self.assertEqual(original, self.store.live.read_bytes())
        self.store.open()
        backup = self.store.list_backups()[0]
        path = self.store.root / "before"
        unpack(self.store.backups / backup, path)
        self.assertEqual(verify(path, allow_old=True), 3)
        self.assertEqual(verify(self.store.live), 7)
        self.assertEqual(self.store.state()["memo"]["body"], "가상 메모")
        self.assertEqual(self.store.state()["display"]["size"], 17)
        self.assertEqual(self.rows()[task.id]["revision"], 7)
        self.assertEqual(self.value(task.id), task)
        self.assertEqual(self.store.state()["history"][slot.id][0]["start"], slot.start)
        self.edit(alarm, action="read")
        self.assertEqual(self.rows()[alarm.id]["alarm"], "read")
        self.store.close()
        self.store.open()
        self.assertEqual(self.value(task.id), task)
        self.assertEqual(self.value(slot.id), slot)

    def test_occurrences(self):
        first = event(self.d(), remind=15)
        self.edit(first, scope="create", pattern=schedule.Pattern(weekdays=list(range(7))))

        def dates():
            return {v["original"]: k for k, v in self.store.state()["occurrences"].items()}

        keys = dates()
        self.assertEqual(len(keys), 43)
        one, two, three, four, five = [self.value(keys[self.d(i)]) for i in range(1, 6)]
        moved = schedule.shifted(one, timedelta(days=1, hours=3))
        self.edit(moved)
        self.edit(changed(two, status="cancel"))
        self.edit(changed(four, status="done"))
        later = schedule.shifted(three, timedelta(hours=1))
        self.edit(
            later, scope="following", pattern=schedule.Pattern(weekdays=[3, 5], until=self.d(12))
        )
        self.assertEqual(self.value(five.id).start, self.d(5) + "T10:00")
        self.assertEqual(self.value(first.id), first)
        self.assertEqual(self.rows()[two.id]["alarm"], "off")
        self.assertTrue(self.value(keys[self.d(13)]).deleted)
        self.edit(
            changed(later, title="전체 변경"),
            scope="all",
            pattern=schedule.Pattern(weekdays=list(range(7)), until=self.d(10)),
        )
        self.store.close()
        self.store.open()
        self.store.expand(self.monday)
        self.assertEqual(keys, dates())
        self.assertEqual(self.value(one.id), moved)
        self.assertEqual(self.value(two.id).status, "cancel")
        self.assertEqual(self.value(four.id).status, "done")
        self.assertEqual(self.value(first.id).start, self.d() + "T10:00")
        self.assertEqual(len([x for x in self.rows().values() if not x["value"]["deleted"]]), 11)
        self.assertEqual(verify(self.store.live), 7)

    def test_weekly_tasks(self):
        task = new(
            kind="task",
            start=self.d(),
            estimate=90,
            checks=[planner.Check(text="첫 단계", done=True)],
        )
        self.edit(task, scope="create", pattern=schedule.Pattern(weekdays=[0]))
        self.assertEqual(sum(r["value"]["checks"][0]["done"] for r in self.rows().values()), 1)
        self.edit(changed(task, status="done"))
        self.store.expand(self.monday + timedelta(days=3650))
        count = len(self.rows())
        self.store.expand(self.monday + timedelta(days=3650))
        self.assertLess(count, 23)
        self.assertEqual(count, len(self.rows()))
        self.assertEqual(sum(e["value"]["status"] == "done" for e in self.rows().values()), 1)

    def test_lock_and_stale_batch(self):
        pattern = schedule.Pattern(weekdays=[0], until=self.d(14))
        first = event(self.d(), fixed=True)
        self.edit(first, scope="create", pattern=pattern)
        free = changed(first, fixed=False)
        self.edit(free, unlock=True)
        with self.assertRaises(schedule.InvalidPlan):
            self.edit(free, scope="all", pattern=pattern)
        self.assertEqual(sum(r["value"]["fixed"] for r in self.rows().values()), 2)
        st = self.store.state()
        cmd = schedule.Batch(kind="push", ids=[free.id])
        self.store.batch(st["epoch"], st["serial"], cmd, str(uuid4()), True)
        self.edit(event(self.d(1)))
        with self.assertRaises(Conflict):
            self.store.batch(st["epoch"], st["serial"], cmd, str(uuid4()), False)
        self.assertEqual(self.value(free.id), free)

    def test_batch_and_undo(self):
        task = new(kind="task", start=self.d() + "T11:00", estimate=90)
        one = event(self.d(), link=task.id)
        two = event(self.d(), "10:00", "10:30", link=task.id)
        locked = event(self.d(), "11:00", "12:00", fixed=True)
        for i in (task, one, two, locked):
            self.edit(i)
        with self.assertRaises(schedule.InvalidPlan):
            self.edit(schedule.shifted(locked, timedelta(hours=1)))
        with self.assertRaises(schedule.InvalidPlan):
            self.group("push", [one.id, locked.id])
        ids = [one.id, two.id]
        preview = self.group("push", ids, True, minutes=60)
        self.assertTrue(preview[1]["overlaps"] and preview[1]["late"])
        self.assertEqual(self.value(one.id), one)
        self.group("push", ids, minutes=60)
        self.assertEqual(self.value(locked.id), locked)
        self.assertEqual(self.value(task.id), task)
        self.store.close()
        self.store.open()
        self.group("undo", undo=self.store.state()["undo"])
        self.assertEqual(self.value(one.id), one)
        self.assertEqual(self.value(two.id), two)
        self.assertEqual(len(self.store.state()["history"][one.id]), 3)
        self.group("tomorrow", ids)
        self.assertEqual(self.value(one.id).start, self.d(1) + "T09:00")
        self.group("park", ids)
        self.assertTrue(self.value(one.id).parked)
        self.edit(changed(self.value(two.id), parked=False))
        with self.assertRaises(Conflict):
            self.group("undo", undo=self.store.state()["undo"])
        self.assertTrue(self.value(one.id).parked)
        self.assertEqual(self.store.state()["timer"]["confirmed"], 0)

    def test_restore_occurrences_and_undo(self):
        first = event(self.d())
        self.edit(first, scope="create", pattern=schedule.Pattern(weekdays=[0], until=self.d(14)))
        self.group("tomorrow", [first.id])
        before = self.store.state()
        backup = self.store.backup()
        self.group("undo", undo=before["undo"])
        current = self.store.state()
        self.store.restore(
            backup,
            current["epoch"],
            current["memo"]["revision"],
            current["prefs"]["revision"],
            current["serial"],
        )
        self.assertEqual(self.store.state()["occurrences"], before["occurrences"])
        self.assertEqual(self.store.state()["history"], before["history"])
        self.assertEqual(self.value(first.id).start, self.d(1) + "T09:00")
        self.group("undo", undo=before["undo"])
        self.assertEqual(self.value(first.id), first)
        self.assertEqual(self.store.state()["occurrences"][first.id]["mode"], "normal")

    def test_copy(self):
        task = new(
            kind="task", estimate=90, status="done", checks=[planner.Check(text="보기", done=True)]
        )
        self.edit(task)
        self.edit(event(self.d(), link=task.id))
        self.edit(event(self.d(), "11:00", "11:30", link=task.id))
        self.edit(
            event(self.d(), "13:00", "14:00"),
            scope="create",
            pattern=schedule.Pattern(weekdays=[0]),
        )
        self.assertEqual(len(self.group("copy", week=self.d(7))), 2)
        self.store.close()
        self.store.open()
        self.assertEqual(self.group("copy", week=self.d(7)), [])
        copied = [
            r["value"]
            for r in self.rows().values()
            if r["value"]["link"] and r["value"]["link"] != task.id
        ]
        self.assertEqual(len(copied), 2)
        self.assertEqual(copied[0]["link"], copied[1]["link"])
        clone = self.value(copied[0]["link"])
        self.assertEqual(clone.status, "open")
        self.assertFalse(clone.checks[0].done)
        self.assertEqual(self.value(task.id), task)
        self.assertEqual(self.store.state()["timer"]["confirmed"], 0)
