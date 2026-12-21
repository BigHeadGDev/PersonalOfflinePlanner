"""Synthetic wall/monotonic/awake clocks. No real profile or sleep required."""

import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
from pop import focus, planner, schedule
from pop.config import BASE
from pop.storage import Store, Conflict, verify, connection, initialize, upgrade, unpack, utc


class FakeTime:
    def __init__(self):
        self.at = [1797386400000, 0, 0, 540]

    def __call__(self):
        return tuple(self.at)

    def add(self, seconds):
        for n in range(3):
            self.at[n] += int(seconds * 1000)


class FocusTests(unittest.TestCase):
    def setUp(self):
        (BASE / ".test").mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=BASE / ".test")
        self.addCleanup(tmp.cleanup)
        self.db = Store(Path(tmp.name))
        self.time = FakeTime()
        self.db.clock = focus.Clock(self.time)
        if self._testMethodName not in ("test_kill", "test_migration"):
            self.db.open()

    def call(self, op, **kw):
        st = self.db.state()
        return self.db.control(
            st["epoch"], st["focus"]["revision"], str(uuid4()), focus.Command(action=op, **kw)
        )

    def session(self):
        return self.db.focused().session

    def start(self, **opts):
        self.call("options", options=focus.Options(**opts))
        self.call("start")

    def test_pause_expiry(self):
        self.start()
        self.time.add(720)
        self.call("pause")
        self.time.add(420)
        self.call("resume")
        self.time.add(780)
        self.assertEqual(self.db.pulse(), "expired")
        self.assertFalse(self.db.pulse())
        s = self.session()
        self.assertEqual(s.elapsed, 1500000)
        self.assertEqual([i.ms for i in s.record.spans], [720000, 780000])
        self.assertEqual(s.record.pauses[0].ms, 420000)
        self.call("save", record=s.record, rest=True)
        self.time.add(300)
        self.assertEqual(self.db.pulse(), "rested")
        self.assertEqual(self.session().phase, "ready")
        self.assertEqual(self.db.state()["records"][0]["restMs"], 300000)
        self.call("next")
        self.time.add(2100)
        self.assertEqual(self.db.pulse(), "expired")
        self.assertEqual(self.session().record.spans[0].ms, 1500000)
        self.assertEqual(self.session().number, 2)

    def test_rest(self):
        self.start(minutes=50, short=10, every=1, long=25, auto=True)
        self.time.add(3000)
        self.db.pulse()
        self.call("save", record=self.session().record, rest=True)
        self.assertEqual(self.session().limit, 1500000)
        self.time.add(1501)
        self.db.pulse()
        self.assertEqual((self.session().number, self.session().elapsed), (2, 0))
        self.time.add(30)
        self.call("finish")
        self.call("save", record=self.session().record, rest=True)
        self.call("skip")
        self.assertEqual(self.session().phase, "ready")
        self.call("discard")
        self.start(mode="countdown", countdown=1)
        self.time.add(75)
        self.db.pulse()
        self.assertEqual(self.session().elapsed, 60000)
        self.assertEqual(self.session().record.mode, "countdown")

    def test_interruption(self):
        self.start(mode="watch")
        self.time.add(60)
        self.db.pulse()
        self.time.at[0] += 3600000
        self.time.at[1] += 3600000
        self.assertEqual(self.db.pulse(), "review")
        self.assertEqual(self.session().elapsed, 60000)
        self.call("resume")
        self.time.add(30)
        self.db.pulse()
        self.time.at[0] -= 300000
        self.assertEqual(self.db.pulse(), "review")
        self.assertEqual(self.session().elapsed, 90000)
        self.call("discard")
        self.start()
        self.time.add(40)
        self.db.pulse()
        self.time.add(9)
        self.db.interrupt("절전")
        self.assertEqual(self.session().elapsed, 40000)
        self.assertEqual(self.session().phase, "recovery")

    def test_kill(self):
        child = """from pop.storage import Store
from pop.focus import Clock,Command
from tests.test_focus import FakeTime
from pathlib import Path
import sys,os
s=Store(Path(sys.argv[1]))
clock=FakeTime()
s.clock=Clock(clock)
s.open()
s.control(s.epoch,0,'run',Command(action='start'))
clock.add(45)
s.pulse()
clock.add(7)
os._exit(19)"""
        proc = subprocess.run([sys.executable, "-c", child, str(self.db.root)], cwd=BASE)
        self.assertEqual(proc.returncode, 19)
        self.db.open()
        self.assertTrue(self.db.warning)
        self.assertEqual((self.session().phase, self.session().elapsed), ("recovery", 45000))
        with self.assertRaises(Conflict):
            self.call("start")
        self.call("save", record=self.session().record)
        self.assertEqual(len(self.db.state()["records"]), 1)

    def test_concurrent(self):
        self.start()
        with self.assertRaises(Conflict):
            self.call("start")
        self.time.add(51)

        def race(cmd):
            rev = self.db.state()["focus"]["revision"]

            def submit(_):
                try:
                    self.db.control(self.db.epoch, rev, str(uuid4()), cmd)
                    return 1
                except Conflict:
                    return 0

            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sum(pool.map(submit, range(2))), 1)

        race(focus.Command(action="finish"))
        race(focus.Command(action="save", record=self.session().record))
        self.assertEqual(len(self.db.state()["records"]), 1)

    def test_actuals(self):
        task = planner.Item(
            id=str(uuid4()), kind="task", title="NCS", goal=20, unit="문제", estimate=90
        )

        def add(item):
            self.db.plan(self.db.epoch, 0, item=item, request=str(uuid4()))

        add(task)
        for k, qty in enumerate((14, 6)):
            b = planner.Item(
                id=str(uuid4()),
                kind="event",
                link=task.id,
                title="NCS",
                start=f"2026-12-15T1{k}:00",
                end=f"2026-12-15T1{k}:30",
            )
            add(b)
            self.call("start", target=b.id)
            self.time.add(500)
            self.call("finish")
            r = self.session().record
            r.quantity = qty
            self.call("save", record=r)
        data = self.db.state()
        self.assertEqual(sum(i["quantity"] for i in data["records"] if i["task"] == task.id), 20)
        self.assertTrue(all(i["value"]["status"] == "open" for i in data["items"]))
        backup = self.db.backup()
        r.quantity = 3
        self.call("edit", record=r)
        self.call("delete", record=r)
        manual = r.model_copy(update={"id": str(uuid4()), "mode": "manual"})
        self.call("edit", record=manual)
        with self.assertRaises(focus.Overlap):
            self.call("restore", record=r)
        self.call("delete", record=manual)
        self.call("restore", record=r)
        self.assertEqual(
            sum(i["quantity"] for i in self.db.state()["records"] if not i["deleted"]), 17
        )
        s = self.db.state()
        self.db.restore(backup, s["epoch"], 0, 0, s["serial"])
        self.assertEqual(data["records"], self.db.state()["records"])

    def test_backup_during_run(self):
        self.start()
        self.time.add(35)
        self.db.pulse()
        snap = self.db.backup()
        with self.assertRaises(Conflict):
            self.db.restore(snap, self.db.epoch, 0, 0, self.db.state()["serial"])
        self.call("discard")
        self.db.restore(snap, self.db.epoch, 0, 0, self.db.state()["serial"])
        self.assertEqual((self.session().phase, self.session().elapsed), ("recovery", 35000))

    def test_migration(self):
        with connection(self.db.live, create=True) as db, db:
            initialize(db)
            upgrade(db)
            planner.install(db)
            schedule.install(db, utc())
            first = planner.Item(
                id=str(uuid4()),
                kind="event",
                status="done",
                title="완료",
                start="2026-01-01T09:00",
                end="2026-01-01T10:30",
            )
            schedule.write(db, first, 0, "one", utc(), Conflict, "최초 배치")
            db.execute("UPDATE item SET body=?", (first.model_dump_json(exclude={"goal", "unit"}),))
        before = self.db.live.read_bytes()
        with patch("pop.focus.install", side_effect=OSError):
            with self.assertRaises(OSError):
                self.db.open()
        self.assertEqual(before, self.db.live.read_bytes())
        self.db.open()
        dest = self.db.root / "before"
        unpack(self.db.backups / self.db.list_backups()[0], dest)
        self.assertEqual(verify(dest, allow_old=True), 4)
        self.assertEqual(verify(self.db.live), 6)
        self.assertEqual(self.db.state()["items"][0]["value"], first.model_dump())
        self.assertEqual(self.db.state()["history"][first.id][0]["start"], first.start)
