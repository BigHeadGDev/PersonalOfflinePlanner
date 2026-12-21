"""Disposable note migration, references, privacy policies and atomic writes."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4
from pop import planner, study, focus, schedule, notes
from pop.storage import Store, Conflict, connection, initialize, upgrade, unpack, utc, verify
from pop.config import BASE


def uid():
    return str(uuid4())


class NoteTests(unittest.TestCase):
    def setUp(self):
        (BASE / ".test").mkdir(exist_ok=True)
        folder = tempfile.TemporaryDirectory(dir=BASE / ".test")
        self.addCleanup(folder.cleanup)
        self.db = Store(Path(folder.name))
        if self._testMethodName != "test_v6":
            self.db.open()

    def save(self, i, revision=0, request=None):
        self.db.plan(self.db.epoch, revision, item=i, request=request or uid())

    def row(self, key):
        return next(v for v in self.db.state()["items"] if v["value"]["id"] == key)

    def test_v6(self):
        with connection(self.db.live, create=True) as db, db:
            initialize(db)
            upgrade(db)
            planner.install(db)
            schedule.install(db, utc())
            focus.install(db)
            study.install(db)
            db.execute("UPDATE memo SET body='기존 빠른 메모장',revision=6")
            scratch = dict(db.execute("SELECT * FROM memo").fetchone())
            task = planner.Item(kind="task", title="원본 할 일", id=uid())
            old = planner.Item(
                kind="note",
                id=uid(),
                title="기존 제목",
                body="한글\r\n  원문",
                link=task.id,
                category="원본",
            )
            for i in [task, old]:
                planner.save(db, i, 0, uid(), utc(), Conflict)
                db.execute(
                    "UPDATE item SET body=? WHERE id=?", (i.model_dump_json(exclude={"note"}), i.id)
                )
            original = db.execute("SELECT body FROM item WHERE id=?", (old.id,)).fetchone()[0]
        before = self.db.live.read_bytes()
        with patch("pop.notes.install", side_effect=OSError), self.assertRaises(OSError):
            self.db.open()
        self.assertEqual(self.db.live.read_bytes(), before)
        self.db.open()
        copy = self.db.root / "previous"
        unpack(self.db.backups / self.db.list_backups()[0], copy)
        self.assertEqual(verify(copy, allow_old=True), 6)
        self.assertEqual(verify(self.db.live), 7)
        with connection(self.db.live, readonly=True) as db:
            self.assertEqual(
                db.execute("SELECT body FROM item WHERE id=?", (old.id,)).fetchone()[0], original
            )
        self.assertEqual(self.row(old.id)["value"], old.model_dump())
        self.assertEqual(self.row(scratch["id"])["value"]["body"], scratch["body"])
        self.assertEqual(self.db.state()["memo"], scratch)
        self.db.close()
        self.db = Store(self.db.root)
        self.db.open()
        self.assertEqual(len(self.db.state()["items"]), 3)

    def test_conversion_and_replay(self):
        n = planner.Item(kind="note", id=uid(), body="문맥 교환")
        self.save(n)
        task = uid()

        def create():
            self.db.note_task(self.db.epoch, 1, n.id, task, "스케줄링 확인")

        with patch("pop.notes.save", side_effect=OSError), self.assertRaises(OSError):
            create()
        self.assertEqual(len(self.db.state()["items"]), 1)
        create()
        create()
        self.assertEqual(len(self.db.state()["items"]), 2)
        with self.assertRaises(Conflict):
            self.db.note_task(self.db.epoch, 1, n.id, uid(), "오래된 초안")
        t = planner.Item(**self.row(task)["value"])
        t.title = "새 이름"
        self.save(t, 1)
        t.deleted = True
        self.save(t, 2)
        note = planner.Item(**self.row(n.id)["value"])
        self.assertEqual(note.body, "문맥 교환")
        self.assertEqual(note.note.refs[0].id, t.id)
        t.deleted = False
        self.save(t, 3)
        note.deleted = True
        self.save(note, 2)
        self.assertFalse(self.row(task)["value"]["deleted"])
        self.assertEqual(verify(self.db.live), 7)

    def test_backup_privacy(self):
        n = planner.Item(
            id=uid(),
            kind="note",
            body="가상 민감 원문",
            pin=True,
            note=planner.NoteInfo(sensitive=True, tags=["개인"]),
        )
        self.assertTrue(n.note.excluded)
        self.assertFalse(notes.shareable(n))
        self.assertFalse(
            notes.shareable(n.model_copy(update={"note": planner.NoteInfo(excluded=True)}))
        )
        self.assertTrue(notes.shareable(n.model_copy(update={"note": None})))
        self.save(n)
        name = self.db.backup()
        before = self.row(n.id)
        n.deleted = True
        self.save(n, 1)
        self.db.restore(name, self.db.epoch, 0, 0, self.db.state()["serial"])
        self.assertEqual(before, self.row(n.id))
        self.assertFalse((self.db.root / "errors.log").exists())

    def test_refs_and_stale(self):
        n = planner.Item(kind="note", id=uid(), body="초안")
        self.save(n)
        n.body = "수정"
        req = uid()
        self.save(n, 1, req)
        self.save(n, 1, req)
        with self.assertRaises(Conflict):
            self.save(n.model_copy(update={"body": "다른 초안"}), 1)
        for kind in ("study", "item"):
            n.note = planner.NoteInfo(refs=[planner.NoteReference(kind=kind, id=uid())])
            with self.assertRaises(ValueError):
                self.save(n, 2)
        self.assertEqual(self.row(n.id)["revision"], 2)
        with self.assertRaises(ValueError):
            planner.NoteInfo(tags=["자료", "자료"])

    def test_links(self):
        urls = [
            "https://example.org/help",
            "javascript:alert(1)",
            "data:text/html,abc",
            "file:///local",
            "https://u:p@example.org",
            "http://x\\a",
            "https://x/ a",
        ]
        n = planner.Item(
            id=uid(), kind="note", body="\n".join("[주소](" + url + ")" for url in urls)
        )
        self.save(n)

        def check(url, revision=1):
            notes.check_url(self.db.live, n.id, revision, url, Conflict)

        check(urls[0])
        for url in urls[1:]:
            with self.assertRaises(ValueError):
                check(url)
        with self.assertRaises(Conflict):
            check("https://example.org/other")
        with self.assertRaises(Conflict):
            check(urls[0], 2)
