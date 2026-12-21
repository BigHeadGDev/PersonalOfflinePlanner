"""Optional reflections are keyed to the same Monday as study goals."""

from datetime import date
from uuid import UUID

from pydantic import Field, model_validator

from .planner import Model

SQL = """CREATE TABLE reflection (
    week TEXT PRIMARY KEY NOT NULL, revision INTEGER NOT NULL CHECK(revision>0),
    request TEXT NOT NULL, body TEXT NOT NULL
) STRICT"""


class Reflection(Model):
    week: str
    good: str = Field(default="", max_length=5000)
    delayed: str = Field(default="", max_length=5000)
    adjust: str = Field(default="", max_length=5000)

    @model_validator(mode="after")
    def monday(self):
        start = date.fromisoformat(self.week)
        if start.isoformat() != self.week or start.weekday() != 0:
            raise ValueError("week")
        return self


def install(db):
    db.execute(SQL)
    db.execute("PRAGMA user_version=8")


def snapshot(db):
    weeks = {}
    for row in db.execute("SELECT * FROM reflection ORDER BY week DESC"):
        UUID(row["request"])
        value = Reflection.model_validate_json(row["body"])
        if value.week != row["week"]:
            raise ValueError("week")
        weeks[value.week] = dict(value=value.model_dump(), revision=row["revision"])
    return weeks


def save(db, revision, request, value, conflict):
    row = db.execute("SELECT * FROM reflection WHERE week=?", (value.week,)).fetchone()
    body = value.model_dump_json()
    if row and row["request"] == request and row["body"] == body:
        return
    if (row["revision"] if row else 0) != revision:
        raise conflict()
    db.execute(
        """INSERT INTO reflection VALUES(?,?,?,?)
           ON CONFLICT(week) DO UPDATE SET revision=excluded.revision,
           request=excluded.request,body=excluded.body""",
        (value.week, revision + 1, request, body),
    )
    db.execute("UPDATE display SET revision=revision+1")
