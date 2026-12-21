"""Calendar records. Local wall times are minute-precision, dated deadlines are not events."""

from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, model_validator

ITEM_SQL = """CREATE TABLE item (
    id TEXT PRIMARY KEY NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>0),
    request TEXT NOT NULL,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    body TEXT NOT NULL,
    alarm TEXT NOT NULL CHECK(alarm IN ('off','pending','fired','read')),
    due TEXT NOT NULL
) STRICT"""
DISPLAY_SQL = """CREATE TABLE display (
    id INTEGER PRIMARY KEY CHECK(id=1),
    revision INTEGER NOT NULL CHECK(revision>=0),
    body TEXT NOT NULL
) STRICT"""


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Display(Model):
    autoBackup: bool = True
    autoKeep: int = Field(default=14, ge=1, le=90)
    weekStart: int = Field(default=1, ge=0, le=6)
    timeFormat: Literal["units", "clock"] = "units"
    studyHidden: bool = False
    system: bool = False
    collapsed: bool = False
    compact: bool = False
    trayHidden: bool = False
    hourHeight: int = Field(default=68, ge=44, le=144)
    firstHour: int = Field(default=7, ge=0, le=23)
    lastHour: int = Field(default=23, ge=1, le=24)

    @model_validator(mode="after")
    def ordered(self):
        if self.firstHour >= self.lastHour:
            raise ValueError("hours")
        return self

    size: Literal[14, 15, 17] = 15


class Check(Model):
    text: str = Field(min_length=1, max_length=500)
    done: bool


def minute(text):
    value = datetime.fromisoformat(text)
    if value.isoformat(timespec="minutes") != text or value.tzinfo:
        raise ValueError("local minute")
    return value


class NoteReference(Model):
    kind: Literal["item", "study", "session"]
    id: str

    @model_validator(mode="after")
    def valid(self):
        if str(UUID(self.id)) != self.id:
            raise ValueError()
        return self


class NoteInfo(Model):
    tags: list[str] = Field(default_factory=list, max_length=50)
    refs: list[NoteReference] = Field(default_factory=list, max_length=100)
    sensitive: bool = False
    excluded: bool = False

    @model_validator(mode="after")
    def valid(self):
        if any(not t.strip() or t != t.strip() or len(t) > 48 or "\n" in t for t in self.tags):
            raise ValueError()
        if len(set(t.casefold() for t in self.tags)) != len(self.tags) or len(
            set((r.kind, r.id) for r in self.refs)
        ) != len(self.refs):
            raise ValueError()
        if self.sensitive:
            self.excluded = True
        return self


class Item(Model):
    note: NoteInfo | None = None
    studyId: str = ""
    id: str
    kind: Literal["task", "event", "note"]
    title: str = Field(default="", max_length=500)
    body: str = Field(default="", max_length=100000)
    category: str = Field(default="", max_length=60)
    status: Literal["open", "done", "hold", "cancel", "archive"] = "open"
    deleted: bool = False
    start: str = ""
    end: str = ""
    allDay: bool = False
    fixed: bool = False
    parked: bool = False
    pin: bool = False
    color: Literal["green", "blue", "purple", "gold", "red"] = "green"
    location: str = Field(default="", max_length=300)
    url: str = ""
    link: str = ""
    priority: Literal["normal", "high", "low"] = "normal"
    goal: int = Field(default=0, ge=0, le=99999999)
    unit: str = Field(default="", max_length=24)
    estimate: int = Field(default=0, ge=0, le=99999)
    checks: list[Check] = Field(default_factory=list, max_length=200)
    remind: int | None = Field(default=None, ge=0, le=10080)

    @model_validator(mode="after")
    def valid(self):
        if str(UUID(self.id)) != self.id or (
            self.kind != "note" and (not self.title.strip() or self.note is not None)
        ):
            raise ValueError("id or title")
        if (self.goal and not self.unit.strip()) or (
            (self.unit or self.goal) and self.kind != "task"
        ):
            raise ValueError("goal")
        if self.parked and (self.kind != "event" or self.fixed or self.allDay):
            raise ValueError("parked")
        if self.url:
            parsed = TypeAdapter(HttpUrl).validate_python(self.url)
            if (
                not self.url.lower().startswith(("https://", "http://"))
                or parsed.username
                or parsed.password
                or "\\" in self.url
                or any(ord(c) < 33 for c in self.url)
            ):
                raise ValueError("url")
        if self.kind == "event":
            if self.allDay:
                if (
                    date.fromisoformat(self.start).isoformat() != self.start
                    or date.fromisoformat(self.end).isoformat() != self.end
                    or self.end < self.start
                ):
                    raise ValueError("dates")
            elif minute(self.end) <= minute(self.start):
                raise ValueError("range")
        elif self.end or self.fixed or self.allDay or self.location or self.url:
            raise ValueError("event fields")
        elif self.kind == "note":
            if self.start:
                raise ValueError("note")
        elif self.start:
            if len(self.start) == 10:
                date.fromisoformat(self.start)
            else:
                minute(self.start)
        if (self.pin and not self.start and self.kind != "note") or (
            self.kind == "task" and self.link
        ):
            raise ValueError("pin/link")
        if self.remind is not None:
            if len(self.start) != 16:
                raise ValueError("missing time")
            try:
                self.alarm_time()
            except OverflowError as exc:
                raise ValueError("range") from exc
        return self

    def alarm_time(self):
        if (
            self.remind is not None
            and self.status == "open"
            and not self.deleted
            and not self.parked
        ):
            return (minute(self.start) - timedelta(minutes=self.remind)).isoformat(
                timespec="minutes"
            )
        return ""


