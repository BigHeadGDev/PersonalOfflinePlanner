"""Per-launch loopback listener. No public docs, CORS, URL credentials or request logging."""

import tempfile
import secrets
from starlette.concurrency import run_in_threadpool
import socket
import threading
import time
from pathlib import Path
from typing import Literal
from uuid import UUID

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import archive, exports, updates
from . import VERSION, schedule, focus, study, notes, review
from datetime import date
from .planner import Item, Display
from .storage import Conflict, InvalidData, Store, log_failure, connection


class Versioned(BaseModel):
    model_config = ConfigDict(extra="forbid")
    epoch: UUID
    revision: int = Field(ge=0)


class Memo(Versioned):
    event: UUID
    body: str = Field(max_length=100000)


class NoteTask(Versioned):
    id: UUID
    task: UUID
    title: str = Field(min_length=1, max_length=500)


class NoteLink(Versioned):
    id: UUID
    url: str = Field(max_length=2048)


class Preferences(Versioned):
    theme: Literal["light", "dark"]
    close_action: Literal["tray", "exit"]


class Reflection(Versioned):
    request: UUID
    value: review.Reflection


class Library(Versioned):
    request: UUID
    edit: study.Edit


class Control(Versioned):
    request: UUID
    command: focus.Command


class Group(Versioned):
    command: schedule.Batch
    request: UUID
    preview: bool


class Range(BaseModel):
    center: date


class Edit(Versioned):
    scope: Literal["one", "create", "following", "all"] = "one"
    pattern: schedule.Pattern | None = None
    unlock: bool = False
    serial: int | None = None
    item: Item
    request: UUID
    action: Literal["save", "snooze", "read"] = "save"


class View(Versioned):
    display: Display


class UpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["status", "check", "startup", "skip", "unskip", "on", "off", "page", "download"]
    tag: str = Field(default="", max_length=20)


class CheckFile(BaseModel):
    name: str = Field(max_length=90)


class Restore(Versioned):
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    serial: int = Field(ge=0)
    prefs_rev: int = Field(ge=0)
    name: str = Field(max_length=90)


