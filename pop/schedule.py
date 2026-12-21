"""Timetable commands run in the same transaction as planner items and their alarms."""

from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid5

from pydantic import Field

from . import planner
from .planner import Item, Model

TABLES = {
    "series": """CREATE TABLE series (
        id TEXT NOT NULL, effective TEXT NOT NULL, body TEXT NOT NULL,
        PRIMARY KEY(id,effective)
    ) STRICT""",
    "occurrence": """CREATE TABLE occurrence (
        id TEXT PRIMARY KEY NOT NULL REFERENCES item(id),
        series TEXT NOT NULL, original TEXT NOT NULL,
        mode TEXT NOT NULL CHECK(mode IN ('normal','exception','retired')),
        UNIQUE(series,original)
    ) STRICT""",
    "movement": """CREATE TABLE movement (
        seq INTEGER PRIMARY KEY, id TEXT NOT NULL REFERENCES item(id),
        stamp TEXT NOT NULL, reason TEXT NOT NULL,
        start TEXT NOT NULL, end TEXT NOT NULL
    ) STRICT""",
    "batch": """CREATE TABLE batch (
        id TEXT PRIMARY KEY NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL,
        undone INTEGER NOT NULL DEFAULT 0 CHECK(undone IN (0,1))
    ) STRICT""",
}


class Pattern(Model):
    weekdays: list[int] = Field(min_length=1, max_length=7)
    until: str = ""


class Segment(Model):
    template: Item
    pattern: Pattern


class Batch(Model):
    kind: Literal["push", "tomorrow", "park", "copy", "undo", "close"]
    defer: list[str] = Field(default_factory=list, max_length=500)
    ids: list[str] = Field(default_factory=list, max_length=500)
    minutes: int = Field(default=30, ge=1, le=10080)
    week: str = ""
    undo: str = ""


class InvalidPlan(ValueError):
    pass


def day(text):
    result = date.fromisoformat(text)
    if result.isoformat() != text:
        raise InvalidPlan()
    return result


def check_rule(segment, start):
    p = segment.pattern
    if not all(0 <= n < 7 for n in p.weekdays) or (p.until and day(p.until) < day(start)):
        raise InvalidPlan()
    i = segment.template
    if i.kind == "note" or i.link or not i.start or i.parked or i.deleted or i.status != "open":
        raise InvalidPlan()


ORIGIN_SQL = """CREATE TABLE plan_origin (
    id TEXT PRIMARY KEY NOT NULL REFERENCES item(id),
    budget INTEGER NOT NULL CHECK(budget IN (0,1))
) STRICT"""


def remember_plan(db, item):
    # A later lock/unlock or link change must not rewrite the initial budget.
    eligible = not item.fixed or bool(item.link or item.studyId)
    db.execute("INSERT INTO plan_origin VALUES(?,?)", (item.id, int(eligible)))


def install_origins(db):
    db.execute(ORIGIN_SQL)
    for row in db.execute("SELECT body FROM item WHERE json_extract(body,'$.kind')='event'"):
        remember_plan(db, Item.model_validate_json(row[0]))


def log(db, item, stamp, reason):
    if item.kind == "event":
        db.execute(
            "INSERT INTO movement(id,stamp,reason,start,end) VALUES(?,?,?,?,?)",
            (item.id, stamp, reason, item.start, item.end),
        )


def install(db, stamp):
    for sql in TABLES.values():
        db.execute(sql)
    for row in db.execute("SELECT body FROM item"):
        log(db, Item.model_validate_json(row[0]), stamp, "이전 시점")
    db.execute("PRAGMA user_version=4")


def rules(db):
    groups = {}
    for row in db.execute("SELECT * FROM series ORDER BY effective"):
        groups.setdefault(row["id"], []).append(
            (row["effective"], Segment.model_validate_json(row["body"]))
        )
    return groups


def applicable(segments, original):
    return next((s for start, s in reversed(segments) if start <= original), None)


def validate(db):
    groups = rules(db)
    for key, parts in groups.items():
        UUID(key)
        for start, segment in parts:
            day(start)
            check_rule(segment, start)
    for row in db.execute("SELECT * FROM occurrence"):
        day(row["original"])
        if not applicable(groups.get(row["series"], []), row["original"]):
            raise InvalidPlan()
    for row in db.execute("SELECT body FROM batch"):
        Undo.model_validate_json(row[0])


