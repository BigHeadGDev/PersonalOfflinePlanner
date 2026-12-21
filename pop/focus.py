"""One clock per profile. Timed intervals are half-open and measured in milliseconds."""

import ctypes
import sys
import time
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, model_validator
from .planner import Item, Model
from . import study

TABLES = {
    "focus_state": """CREATE TABLE focus_state (
        id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL,
        request TEXT NOT NULL, body TEXT NOT NULL
    ) STRICT""",
    "focus_record": """CREATE TABLE focus_record (
        id TEXT PRIMARY KEY NOT NULL, body TEXT NOT NULL
    ) STRICT""",
}
Mode = Literal["pomodoro", "watch", "countdown", "manual"]
TICKING = {"running", "rest"}
CHECKPOINT = 30000


class Overlap(ValueError):
    pass


class Options(Model):
    mode: Literal["pomodoro", "watch", "countdown"] = "pomodoro"
    minutes: int = Field(default=25, ge=1, le=720)
    countdown: int = Field(default=10, ge=1, le=1440)
    short: int = Field(default=5, ge=1, le=180)
    long: int = Field(default=20, ge=1, le=240)
    every: int = Field(default=4, ge=1, le=20)
    auto: bool = False
    muted: bool = False
    volume: int = Field(default=45, ge=0, le=100)


class Span(Model):
    start: int = Field(ge=0, le=253402000000000)
    ms: int = Field(ge=0, le=31536000000)
    offset: int = Field(ge=-840, le=840)


class Record(Model):
    studyId: str = ""
    subjectId: str = ""
    activityId: str = ""
    studyName: str = Field(default="", max_length=250)
    studyCredit: bool = False
    review: bool = False
    ranges: list[list[int]] = Field(default_factory=list, max_length=250)
    position: int = Field(default=0, ge=0, le=99999999)
    resumeAt: int = Field(default=0, ge=0, le=99999999)
    id: str
    title: str = Field(min_length=1, max_length=500)
    task: str = ""
    block: str = ""
    category: str = Field(default="", max_length=60)
    mode: Mode
    spans: list[Span]
    pauses: list[Span] = Field(default_factory=list)
    restMs: int = Field(default=0, ge=0, le=86400000)
    quantity: int = Field(default=0, ge=0, le=99999999)
    unit: str = Field(default="", max_length=24)
    memo: str = Field(default="", max_length=1000)
    nextAuto: bool = False
    next: str = Field(default="", max_length=500)
    deleted: bool = False

    @model_validator(mode="after")
    def valid(self):
        UUID(self.id)
        for a, b in self.ranges:
            if not 1 <= a <= b <= 99999999:
                raise ValueError()
        if not self.title.strip() or not self.spans:
            raise ValueError()
        for a, b in zip(self.spans, self.spans[1:]):
            if a.start + a.ms > b.start:
                raise Overlap()
        return self


class Session(Model):
    record: Record
    phase: Literal["running", "paused", "finish", "recovery", "rest", "restPaused", "ready"]
    number: int = Field(default=1, ge=1)
    limit: int = Field(ge=0)
    elapsed: int = Field(default=0, ge=0)
    reason: str = ""
    pauseStart: int = 0
    pauseOffset: int = 0


class State(Model):
    options: Options = Field(default_factory=Options)
    session: Session | None = None


class Command(Model):
    studyId: str | None = None
    action: Literal[
        "options",
        "start",
        "pause",
        "resume",
        "finish",
        "save",
        "discard",
        "skip",
        "next",
        "edit",
        "delete",
        "restore",
    ]
    options: Options | None = None
    record: Record | None = None
    target: str = ""
    rest: bool = False


def install(db):
    for sql in TABLES.values():
        db.execute(sql)
    db.execute("INSERT INTO focus_state VALUES(1,0,'',?)", (State().model_dump_json(),))
    db.execute("PRAGMA user_version=5")


def load(db):
    row = db.execute("SELECT * FROM focus_state").fetchone()
    return State.model_validate_json(row["body"]), row["revision"], row["request"]


def records(db):
    return [Record.model_validate_json(r[0]) for r in db.execute("SELECT body FROM focus_record")]


def validate(db):
    state, _, _ = load(db)
    for row in db.execute("SELECT * FROM focus_record"):
        r = Record.model_validate_json(row["body"])
        if r.id != row["id"] or not any(s.ms for s in r.spans):
            raise ValueError()
    if (
        state.session
        and state.session.phase in ("rest", "restPaused", "ready")
        and not db.execute(
            "SELECT 1 FROM focus_record WHERE id=?", (state.session.record.id,)
        ).fetchone()
    ):
        raise ValueError()


