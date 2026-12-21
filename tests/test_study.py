"""Synthetic study history, v5 migration, timer inheritance and library conflicts."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from pop import focus, planner, schedule, study
from pop.config import BASE
from pop.storage import (
    Store,
    Conflict,
    InvalidData,
    connection,
    initialize,
    upgrade,
    utc,
    verify,
    unpack,
)
from tests.test_focus import FakeTime


def uid():
    return str(uuid4())


class StudyTests(unittest.TestCase):
    def setUp(self):
        (BASE / ".test").mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=BASE / ".test")
        self.addCleanup(tmp.cleanup)
        self.db = Store(Path(tmp.name))
        self.time = FakeTime()
        self.db.clock = focus.Clock(self.time)
        if self._testMethodName == "test_migration":
            return
        self.db.open()
        self.school, self.dev, _ = self.db.state()["study"]["entries"]
        self.subject = study.Entry(id=uid(), name="NCS", parent=self.school, kind="subject")
        self.book = study.Entry(
            id=uid(), name="자료해석", parent=self.subject.id, kind="book", unit="문제", size=20
        )
        self.write(entry=self.subject)
        self.write(entry=self.book)

    def write(self, **kw):
        self.db.manage(self.db.epoch, self.db.state()["serial"], uid(), study.Edit(**kw))

    def call(self, op, **kw):
        self.db.control(
            self.db.epoch,
            self.db.state()["focus"]["revision"],
            uid(),
            focus.Command(action=op, **kw),
        )

    def test_migration(self):
        with connection(self.db.live, create=True) as db, db:
            initialize(db)
            upgrade(db)
            planner.install(db)
            schedule.install(db, utc())
            focus.install(db)
            task = planner.Item(
                id=uid(), title="NCS", kind="task", goal=20, unit="문제", category="시험"
            )
            schedule.write(db, task, 0, uid(), utc(), Conflict, "최초")
            db.execute("UPDATE item SET body=?", (task.model_dump_json(exclude={"studyId"}),))
            db.execute("UPDATE display SET body=json_remove(body,'$.studyHidden')")
            log = focus.Record(
                id=uid(),
                mode="watch",
                task=task.id,
                title=task.title,
                category="시험",
                spans=[focus.Span(start=0, ms=60000, offset=540)],
                quantity=14,
                unit="문제",
                next="15번 문제",
                nextAuto=True,
            )
            original = log.model_dump_json(
                exclude={
                    "activityId",
                    "subjectId",
                    "studyName",
                    "studyId",
                    "studyCredit",
                    "ranges",
                    "review",
                    "position",
                    "resumeAt",
                }
            )
            db.execute("INSERT INTO focus_record VALUES(?,?)", (log.id, original))
        before = self.db.live.read_bytes()
        with patch("pop.study.install", side_effect=OSError), self.assertRaises(OSError):
            self.db.open()
        self.assertEqual(before, self.db.live.read_bytes())
        self.db.open()
        dest = self.db.root / "before"
        unpack(self.db.backups / self.db.list_backups()[0], dest)
        self.assertEqual(verify(dest, allow_old=True), 5)
        self.assertEqual(verify(self.db.live), 9)
        state = self.db.state()
        self.assertEqual(state["records"], [log.model_dump()])
        self.assertEqual(state["items"][0]["value"], task.model_dump())
        with connection(self.db.live, readonly=True) as db:
            self.assertEqual(db.execute("SELECT body FROM focus_record").fetchone()[0], original)

    def test_identity(self):
        task = planner.Item(
            id=uid(), kind="task", title="NCS", studyId=self.book.id, goal=20, unit="문제"
        )
        block = planner.Item(
            id=uid(),
            kind="event",
            title="공부",
            link=task.id,
            start="2026-01-01T08:00",
            end="2026-01-01T09:00",
        )
        for item in (task, block):
            self.db.plan(self.db.epoch, 0, item=item, request=uid())
        self.call("start", target=block.id)
        self.time.add(60)
        self.call("finish")
        r = self.db.focused().session.record
        self.assertEqual(
            (r.subjectId, r.studyId, r.task, r.studyCredit),
            (self.subject.id, self.book.id, task.id, True),
        )
        r.ranges = [[1, 14]]
        r.quantity = 14
        self.call("save", record=r)
        self.subject.parent = self.dev
        self.subject.name = "개발 과목"
        self.write(entry=self.subject)
        self.book.name = "변경됨"
        self.book.archived = True
        self.write(entry=self.book)
        r.memo = "수정"
        r.studyCredit = False
        r.activityId = self.dev
        r.studyName = "바뀐 이름"
        for op in ("edit", "delete", "restore"):
            self.call(op, record=r)
            (saved,) = self.db.state()["records"]
            self.assertEqual(
                (saved["activityId"], saved["studyCredit"], saved["studyName"], saved["quantity"]),
                (self.school, True, "공부 · NCS · 자료해석", 14),
            )
        self.call("start", target=task.id)
        self.assertFalse(self.db.focused().session.record.studyId)
        self.call("discard")
        self.book.archived = False
        self.write(entry=self.book)
        self.call("start", target=block.id)
        self.assertFalse(self.db.focused().session.record.studyCredit)
        self.call("discard")
        r.studyId = self.dev
        r.ranges = []
        self.call("edit", record=r)
        self.assertFalse(self.db.state()["records"][0]["studyCredit"])

    def test_settings_and_rest(self):
        self.call("start", studyId=self.book.id)
        self.time.add(65)
        self.call("finish")
        self.call("save", record=self.db.focused().session.record, rest=True)
        self.call("skip")
        self.call("next")
        self.assertEqual(self.db.focused().session.record.studyId, self.book.id)
        self.call("discard")
        before = self.db.state()
        self.db.plan(self.db.epoch, before["serial"], display=planner.Display(studyHidden=True))
        self.call("start", studyId=self.book.id)
        self.assertFalse(self.db.focused().session.record.studyId)
        self.call("discard")
        self.assertEqual(self.db.state()["records"], before["records"])

    def test_backup_and_goals(self):
        self.call("start", studyId=self.book.id)
        self.time.add(300)
        self.call("finish")
        r = self.db.focused().session.record
        r.ranges = [[1, 3], [9, 12]]
        r.position = 10
        r.resumeAt = 13
        r.quantity = 7
        self.call("save", record=r)
        for week, value in (("2026-12-07", 10), ("2026-12-14", 20), ("2026-12-14", 30)):
            self.write(
                goal=study.Goal(
                    subject=self.subject.id, week=week, kind="amount", unit="문제", value=value
                )
            )
        self.write(goal=study.Goal(subject=self.subject.id, week=week, kind="time", value=45))
        before = self.db.state()
        self.assertEqual([g["value"] for g in before["study"]["goals"]], [10, 30, 45])
        name = self.db.backup()
        self.call("delete", record=r)
        self.write(entry=self.subject.model_copy(update={"archived": True}))
        self.db.restore(name, self.db.epoch, 0, 0, self.db.state()["serial"])
        for k in ("records", "study"):
            self.assertEqual(before[k], self.db.state()[k])
        with connection(self.db.live) as db, db:
            db.execute("UPDATE focus_record SET body=json_set(body,'$.studyId','unknown')")
        with self.assertRaises(InvalidData):
            verify(self.db.live)

    def test_conflicts_and_ranges(self):
        rev = self.db.state()["serial"]
        request = uid()
        edit = study.Edit(entry=self.subject)
        for _ in range(2):
            self.db.manage(self.db.epoch, rev, request, edit)
        self.assertEqual(self.db.state()["serial"], rev + 1)
        with self.assertRaises(Conflict):
            self.db.manage(self.db.epoch, rev, uid(), edit)
        self.call("start", studyId=self.book.id)
        self.time.add(60)
        self.call("finish")
        r = self.db.focused().session.record
        r.ranges = [[20, 21]]
        with self.assertRaises(ValueError):
            self.call("save", record=r)
        r.ranges = [[15, 20]]
        self.call("save", record=r)
        for updates in ({"unit": "장"}, {"size": 19}, {"parent": self.school}):
            with self.assertRaises(ValueError):
                self.write(entry=self.book.model_copy(update=updates))
        self.assertEqual(verify(self.db.live), 9)