def make_app(store: Store, origin: str, token: str, ui: Path, profile: str, command):
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        headers = request.headers
        if "http://" + headers.get("host", "") != origin:
            return Response(status_code=403)
        if request.url.path.startswith("/api/"):
            if not secrets.compare_digest(headers.get("x-pop", "").encode(), token.encode()):
                return Response(status_code=403)
            if request.method != "GET" and headers.get("origin") != origin:
                return Response(status_code=403)
        try:
            response = await call_next(request)
            if response.status_code == 200 and request.url.path in {
                "/api/note",
                "/api/item",
                "/api/study",
                "/api/preferences",
                "/api/restore",
                "/api/display",
                "/api/note-task",
                "/api/memo",
                "/api/focus",
                "/api/review",
                "/api/batch",
                "/api/range",
            }:
                await run_in_threadpool(store.queue_auto)
        except focus.Overlap:
            response = JSONResponse({"error": "overlap"}, status_code=412)
        except (ValueError, OverflowError):
            response = JSONResponse({"error": "invalid plan"}, status_code=422)
        except Conflict:
            response = JSONResponse({"error": "conflict"}, status_code=409)
        except InvalidData as exc:
            log_failure(store.root, "verify", exc)
            response = JSONResponse({"error": archive.error_code(exc)}, status_code=422)
        except Exception as exc:
            log_failure(store.root, "request", exc)
            response = JSONResponse({"error": archive.error_code(exc)}, status_code=503)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-eval'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            }
        )
        return response

    updates_client = updates.Updates(store.root)

    @app.post("/api/updates")
    def update_request(request: UpdateRequest):
        return updates_client.handle(request.action, request.tag)

    @app.get("/api/state")
    def state():
        return store.state() | dict(path=str(store.root), profile=profile, version=VERSION)

    @app.post("/api/sound/{volume}")
    def sound(volume: int):
        if not 0 <= volume <= 100:
            raise ValueError()
        return {"accepted": command("sound:" + str(volume))}

    @app.post("/api/review")
    def reflect(data: Reflection):
        with store.lock:
            store.reflect(str(data.epoch), data.revision, str(data.request), data.value)
            return state()

    @app.post("/api/study")
    def manage(data: Library):
        with store.lock:
            store.manage(str(data.epoch), data.revision, str(data.request), data.edit)
            return state()

    @app.post("/api/focus")
    def control(data: Control):
        with store.lock:
            event = store.control(str(data.epoch), data.revision, str(data.request), data.command)
            command(event or "focus")
            if event:
                raise Conflict()
            return state()

    @app.post("/api/memo")
    def save(data: Memo):
        with store.lock:
            store.change(str(data.epoch), data.revision, text=data.body, event=str(data.event))
            return state()

    @app.post("/api/preferences")
    def preferences(data: Preferences):
        with store.lock:
            store.change(str(data.epoch), data.revision, prefs=(data.theme, data.close_action))
            return state()

    @app.post("/api/note")
    def save_note(data: Edit):
        if data.item.kind != "note":
            raise ValueError()
        with store.lock:
            store.plan(str(data.epoch), data.revision, item=data.item, request=str(data.request))
            # Avoid retransmitting the entire library for each debounce.
            with connection(store.live, readonly=True) as db:
                row = db.execute("SELECT * FROM item WHERE id=?", (data.item.id,)).fetchone()
                return dict(
                    serial=db.execute("SELECT revision FROM display").fetchone()[0],
                    entry=dict(
                        value=data.item.model_dump(),
                        created=row["created"],
                        updated=row["updated"],
                        request=row["request"],
                        revision=row["revision"],
                        alarm="off",
                        due="",
                    ),
                    memo=dict(db.execute("SELECT * FROM memo").fetchone()),
                )

    @app.post("/api/item")
    def edit(data: Edit):
        with store.lock:
            store.plan(
                str(data.epoch),
                data.revision,
                item=data.item,
                request=str(data.request),
                action=data.action,
                scope=data.scope,
                pattern=data.pattern,
                unlock=data.unlock,
                serial=data.serial,
            )
            command("reschedule")
            return state()

    @app.post("/api/range")
    def expand(data: Range):
        with store.lock:
            if store.expand(data.center):
                command("reschedule")
            return state()

    @app.post("/api/batch")
    def batch(data: Group):
        with store.lock:
            result = store.batch(
                str(data.epoch), data.revision, data.command, str(data.request), data.preview
            )
            if data.preview:
                return result
            command("reschedule")
            return state()

    @app.post("/api/display")
    def display(data: View):
        with store.lock:
            store.plan(str(data.epoch), data.revision, display=data.display)
            return state()

    @app.post("/api/note-task")
    def note_task(data: NoteTask):
        with store.lock:
            store.note_task(
                str(data.epoch), data.revision, str(data.id), str(data.task), data.title
            )
            return state()

    @app.post("/api/note-link")
    def note_link(data: NoteLink):
        import webbrowser

        with store.lock:
            if str(data.epoch) != store.epoch:
                raise Conflict()
            notes.check_url(store.live, str(data.id), data.revision, data.url, Conflict)
            return {"accepted": webbrowser.open(data.url)}

    @app.post("/api/link")
    def link(data: Edit):
        import webbrowser

        with store.lock:
            current = state()
            if (
                data.item.url
                and not data.item.deleted
                and str(data.epoch) == current["epoch"]
                and any(
                    r["revision"] == data.revision and r["value"] == data.item.model_dump()
                    for r in current["items"]
                )
            ):
                return {"accepted": webbrowser.open(data.item.url)}
            raise Conflict()

    @app.post("/api/backup")
    def backup():
        with store.lock:
            if store.clock.running:
                event = store.pulse(force=True)
                if event:
                    command(event)
            store.backup()
            return state()

    @app.post("/api/check-file")
    def check_file(data: CheckFile):
        return store.preflight(data.name)

    @app.post("/api/import-file")
    async def import_file(request: Request):
        # An explicit file picker supplies bytes only. Do not use client paths.
        size = int(request.headers.get("content-length", "0"))
        if size <= 0 or request.headers.get("content-type") != "application/octet-stream":
            raise InvalidData()
        archive.reserve(store.root, size)
        with tempfile.TemporaryDirectory(dir=store.root) as tmp:
            incoming = Path(tmp) / "incoming"
            with incoming.open("xb") as out:
                async for chunk in request.stream():
                    size -= len(chunk)
                    if size < 0:
                        raise InvalidData()
                    await run_in_threadpool(out.write, chunk)
            if size:
                raise InvalidData()
            return await run_in_threadpool(store.preflight, incoming=incoming)

    @app.post("/api/export")
    def export_file(data: exports.Selection):
        return exports.process(store, data)

    @app.post("/api/restore")
    def restore(data: Restore):
        store.restore(
            data.name, str(data.epoch), data.revision, data.prefs_rev, data.serial, data.fingerprint
        )
        command("reschedule")
        command("focus")
        return state()

    @app.post("/api/ack")
    def ack():
        store.warning = False
        return state()

    @app.post("/api/window/{action}")
    def window(action: Literal["mini", "main", "folder", "backups", "exports", "exit"]):
        if action in ("backups", "exports"):
            archive.directory(store.root, action, create=True)
        return {"accepted": command(action)}

    app.mount("/", StaticFiles(directory=ui, html=True))
    return app


class Listener:
    def __init__(self, store, ui, profile, command):
        self.sock = socket.socket()
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.origin = f"http://127.0.0.1:{self.port}"
        self.token = secrets.token_urlsafe(32)
        app = make_app(store, self.origin, self.token, ui, profile, command)
        self.server = uvicorn.Server(
            uvicorn.Config(
                app,
                host="127.0.0.1",
                port=self.port,
                log_config=None,
                proxy_headers=False,
                access_log=False,
                ws="none",
                loop="asyncio",
                http="h11",
                lifespan="off",
                timeout_keep_alive=2,
            )
        )
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.sock]})

    def url(self, mini=False):
        return self.origin + ("/?mini#" if mini else "/#") + self.token

    def __enter__(self):
        self.thread.start()
        for _ in range(250):
            if self.server.started:
                return self
            if not self.thread.is_alive():
                break
            time.sleep(0.02)
        self.__exit__()
        raise RuntimeError("local server")

    def __exit__(self, *_):
        self.server.should_exit = True
        self.thread.join()
        self.sock.close()
