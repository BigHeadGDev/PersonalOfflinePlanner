"""Blank and populated production UI, with GitHub replaced by an in-process stub."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
from pop.config import BASE, UI
from pop.server import Listener
from pop.storage import Store
from tests.stats_ui import populate
from tests.test_updates import release


def run():
    out = BASE / "docs/step10"
    out.mkdir(exist_ok=True)
    (BASE / ".test").mkdir(exist_ok=True)
    errors = []
    with (
        TemporaryDirectory(dir=BASE / ".test") as d,
        sync_playwright() as pw,
        patch("pop.updates.latest", return_value=release()) as latest,
        patch("pop.updates.edition", return_value="설치형"),
        patch("pop.server.VERSION", "1.0.0"),
    ):
        db = Store(Path(d))
        db.open()
        with Listener(db, UI, "test", lambda _: True) as api:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            p = browser.new_page(locale="ko-KR", viewport={"width": 1320, "height": 920})
            p.set_default_timeout(4000)
            p.on("pageerror", lambda e: errors.append(str(e)))

            def route(r):
                if r.request.url.startswith(api.origin + "/"):
                    r.continue_()
                else:
                    errors.append("external request")
                    r.abort()

            p.route("**/*", route)
            p.goto(api.url(False))
            pages = [
                "오늘",
                "주간 시간표",
                "월간 캘린더",
                "할 일",
                "집중 타이머",
                "공부 관리",
                "메모",
                "실제 기록",
                "통계와 회고",
                "휴지통",
                "백업 및 복원",
                "설정",
            ]

            def nav(page):
                p.locator("nav").get_by_role("button", name=page, exact=True).click()
                p.wait_for_timeout(160)

            def click(name):
                p.get_by_role("button", name=name, exact=True).first.click()

            def scan():
                for name in pages:
                    nav(name)
                    assert p.locator("main").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), name

            scan()
            latest.assert_not_called()
            click("업데이트 확인")
            expect(p.locator(".releaseInfo")).to_contain_text("v1.2.0")
            expect(p.locator(".releaseInfo")).to_contain_text("설치 파일 EXE")
            p.mouse.move(0, 0)
            p.locator(".aboutPop").screenshot(path=out / "updates.png")
            click("이 버전 알림 건너뛰기")
            expect(p.locator(".releaseInfo")).to_contain_text("알림 다시 받기")
            latest.side_effect = TimeoutError()
            click("업데이트 확인")
            expect(p.locator(".releaseInfo")).to_contain_text("연결할 수 없습니다")
            p.locator(".aboutPop").screenshot(path=out / "offline.png")
            p.get_by_label("글자 크기").select_option("17")
            expect(p.get_by_label("글자 크기")).to_have_value("17")
            populate(db)
            p.reload()
            p.get_by_title("차콜 테마").click()
            p.locator(".dark").wait_for()
            p.set_viewport_size({"width": 620, "height": 610})
            scan()
            assert not errors, errors
            browser.close()
            print("12 screens x 2, offline and update UI OK")
        db.close()


if __name__ == "__main__":
    run()