def snapshot(db):
    groups = rules(db)
    membership = {}
    for row in db.execute("SELECT * FROM occurrence"):
        seg = applicable(groups[row["series"]], row["original"])
        membership[row["id"]] = dict(
            series=row["series"],
            original=row["original"],
            mode=row["mode"],
            pattern=seg.pattern.model_dump(),
        )
    history = {}
    for row in db.execute("SELECT * FROM movement ORDER BY seq"):
        history.setdefault(row["id"], []).append(dict(row))
    for key, budget in db.execute("SELECT id,budget FROM plan_origin"):
        if key in history:
            history[key][0]["budget"] = bool(budget)
    last = db.execute(
        "SELECT id FROM batch WHERE undone=0 AND kind IN ('push','tomorrow','park','close') ORDER BY rowid DESC LIMIT 1"
    ).fetchone()
    return dict(occurrences=membership, history=history, undo=last[0] if last else "")


def load(db, key):
    row = db.execute("SELECT * FROM item WHERE id=?", (key,)).fetchone()
    if row is None:
        return None, 0
    return Item.model_validate_json(row["body"]), row["revision"]


def member(db, key):
    return db.execute("SELECT * FROM occurrence WHERE id=?", (key,)).fetchone()


def change_time(text, delta):
    if not text:
        return ""
    if len(text) == 10:
        return (day(text) + delta).isoformat()
    return (planner.minute(text) + delta).isoformat(timespec="minutes")


def shifted(item, delta, **changes):
    return Item.model_validate(
        item.model_dump()
        | dict(start=change_time(item.start, delta), end=change_time(item.end, delta), **changes)
    )


def write(db, item, rev, request, now, conflict, reason):
    planner.save(db, item, rev, request, now, conflict)
    if not rev and item.kind == "event" and db.execute("PRAGMA user_version").fetchone()[0] >= 8:
        remember_plan(db, item)
    log(db, item, now, reason)


def materialize(db, center, now, conflict, *, changed=None, request=""):
    """Expand at most a calendar-sized window plus existing slots affected by an edit."""
    groups = rules(db)
    for series, parts in groups.items():
        if changed and series != changed:
            continue
        existing = {
            r["original"]: r
            for r in db.execute("SELECT * FROM occurrence WHERE series=?", (series,))
        }
        dates = {
            date.fromordinal(n).isoformat()
            for n in range(
                max(1, center.toordinal() - 42),
                min(date.max.toordinal(), center.toordinal() + 42) + 1,
            )
        }
        if changed:
            dates.update(existing)
        for original in sorted(dates):
            row = existing.get(original)
            if row and (not changed or row["mode"] == "exception"):
                continue
            seg = applicable(parts, original)
            if not seg:
                continue
            p = seg.pattern
            enabled = (not p.until or original <= p.until) and day(original).weekday() in p.weekdays
            if not enabled and not row:
                continue
            key = row["id"] if row else str(uuid5(UUID(series), original))
            old, rev = load(db, key)
            if old and not row:
                raise conflict()
            if old and old.status == "done":
                continue
            if (
                old
                and old.kind == "task"
                and db.execute(
                    "SELECT 1 FROM item WHERE json_extract(body,'$.link')=? AND json_extract(body,'$.kind')='event' LIMIT 1",
                    (key,),
                ).fetchone()
            ):
                db.execute("UPDATE occurrence SET mode='exception' WHERE id=?", (key,))
                continue
            if enabled:
                i = seg.template
                item = shifted(i, day(original) - day(i.start[:10]), id=key)
                if item.id != i.id and item.checks:
                    item.checks = [c.model_copy(update={"done": False}) for c in item.checks]
            else:
                item = old.model_copy(update={"deleted": True})
            if old != item:
                write(db, item, rev, request, now, conflict, "반복 변경" if old else "반복 배치")
                if original < date.today().isoformat():
                    db.execute(
                        "UPDATE item SET alarm='read' WHERE id=? AND alarm='pending' AND due<?",
                        (key, datetime.now().isoformat(timespec="seconds")),
                    )
            db.execute(
                """INSERT INTO occurrence VALUES(?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET mode=excluded.mode""",
                (key, series, original, "normal" if enabled else "retired"),
            )


