"""Versioned notes share planner IDs. The v2 scratchpad is a compatibility mirror."""

from urllib.parse import urlsplit

from pydantic import HttpUrl, TypeAdapter
from . import planner, study


def install(db):
    row = db.execute("SELECT * FROM memo").fetchone()
    if row["body"]:
        item = planner.Item(
            kind="note",
            id=row["id"],
            body=row["body"],
            status="archive" if row["archived"] else "open",
        )
        db.execute(
            "INSERT INTO item VALUES(?,?,?,?,?,?,'off','')",
            (
                item.id,
                max(1, row["revision"]),
                row["event"],
                row["created"],
                row["updated"],
                item.model_dump_json(),
            ),
        )
    db.execute("PRAGMA user_version=7")


def sync_scratch(db, request, conflict):
    row = db.execute("SELECT * FROM memo").fetchone()
    old = db.execute("SELECT * FROM item WHERE id=?", (row["id"],)).fetchone()
    item = (
        planner.Item.model_validate_json(old["body"])
        if old
        else planner.Item(id=row["id"], kind="note")
    )
    item.body = row["body"]
    planner.save(db, item, old["revision"] if old else 0, request, row["updated"], conflict)


def validate_refs(db, item):
    if not item.note:
        return
    for ref in item.note.refs:
        if ref.kind == "item":
            row = db.execute(
                "SELECT json_extract(body,'$.kind') FROM item WHERE id=?", (ref.id,)
            ).fetchone()
            if not row or row[0] == "note":
                raise ValueError()
        if ref.kind == "study":
            study.load(db).chain(ref.id)
        # A session can be discarded after a note was written during focus.
        # Keep that UUID even when there is no longer a result row.


def validate(db):
    scratch = db.execute("SELECT * FROM memo").fetchone()
    if scratch["body"]:
        row = db.execute("SELECT body FROM item WHERE id=?", (scratch["id"],)).fetchone()
        if not row:
            raise ValueError()
        linked = planner.Item.model_validate_json(row[0])
        if linked.kind != "note" or linked.body != scratch["body"]:
            raise ValueError()
    for row in db.execute("SELECT body FROM item WHERE json_extract(body,'$.kind')='note'"):
        validate_refs(db, planner.Item.model_validate_json(row[0]))


def save(db, item, revision, request, now, conflict):
    validate_refs(db, item)
    previous = db.total_changes
    planner.save(db, item, revision, request, now, conflict)
    if db.total_changes != previous:
        db.execute(
            """UPDATE memo SET body=?,event=?,updated=?,revision=revision+1
            WHERE id=?""",
            (item.body, request, now, item.id),
        )


def make_task(db, key, revision, task_id, title, now, conflict):
    row = db.execute("SELECT * FROM item WHERE id=?", (key,)).fetchone()
    if not row:
        raise conflict()
    note = planner.Item.model_validate_json(row["body"])
    if note.kind != "note" or note.deleted:
        raise conflict()
    if not note.note:
        note.note = planner.NoteInfo()
    ref = planner.NoteReference(kind="item", id=task_id)
    if ref in note.note.refs and row["request"] == task_id:
        return
    if row["revision"] != revision:
        raise conflict()
    if len(note.note.refs) >= 100:
        raise ValueError()
    task = planner.Item(kind="task", id=task_id, title=title.strip())
    planner.save(db, task, 0, task_id, now, conflict)
    note.note.refs.append(ref)
    save(db, note, revision, task_id, now, conflict)


def shareable(item):
    """Only for future external exports. Private recovery uses the entire database."""
    return (
        item.kind == "note"
        and not item.deleted
        and not (item.note and (item.note.sensitive or item.note.excluded))
    )


def check_url(path, key, revision, url, conflict):
    from .storage import connection

    parsed = TypeAdapter(HttpUrl).validate_python(url)
    if (
        not url.lower().startswith(("http://", "https://"))
        or not urlsplit(url).hostname
        or parsed.username
        or parsed.password
        or "@" in urlsplit(url).netloc
        or any(c in url for c in ("\\", '"', "<", ">"))
        or any(c.isspace() or ord(c) < 32 for c in url)
    ):
        raise ValueError()
    with connection(path, readonly=True) as db:
        row = db.execute("SELECT * FROM item WHERE id=? AND revision=?", (key, revision)).fetchone()
        if not row:
            raise conflict()
        note = planner.Item.model_validate_json(row["body"])
        if note.kind != "note" or note.deleted or "](" + url + ")" not in note.body:
            raise conflict()