def install(db):
    db.execute(ITEM_SQL)
    db.execute(DISPLAY_SQL)
    db.execute("INSERT INTO display VALUES(1,0,?)", (Display().model_dump_json(),))
    db.execute("PRAGMA user_version=3")


def due_at(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S") if len(text) == 19 else minute(text)


def validate(db):
    Display.model_validate_json(db.execute("SELECT body FROM display").fetchone()[0])
    items = {}
    armed = set()
    for row in db.execute("SELECT * FROM item"):
        item = Item.model_validate_json(row["body"])
        if row["id"] != item.id or bool(row["due"]) != (row["alarm"] != "off"):
            raise ValueError("bad record")
        if row["due"]:
            due_at(row["due"])
            if not item.alarm_time():
                raise ValueError("inactive alarm")
            armed.add(item.id)
        items[item.id] = item
    for item in items.values():
        if item.link:
            parent = items.get(item.link)
            if (
                not parent
                or parent.kind == "note"
                or item.kind == "event"
                and parent.kind != "task"
            ):
                raise ValueError("missing parent")
            if item.id in armed and (parent.deleted or parent.status != "open"):
                raise ValueError("inactive parent")


def state(db):
    display = db.execute("SELECT * FROM display").fetchone()
    return dict(
        serial=display["revision"],
        display=Display.model_validate_json(display["body"]).model_dump(),
        items=[
            dict(
                value=Item.model_validate_json(r["body"]).model_dump(),
                revision=r["revision"],
                alarm=r["alarm"],
                due=r["due"],
                request=r["request"],
                created=r["created"],
                updated=r["updated"],
            )
            for r in db.execute("SELECT * FROM item ORDER BY updated DESC,rowid DESC")
        ],
    )


def save(db, item, revision, request, now, conflict, action="save"):
    old = db.execute("SELECT * FROM item WHERE id=?", (item.id,)).fetchone()
    body = item.model_dump_json()
    if old and old["request"] == request and Item.model_validate_json(old["body"]) == item:
        return
    if (old["revision"] if old else 0) != revision:
        raise conflict()
    prev = Item.model_validate_json(old["body"]) if old else None
    if prev and prev.kind != item.kind:
        raise conflict()
    parent = None
    if item.link:
        row = db.execute("SELECT body FROM item WHERE id=?", (item.link,)).fetchone()
        parent = Item.model_validate_json(row[0]) if row else None
        if (
            not parent
            or parent.kind == "note"
            or item.kind == "event"
            and parent.kind != "task"
            or parent.deleted
            and (not prev or prev.link != item.link)
        ):
            raise conflict()
    due = item.alarm_time()
    if parent and (parent.deleted or parent.status != "open"):
        due = ""
    alarm = "pending" if due else "off"
    if action != "save":
        if not old or old["alarm"] != "fired" or prev != item:
            raise conflict()
        if action == "snooze":
            due = (datetime.now() + timedelta(minutes=5)).isoformat(timespec="seconds")
        else:
            alarm, due = "read", old["due"]
    elif prev and (prev.start, prev.remind, prev.status, prev.deleted, prev.link, prev.parked) == (
        item.start,
        item.remind,
        item.status,
        item.deleted,
        item.link,
        item.parked,
    ):
        alarm, due = old["alarm"], old["due"]
    elif (
        due
        and due <= datetime.now().isoformat(timespec="minutes")
        and prev
        and (prev.parked or prev.deleted or prev.status != "open")
    ):
        alarm = "read"
    db.execute(
        """INSERT INTO item VALUES(?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, request=excluded.request,
           updated=excluded.updated,body=excluded.body,alarm=excluded.alarm,due=excluded.due""",
        (item.id, revision + 1, request, old["created"] if old else now, now, body, alarm, due),
    )
    if prev and item.kind == "task" and (prev.deleted, prev.status) != (item.deleted, item.status):
        for child in db.execute(
            "SELECT id,body FROM item WHERE json_extract(body,'$.link')=?", (item.id,)
        ).fetchall():
            value = Item.model_validate_json(child["body"])
            if value.kind != "event":
                continue
            if item.deleted:
                # Keep a readable snapshot of the task while it is in the trash.
                value.title = item.title
                value.status = item.status if item.status in ("open", "done") else "open"
            else:
                value.status = "open"
            due = value.alarm_time() if item.status == "open" and not item.deleted else ""
            alarm = (
                ("pending" if due > datetime.now().isoformat(timespec="minutes") else "read")
                if due
                else "off"
            )
            db.execute(
                "UPDATE item SET revision=revision+1,request='',alarm=?,due=?,body=? WHERE id=?",
                (alarm, due, value.model_dump_json(), child["id"]),
            )
    db.execute("UPDATE display SET revision=revision+1")


def restore_reminders(db):
    # Restoring an old snapshot must not repeat past Windows notifications.
    db.execute(
        "UPDATE item SET alarm='fired' WHERE alarm='pending' AND due<=?",
        (datetime.now().isoformat(timespec="seconds"),),
    )


def fire(db, now):
    count = db.execute(
        """UPDATE item SET alarm='fired',revision=revision+1,request=''
        WHERE alarm='pending' AND due<=?""",
        (now.isoformat(timespec="seconds"),),
    ).rowcount
    if count:
        db.execute("UPDATE display SET revision=revision+1")
    next_due = db.execute("SELECT min(due) FROM item WHERE alarm='pending'").fetchone()[0]
    return count, due_at(next_due) if next_due else None
