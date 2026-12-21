"""A single SQLite payload, never an archive-supplied extraction path."""

import errno
import hashlib
import json
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import VERSION

MAGIC = b"POP backup v1\n"
CURRENT = b"POP backup v2\n"
PATTERN = re.compile(
    r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}-(manual|migration|restore|auto|import)\.popbak"
)
MAX_HEADER = 4096


class InvalidData(Exception):
    """Unknown or inconsistent application data."""


class NewerVersion(InvalidData):
    pass


def error_code(exc):
    if isinstance(exc, NewerVersion):
        return "newer"
    if isinstance(exc, PermissionError):
        return "permission"
    if getattr(exc, "errno", None) == errno.ENOSPC or getattr(exc, "sqlite_errorcode", None) == 13:
        return "space"
    if isinstance(exc, FileNotFoundError):
        return "missing"
    return "invalid" if isinstance(exc, (InvalidData, ValueError)) else "io"


def reserve(folder, size):
    if shutil.disk_usage(folder).free < size + 1024 * 1024:
        raise OSError(errno.ENOSPC, "space")


def directory(root, key, *, create=False):
    path = root / key
    if create:
        path.mkdir(exist_ok=True)
    if not path.is_dir() or path.is_symlink() or path.is_junction() or path.resolve() != path:
        raise InvalidData()
    return path


def filename(kind):
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8] + f"-{kind}.popbak"


def header(source, schema, created):
    with source.open("rb") as f:
        checksum = hashlib.file_digest(f, "sha256").hexdigest()
    return dict(
        format=2,
        app=VERSION,
        schema=schema,
        created=created,
        files=[dict(name="pop.sqlite3", size=source.stat().st_size, sha256=checksum)],
    )


def pack(source, archive, schema):
    info = header(source, schema, datetime.now(timezone.utc).isoformat(timespec="seconds"))
    encoded = json.dumps(info, separators=(",", ":")).encode() + b"\n"
    with source.open("rb") as data, archive.open("xb") as out:
        out.write(CURRENT)
        out.write(hashlib.sha256(encoded).digest())
        out.write(encoded)
        shutil.copyfileobj(data, out)
        out.flush()
        os.fsync(out.fileno())


def extract(archive, candidate):
    with archive.open("rb") as data:
        kind = data.read(len(MAGIC))
        checksum = data.read(32)
        manifest = None
        if kind == CURRENT:
            raw = data.readline(MAX_HEADER)
            if len(raw) >= MAX_HEADER or hashlib.sha256(raw).digest() != checksum:
                raise InvalidData()
            try:
                manifest = json.loads(raw)
                (file,) = manifest["files"]
                if not (
                    manifest["format"] == 2
                    and file["name"] == "pop.sqlite3"
                    and type(manifest["schema"]) is int
                    and type(file["size"]) is int
                    and file["size"] == os.fstat(data.fileno()).st_size - data.tell()
                    and datetime.fromisoformat(manifest["created"]).tzinfo
                    and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.]+)?", manifest["app"])
                ):
                    raise InvalidData()
                expected = bytes.fromhex(file["sha256"])
            except (KeyError, ValueError, TypeError, RecursionError) as exc:
                raise InvalidData() from exc
        elif kind == MAGIC:
            expected = checksum
        else:
            raise InvalidData()
        reserve(candidate.parent, os.fstat(data.fileno()).st_size)
        payload = hashlib.sha256()
        fingerprint = hashlib.sha256(kind + checksum)
        with candidate.open("xb") as out:
            while chunk := data.read(1024 * 1024):
                payload.update(chunk)
                fingerprint.update(chunk)
                out.write(chunk)
        if payload.digest() != expected:
            raise InvalidData()
    return manifest, fingerprint.hexdigest()


class Status:
    """Operational status belongs to the device, not the restored database."""

    def __init__(self, root):
        self.root = root
        self.path = root / "backup-status.json"
        self.last = ""
        self.failure = ""
        self.auto_day = ""
        try:
            if self.path.is_symlink():
                return
            value = json.loads(self.path.read_text(encoding="utf8"))
            if isinstance(value, dict):
                if PATTERN.fullmatch(str(value.get("last", ""))):
                    self.last = value["last"]
                if value.get("failure") in (
                    "permission",
                    "space",
                    "io",
                    "invalid",
                    "newer",
                    "missing",
                ):
                    self.failure = value["failure"]
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value.get("auto", ""))):
                    self.auto_day = value["auto"]
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                p = Path(tmp) / "status"
                p.write_text(
                    json.dumps(dict(last=self.last, failure=self.failure, auto=self.auto_day)),
                    encoding="utf8",
                )
                os.replace(p, self.path)
        except OSError:
            self.failure = self.failure or "io"
