"""Step 03 acceptance in a clean Edge context served from the product listener."""

from datetime import datetime
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
import tempfile
from playwright.sync_api import sync_playwright, expect

from pop.config import BASE, UI
from pop.planner import Item
from pop.server import Listener
from pop.storage import Store


def run():
    folder = BASE / ".test"
    folder.mkdir(exist_ok=True)
    output = BASE / "docs" / "step03"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp, sync_playwright() as pw:
        db = Store(Path(temp))
        db.open()
        errors = []
        browser = pw.chromium.launch(channel="msedge", headless=True)
        with Listener(db, UI, "test", lambda _: True) as api:
            ctx = browser.new_context(
                locale="ko-KR", timezone_id="Asia/Seoul", viewport={"width": 1440, "height": 960}
            )
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "request",
                lambda r: errors.append("external request")
                if not r.url.startswith(api.origin + "/")
                else None,
            )
            page.clock.set_fixed_time(datetime.fromisoformat("2026-12-16T09:15:00+09:00"))
            page.set_default_timeout(5000)
            page.goto(api.url())
            modal = page.locator("dialog.composer,dialog.quickNoteDialog")

            def field(name):
                return modal.get_by_label(name, exact=name not in ["우선순위", "알림", "관련 항목"])

            def button(name):
                return page.get_by_role("button", name=name, exact=True).first

            def nav(n):
                page.locator("nav").get_by_role("button", name=n, exact=True).click()

            def commit():
                modal.locator(".primary").click()
                expect(modal).to_have_count(0)

            def shot(name):
                page.mouse.move(0, 0)
                page.evaluate("document.fonts.ready")
                page.screenshot(path=output / (name + ".png"), animations="disabled")

            expect(page.locator(".timeline")).to_be_visible()
            shot("empty")
            quick = page.get_by_label("할 일 빠른 입력")
            quick.fill("NCS 20문")
            cdp = ctx.new_cdp_session(page)
            quick.press("End")
            page.evaluate("""window.events=[];for(const e of ['compositionstart','compositionend','keydown'])
                document.addEventListener(e,ev=>events.push([ev.type,ev.isComposing]))""")
            cdp.send(
                "Input.imeSetComposition", {"text": "제", "selectionStart": 1, "selectionEnd": 1}
            )
            quick.press("Enter")
            assert not db.state()["items"]
            cdp.send("Input.insertText", {"text": "제"})
            expect(quick).to_have_value("NCS 20문제")
            events = page.evaluate("window.events")
            assert ["keydown", True] in events and any(e[0] == "compositionend" for e in events), (
                events
            )
            quick.press("Enter")
            quick.press("Enter")
            expect(page.locator(".taskRow")).to_have_count(1)
            assert len(db.state()["items"]) == 1 and not db.state()["items"][0]["value"]["start"]
            print("Edge IME, repeated Enter and undated task OK", flush=True)
            page.locator(".itemTitle").click()
            field("활동 분류").fill("NCS")
            field("예상 시간 (분)").fill("60")
            field("우선순위").select_option("high")
            modal.get_by_placeholder("체크리스트 추가").fill("오답 확인")
            commit()
            page.get_by_title("일정에 배치").click()
            field("시작").fill("2026-12-16T09:00")
            field("종료").fill("2026-12-16T10:00")
            commit()
            expect(page.locator(".live")).to_have_count(1)
            page.locator(".block .check").click()
            expect(page.locator(".taskRow .check")).to_have_attribute("aria-checked", "true")
            page.locator(".taskRow .check").click()
            expect(page.locator(".block .check")).to_have_attribute("aria-checked", "false")
            button("일정 추가").click()
            field("제목").fill("모의시험")
            field("시작").fill("2026-12-16T14:00")
            field("종료").fill("2026-12-16T15:30")
            field("고정 일정").check()
            field("장소").fill("도서관")
            field("웹 링크").fill("https://example.org/")
            field("알림").select_option("10")
            shot("edit")
            commit()
            button("일정 추가").click()
            modal.get_by_role("button", name="할 일", exact=True).click()
            field("제목").fill("원서 접수 마감")
            field("마감일").fill("2026-12-20")
            field("D-Day 고정").check()
            expect(field("알림")).to_be_disabled()
            commit()
            page.locator(".title .button").first.click()
            field("제목").fill("나중에 볼 메모")
            modal.get_by_title("연결 관리").click()
            field("관련 항목").select_option(
                index=next(
                    n
                    for n, s in enumerate(field("관련 항목").locator("option").all_text_contents())
                    if "NCS" in s
                )
            )
            field("메모 본문").fill("수리능력 오답 체크")
            modal.locator("textarea").press("Control+Enter")
            expect(modal).to_have_count(0)
            assert len(db.state()["items"]) == 5
            print("Linked completion, timed event, date only, attached note OK", flush=True)

            def seed(kind, title, **fields):
                value = Item(id=str(uuid4()), kind=kind, title=title, **fields)
                db.plan(db.epoch, 0, item=value, request=str(uuid4()))
                return value

            for a, b, title, category, color in [
                ("08:00", "08:40", "영단어 30개 복습", "영어", "blue"),
                ("10:30", "12:00", "운영체제 4장 정리", "전공", "purple"),
                ("12:00", "13:00", "점심 및 휴식", "생활", "gold"),
                ("15:30", "17:00", "영어 모의고사 오답 복습", "영어", "blue"),
                ("17:00", "18:30", "운영체제 기출문제 풀이", "전공", "purple"),
            ]:
                link = ""
                if color != "gold":
                    link = seed(
                        "task", title, category=category, status="done" if a == "08:00" else "open"
                    ).id
                seed(
                    "event",
                    title,
                    start="2026-12-16T" + a,
                    end="2026-12-16T" + b,
                    link=link,
                    color=color,
                    category=category,
                )
            seed("task", "도서관 책 반납하기", start="2026-12-16")
            seed("task", "신청 서류 확인", start="2026-12-15")
            night = seed(
                "event",
                "야간 독서",
                start="2026-12-17T23:00",
                end="2026-12-18T00:30",
                category="독서",
                color="purple",
            )
            for n, title in [
                (3, "모의고사"),
                (5, "독서 모임"),
                (8, "네트워크"),
                (9, "기출 풀이"),
                (14, "컴퓨터 구조"),
                (15, "자료구조"),
                (19, "가벼운 산책"),
                (22, "병원 예약"),
                (23, "모의시험 복기"),
                (25, "가족 식사"),
                (28, "독서 모임"),
            ]:
                d = f"2026-12-{n:02}"
                seed(
                    "event",
                    title,
                    start=d,
                    end=d,
                    allDay=True,
                    fixed=n % 5 == 0,
                    color=["red", "blue", "gold", "purple", "green"][n % 5],
                )
            page.reload()
            expect(page.locator(".slot")).to_have_count(7)
            shot("home")
            with patch("webbrowser.open", return_value=True) as opened:
                page.locator(".details").filter(has_text="모의시험").click()
                opened.assert_not_called()
                with page.expect_response("**/api/link") as response:
                    modal.get_by_text("열기", exact=True).click()
                assert response.value.ok, response.value.status
                expect(modal.locator("fieldset")).to_be_enabled()
                opened.assert_called_once_with("https://example.org/")
                modal.get_by_role("button", name="취소", exact=True).click()
            page.get_by_title("차콜 테마").click()
            expect(page.locator(".dark")).to_have_count(1)
            shot("dark")
            page.get_by_title("아이보리 테마").click()
            expect(page.locator(".dark")).to_have_count(0)
            nav("월간 캘린더")
            shot("month")
            button("2026-12-17").click()
            expect(page.locator(".timeline")).to_contain_text("야간 독서")
            page.locator("main").get_by_title("다음 날").click()
            page.locator(".details").click()
            field("제목").fill("야간 독서 수정")
            commit()
            page.locator("main").get_by_title("전날").click()
            expect(page.locator(".details")).to_contain_text("야간 독서 수정")
            assert len([x for x in db.state()["items"] if x["value"]["id"] == night.id]) == 1
            button("월간").click()
            page.get_by_label("분류 필터").select_option("독서")
            page.get_by_label("제목 검색").fill("야간")
            expect(page.locator(".chip")).to_have_count(2)
            page.locator("main").get_by_title("다음 달").click()
            expect(page.locator(".chip")).to_have_count(0)
            page.locator(".tools").get_by_text("오늘").click()
            expect(page.locator(".chip")).to_have_count(2)
            nav("오늘")
            page.locator(".itemTitle").filter(has_text="NCS").click()
            modal.get_by_text("삭제", exact=True).click()
            expect(modal).to_contain_text("일정 1건과 메모 1건")
            shot("delete")
            commit()
            nav("휴지통")
            button("복구").click()
            expect(page.locator(".backup")).to_have_count(0)
            nav("오늘")
            expect(page.locator(".taskRow").filter(has_text="NCS")).to_have_count(1)
            expect(page.locator(".noteRow").filter(has_text="나중에")).to_have_count(1)
            print("Calendar, cross-midnight, filters, reversible deletion OK", flush=True)
            assert db.reminders(datetime(2026, 12, 16, 14))[0] == 1
            page.reload()
            expect(page.locator(".alarms")).to_contain_text("모의시험")
            button("5분 후 다시").click()
            expect(page.locator(".alarms")).to_have_count(0)
            assert db.reminders(datetime(2099, 1, 1))[0] == 1
            page.reload()
            page.locator(".alarms").get_by_text("확인", exact=True).click()
            expect(page.locator(".alarms")).to_have_count(0)
            assert db.reminders(datetime(2099, 1, 1))[0] == 0

            # Exercise a lost POST response, a stale draft and a real update through the product endpoints.
            def lose(route):
                route.fetch()
                route.abort()

            page.route("**/api/note", lose, times=1)
            page.locator(".title .button").first.click()
            field("제목").fill("응답 유실 검증")
            modal.locator(".primary").click()
            expect(modal.get_by_role("alert")).to_be_visible()
            expect(field("제목")).to_have_value("응답 유실 검증")
            modal.get_by_text("다시 시도").click()
            expect(modal.locator(".status")).to_have_text("저장됨")
            commit()
            assert (
                len([e for e in db.state()["items"] if e["value"]["title"] == "응답 유실 검증"])
                == 1
            )
            page.locator(".noteRow").filter(has_text="응답 유실").click()
            field("제목").fill("저장 전 초안")
            row = next(e for e in db.state()["items"] if e["value"]["title"] == "응답 유실 검증")
            db.plan(
                db.epoch,
                row["revision"],
                item=Item(**(row["value"] | {"title": "다른 창"})),
                request=str(uuid4()),
            )
            modal.locator(".primary").click()
            expect(modal.locator("pre")).to_contain_text("다른 창")
            expect(field("제목")).to_have_value("저장 전 초안")
            modal.get_by_text("최신본 사용").click()
            expect(field("제목")).to_have_value("다른 창")
            modal.get_by_title("닫기").click()
            button("일정 추가").click()
            field("제목").fill("종일 일정")
            field("종일").check()
            commit()
            page.locator(".details").filter(has_text="종일 일정").click()
            modal.get_by_label("상태").select_option("cancel")
            commit()
            expect(page.locator(".timeline")).not_to_contain_text("종일 일정")
            nav("월간 캘린더")
            page.get_by_text("취소·보관 포함").click()
            button("2026-12-16").click()
            expect(page.locator(".timeline")).to_contain_text("종일 일정")
            print("Replay, stale draft, all-day cancellation and hidden items OK", flush=True)
            nav("오늘")
            page.keyboard.press("n")
            field("제목").fill("당일 기한 지남")
            field("마감일").fill("2026-12-16")
            field("마감 시각").fill("08:00")
            commit()
            nav("할 일")
            page.get_by_label("할 일 상태").select_option("기한 지남")
            expect(page.locator(".taskRow")).to_have_count(2)
            nav("설정")
            page.get_by_label("글자 크기").select_option("17")
            expect(page.locator(".shell")).to_have_css("font-size", "17px")
            button("촘촘하게").click()
            expect(page.locator(".compact")).to_have_count(1)
            button("시스템").click()
            page.emulate_media(color_scheme="dark")
            expect(page.locator(".dark")).to_have_count(1)
            page.emulate_media(color_scheme="light")
            expect(page.locator(".dark")).to_have_count(0)
            page.get_by_title("사이드바 접기").click()
            expect(page.locator(".collapsed")).to_have_count(1)
            page.get_by_title("사이드바 펼치기").click()
            expect(page.locator(".collapsed")).to_have_count(0)
            page.set_viewport_size({"width": 620, "height": 720})
            nav("오늘")
            shot("narrow")
            for name in ["오늘", "월간 캘린더", "할 일", "메모", "설정"]:
                nav(name)
                assert page.evaluate(
                    "document.querySelector('main').scrollWidth===document.querySelector('main').clientWidth"
                ), name
            nav("오늘")
            button("일정 추가").click()
            field("제목").fill("매우긴제목" * 90)
            field("시작").fill("2026-12-16T09:15")
            field("종료").fill("2026-12-16T09:30")
            expect(modal).to_contain_text("겹치는 일정")
            commit()
            expect(page.locator(".clash")).to_have_count(2)
            assert page.evaluate(
                "document.querySelector('main').scrollWidth===document.querySelector('main').clientWidth"
            )
            assert not errors, errors
            print("Reminder inbox, system theme, density, narrow window, offline OK", flush=True)
            ctx.close()
        browser.close()
        db.close()


if __name__ == "__main__":
    run()