def now():
    wall = time.time_ns() // 1000000
    mono = time.monotonic_ns() // 1000000
    awake = mono
    if sys.platform == "win32":
        unbiased = ctypes.c_ulonglong()
        if ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(unbiased)):
            awake = unbiased.value // 10000
    offset = int(datetime.fromtimestamp(wall / 1000).astimezone().utcoffset().total_seconds() / 60)
    return wall, mono, awake, offset


def timer_limit(opt):
    return (
        0
        if opt.mode == "watch"
        else 60000 * (opt.minutes if opt.mode == "pomodoro" else opt.countdown)
    )


def lookup(db, key):
    row = db.execute("SELECT body FROM item WHERE id=?", (key,)).fetchone()
    if row is None:
        raise ValueError()
    return Item.model_validate_json(row[0])


def blank_span(at):
    return Span(start=at[0], ms=0, offset=at[3])


def begin(db, opt, target, at, number=1, studyId=None):
    i = lookup(db, target) if target else None
    block = i if i and i.kind == "event" else None
    task = lookup(db, i.link) if block and i.link else i if i and i.kind == "task" else None
    if (i and (i.deleted or i.kind == "note" or i.parked)) or (task and task.deleted):
        raise ValueError()
    source = task or block
    r = Record(
        id=str(uuid4()),
        title=source.title
        if source
        else ("카운트다운" if opt.mode == "countdown" else "바로 집중"),
        category=source.category if source else "",
        mode=opt.mode,
        task=task.id if task else "",
        block=block.id if block else "",
        unit=task.unit if task else "",
        spans=[blank_span(at)],
    )
    directory = study.load(db)
    if (
        opt.mode != "countdown"
        and not db.execute("SELECT json_extract(body,'$.studyHidden') FROM display").fetchone()[0]
    ):
        key = (
            studyId
            if studyId is not None
            else ((block and block.studyId) or (source and source.studyId) or "")
        )
        path = directory.chain(key)
        if path and not any(i.archived for i in path):
            r.studyId = key
            if not source:
                r.title = path[-1].name
    study.bind(directory, r)
    return Session(record=r, phase="running", number=number, limit=timer_limit(opt))


def save_record(db, r):
    if not r.deleted:
        if not all(s.ms for s in r.spans) or (r.quantity and not r.unit.strip()):
            raise ValueError()
        if r.task and lookup(db, r.task).kind != "task":
            raise ValueError()
        if r.block and lookup(db, r.block).kind != "event":
            raise ValueError()
        for old in records(db):
            if old.deleted or old.id == r.id:
                continue
            if any(
                a.start < b.start + b.ms and b.start < a.start + a.ms
                for a in old.spans
                for b in r.spans
            ):
                raise Overlap()
    db.execute(
        "INSERT INTO focus_record VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
        (r.id, r.model_dump_json()),
    )


def following(db, opt, previous, at):
    r = previous.record
    new = begin(db, opt, r.block or r.task, at, number=previous.number + 1, studyId=r.studyId)
    if not r.task and not r.block:
        new.record.title = r.title
        new.record.category = r.category
        new.record.unit = r.unit
    return new


def save_rest(db, s):
    s.record.restMs = s.elapsed
    db.execute(
        "UPDATE focus_record SET body=? WHERE id=?", (s.record.model_dump_json(), s.record.id)
    )


