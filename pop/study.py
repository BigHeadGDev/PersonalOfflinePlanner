"""Stable activity/subject/book IDs, dated weekly targets and immutable log classifications."""

import json
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator
from .planner import Model

SQL = """CREATE TABLE study (
    id INTEGER PRIMARY KEY CHECK(id=1), request TEXT NOT NULL, body TEXT NOT NULL
) STRICT"""


class Entry(Model):
    id: str
    kind: Literal["activity", "subject", "book"]
    name: str = Field(min_length=1, max_length=80)
    parent: str = ""
    group: str = Field(default="", max_length=60)
    color: str = Field(default="#30745e", pattern="^#[a-fA-F0-9]{6}$")
    archived: bool = False
    credit: bool = False
    unit: str = Field(default="", max_length=24)
    size: int = Field(default=0, ge=0, le=99999999)

    @model_validator(mode="after")
    def valid(self):
        UUID(self.id)
        if not self.name.strip() or (self.kind == "book" and not self.unit.strip()):
            raise ValueError()
        if (self.kind != "book" and (self.unit or self.size)) or (
            self.kind != "activity" and self.credit
        ):
            raise ValueError()
        return self


class Goal(Model):
    subject: str = ""
    week: str
    kind: Literal["time", "amount"]
    unit: str = Field(default="", max_length=24)
    value: int = Field(ge=0, le=99999999)

    @model_validator(mode="after")
    def valid(self):
        d = date.fromisoformat(self.week)
        if d.weekday() or self.week != d.isoformat():
            raise ValueError()
        if self.kind == "amount" and (not self.subject or not self.unit.strip()):
            raise ValueError()
        if self.kind == "time" and self.unit:
            raise ValueError()
        return self

    @property
    def key(self):
        return self.subject, self.kind, self.unit, self.week


class Directory(Model):
    entries: dict[str, Entry] = Field(default_factory=dict)
    goals: list[Goal] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid(self):
        for key, i in self.entries.items():
            if key != i.id:
                raise ValueError()
            if i.kind == "activity":
                if i.parent:
                    raise ValueError()
            elif i.parent not in self.entries or self.entries[i.parent].kind != (
                "subject" if i.kind == "book" else "activity"
            ):
                raise ValueError()
        if len({g.key for g in self.goals}) != len(self.goals):
            raise ValueError()
        for g in self.goals:
            if g.subject and (
                g.subject not in self.entries or self.entries[g.subject].kind != "subject"
            ):
                raise ValueError()
        return self

    def chain(self, key):
        path = []
        while key:
            if key not in self.entries:
                raise ValueError()
            node = self.entries[key]
            path.insert(0, node)
            key = node.parent
        return path


class Edit(Model):
    entry: Entry | None = None
    goal: Goal | None = None


def install(db):
    entries = {}
    for n, (name, color) in enumerate(
        [("공부", "#30745e"), ("개발", "#526faf"), ("생활", "#b47836")], 1
    ):
        key = str(UUID(int=n))
        entries[key] = Entry(id=key, kind="activity", name=name, credit=n == 1, color=color)
    db.execute(SQL)
    db.execute("INSERT INTO study VALUES(1,'',?)", (Directory(entries=entries).model_dump_json(),))
    db.execute("PRAGMA user_version=6")


def load(db):
    return Directory.model_validate_json(db.execute("SELECT body FROM study").fetchone()[0])


def change(db, revision, request, edit, conflict):
    if db.execute("SELECT request FROM study").fetchone()[0] == request:
        return
    if revision != db.execute("SELECT revision FROM display").fetchone()[0]:
        raise conflict()
    data = load(db)
    i = edit.entry
    g = edit.goal
    if bool(i) == bool(g):
        raise ValueError()
    if i:
        old = data.entries.get(i.id)
        if old and i.kind != old.kind:
            raise ValueError()
        if (
            i.parent
            and (not old or old.parent != i.parent)
            and any(p.archived for p in data.chain(i.parent))
        ):
            raise ValueError()
        if i.kind == "book" and old:
            # A different unit would silently reinterpret old positions.
            for row in db.execute(
                """SELECT body FROM focus_record WHERE json_extract(body,'$.studyId')=?
            UNION ALL SELECT json_extract(body,'$.session.record') FROM focus_state WHERE json_extract(body,'$.session.record.studyId')=?""",
                (i.id, i.id),
            ):
                record = json.loads(row[0])
                if i.unit != old.unit:
                    raise ValueError()
                check_bounds(
                    i,
                    record.get("ranges", []),
                    max(record.get("position", 0), record.get("resumeAt", 0)),
                )
        data.entries[i.id] = i
    else:
        data.goals = [v for v in data.goals if v.key != g.key] + [g]
    body = data.model_dump_json()
    Directory.model_validate_json(body)
    db.execute("UPDATE study SET request=?,body=?", (request, body))
    db.execute("UPDATE display SET revision=revision+1")


def check_bounds(book, ranges, position):
    for a, b in ranges:
        if a < 1 or b < a or b > 99999999 or (book.size and b > book.size):
            raise ValueError()
    if book.size and position > book.size:
        raise ValueError()


def bind(data, r, previous=None):
    """Changing only duration or a title must never reclassify a historical record."""
    path = data.chain(r.studyId)
    if previous and previous.studyId == r.studyId:
        r.subjectId = previous.subjectId
        r.activityId = previous.activityId
        r.studyName = previous.studyName
        r.studyCredit = previous.studyCredit
    else:
        if any(i.archived for i in path):
            raise ValueError()
        r.subjectId = path[1].id if len(path) > 1 else ""
        r.activityId = path[0].id if path else ""
        r.studyName = " · ".join(i.name for i in path)
        r.studyCredit = bool(path and path[0].credit)
    if len(path) == 3:
        book = path[-1]
        if r.quantity and r.unit != book.unit:
            raise ValueError()
        r.unit = book.unit
        check_bounds(book, r.ranges, max(r.position, r.resumeAt))
    elif r.ranges or r.position or r.resumeAt or r.review:
        raise ValueError()
    if r.mode == "countdown" and path:
        raise ValueError()


def validate(db):
    data = load(db)
    for row in db.execute("""SELECT body FROM focus_record UNION ALL
        SELECT json_extract(body,'$.session.record') FROM focus_state WHERE json_extract(body,'$.session.record') IS NOT NULL"""):
        r = json.loads(row[0])
        path = data.chain(r.get("studyId", ""))
        for field, kind in (("subjectId", "subject"), ("activityId", "activity")):
            key = r.get(field, "")
            if key and (key not in data.entries or data.entries[key].kind != kind):
                raise ValueError()
        if len(path) == 3:
            if r.get("unit") != path[-1].unit:
                raise ValueError()
            check_bounds(
                path[-1], r.get("ranges", []), max(r.get("position", 0), r.get("resumeAt", 0))
            )
        elif any(r.get(k) for k in ("ranges", "position", "resumeAt", "review")):
            raise ValueError()
        if (
            bool(r.get("activityId")) != bool(path)
            or bool(r.get("subjectId")) != (len(path) > 1)
            or (not path and r.get("studyCredit"))
            or (path and r.get("mode") == "countdown")
        ):
            raise ValueError()
    for row in db.execute("SELECT json_extract(body,'$.studyId') FROM item"):
        if row[0]:
            data.chain(row[0])