def edit(db, item, rev, request, now, conflict, action, scope, pattern, unlock, serial):
    prev, version = load(db, item.id)
    if (
        prev
        and request
        and db.execute("SELECT request FROM item WHERE id=?", (item.id,)).fetchone()[0] == request
        and prev == item
    ):
        return
    if action != "save":
        return planner.save(db, item, rev, request, now, conflict, action)
    if version != rev:
        raise conflict()
    if (
        prev
        and prev.fixed
        and (item.start, item.end, item.fixed, item.parked)
        != (prev.start, prev.end, prev.fixed, prev.parked)
        and not unlock
    ):
        raise InvalidPlan()
    slot = member(db, item.id)
    if slot and slot["mode"] == "retired":
        raise conflict()
    if scope != "one":
        if not pattern or serial != db.execute("SELECT revision FROM display").fetchone()[0]:
            raise conflict()
        if (not slot and scope != "create") or (slot and scope == "create"):
            raise InvalidPlan()
        original = slot["original"] if slot else item.start[:10]
        if (
            not original
            or item.start[:10] != original
            or day(original).weekday() not in pattern.weekdays
            or (prev and prev.status == "done")
        ):
            raise InvalidPlan()
        series = slot["series"] if slot else item.id
        effective = rules(db)[series][0][0] if scope == "all" else original
        # An unlocked exception must not silently move other locked appointments.
        if (
            slot
            and not unlock
            and db.execute(
                """SELECT 1 FROM occurrence o JOIN item i ON o.id=i.id
               WHERE o.series=? AND o.original>=? AND o.mode='normal'
               AND json_extract(i.body,'$.fixed')=1 LIMIT 1""",
                (series, effective),
            ).fetchone()
        ):
            raise InvalidPlan()
        segment = Segment(template=item, pattern=pattern)
        check_rule(segment, original)
        db.execute("DELETE FROM series WHERE id=? AND effective>=?", (series, effective))
        db.execute(
            "INSERT INTO series VALUES(?,?,?)", (series, effective, segment.model_dump_json())
        )
        write(db, item, rev, request, now, conflict, "반복 설정" if not slot else "반복 변경")
        db.execute(
            """INSERT INTO occurrence VALUES(?,?,?,'normal')
                    ON CONFLICT(id) DO UPDATE SET mode='normal'""",
            (item.id, series, original),
        )
        materialize(db, day(original), now, conflict, changed=series, request=request)
        if abs((date.today() - day(original)).days) > 35:
            materialize(db, date.today(), now, conflict)
        return
    if slot:
        db.execute("UPDATE occurrence SET mode='exception' WHERE id=?", (item.id,))
    reason = "최초 배치" if not prev else "편집"
    if item.deleted:
        reason = "삭제"
    elif prev and prev.deleted:
        reason = "복구"
    elif item.status == "cancel":
        reason = "건너뛰기" if slot else "취소"
    elif prev and (prev.start, prev.end) != (item.start, item.end):
        reason = "회차 이동" if slot else "시간 변경"
    elif prev and prev.parked and not item.parked:
        reason = "다시 배치"
    elif prev and prev.status != item.status:
        reason = "상태 변경"
    write(db, item, rev, request, now, conflict, reason)


class Previous(Model):
    item: Item
    revision: int
    mode: str = ""


class Undo(Model):
    records: list[Previous]


def active(i):
    return not i.deleted and not i.parked and i.status not in ("archive", "cancel")


