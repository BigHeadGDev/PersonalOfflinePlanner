"""Opt-in GitHub stable-release lookup. The client receives no planner data."""

import http.client
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

from . import TARGET

REPO = "BigHeadGDev/PersonalOfflinePlanner"
PAGE = f"https://github.com/{REPO}/releases"


def version(tag):
    if not isinstance(tag, str) or not re.fullmatch(
        r"v(?:0|[1-9]\d{0,4})(?:\.(?:0|[1-9]\d{0,4})){2}", tag, re.ASCII
    ):
        return ()
    return tuple(map(int, tag[1:].split(".")))


def latest():
    client = http.client.HTTPSConnection("api.github.com", timeout=5)
    try:
        client.request(
            "GET",
            f"/repos/{REPO}/releases/latest",
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "PersonalOfflinePlanner",
            },
        )
        response = client.getresponse()
        if response.status != 200:
            return {404: "none", 403: "limited", 429: "limited"}.get(response.status, "offline")
        data = response.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            return "invalid"
        return json.loads(data)
    finally:
        client.close()


def edition():
    if not getattr(sys, "pop_release", False):
        return "개발용"
    return "설치형" if Path(sys.executable).with_name("owned.sha256").is_file() else "포터블"


def asset(tag, kind):
    return f"POP-Setup-{tag}.exe" if kind == "설치형" else f"POP-Portable-{tag}.zip"


class Updates:
    def __init__(self, root):
        self.path = root / "updates.json"
        self.lock = threading.Lock()
        self.checking = threading.Lock()
        self.edition = edition()
        self.data = dict(auto=False, attempt=0, success=0, skip="")
        self.result = dict(status="idle", tag="", notes="", file=False, available=False)
        try:
            if self.path.is_symlink():
                return
            obj = json.loads(self.path.read_text(encoding="utf8"))
            if isinstance(obj, dict):
                for k, v in self.data.items():
                    if type(obj.get(k)) is type(v) and (k != "skip" or version(obj[k])):
                        self.data[k] = obj[k]
        except (OSError, ValueError):
            pass

    def write(self, **changes):
        data = self.data | changes
        import tempfile

        with tempfile.TemporaryDirectory(dir=self.path.parent) as td:
            tmp = Path(td) / "settings"
            tmp.write_text(json.dumps(data), encoding="utf8")
            os.replace(tmp, self.path)
        self.data = data

    def view(self, **changes):
        return self.data | self.result | dict(edition=self.edition, notify=False) | changes

    def handle(self, action, tag=""):
        if action in ("check", "startup"):
            return self.check(action == "startup")
        with self.lock:
            if action in ("on", "off"):
                self.write(auto=action == "on")
            elif action == "unskip":
                self.write(skip="")
            elif action != "status":
                if not version(tag) or self.result["tag"] != tag:
                    raise ValueError()
                if action == "skip" and self.result["available"]:
                    self.write(skip=tag)
                elif action == "page":
                    os.startfile(PAGE + "/tag/" + tag)
                elif action == "download" and self.result["file"] and self.result["available"]:
                    os.startfile(PAGE + "/download/" + tag + "/" + asset(tag, self.edition))
                else:
                    raise ValueError()
            return self.view()

    def check(self, startup):
        if not self.checking.acquire(blocking=False):
            with self.lock:
                return self.view(status="busy")
        try:
            with self.lock:
                now = int(time.time())
                if startup and (not self.data["auto"] or 0 <= now - self.data["attempt"] < 86400):
                    return self.view()
                self.write(attempt=now)
            try:
                obj = latest()
                if isinstance(obj, str) and obj in ("limited", "none", "offline", "invalid"):
                    return self.failure(obj)
                tag = obj.get("tag_name")
                if (
                    obj.get("draft") is not False
                    or obj.get("prerelease") is not False
                    or not version(tag)
                ):
                    return self.failure("invalid")
                found = version(tag) > version("v" + TARGET)
                name = asset(tag, self.edition)
                downloadable = any(
                    isinstance(x, dict) and x.get("name") == name and x.get("state") == "uploaded"
                    for x in obj.get("assets", [])
                )
                notes = obj.get("body") or ""
                if not isinstance(notes, str):
                    return self.failure("invalid")
            except (ValueError, TypeError, AttributeError, RecursionError):
                return self.failure("invalid")
            except (OSError, http.client.HTTPException):
                return self.failure("offline")
            with self.lock:
                self.write(success=int(time.time()))
                self.result = dict(
                    status="new" if found else "current",
                    tag=tag,
                    notes=notes[:3500],
                    available=found,
                    file=downloadable,
                )
                return self.view(
                    notify=startup and self.data["auto"] and found and self.data["skip"] != tag
                )
        finally:
            self.checking.release()

    def failure(self, status):
        with self.lock:
            self.result = dict(status=status, tag="", notes="", available=False, file=False)
            return self.view()
