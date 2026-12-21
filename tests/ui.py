"""Browser-level tests over the same offline loopback app. No user browser session."""

import stat
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

from pop.config import BASE, UI
from pop.storage import Store
from pop.server import Listener


def run():
    output = BASE / "docs" / "step03"
    output.mkdir(exist_ok=True)
    (BASE / ".test").mkdir(exist_ok=True)
    errors = []
    with (
        tempfile.TemporaryDirectory(dir=BASE / ".test", prefix="문서 확인 ") as temp,
        sync_playwright() as pw,
    ):
        db = Store(Path(temp))
        db.open()
        browser = pw.chromium.launch(channel="msedge", headless=True)
        with Listener(db, UI, "test", lambda _: True) as api:
            ctx = browser.new_context(locale="ko-KR", viewport=dict(width=1380, height=880))

            def offline(route):
                if not route.request.url.startswith(api.origin + "/"):
                    errors.append("external request")
                    route.abort()
                else:
                    route.continue_()

            ctx.route("**/*", offline)
            ctx.on("page", lambda page: page.on("pageerror", lambda e: errors.append(str(e))))
            page = ctx.new_page()
            page.set_default_timeout(5000)
            page.goto(api.url())
            field = page.locator("textarea")
            status = page.locator(".status")

            def click(text):
                page.get_by_role("button", name=text, exact=True).first.click()

            def shot(name):
                page.mouse.move(0, 0)
                page.evaluate("document.fonts.ready")
                page.screenshot(path=output / (name + ".png"))

            click("메모")
            expect(field).to_have_value("")
            sample = "오늘의 공부 계획\n\n오전에는 자료해석 연습문제 20개 풀기\n오후에는 운영체제 4장 읽고 요약하기\n\n다음 시작점\n15번부터 이어서 풀기"
            field.fill(sample)
            expect(status).to_contain_text("저장됨")
            page.reload()
            click("메모")
            expect(field).to_have_value(sample)
            click("백업 및 복원")
            click("수동 백업")
            expect(page.locator(".notice")).to_contain_text("무결성")
            click("알림 닫기")
            shot("manual")
            page.get_by_title("차콜 테마").click()
            expect(page.locator(".dark")).to_have_count(1)
            shot("manualDark")
            page.get_by_title("아이보리 테마").click()
            expect(page.locator(".dark")).to_have_count(0)
            page.set_viewport_size(dict(width=620, height=720))
            shot("manualNarrow")
            assert page.evaluate(
                "document.querySelector('main').scrollWidth===document.querySelector('main').clientWidth"
            )
            page.set_viewport_size(dict(width=1380, height=880))
            click("설정")
            shot("settings")
            page.get_by_label("메인 창 닫기").select_option("exit")
            expect(page.get_by_label("메인 창 닫기")).to_have_value("exit")
            page.reload()
            click("메모")
            assert db.state()["prefs"]["close_action"] == "exit"
            # A real read-only database must not lose the draft or update the record.
            db.live.chmod(stat.S_IREAD)
            try:
                field.fill("다시 시도할 초안")
                expect(status).to_contain_text("저장 실패")
                assert db.state()["memo"]["body"] == sample
                assert not page.evaluate("window.popPrepare()")
                page.evaluate("window.popCancel()")
                expect(field).to_have_value("다시 시도할 초안")
                shot("retry")
            finally:
                db.live.chmod(stat.S_IWRITE | stat.S_IREAD)
            click("다시 시도")
            expect(status).to_contain_text("저장됨")
            print("read-only, cancel exit, retry OK", flush=True)
            click("백업 및 복원")
            shot("backups")
            click("검사 및 복원")
            click("확인하고 복원")
            expect(page.locator(".notice")).to_contain_text("복원했습니다")
            assert len(db.list_backups()) == 2
            click("메모")
            expect(field).to_have_value(sample)
            assert db.state()["prefs"]["close_action"] == "tray"
            # The second view is a separate page served by the same app.
            other = ctx.new_page()
            other.set_viewport_size(dict(width=380, height=320))
            other.goto(api.url(True))
            second = other.locator("textarea")
            expect(second).to_have_value(sample)
            other.screenshot(path=output / "mini.png")
            second.fill("미니 창에서 쓴 글")
            expect(field).to_have_value("미니 창에서 쓴 글")
            # Competing native writes during debounce exercise optimistic concurrency.
            field.fill("수정 중인 초안")
            base = db.state()
            db.change(
                base["epoch"],
                base["memo"]["revision"],
                text="다른 창의 최신본",
                event="test-update",
            )
            expect(status).to_contain_text("변경 충돌")
            expect(page.locator("pre")).to_contain_text("다른 창의 최신본")
            expect(field).to_have_value("수정 중인 초안")
            shot("conflict")
            click("둘 다 보관")
            expect(status).to_contain_text("저장됨")
            expect(second).to_have_value("다른 창의 최신본")
            assert any(e["value"]["body"]=="수정 중인 초안" for e in db.state()["items"])
            page.locator(".noteResult").filter(has_text="다른 창의 최신본").click()
            # More edits while a response is in flight.
            page.evaluate("""() => {
              const original = window.fetch;
              window.fetch = async (...args) => {
                const result = await original(...args);
                if(args[0]==='/api/note'){
                  window.fetch = original;
                  await new Promise(resolve=>window.releaseWrite=resolve);
                }
                return result;
              }
            }""")
            field.fill("먼저")
            expect(status).to_contain_text("저장 중")
            page.wait_for_function("!!window.releaseWrite")
            field.fill("나중")
            page.evaluate("window.releaseWrite()")
            expect(status).to_contain_text("저장됨")
            assert db.state()["memo"]["body"] == "나중"

            # Simulate a response lost after COMMIT, then replay the same mutation.
            def lose(route):
                route.fetch()
                route.abort()

            page.route("**/api/note", lose, times=1)
            field.fill("응답 유실")
            expect(status).to_contain_text("저장 실패")
            rev = db.state()["memo"]["revision"]
            click("다시 시도")
            expect(status).to_contain_text("저장됨")
            assert db.state()["memo"]["revision"] == rev
            print("restore, competing draft, queue and replay OK", flush=True)
            for w in (620, 960, 1280):
                page.set_viewport_size(dict(width=w, height=720))
                for i in range(7):
                    page.locator("nav button").nth(i).click()
                    assert page.evaluate(
                        "document.querySelector('main').scrollWidth===document.querySelector('main').clientWidth"
                    )
            assert not errors, errors
            ctx.close()
        browser.close()
        db.close()
    print("Browser checks OK")


if __name__ == "__main__":
    run()
