"""SQLite state and verified local snapshots. One writer for each data directory."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from . import VERSION, planner, schedule, focus, study, notes, review

APP_ID = 0x504F5001
SCHEMA = 8
MAGIC = b"POP backup v1\n"
NOTE_SQL = """CREATE TABLE memo (
    id TEXT PRIMARY KEY NOT NULL,
    body TEXT NOT NULL,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    archived INTEGER NOT NULL DEFAULT 0 CHECK(archived in (0,1)),
    revision INTEGER NOT NULL CHECK(revision>=0),
    event TEXT NOT NULL
) STRICT"""
PREF_SQL = """CREATE TABLE preferences (
    id INTEGER PRIMARY KEY CHECK(id=1),
    theme TEXT NOT NULL CHECK(theme in ('light','dark')),
    close_action TEXT NOT NULL CHECK(close_action in ('tray','exit')),
    revision INTEGER NOT NULL CHECK(revision>=0)
) STRICT"""
GUARD_SQL = """CREATE TABLE checkpoint (
    id INTEGER PRIMARY KEY CHECK(id=1),
    phase TEXT NOT NULL CHECK(phase in ('idle','active','review')),
    confirmed INTEGER NOT NULL CHECK(confirmed>=0)
) STRICT"""


class Conflict(Exception):
    """The editor must compare its draft with a new snapshot."""


class InvalidData(Exception):
    """Do not change a database with an unknown shape or failed integrity check."""


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@contextmanager
def connection(path: Path, *, create=False, readonly=False):
    mode = "ro" if readonly else ("rwc" if create else "rw")
    db = sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        yield db
    finally:
        db.close()


def initialize(db):
    db.execute(f"PRAGMA application_id={APP_ID}")
    db.execute(NOTE_SQL)
    now = utc()
    db.execute("INSERT INTO memo VALUES(?,?,?,?,0,0,'')", (str(uuid4()), "", now, now))
    db.execute("PRAGMA user_version=1")


def upgrade(db):
    db.execute(PREF_SQL)
    db.execute("INSERT INTO preferences VALUES(1,'light','tray',0)")
    db.execute(GUARD_SQL)
    db.execute("INSERT INTO checkpoint VALUES(1,'idle',0)")
    db.execute("PRAGMA user_version=2")


def verify(path: Path, *, allow_old=False):
    with connection(path, readonly=True) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if db.execute("PRAGMA application_id").fetchone()[0] != APP_ID:
            raise InvalidData()
        if version != SCHEMA and not (allow_old and version in (1, 2, 3, 4, 5, 6, 7)):
            raise InvalidData()
        actual = dict(db.execute("SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL"))
        expected = {"memo": NOTE_SQL}
        if version >= 2:
            expected.update(preferences=PREF_SQL, checkpoint=GUARD_SQL)
        if version >= 3:
            expected.update(item=planner.ITEM_SQL, display=planner.DISPLAY_SQL)
        if version >= 4:
            expected.update(schedule.TABLES)
        if version >= 5:
            expected.update(focus.TABLES)
        if version >= 6:
            expected["study"] = study.SQL
        if version >= 8:
            expected["reflection"] = review.SQL
            expected["plan_origin"] = schedule.ORIGIN_SQL
        if actual != expected or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise InvalidData()
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise InvalidData()
        for name in (
            expected.keys()
            - {"item", "focus_record", "reflection", "plan_origin"}
            - schedule.TABLES.keys()
        ):
            if db.execute(f"SELECT count(*) FROM {name}").fetchone()[0] != 1:
                raise InvalidData()
        try:
            if version >= 3:
                planner.validate(db)
            if version >= 4:
                schedule.validate(db)
            if version >= 5:
                focus.validate(db)
            if version >= 6:
                study.validate(db)
            if version >= 7:
                notes.validate(db)
            if version >= 8:
                review.snapshot(db)
            UUID(db.execute("SELECT id FROM memo").fetchone()[0])
        except ValueError as exc:
            raise InvalidData() from exc
        return version


def snapshot(src: Path, dest: Path):
    # SQLite's online backup returns a consistent snapshot even during other reads.
    with connection(src, readonly=True) as source, connection(dest, create=True) as target:
        source.backup(target)
    verify(dest, allow_old=True)


def promote(candidate: Path, live: Path):
    # Never mix a database with a journal that belongs to a different generation.
    if any(Path(str(live) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise InvalidData()
    with candidate.open("rb+") as f:
        os.fsync(f.fileno())
    os.replace(candidate, live)


def unpack(archive: Path, candidate: Path):
    with archive.open("rb") as data, candidate.open("xb") as target:
        if data.read(len(MAGIC)) != MAGIC:
            raise InvalidData()
        digest = data.read(32)
        shutil.copyfileobj(data, target)
    with candidate.open("rb") as data:
        if hashlib.file_digest(data, "sha256").digest() != digest:
            raise InvalidData()
    verify(candidate, allow_old=True)


def migrate_copy(candidate: Path):
    version = verify(candidate, allow_old=True)
    if version < SCHEMA:
        with connection(candidate) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if version == 1:
                upgrade(db)
            if version < 3:
                planner.install(db)
            if version < 4:
                schedule.install(db, utc())
            if version < 5:
                focus.install(db)
            if version < 6:
                study.install(db)
            if version < 7:
                notes.install(db)
            schedule.install_origins(db)
            review.install(db)
    verify(candidate)


def log_failure(root: Path, operation: str, error: Exception):
    # Exception messages, SQL, request bodies and paths can contain private text.
    try:
        with (root / "errors.log").open("a", encoding="utf8") as f:
            f.write(
                json.dumps(dict(at=utc(), app=VERSION, op=operation, error=type(error).__name__))
                + "\n"
            )
    except OSError:
        pass


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.live = self.root / "pop.sqlite3"
        self.backups = self.root / "backups"
        self.marker = self.root / ".running"
        self.lock = threading.RLock()
        self.epoch = str(uuid4())
        self.warning = False
        self.clock = focus.Clock()

    def open(self):
        self.backups.mkdir(parents=True, exist_ok=True)
        self.warning = self.marker.exists()
        if not self.live.exists():
            # A missing live file in an existing profile must not silently replace records.
            if self.warning or self.list_backups():
                raise InvalidData()
            with tempfile.TemporaryDirectory(dir=self.root) as folder:
                new = Path(folder) / "new"
                with connection(new, create=True) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    initialize(db)
                    upgrade(db)
                    planner.install(db)
                    schedule.install(db, utc())
                    focus.install(db)
                    study.install(db)
                    notes.install(db)
                    schedule.install_origins(db)
                    review.install(db)
                verify(new)
                promote(new, self.live)
        else:
            # Let SQLite finish any interrupted rollback journal before validation.
            with connection(self.live) as db:
                db.execute("SELECT count(*) FROM sqlite_schema").fetchone()
            if verify(self.live, allow_old=True) < SCHEMA:
                self.backup("migration")
                with tempfile.TemporaryDirectory(dir=self.root) as folder:
                    new = Path(folder) / "migration"
                    snapshot(self.live, new)
                    migrate_copy(new)
                    promote(new, self.live)
        self.expanded_day = None
        self.expand(datetime.now().date())
        self.marker.write_text(utc(), encoding="ascii")
        self.interrupt()

    def close(self):
        with self.lock:
            self.interrupt()
            self.marker.unlink(missing_ok=True)

    def list_backups(self):
        return sorted(
            (
                p.name
                for p in self.backups.glob("*.popbak")
                if p.is_file()
                and not p.is_symlink()
                and re.fullmatch(
                    r"\d{8}-\d{6}-[a-f0-9]{8}-(manual|migration|restore)\.popbak", p.name
                )
            ),
            key=lambda name: (self.backups / name).stat().st_mtime_ns,
            reverse=True,
        )

    def state(self):
        with self.lock, connection(self.live, readonly=True) as db:
            return dict(
                **planner.state(db),
                **schedule.snapshot(db),
                study=study.load(db).model_dump(),
                reviews=review.snapshot(db),
                **self.clock.snapshot(db),
                epoch=self.epoch,
                warning=self.warning,
                backups=self.list_backups(),
                memo=dict(db.execute("SELECT * FROM memo").fetchone()),
                prefs=dict(db.execute("SELECT * FROM preferences").fetchone()),
                timer=dict(db.execute("SELECT * FROM checkpoint").fetchone()),
            )

    def change(self, epoch: str, revision: int, *, text=None, event=None, prefs=None):
        with self.lock:
            if epoch != self.epoch:
                raise Conflict()
            with connection(self.live) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if prefs is None:
                    old = db.execute("SELECT * FROM memo").fetchone()
                    if event and old["event"] == event and old["body"] == text:
                        return
                    if old["revision"] != revision or not event:
                        raise Conflict()
                    db.execute(
                        """UPDATE memo SET body=?, event=?, updated=?,
                                  revision=revision+1 WHERE id=?""",
                        (text, event, utc(), old["id"]),
                    )
                    notes.sync_scratch(db, event, Conflict)
                else:
                    changed = db.execute(
                        """UPDATE preferences SET theme=?,close_action=?,
                                           revision=revision+1 WHERE revision=?""",
                        (*prefs, revision),
                    )
                    if changed.rowcount != 1:
                        raise Conflict()

    def plan(
        self,
        epoch,
        revision,
        *,
        item=None,
        request=None,
        action="save",
        display=None,
        scope="one",
        pattern=None,
        unlock=False,
        serial=None,
    ):
        with self.lock, connection(self.live) as db, db:
            if epoch != self.epoch:
                raise Conflict()
            db.execute("BEGIN IMMEDIATE")
            if display is not None:
                if not db.execute(
                    "UPDATE display SET revision=revision+1,body=? WHERE revision=?",
                    (display.model_dump_json(), revision),
                ).rowcount:
                    raise Conflict()
            else:
                if item.kind == "note":
                    notes.save(db, item, revision, request, utc(), Conflict)
                    return
                if item.studyId:
                    study.load(db).chain(item.studyId)
                schedule.edit(
                    db,
                    item,
                    revision,
                    request,
                    utc(),
                    Conflict,
                    action,
                    scope,
                    pattern,
                    unlock,
                    serial,
                )

    def note_task(self, epoch, revision, key, task_id, title):
        with self.lock, connection(self.live) as db, db:
            if epoch != self.epoch:
                raise Conflict()
            db.execute("BEGIN IMMEDIATE")
            notes.make_task(db, key, revision, task_id, title, utc(), Conflict)

    def reflect(self, epoch, revision, request, value):
        with self.lock, connection(self.live) as db, db:
            if epoch != self.epoch:
                raise Conflict()
            db.execute("BEGIN IMMEDIATE")
            review.save(db, revision, request, value, Conflict)

    def manage(self, epoch, revision, request, edit):
        with self.lock, connection(self.live) as db, db:
            if epoch != self.epoch:
                raise Conflict()
            db.execute("BEGIN IMMEDIATE")
            study.change(db, revision, request, edit, Conflict)

    def expand(self, center):
        with self.lock, connection(self.live) as db, db:
            before = db.total_changes
            schedule.materialize(db, center, utc(), Conflict)
            if center == datetime.now().date():
                self.expanded_day = center
            return db.total_changes > before

    def batch(self, epoch, serial, command, request, preview):
        with self.lock, connection(self.live) as db, db:
            if epoch != self.epoch:
                raise Conflict()
            db.execute("BEGIN IMMEDIATE")
            return schedule.batch(db, command, serial, request, utc(), Conflict, preview)

    def has_repeats(self):
        with self.lock, connection(self.live, readonly=True) as db:
            return db.execute("SELECT 1 FROM series LIMIT 1").fetchone() is not None

    def reminders(self, now):
        with self.lock, connection(self.live) as db, db:
            return planner.fire(db, now)

    def pulse(self, reason="", force=False):
        """The Windows host arms a single deadline. Ordinary reads never write to SQLite."""
        with self.lock:
            at = self.clock.sample()
            if not reason and not force and not self.clock.due(at):
                return ""
            with connection(self.live) as db, db:
                db.execute("BEGIN IMMEDIATE")
                state, rev, request = focus.load(db)
                event = self.clock.advance(db, state, at, reason)
                if event or self.clock.running:
                    focus.persist(db, state, rev + bool(event), request)
            self.clock.reset(state.session, at)
            return event

    def control(self, epoch, revision, request, command):
        with self.lock:
            if epoch != self.epoch:
                raise Conflict()
            at = self.clock.sample()
            with connection(self.live) as db, db:
                db.execute("BEGIN IMMEDIATE")
                state, rev, last = focus.load(db)
                if request == last:
                    return ""
                if rev != revision:
                    raise Conflict()
                event = self.clock.advance(db, state, at, "")
                if not event:
                    focus.apply(db, state, command, at, Conflict)
                    db.execute("UPDATE display SET revision=revision+1")
                focus.persist(db, state, rev + 1, last if event else request)
            self.clock.reset(state.session, at)
            return event

    def focused(self):
        with self.lock, connection(self.live, readonly=True) as db:
            return focus.load(db)[0]

    def checkpoint(self, confirmed: int):
        """Internal E04 seam. Call only with verified active seconds; no wall-time inference."""
        with self.lock, connection(self.live) as db, db:
            if not db.execute(
                """UPDATE checkpoint SET phase='active',confirmed=?
                               WHERE phase!='review' AND confirmed<=?""",
                (confirmed, confirmed),
            ).rowcount:
                raise Conflict()

    def interrupt(self, reason="이전 실행 중단"):
        with self.lock, connection(self.live) as db, db:
            self.pulse(reason)
            if db.execute("SELECT phase FROM checkpoint").fetchone()[0] == "active":
                db.execute("UPDATE checkpoint SET phase='review'")

    def backup(self, kind="manual"):
        name = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8] + f"-{kind}.popbak"
        with self.lock, tempfile.TemporaryDirectory(dir=self.root) as folder:
            copy = Path(folder) / "snapshot"
            archive = Path(folder) / "temp.popbak"
            snapshot(self.live, copy)
            with copy.open("rb") as data, archive.open("xb") as out:
                out.write(MAGIC)
                out.write(hashlib.file_digest(data, "sha256").digest())
                data.seek(0)
                shutil.copyfileobj(data, out)
                out.flush()
                os.fsync(out.fileno())
            unpack(archive, Path(folder) / "verify")
            os.replace(archive, self.backups / name)
        return name

    def restore(self, name: str, epoch: str, memo_rev: int, prefs_rev: int, serial: int):
        with self.lock, tempfile.TemporaryDirectory(dir=self.root) as folder:
            state = self.state()
            if state["focus"]["session"]:
                raise Conflict()
            if (epoch, memo_rev, prefs_rev, serial) != (
                self.epoch,
                state["memo"]["revision"],
                state["prefs"]["revision"],
                state["serial"],
            ):
                raise Conflict()
            if name not in self.list_backups():
                raise InvalidData()
            candidate = Path(folder) / "restore"
            unpack(self.backups / name, candidate)
            migrate_copy(candidate)
            with connection(candidate) as db, db:
                db.execute("UPDATE checkpoint SET phase='review' WHERE phase='active'")
                planner.restore_reminders(db)
                resumed, rev, _ = focus.load(db)
                if self.clock.advance(db, resumed, self.clock.sample(), "백업 복원"):
                    focus.persist(db, resumed, rev + 1, "")
            verify(candidate)
            self.backup("restore")
            promote(candidate, self.live)
            self.epoch = str(uuid4())
            self.expanded_day = None