def batch(db, cmd, serial, request, now, conflict, preview):
    """Preview and commit use the same server calculation and revision fence."""
    if not preview and db.execute("SELECT 1 FROM batch WHERE id=?", (request,)).fetchone():
        return []
    if serial != db.execute("SELECT revision FROM display").fetchone()[0]:
        raise conflict()
    items = {r["id"]: Item.model_validate_json(r["body"]) for r in db.execute("SELECT * FROM item")}

    def parent(i):
        task = items.get(i.link)
        return task if task and not task.deleted else i

    def eligible(i):
        return i and i.kind == "event" and active(i) and active(parent(i))

    targets = []
    new_tasks = {}
    restore = {}
    if cmd.kind == "copy":
        monday = day(cmd.week)
        if monday.weekday() != 0:
            raise InvalidPlan()
        prior = (monday - timedelta(days=7)).isoformat()
        week = monday.isoformat()
        for i in items.values():
            if not eligible(i) or not prior <= i.start[:10] < week:
                continue
            task = parent(i)
            if member(db, i.id) or member(db, task.id):
                continue
            uid = str(uuid5(UUID(i.id), "copy:" + week))
            if uid in items:
                continue
            link = ""
            if task != i:
                link = str(uuid5(UUID(task.id), "copy:" + week))
                if link not in items:
                    checks = [c.model_copy(update={"done": False}) for c in task.checks]
                    new_tasks[link] = shifted(
                        task, timedelta(days=7), id=link, status="open", checks=checks
                    )
            target = shifted(
                i, timedelta(days=7), id=uid, status="open", link=link, title=task.title
            )
            targets.append((i, target))
    elif cmd.kind == "undo":
        row = db.execute(
            "SELECT * FROM batch WHERE kind IN ('push','tomorrow','park','close') AND undone=0 ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        if not row or row["id"] != cmd.undo:
            raise conflict()
        for record in Undo.model_validate_json(row["body"]).records:
            i, rev = load(db, record.item.id)
            if (
                rev != record.revision
                or not i
                or i.fixed
                or (i.kind == "event" and parent(i).status != "open")
                or (
                    i.kind == "task"
                    and any(v.kind == "event" and v.link == i.id for v in items.values())
                )
            ):
                raise conflict()
            targets.append((i, record.item))
            restore[i.id] = record.mode
    else:
        deferred = set(cmd.defer)
        if deferred and (cmd.kind != "close" or deferred.intersection(cmd.ids)):
            raise InvalidPlan()
        linked = {v.link for v in items.values() if v.kind == "event"}
        for key in dict.fromkeys(cmd.ids + cmd.defer):
            i = items.get(key)
            if cmd.kind == "close" and i and i.kind == "task":
                # A task status change can also reset alarms on its children.
                if not i.start or i.deleted or i.status != "open" or i.id in linked:
                    raise InvalidPlan()
                target = (
                    i.model_copy(update={"status": "hold"})
                    if key in deferred
                    else shifted(i, timedelta(days=1))
                )
                targets.append((i, target))
                continue
            if (
                not eligible(i)
                or i.fixed
                or i.allDay
                or parent(i).status != "open"
                or i.status != "open"
            ):
                raise InvalidPlan()
            if cmd.kind == "park" or key in deferred:
                target = i.model_copy(update={"parked": True})
            else:
                delta = (
                    timedelta(days=1)
                    if cmd.kind in ("tomorrow", "close")
                    else timedelta(minutes=cmd.minutes)
                )
                target = shifted(i, delta)
            targets.append((i, target))
    replacing = {target.id for _, target in targets}
    occupied = [i for i in items.values() if i.id not in replacing and eligible(i)]
    occupied.extend(t for _, t in targets if not t.parked and t.kind == "event")
    rows = []
    for old, t in targets:
        task = new_tasks.get(t.link) or parent(t)
        overlaps = (
            []
            if t.kind == "task" or t.parked or t.allDay
            else [
                parent(i).title
                for i in occupied
                if not i.allDay and i.id != t.id and i.start < t.end and t.start < i.end
            ]
        )
        limit = task.start + ("T23:59" if len(task.start) == 10 else "")
        rows.append(
            dict(
                title=parent(old).title,
                before=old.start,
                end=old.end,
                after=t.start if not t.parked and t.status != "hold" else "",
                finish=t.end,
                overlaps=overlaps,
                late=bool(not t.parked and t.link and limit and t.end > limit),
            )
        )
    if preview or not targets:
        return rows
    for task in new_tasks.values():
        write(db, task, 0, request, now, conflict, "복사")
    records = []
    for i, t in targets:
        slot = member(db, i.id)
        reason = {
            "push": "일괄 이동",
            "tomorrow": "다음 날로 이동",
            "park": "미배치",
            "close": "마감 · 미배치" if t.parked else "마감 · 다음 날",
            "copy": "이전 주 복사",
            "undo": "이동 취소",
        }[cmd.kind]
        rev = load(db, t.id)[1]
        write(db, t, rev, request, now, conflict, reason)
        if cmd.kind not in ("copy", "undo"):
            records.append(Previous(item=i, revision=rev + 1, mode=slot["mode"] if slot else ""))
        if slot:
            db.execute(
                "UPDATE occurrence SET mode=? WHERE id=?", (restore.get(t.id, "exception"), t.id)
            )
    if cmd.kind == "undo":
        db.execute("UPDATE batch SET undone=1 WHERE id=?", (cmd.undo,))
    if records:
        # Only the most recent batch is reversible. Its journal survives a restart.
        db.execute(
            "UPDATE batch SET undone=1 WHERE undone=0 AND kind IN ('push','tomorrow','park','close')"
        )
    db.execute(
        "INSERT INTO batch(id,kind,body) VALUES(?,?,?)",
        (request, cmd.kind, Undo(records=records).model_dump_json()),
    )
    return rows