def apply(db, state, command, at, conflict):
    c = command
    op = c.action
    s = state.session
    r = c.record
    opt = state.options
    if op == "options" and c.options:
        if s and c.options.model_dump(exclude={"muted", "volume"}) != opt.model_dump(
            exclude={"muted", "volume"}
        ):
            raise conflict()
        state.options = c.options
    elif op == "start" and not s:
        state.session = begin(db, opt, c.target, at, studyId=c.studyId)
    elif op in ("edit", "delete", "restore") and not s and r:
        row = db.execute("SELECT body FROM focus_record WHERE id=?", (r.id,)).fetchone()
        prev = Record.model_validate_json(row[0]) if row else None
        if op == "edit":
            if (
                r.deleted
                or (prev and (prev.deleted or r.mode != prev.mode))
                or (not prev and r.mode != "manual")
            ):
                raise conflict()
            study.bind(study.load(db), r, prev)
        else:
            if not prev or prev.deleted != (op == "restore"):
                raise conflict()
            r = prev.model_copy(update={"deleted": op == "delete"})
        save_record(db, r)
    elif not s:
        raise conflict()
    elif op == "discard":
        if s.phase in ("rest", "restPaused"):
            save_rest(db, s)
        state.session = None
    elif op == "pause" and s.phase in TICKING:
        s.phase = "paused" if s.phase == "running" else "restPaused"
        s.pauseStart, s.pauseOffset = at[0], at[3]
    elif op == "resume" and s.phase in ("paused", "recovery", "restPaused", "finish"):
        if s.limit and s.elapsed >= s.limit:
            raise conflict()
        if s.phase == "restPaused":
            s.phase = "rest"
        else:
            if s.pauseStart and at[0] > s.pauseStart:
                s.record.pauses.append(
                    Span(start=s.pauseStart, ms=at[0] - s.pauseStart, offset=s.pauseOffset)
                )
            s.phase = "running"
            s.record.spans.append(blank_span(at))
        s.reason = ""
        s.pauseStart = 0
    elif op == "finish" and s.phase in ("running", "paused"):
        if s.phase == "paused" and at[0] > s.pauseStart:
            s.record.pauses.append(
                Span(start=s.pauseStart, ms=at[0] - s.pauseStart, offset=s.pauseOffset)
            )
        s.phase = "finish"
        s.pauseStart, s.pauseOffset = at[0], at[3]
    elif op == "save" and s.phase in ("finish", "recovery") and r:
        if r.id != s.record.id or r.mode != s.record.mode or r.deleted:
            raise conflict()
        study.bind(study.load(db), r, s.record)
        r.pauses = s.record.pauses
        save_record(db, r)
        if c.rest and r.mode == "pomodoro":
            duration = opt.long if s.number % opt.every == 0 else opt.short
            state.session = Session(record=r, phase="rest", limit=duration * 60000, number=s.number)
        else:
            state.session = None
    elif op == "skip" and s.phase in ("rest", "restPaused"):
        save_rest(db, s)
        s.phase = "ready"
    elif op == "next" and s.phase == "ready":
        state.session = following(db, opt, s, at)
    else:
        raise conflict()


class Clock:
    """Read-only projections never accrue time. Only a committed checkpoint advances the anchor."""

    def __init__(self, sample=now):
        self.sample = sample
        self.anchor = None
        self.running = False
        self.limit = 0

    def reset(self, session, at):
        self.anchor = at
        self.running = bool(session and session.phase in TICKING)
        self.limit = (session.limit - session.elapsed) if self.running and session.limit else 0

    def delta(self, at):
        if not self.running:
            return 0
        w, m, a, zone = self.anchor
        delta = at[1] - m
        if (
            delta < 0
            or abs(at[0] - w - delta) > 1500
            or abs(at[2] - a - delta) > 1500
            or zone != at[3]
        ):
            return None
        return delta

    def due(self, at):
        if not self.running:
            return False
        delta = self.delta(at)
        return delta is None or delta >= CHECKPOINT or (self.limit and delta >= self.limit)

    def interval(self):
        if not self.running:
            return 0
        elapsed = self.delta(self.sample()) or 0
        return max(50, min(CHECKPOINT, self.limit or CHECKPOINT) - elapsed)

    def snapshot(self, db):
        state, rev, _ = load(db)
        extra = self.delta(self.sample()) or 0
        s = state.session
        if s and s.phase in TICKING:
            s.elapsed += min(s.limit - s.elapsed, extra) if s.limit else extra
        return dict(
            focus=state.model_dump() | dict(revision=rev),
            records=[r.model_dump() for r in records(db)],
        )

    def advance(self, db, state, at, interrupt):
        s = state.session
        if not s:
            return ""
        delta = self.delta(at)
        if interrupt or delta is None:
            if s.phase in ("running", "paused"):
                s.phase = "recovery"
                s.reason = interrupt or "시스템 시각 또는 절전 상태 변경"
                s.pauseStart = 0
                return "review"
            if s.phase == "rest":
                s.phase = "restPaused"
                return "review"
            return ""
        if s.phase not in TICKING:
            return ""
        step = min(s.limit - s.elapsed, delta) if s.limit else delta
        s.elapsed += step
        if s.phase == "running":
            s.record.spans[-1].ms += step
        if s.limit and s.elapsed >= s.limit:
            if s.phase == "running":
                s.phase = "finish"
                return "expired"
            save_rest(db, s)
            s.phase = "ready"
            if state.options.auto:
                try:
                    state.session = following(db, state.options, s, at)
                except ValueError:
                    pass
            return "rested"
        return ""


def persist(db, state, revision, request):
    State.model_validate_json(state.model_dump_json())
    db.execute(
        "UPDATE focus_state SET body=?,revision=?,request=? WHERE id=1",
        (state.model_dump_json(), revision, request),
    )
