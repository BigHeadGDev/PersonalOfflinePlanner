import os
import sys
import json
from pathlib import Path
from dataclasses import dataclass

BASE = Path(__file__).resolve().parents[1]
UI = BASE / "ui" / "dist"


@dataclass(frozen=True)
class Profile:
    root: Path
    name: str


def profile():
    # No source checkout or automated test ever implicitly opens real user data.
    if os.getenv("POP_TEST_HOME"):
        root = Path(os.environ["POP_TEST_HOME"])
        if not root.is_absolute():
            raise ValueError("absolute test home required")
        selected = Profile(root.resolve(), "test")
    elif "--dev" in sys.argv or not getattr(sys, "frozen", False):
        project = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else BASE
        location = Path(os.environ.get("POP_DEV_HOME", project / ".dev"))
        selected = Profile(location.resolve(), "dev")
    else:
        return Profile((Path(os.environ["LOCALAPPDATA"]) / "POP").resolve(), "user")
    if "LOCALAPPDATA" in os.environ:
        real = (Path(os.environ["LOCALAPPDATA"]) / "POP").resolve()
        if selected.root == real or selected.root.is_relative_to(real):
            raise ValueError("reserved user profile")
    return selected


def fit(bounds, screens):
    """Use the nearest work area, including negative origins and unplugged displays."""
    x, y, w, h = bounds
    left, top, right, bottom = min(
        screens,
        key=lambda a: max(a[0] - x, x + w - a[2], 0) ** 2 + max(a[1] - y, y + h - a[3], 0) ** 2,
    )
    w, h = min(w, right - left), min(h, bottom - top)
    return max(left, min(x, right - w)), max(top, min(y, bottom - h)), w, h


class Layout:
    def __init__(self, root):
        self.file = root / "windows.json"
        try:
            self.data = json.loads(self.file.read_text(encoding="utf8"))
            if not isinstance(self.data, dict):
                self.data = {}
        except (OSError, ValueError):
            self.data = {}

    def get(self, key, fallback):
        info = self.data.get(key)
        if (
            isinstance(info, list)
            and len(info) == 5
            and all(type(x) is int and abs(x) < 100000 for x in info[:4])
            and min(info[2:4]) >= 150
        ):
            return info[:4], bool(info[4])
        return fallback, False

    def put(self, key, rect, maximized):
        self.data[key] = [rect.X, rect.Y, rect.Width, rect.Height, maximized]
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data), encoding="utf8")
        tmp.replace(self.file)
