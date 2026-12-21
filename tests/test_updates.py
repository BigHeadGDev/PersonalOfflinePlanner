import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pop import updates as u
from pop.config import BASE


def release(tag="v1.2.0"):
    return dict(
        draft=False,
        prerelease=False,
        tag_name=tag,
        body="시간표 가독성 개선\n메모 편집과 백업 안정성 개선",
        assets=[
            dict(
                name=u.asset(tag, k),
                state="uploaded",
                browser_download_url="https://invalid.example/",
            )
            for k in ("설치형", "포터블")
        ],
    )


class UpdateTests(unittest.TestCase):
    def setUp(self):
        (BASE / ".test").mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=BASE / ".test")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.c = u.Updates(self.home)

    def test_off_and_skip(self):
        with patch("pop.updates.latest", return_value=release()) as call:
            self.c.handle("startup")
            call.assert_not_called()
            self.c.handle("on")
            self.assertTrue(u.Updates(self.home).handle("startup")["notify"])
            self.c = u.Updates(self.home)
            self.assertFalse(self.c.handle("startup")["notify"])
            self.assertEqual(call.call_count, 1)
            self.assertTrue(self.c.handle("check")["available"])
            self.c.handle("skip", "v1.2.0")
            with patch("pop.updates.time.time", return_value=self.c.data["attempt"] + 86401):
                self.assertFalse(self.c.handle("startup")["notify"])
                self.assertTrue(self.c.handle("check")["available"])
            self.c.handle("off")
            self.assertFalse(u.Updates(self.home).data["auto"])

    def test_response(self):
        for flag in ("draft", "prerelease"):
            with patch("pop.updates.latest", return_value=release() | {flag: True}):
                self.assertEqual(self.c.handle("check")["status"], "invalid")
        for tag in ["v1.2.4-pre", "v1.02.3", "v2.0", "v3.1.0/../../x"]:
            self.assertFalse(u.version(tag))
        self.assertGreater(u.version("v1.10.0"), u.version("v1.9.9"))
        for t in ("v1.0.0", "v0.9.0"):
            with patch("pop.updates.latest", return_value=release(t)):
                self.assertEqual(self.c.handle("check")["status"], "current")
        previous = self.c.data["success"]
        with patch("pop.updates.latest", side_effect=TimeoutError):
            self.assertEqual(self.c.handle("check")["status"], "offline")
            self.assertEqual(self.c.data["success"], previous)
        for code, label in [(404, "none"), (403, "limited"), (429, "limited"), (503, "offline")]:
            with patch("pop.updates.http.client.HTTPSConnection") as client:
                conn = client.return_value
                conn.getresponse.return_value.status = code
                self.assertEqual(self.c.handle("check")["status"], label)
                conn.request.assert_called_once_with(
                    "GET",
                    "/repos/BigHeadGDev/PersonalOfflinePlanner/releases/latest",
                    headers={
                        "Accept": "application/vnd.github+json",
                        "User-Agent": "PersonalOfflinePlanner",
                    },
                )

    def test_trusted_urls(self):
        for kind, file in [
            ("설치형", "POP-Setup-v1.2.0.exe"),
            ("포터블", "POP-Portable-v1.2.0.zip"),
        ]:
            self.c.edition = kind
            with (
                patch("pop.updates.latest", return_value=release()),
                patch("pop.updates.os.startfile") as start,
            ):
                self.c.handle("check")
                start.assert_not_called()
                self.c.handle("download", "v1.2.0")
                start.assert_called_with(u.PAGE + "/download/v1.2.0/" + file)
                self.c.handle("page", "v1.2.0")
                start.assert_called_with(u.PAGE + "/tag/v1.2.0")
                with self.assertRaises(ValueError):
                    self.c.handle("page", "v1.0.1")
