"""Bounded result rendering on a disposable 1,200-note library."""

from pathlib import Path
import tempfile
from uuid import uuid4
from time import perf_counter
from playwright.sync_api import sync_playwright, expect
from pop import planner
from pop.config import BASE, UI
from pop.storage import Store, connection, utc, Conflict
from pop.server import Listener


def run():
    (BASE / ".test").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASE / ".test") as tmp, sync_playwright() as pw:
        db = Store(Path(tmp))
        db.open()
        with connection(db.live) as c, c:
            for i in range(1200):
                body = "진도 관리와 시험 준비\n" * 85 + ("교환 TARGET" if i == 12 else "")
                n = planner.Item(id=str(uuid4()), title=f"가상 기록 {i}", kind="note", body=body)
                planner.save(c, n, 0, str(uuid4()), utc(), Conflict)
        with Listener(db, UI, "test", lambda _: True) as api:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            page = browser.new_page(locale="ko-KR")
            page.goto(api.url())
            page.locator("nav").get_by_role("button", name="메모", exact=True).click()
            results = page.locator(".noteResult")
            expect(results).to_have_count(60)
            search = page.get_by_label("메모 검색")
            start = perf_counter()
            search.fill("교환 target")
            expect(results).to_have_count(1)
            expect(results.locator("mark")).to_have_text("교환 TARGET")
            print(
                f"1200 notes, first 60 rendered, mixed language query + Edge checks {(perf_counter() - start) * 1000:.0f} ms"
            )
            page.get_by_role("button", name="초기화", exact=True).click()
            page.get_by_label("정렬").select_option("created")
            expect(results).to_have_count(60)
            page.get_by_role("button", name="더 보기", exact=True).click()
            expect(results).to_have_count(120)
            browser.close()
        db.close()


if __name__ == "__main__":
    run()
