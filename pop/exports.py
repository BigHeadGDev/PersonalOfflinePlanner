"""Local, non-restorable exports. Never accept a filename or body from the UI."""

import csv
import hashlib
import io
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field

from . import archive, focus, notes, planner, review
from .storage import Conflict, connection

Number = Annotated[int, Field(ge=0, le=10**15)]


class Totals(planner.Model):
    """Only numbers can cross the weekly-summary boundary. No user strings."""

    plan: Number
    credit: Number
    focus: Number
    study: Number
    completed: Number
    tasks: Number
    goal: Number | None
    outside: Number
    extra: Number
    groups: list[Number]
    days: list[Number] = Field(max_length=7)


class Selection(planner.Model):
    epoch: str
    serial: int
    kind: Literal["sessions", "tasks", "notes", "reviews", "weekly"]
    keys: list[str] = Field(default_factory=list)
    titles: bool = False
    details: bool = False
    summary: Totals | None = None
    confirm: str = Field(default="", pattern=r"^([a-f0-9]{64})?$")


def cell(value):
    text = str(value)
    # Spreadsheet importers can trim spaces, tabs, BOM and zero-width characters.
    if re.match(r"^[\s\x00-\x1f\ufeff\u200b]*[=+@\-＝＋－＠]", text) or text.startswith(
        ("\t", "\r", "\n")
    ):
        return "'" + text
    return text


def csv_text(rows):
    out = io.StringIO(newline="")
    writer = csv.writer(out, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    for row in rows:
        writer.writerow(map(cell, row))
    return out.getvalue()


def stamp(span, finish=False):
    ms = span.start + span.offset * 60000 + (span.ms if finish else 0)
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


def personal(db, selection):
    keys = set(selection.keys)
    titles, details = selection.titles, selection.details
    if selection.kind == "reviews":
        docs = []
        for week, row in review.snapshot(db).items():
            if week in keys:
                r = row["value"]
                docs.append(
                    f"## {week} 주간 회고\n\n### 잘된 점\n\n{r['good']}\n\n### 계획이 밀린 이유\n\n{r['delayed']}\n\n### 다음 주에 조정할 사항\n\n{r['adjust']}"
                )
        return "\n\n---\n\n".join(docs), len(docs)
    if selection.kind == "sessions":
        rows = [
            [
                "시작 (현지)",
                "종료 (현지)",
                "종류",
                "집중 (ms)",
                "정지 (ms)",
                "휴식 (ms)",
                "순공",
                "수행량",
                "단위",
            ]
            + (["제목", "학습 분류"] if titles else [])
            + (["한 줄 메모", "다음 할 일"] if details else [])
        ]
        for r in sorted(focus.records(db), key=lambda r: r.spans[0].start):
            if r.id not in keys or r.deleted or r.mode == "countdown":
                continue
            rows.append(
                [
                    stamp(r.spans[0]),
                    stamp(r.spans[-1], True),
                    r.mode,
                    sum(s.ms for s in r.spans),
                    sum(s.ms for s in r.pauses),
                    r.restMs,
                    "예" if r.studyCredit else "아니요",
                    r.quantity,
                    r.unit,
                ]
                + ([r.title, r.studyName] if titles else [])
                + ([r.memo, r.next] if details else [])
            )
        return csv_text(rows), len(rows) - 1
    docs = []
    rows = [
        ["마감", "상태", "우선순위", "예상 (분)", "목표량", "단위"]
        + (["제목", "분류"] if titles else [])
        + (["본문"] if details else [])
    ]
    for row in db.execute("SELECT id,body,updated FROM item ORDER BY updated,id"):
        if row["id"] not in keys:
            continue
        item = planner.Item.model_validate_json(row["body"])
        if selection.kind == "notes" and notes.shareable(item):
            label = " ".join(item.title.splitlines()) if titles else ""
            docs.append(
                "## "
                + (label or "메모")
                + f"\n\n수정일 {datetime.fromisoformat(row['updated']).astimezone().date()}\n\n"
                + item.body
            )
        if selection.kind == "tasks" and item.kind == "task" and not item.deleted:
            rows.append(
                [item.start, item.status, item.priority, item.estimate, item.goal, item.unit]
                + ([item.title, item.category] if titles else [])
                + ([item.body] if details else [])
            )
    if selection.kind == "notes":
        return "\n\n---\n\n".join(docs), len(docs)
    return csv_text(rows), len(rows) - 1


def anonymous(t):
    if (
        t is None
        or t.credit + t.extra + t.outside != t.focus
        or t.credit > t.plan
        or t.study > t.focus
        or t.completed > t.tasks
    ):
        raise ValueError()
    if (t.groups and sum(t.groups) != t.focus) or (
        t.days and (len(t.days) != 7 or sum(t.days) != t.focus)
    ):
        raise ValueError()

    def duration(ms):
        return f"{(ms + 30000) // 60000}분"

    def ratio(value, total):
        return f"{100 * value // total}%" if total else "미설정"

    lines = [
        "# 주간 집중 요약",
        "",
        "월요일부터 일요일까지 · 시간은 분 단위로 반올림",
        "",
        f"- 전체 집중 {duration(t.focus)}",
        f"- 순공 {duration(t.study)}",
        f"- 조정 후 계획 {duration(t.plan)}",
        f"- 인정 {duration(t.credit)} · 이행률 {ratio(t.credit, t.plan) if t.plan else '계획 없음'}",
        f"- 초과 {duration(t.extra)} · 계획 외 {duration(t.outside)}",
        f"- 할 일 완료 {t.completed} / {t.tasks}",
    ]
    if t.goal:
        lines.append(f"- 순공 목표 {duration(t.goal)} · 달성률 {ratio(t.study, t.goal)}")
    if t.groups:
        lines.extend(["", "## 익명 분류별 집중", ""])
        for i, ms in enumerate(sorted(t.groups, reverse=True), 1):
            lines.append(f"- 분류 {i} · {duration(ms)}")
    if t.days:
        lines.extend(["", "## 요일별 집중", ""])
        for d, ms in zip("월화수목금토일", t.days):
            lines.append(f"- {d}요일 · {duration(ms)}")
    return "\n".join(lines) + "\n", 1


def process(store, selection):
    with store.lock, connection(store.live, readonly=True) as db:
        if (
            selection.epoch != store.epoch
            or selection.serial != db.execute("SELECT revision FROM display").fetchone()[0]
        ):
            raise Conflict()
        if selection.kind == "weekly":
            text, count = anonymous(selection.summary)
        else:
            text, count = personal(db, selection)
        csv_mode = selection.kind in ("sessions", "tasks")
        blob = text.encode("utf-8-sig" if csv_mode else "utf8")
        digest = hashlib.sha256(blob).hexdigest()
        if not selection.confirm:
            return dict(text=text, count=count, digest=digest, size=len(blob))
        if not count or selection.confirm != digest:
            raise Conflict()
        dest = archive.directory(store.root, "exports", create=True)
        archive.reserve(dest, len(blob))
        name = f"POP-{selection.kind}-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}" + (
            ".csv" if csv_mode else ".md"
        )
        with tempfile.TemporaryDirectory(dir=store.root) as tmp:
            target = Path(tmp) / "export"
            with target.open("xb") as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            target.rename(dest / name)
        return dict(name=name)
