"""SQLite state and verified local snapshots. One writer for each data directory."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from . import archive
from .archive import extract as extract_payload, InvalidData, MAGIC as MAGIC, NewerVersion
from . import VERSION, planner, schedule, focus, study, notes, review

APP_ID = 0x504F5001
SCHEMA = 9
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
        if version > SCHEMA:
            raise NewerVersion()
        if version != SCHEMA and not (allow_old and 1 <= version < SCHEMA):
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
    info, fingerprint = extract_payload(archive, candidate)
    try:
        schema = verify(candidate, allow_old=True)
    except sqlite3.DatabaseError as exc:
        if getattr(exc, "sqlite_errorcode", None) in (sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR):
            raise
        raise InvalidData() from exc
    if info is not None and info["schema"] != schema:
        raise InvalidData()
    return dict(
        schema=schema,
        format=2 if info else 1,
        app=info["app"] if info else "",
        created=info["created"] if info else "",
        fingerprint=fingerprint,
    )


def install_backup_settings(db):
    # v8 clients reject unknown JSON keys. Advance the format before writing
    # preferences, and only upgrade an existing user's DB on a verified copy.
    row = db.execute("SELECT body FROM display").fetchone()
    settings = planner.Display.model_validate_json(row[0])
    db.execute("UPDATE display SET body=?", (settings.model_dump_json(),))
    db.execute("PRAGMA user_version=9")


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
            if version < 8:
                schedule.install_origins(db)
                review.install(db)
            install_backup_settings(db)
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
        self.status = archive.Status(self.root)
        self._watch = None
        self._auto_job = None
        self._observed = None

    def open(self):
        self.root.mkdir(parents=True, exist_ok=True)
        archive.directory(self.root, "backups", create=True)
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
                    install_backup_settings(db)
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
            if self._auto_job:
                self._auto_job.cancel()
            self.interrupt()
            if self._watch:
                self._watch = None
                self.automatic()
            self.marker.unlink(missing_ok=True)

    def enable_auto(self, notify):
        self._observed = self.live.stat().st_mtime_ns
        self._watch = notify

    def queue_auto(self):
        # One delayed check per burst of writes, no background polling.
        with self.lock:
            if self._watch and not self._auto_job:
                try:
                    stamp = self.live.stat().st_mtime_ns
                    if (
                        stamp == self._observed
                        or self.status.auto_day == datetime.now().date().isoformat()
                    ):
                        self._observed = stamp
                        return
                except OSError:
                    pass
                self._auto_job = threading.Timer(15, self._automatic_tick)
                self._auto_job.daemon = True
                self._auto_job.start()

    def _automatic_tick(self):
        with self.lock:
            self._auto_job = None
            if not self._watch:
                return
            notify = self._watch
            changed = self.automatic()
        if changed:
            notify()

    def automatic(self, day=None):
        with self.lock:
            today = day or datetime.now().date().isoformat()
            try:
                stamp = self.live.stat().st_mtime_ns
                if stamp == self._observed:
                    return False
                if self.status.auto_day == today:
                    self._observed = stamp
                    return False
                with connection(self.live, readonly=True) as db:
                    settings = planner.Display.model_validate_json(
                        db.execute("SELECT body FROM display").fetchone()[0]
                    )
                if not settings.autoBackup:
                    self._observed = stamp
                    return False
                name = self.backup("auto")
                self._observed = stamp
                self.status.auto_day = today
                self.status.save()
                # Only known automatic files are eligible, after the new one verified.
                old = [n for n in self.list_backups() if n != name and n.endswith("-auto.popbak")]
                for stale in old[settings.autoKeep - 1 :]:
                    self.archive_path(stale).unlink()
            except Exception as exc:
                self.status.failure = archive.error_code(exc)
                self.status.save()
                log_failure(self.root, "automatic", exc)
            return True

    def list_backups(self):
        folder = archive.directory(self.root, "backups")
        return sorted(
            (
                p.name
                for p in folder.glob("*.popbak")
                if archive.PATTERN.fullmatch(p.name) and p.is_file() and not p.is_symlink()
            ),
            key=lambda name: (folder / name).stat().st_mtime_ns,
            reverse=True,
        )

    def archive_path(self, name):
        folder = archive.directory(self.root, "backups")
        if not archive.PATTERN.fullmatch(name):
            raise InvalidData()
        path = folder / name
        if path.is_symlink() or path.resolve().parent != folder or not path.is_file():
            raise InvalidData()
        return path

    def inventory(self):
        try:
            names = self.list_backups()
            sizes = {n: (self.backups / n).stat().st_size for n in names}
            error = self.status.failure
        except (OSError, InvalidData) as exc:
            names, sizes, error = [], {}, archive.error_code(exc)
        return dict(
            backups=names,
            backupInfo=dict(
                sizes=sizes,
                dbSize=self.live.stat().st_size,
                last=self.status.last,
                failure=error,
                autoDay=self.status.auto_day,
                schema=SCHEMA,
            ),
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
                **self.inventory(),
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

    def tray_mode(self):
        with self.lock, connection(self.live, readonly=True) as db:
            return db.execute("SELECT close_action FROM preferences").fetchone()[0] == "tray"

    def tray_state(self):
        with self.lock, connection(self.live, readonly=True) as db:
            state, rev, _ = focus.load(db)
            return state.session.phase if state.session else "idle", rev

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
        with self.lock:
            try:
                if kind not in ("manual", "restore", "migration", "auto"):
                    raise InvalidData()
                dest = archive.directory(self.root, "backups", create=True)
                name = archive.filename(kind)
                archive.reserve(self.root, 3 * self.live.stat().st_size)
                with tempfile.TemporaryDirectory(dir=self.root) as folder:
                    copy = Path(folder) / "snapshot"
                    target = Path(folder) / "temp.popbak"
                    snapshot(self.live, copy)
                    with connection(copy, readonly=True) as db:
                        schema = db.execute("PRAGMA user_version").fetchone()[0]
                    archive.pack(copy, target, schema)
                    unpack(target, Path(folder) / "verify")
                    target.rename(dest / name)
                self.status.last = name
                self.status.failure = ""
                return name
            except Exception as exc:
                self.status.failure = archive.error_code(exc)
                raise
            finally:
                self.status.save()

    def prepare(self, path, candidate):
        archive.reserve(self.root, 2 * path.stat().st_size + 4 * self.live.stat().st_size)
        info = unpack(path, candidate)
        migrate_copy(candidate)
        with connection(candidate, readonly=True) as db:
            counts = {
                r[0]: r[1]
                for r in db.execute(
                    "SELECT json_extract(body,'$.kind'),count(*) FROM item GROUP BY 1"
                )
            }
            counts["focus"] = db.execute("SELECT count(*) FROM focus_record").fetchone()[0]
            counts["reviews"] = db.execute("SELECT count(*) FROM reflection").fetchone()[0]
            active = focus.load(db)[0].session is not None
        return info | dict(size=path.stat().st_size, counts=counts, active=active)

    def preflight(self, name="", incoming=None):
        with self.lock, tempfile.TemporaryDirectory(dir=self.root) as folder:
            path = incoming if incoming else self.archive_path(name)
            info = self.prepare(path, Path(folder) / "check")
            if incoming:
                name = archive.filename("import")
                incoming.rename(archive.directory(self.root, "backups", create=True) / name)
            state = self.state()
            return info | dict(
                name=name,
                epoch=self.epoch,
                serial=state["serial"],
                revision=state["memo"]["revision"],
                prefs_rev=state["prefs"]["revision"],
            )

    def restore(
        self, name: str, epoch: str, memo_rev: int, prefs_rev: int, serial: int, fingerprint=None
    ):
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
            candidate = Path(folder) / "restore"
            info = self.prepare(self.archive_path(name), candidate)
            if fingerprint is not None and info["fingerprint"] != fingerprint:
                raise Conflict()
            with connection(candidate) as db, db:
                db.execute("UPDATE checkpoint SET phase='review' WHERE phase='active'")
                planner.restore_reminders(db)
                resumed, rev, _ = focus.load(db)
                if self.clock.advance(db, resumed, self.clock.sample(), "백업 복원"):
                    focus.persist(db, resumed, rev + 1, "")
            verify(candidate)
            safe = self.backup("restore")
            rollback = Path(folder) / "rollback"
            unpack(self.archive_path(safe), rollback)
            promote(candidate, self.live)
            try:
                verify(self.live)
                self.state()
            except Exception:
                promote(rollback, self.live)
                verify(self.live)
                raise
            self.clock.reset(resumed.session, self.clock.sample())
            self.epoch = str(uuid4())
            self.expanded_day = None
