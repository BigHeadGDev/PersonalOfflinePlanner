"""Step 04 product acceptance with a fresh browser and a temporary SQLite profile."""

import tempfile
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import sync_playwright, expect

from pop.config import BASE, UI
from pop.planner import Item
from pop.server import Listener
from pop.storage import Store
from pop.schedule import Pattern


def run():
    root = BASE / ".test"
    root.mkdir(exist_ok=True)
    out = BASE / "docs" / "step04"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as folder, sync_playwright() as pw:
        store = Store(Path(folder))
        store.open()

        def seed(kind, title, repeat=False, **props):
            i = Item(id=str(uuid4()), kind=kind, title=title, **props)
            options = (
                dict(
                    scope="create",
                    pattern=Pattern(weekdays=[0, 2, 4], until="2026-12-25"),
                    serial=store.state()["serial"],
                )
                if repeat
                else {}
            )
            store.plan(store.epoch, 0, item=i, request=str(uuid4()), **options)
            return i

        def event(n, a, b, title, color, **kw):
            return seed(
                "event", title, start=f"2026-12-{n}T{a}", end=f"2026-12-{n}T{b}", color=color, **kw
            )

        task = seed(
            "task", "NCS 자료해석 20문제", estimate=90, start="2026-12-16T12:00", category="NCS"
        )
        seed("task", "도서관 책 반납하기")
        seed("task", "영어 오답 노트", estimate=45)
        event(14, "08:00", "09:00", "영단어 복습", "blue", repeat=True)
        for n, a, b, title, color in [
            (14, "10:00", "12:00", "운영체제", "purple"),
            (14, "14:00", "15:30", "컴퓨터 구조", "purple"),
            (15, "09:00", "10:30", "독해 연습", "blue"),
            (15, "11:00", "12:00", "가벼운 산책", "gold"),
            (15, "13:00", "14:30", "모의고사", "green"),
            (16, "12:00", "13:00", "점심 및 휴식", "gold"),
            (16, "15:30", "16:30", "영어 모의고사 오답", "blue"),
            (16, "17:00", "18:00", "기출문제 풀이", "purple"),
            (17, "10:00", "11:30", "네트워크", "purple"),
            (17, "10:30", "11:15", "독서", "blue"),
            (17, "14:00", "15:30", "프로세스 복습", "purple"),
            (18, "09:30", "11:00", "기출 문제 풀이", "green"),
            (19, "10:00", "11:00", "가벼운 산책", "gold"),
            (20, "11:00", "12:30", "브런치 약속", "red"),
        ]:
            event(n, a, b, title, color, fixed=color == "red")
        fixed = event(16, "14:00", "15:00", "치과 정기 검진", "red", fixed=True)
        event(18, "13:00", "14:00", "스터디 모임", "red", fixed=True)
        problems = []
        with Listener(store, UI, "test", lambda _: True) as api:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            page = browser.new_page(
                locale="ko-KR", timezone_id="Asia/Seoul", viewport={"width": 1440, "height": 960}
            )
            page.set_default_timeout(4000)
            page.on("pageerror", lambda e: problems.append(str(e)))
            page.on(
                "request",
                lambda r: problems.append("external")
                if not r.url.startswith(api.origin + "/")
                else None,
            )
            page.clock.set_fixed_time(datetime.fromisoformat("2026-12-16T09:15:00+09:00"))
            page.goto(api.url())

            def nav():
                page.locator("nav").get_by_role("button", name="주간 시간표").click()
                expect(page.locator(".lane")).to_have_count(7)

            def button(name):
                return page.get_by_role("button", name=name, exact=True).first

            def shot(name):
                page.mouse.move(0, 0)
                page.evaluate("document.fonts.ready")
                page.screenshot(path=out / (name + ".png"), animations="disabled")

            def lane(n):
                return page.locator(f'[data-date="2026-12-{n}"]')

            def tile(n, title):
                return lane(n).locator(".tile").filter(has_text=title)

            modal = page.locator(".composer")

            def field(name):
                return modal.get_by_label(name, exact=True)

            def commit():
                modal.locator("footer .primary").click()
                expect(modal).to_have_count(0)

            def items():
                return [r["value"] for r in store.state()["items"]]

            def linked():
                return sorted(
                    [i for i in items() if i["link"] == task.id], key=lambda i: i["start"]
                )

            def midpoint(locator):
                r = locator.bounding_box()
                return r["x"] + r["width"] / 2, r["y"] + r["height"] / 2

            def point(n, hour):
                r = lane(n).bounding_box()
                return r["x"] + r["width"] / 2, r["y"] + (hour - 7) * r["height"] / 16 + 1

            def drag(start, end, ghost="", capture=False):
                page.mouse.move(*start)
                page.mouse.down()
                page.mouse.move(*end, steps=8)
                if ghost:
                    expect(page.locator(".ghost").first).to_contain_text(ghost)
                if capture:
                    page.screenshot(path=out / "drag.png")
                page.mouse.up()

            nav()
            loose = page.locator(".loose").filter(has_text="NCS")
            expect(loose).to_be_visible()
            drag(midpoint(loose), point(16, 9), "09:00", True)
            expect(field("시작")).to_have_value("2026-12-16T09:00")
            modal.get_by_role("button", name="60분", exact=True).click()
            expect(modal.locator(".allocation")).to_contain_text("남음 30분")
            commit()
            expect(loose).to_contain_text("남은 30분")
            assert len(linked()) == 1
            drag(midpoint(loose), point(16, 11), "11:30")
            expect(modal.locator(".allocation")).to_contain_text("남음 0분")
            shot("split")
            commit()
            expect(loose).to_have_count(0)
            assert [(r["start"][-5:], r["end"][-5:]) for r in linked()] == [
                ("09:00", "10:00"),
                ("11:00", "11:30"),
            ]
            assert store.state()["timer"]["confirmed"] == 0
            assert next(i for i in items() if i["id"] == task.id)["status"] == "open"
            print("split 60+30 OK", flush=True)
            expect(page.locator(".timeActions")).to_contain_text("계획 24시간 45분")
            expect(page.locator(".timeActions")).to_contain_text("실제 0분")
            tile(16, "영단어").locator(".tileBody").focus()
            page.keyboard.press("Tab")
            expect(page.get_by_role("tooltip")).to_contain_text("NCS 자료해석 20문제")
            page.keyboard.press("Escape")
            expect(page.get_by_role("tooltip")).to_have_count(0)
            page.locator(".tileBody:focus").blur()
            shot("week")
            page.get_by_title("차콜 테마").click()
            expect(page.locator(".dark")).to_have_count(1)
            shot("dark")
            page.get_by_title("아이보리 테마").click()
            expect(page.locator(".dark")).to_have_count(0)
            button("일간").click()
            expect(page.locator(".lane")).to_have_count(1)
            expect(page.locator(".timeActions")).to_contain_text("계획 6시간 30분")
            shot("day")
            button("주간").click()
            page.locator(".timeScroll").evaluate("(scroller) => scroller.scrollTop = 204")
            drag(point(15, 15), point(15, 16), "15:00")
            field("제목").fill("시간 조절")
            commit()
            slot = tile(15, "시간 조절")
            expect(slot).to_have_count(1)
            drag(midpoint(slot.locator(".sizeGrip")), point(15, 16.5), "16:30")
            expect(slot).to_contain_text("16:30")
            drag(point(15, 15.25), point(14, 13.25), "13:00")
            expect(modal).to_contain_text("겹치는 일정")
            commit()
            changed = tile(14, "시간 조절")
            expect(changed).to_contain_text("14:30")
            changed.locator("button").focus()
            page.keyboard.press("Enter")
            field("시작").fill("2026-12-14T12:53")
            commit()
            expect(changed).to_contain_text("12:53")
            drag(midpoint(tile(16, "치과")), point(17, 13))
            assert next(i for i in items() if i["id"] == fixed.id)["start"] == fixed.start
            tile(16, "치과").locator("button").click()
            expect(field("시작")).to_be_disabled()
            modal.get_by_role("button", name="취소", exact=True).click()
            print("draw, resize, cross-day drag, keyboard exact time, lock OK", flush=True)
            button("일괄 이동").click()
            dialog = page.locator("dialog.actions")
            expect(
                dialog.locator("label").filter(has_text="치과").locator("input")
            ).to_be_disabled()
            dialog.get_by_label("이동할 분").fill("60")
            expect(dialog.locator(".preview")).to_contain_text("마감 초과")
            dialog.get_by_label("이동할 분").fill("180")
            expect(dialog.locator(".preview")).to_contain_text("겹침")
            shot("batch")
            dialog.locator("footer .primary").click()
            expect(dialog).to_have_count(0)
            assert linked()[0]["start"].endswith("12:00")
            button("이동 취소").click()
            dialog.get_by_text("이동 되돌리기").click()
            expect(dialog).to_have_count(0)
            assert linked()[0]["start"].endswith("09:00")
            assert len(store.state()["history"][linked()[0]["id"]]) == 3
            button("변경 이력").click()
            expect(dialog).to_contain_text("최초 배치")
            expect(dialog).to_contain_text("이동 취소")
            dialog.locator("footer button").click()
            button("일괄 이동").click()
            dialog.get_by_text("미배치로", exact=True).click()
            expect(dialog.locator(".preview")).to_contain_text("미배치")
            dialog.locator("footer .primary").click()
            expect(loose).to_have_count(2)
            expect(tile(16, "NCS")).to_have_count(0)
            button("이동 취소").click()
            dialog.get_by_text("이동 되돌리기").click()
            expect(tile(16, "NCS")).to_have_count(2)
            expect(loose).to_have_count(0)
            print("preview, deadline, undo OK", flush=True)
            tile(16, "영단어").locator("button").click()
            field("시작").fill("2026-12-16T08:15")
            commit()
            expect(tile(16, "영단어")).to_contain_text("08:15")
            tile(18, "영단어").locator("button").click()
            modal.get_by_text("이번 건너뛰기").click()
            expect(tile(18, "영단어")).to_have_count(0)
            page.get_by_title("다음 주", exact=True).click()
            tile(21, "영단어").locator("button").click()
            modal.get_by_text("이번과 이후", exact=True).click()
            field("시작").fill("2026-12-21T08:10")
            modal.locator(".repeatBox").scroll_into_view_if_needed()
            shot("repeat")
            commit()
            expect(tile(23, "영단어")).to_contain_text("08:10")
            button("이전 주 복사").click()
            dialog.locator("footer .primary").click()
            expect(dialog).to_have_count(0)
            count = len(items())
            button("이전 주 복사").click()
            expect(dialog).to_contain_text("새로 복사할 일정이 없습니다")
            assert len(items()) == count
            dialog.get_by_text("취소", exact=True).click()
            page.get_by_title("현재 시각으로 이동").click()
            expect(tile(16, "영단어")).to_contain_text("08:15")
            expect(tile(18, "영단어")).to_have_count(0)
            print("occurrence, skip, following, copy twice OK", flush=True)
            button("2026-12-16 일정 추가").click()
            field("제목").fill("저녁 복습")
            field("시작").fill("2026-12-16T19:00")
            field("종료").fill("2026-12-16T20:00")
            field("반복 주기").select_option("daily")
            field("반복 종료일").fill("2026-12-18")
            commit()
            expect(page.locator(".tile").filter(has_text="저녁 복습")).to_have_count(3)
            tile(17, "저녁 복습").locator("button").click()
            expect(field("제목")).to_have_value("저녁 복습")
            modal.get_by_role("combobox", name="상태", exact=True).select_option("done")
            commit()
            expect(tile(17, "저녁 복습")).to_contain_text("완료")
            expect(tile(18, "저녁 복습")).not_to_contain_text("완료")
            count = len(items())
            print("create daily rule, independent completion OK", flush=True)
            page.get_by_title("표시 시간 설정").click()
            dialog.get_by_role("combobox", name="시작 시각").select_option("10")
            dialog.get_by_role("combobox", name="종료 시각").select_option("22")
            dialog.locator("footer .primary").click()
            expect(dialog).to_have_count(0)
            expect(page.locator(".timeBoard")).to_have_css("height", "816px")
            expect(page.locator(".nowLine")).to_have_count(0)
            expect(page.get_by_text("하루 전체 보기", exact=False)).to_be_visible()
            page.get_by_title("현재 시각으로 이동").click()
            expect(page.locator(".nowLine")).to_be_in_viewport()
            page.get_by_title("표시 시간 설정").click()
            dialog.get_by_role("combobox", name="시작 시각").select_option("7")
            dialog.get_by_role("combobox", name="종료 시각").select_option("23")
            dialog.locator("footer .primary").click()
            expect(dialog).to_have_count(0)
            print("range and now outside the original hours OK", flush=True)
            page.get_by_title("시간축 확대").click()
            expect(page.locator(".timeBoard")).to_have_css("height", "1280px")
            page.get_by_title("시간축 축소").click()
            expect(page.locator(".timeBoard")).to_have_css("height", "1088px")
            page.locator(".trayToggle").click()
            expect(page.locator(".looseList")).to_have_count(0)
            page.reload()
            nav()
            expect(page.locator(".looseList")).to_have_count(0)
            page.set_viewport_size({"width": 620, "height": 720})
            page.get_by_title("현재 시각으로 이동").click()
            expect(page.locator(".nowLine")).to_be_in_viewport()
            shot("narrow")
            assert page.evaluate(
                "document.querySelector('main').scrollWidth===document.querySelector('main').clientWidth"
            )
            assert page.evaluate(
                "document.querySelector('.timeScroll').scrollWidth>document.querySelector('.timeScroll').clientWidth"
            )
            button("일간").click()
            expect(page.locator(".lane")).to_have_count(1)
            assert page.evaluate(
                "document.querySelector('main').scrollWidth===document.querySelector('main').clientWidth"
            )
            assert not problems, problems
            print("zoom, tray, now, 620px, offline OK")
            browser.close()
        store.close()
        store.open()
        assert len(items()) == count and len(linked()) == 2
        assert [i["start"] for i in items() if i["status"] == "done"] == ["2026-12-17T19:00"]
        store.close()


if __name__ == "__main__":
    run()
