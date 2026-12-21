"""Product UI, deterministic planner data and clock, two independent Edge pages."""

import tempfile
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from playwright.sync_api import sync_playwright, expect
from pop.config import BASE, UI
from pop.server import Listener
from pop.storage import Store
from pop import planner, focus
from tests.test_focus import FakeTime


def run():
    root = BASE / ".test"
    root.mkdir(exist_ok=True)
    out = BASE / "docs" / "step05"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp, sync_playwright() as pw:
        db = Store(Path(tmp))
        clock = FakeTime()
        stamp = datetime.fromisoformat("2026-12-16T09:15:00+09:00")
        clock.at[0] = int(stamp.timestamp() * 1000)
        db.clock = focus.Clock(clock)
        db.open()

        def seed(kind, title, **kw):
            i = planner.Item(id=str(uuid4()), kind=kind, title=title, **kw)
            db.plan(db.epoch, 0, item=i, request=str(uuid4()))
            return i

        def event(title, a, b, color="green", **kw):
            return seed(
                "event", title, start="2026-12-16T" + a, end="2026-12-16T" + b, color=color, **kw
            )

        task = seed(
            "task", "NCS 자료해석 20문제", category="NCS", estimate=90, unit="문제", goal=20
        )
        t = seed("task", "영단어 복습", status="done")
        event(t.title, "08:00", "08:40", "blue", link=t.id, category="영어")
        first = event(task.title, "09:00", "10:00", link=task.id, category="NCS")
        event("운영체제 핵심 개념", "10:15", "11:15", "purple", category="전공")
        second = event(task.title, "11:30", "12:00", link=task.id, category="NCS")
        event("점심 및 산책", "12:00", "13:00", "gold")
        event("치과 정기 검진", "14:00", "15:00", "red", fixed=True)
        event("영어 오답 노트", "15:30", "16:30", "blue", category="영어")
        event("자료구조 복습", "17:00", "18:00", "purple", category="전공")
        seed("task", "도서관 책 반납", start="2026-12-16")
        seed("note", "오답 정리", body="계산 전 표의 단위를 먼저 확인하기")
        seed("note", "주말 계획", body="모의고사와 산책")
        actions = []
        errors = []
        with Listener(db, UI, "test", lambda s: actions.append(s) or True) as api:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            ctx = browser.new_context(
                locale="ko-KR", timezone_id="Asia/Seoul", viewport={"width": 1440, "height": 960}
            )

            def setup(mini=False):
                p = ctx.new_page()
                if mini:
                    p.set_viewport_size({"width": 350, "height": 235})
                p.clock.set_fixed_time(stamp)
                p.set_default_timeout(4500)
                p.on("pageerror", lambda e: errors.append(str(e)))
                p.on(
                    "request",
                    lambda r: errors.append("external")
                    if not r.url.startswith(api.origin + "/")
                    else None,
                )
                p.goto(api.url(mini))
                return p

            page = setup()

            def nav(name):
                expect(page.locator(".notice.bad")).to_have_count(0)
                page.locator("nav").get_by_role("button", name=name, exact=True).click()

            def click(name, parent=page):
                parent.get_by_role("button", name=name, exact=True).first.click()

            def shot(name, p=page):
                p.mouse.move(0, 0)
                p.evaluate("document.fonts.ready")
                p.screenshot(path=out / (name + ".png"), animations="disabled")

            def refresh():
                page.evaluate("window.popRefresh()")

            result = page.locator(".focusDialog")
            timer = page.locator(".quickTimer")
            expect(timer).to_contain_text("25:00")
            shot("today")
            page.get_by_title("미니 창 열기", exact=True).first.click()
            mini = setup(True)
            expect(mini.locator(".miniClock")).to_contain_text("바로 집중")
            nav("메모")
            page.get_by_title("미니 창 열기", exact=True).first.click()
            expect(mini.locator(".memo")).to_be_visible()
            nav("오늘")
            page.locator(".live .startItem").click()
            expect(timer).to_contain_text("일시정지")
            assert db.focused().session.record.block == first.id
            expect(mini.locator(".miniClock")).to_contain_text("일시정지")
            clock.add(720)
            click("일시정지", mini)
            expect(timer).to_contain_text("재개")
            expect(timer).to_contain_text("13:00")
            shot("mini", mini)
            clock.add(420)
            expect(mini.locator(".miniClock")).to_contain_text("재개")
            page.keyboard.press("p")
            expect(timer).to_contain_text("일시정지")
            expect(mini.locator(".miniClock")).to_contain_text("일시정지")
            nav("집중 타이머")
            expect(page.locator(".studio")).to_contain_text(task.title)
            shot("pomodoro")
            clock.add(1380)
            assert db.pulse() == "expired"
            refresh()
            expect(result).to_contain_text("25:00")
            result.get_by_label("이번 수행량").fill("14")
            result.get_by_label("한 줄 메모").fill("자료해석 표 문제까지 완료")
            expect(result).to_contain_text("14/20문제 · 70%")
            expect(result.get_by_label("다음 시작점")).to_have_value("15번 문제")
            shot("result")
            click("저장 후 휴식")
            expect(page.locator(".studio")).to_contain_text("휴식 중")
            click("건너뛰기")
            expect(page.locator(".studio")).to_contain_text("다음 집중")
            click("종료")
            expect(page.locator(".studio")).to_contain_text("바로 집중")
            assert db.state()["records"][0]["quantity"] == 14
            print("today → mini pause/resume → expiry +10 → 14/20 and break OK", flush=True)
            nav("주간 시간표")
            tile = page.locator(".lane.currentDay .tile").filter(has_text="NCS").last
            tile.locator("button").click()
            clock.add(5580)
            click("집중 시작", page.locator(".composer"))
            expect(page.locator(".composer")).to_have_count(0)
            assert db.focused().session.record.block == second.id
            clock.add(1080)
            page.locator("h1").click()
            page.keyboard.press("e")
            result.get_by_label("이번 수행량").fill("6")
            expect(result).to_contain_text("20/20문제 · 100%")
            click("기록 저장")
            expect(result).to_have_count(0)
            assert (
                next(i["value"] for i in db.state()["items"] if i["value"]["id"] == task.id)[
                    "status"
                ]
                == "open"
            )
            nav("실제 기록")
            expect(page.locator(".compare")).to_contain_text("43분")
            shot("records")
            click("수정")
            result.get_by_label("이번 수행량").fill("4")
            click("기록 저장")
            expect(page.locator(".records")).to_contain_text("18/20문제")
            expect(page.locator(".records")).to_contain_text("19번 문제")
            click("수정")
            click("삭제", result)
            click("확인", result)
            expect(page.locator(".records")).to_contain_text("14/20문제")
            click("삭제한 기록")
            click("복구")
            expect(page.locator(".records article")).to_have_count(0)
            click("기록으로 돌아가기")
            expect(page.locator(".records")).to_contain_text("18/20문제")
            expect(page.locator(".records")).to_contain_text("19번 문제")
            click("수동 기록 추가")
            result.get_by_label("기록 제목").fill("오전 복습")
            result.get_by_label("시작 1").fill("2026-12-16T09:15:00")
            result.get_by_label("종료 1").fill("2026-12-16T09:20:00")
            click("기록 저장")
            expect(result).to_contain_text("시간이 겹칩니다")
            result.get_by_label("시작 1").fill("2026-12-16T07:15:00")
            result.get_by_label("종료 1").fill("2026-12-16T07:20:00")
            click("기록 저장")
            expect(page.locator(".compare")).to_contain_text("48분")
            print(
                "block link, quantity edit, delete, restore, overlap and manual record OK",
                flush=True,
            )
            nav("집중 타이머")
            for name in ["50 / 10", "90 / 20", "25 / 5"]:
                click(name)
                expect(page.locator(".dial")).to_contain_text(
                    ("01:30:00" if name.startswith("90") else name.split()[0] + ":00")
                )
            click("직접 설정")
            result.get_by_label("집중 (분)").fill("35")
            result.get_by_label("알림 음량").fill("30")
            click("미리 듣기")
            result.get_by_label("무음").check()
            click("설정 저장")
            expect(page.locator(".dial")).to_contain_text("35:00")
            assert "sound:30" in actions
            click("카운트다운")
            expect(page.locator(".dial")).to_contain_text("10:00")
            click("바로 집중", page.locator(".studio"))
            expect(page.locator(".studio")).to_contain_text("마치기")
            clock.add(600)
            db.pulse()
            refresh()
            click("기록 저장")
            nav("실제 기록")
            expect(page.locator(".compare")).to_contain_text("48분")
            nav("집중 타이머")
            click("순공 스톱워치")
            expect(page.locator(".dial")).to_contain_text("00:00")
            clock.add(
                (
                    datetime.fromisoformat("2026-12-16T23:50:00+09:00").timestamp()
                    - clock.at[0] / 1000
                )
            )
            page.locator(".studio h2, .studio .dial").first.click()
            page.keyboard.press("f")
            expect(page.locator(".studio")).to_contain_text("마치기")
            clock.add(690)
            db.pulse()
            refresh()
            expect(page.locator(".dial")).to_contain_text("11:3")
            page.get_by_title("차콜 테마").click()
            expect(page.locator(".dark")).to_have_count(1)
            shot("watch")
            clock.add(810)
            click("마치기")
            click("기록 저장")
            expect(result).to_have_count(0)
            nav("실제 기록")
            expect(page.locator(".compare")).to_contain_text("58분")
            page.locator(".records").get_by_title("다음 날", exact=True).click()
            expect(page.locator(".compare")).to_contain_text("15분")
            expect(page.locator(".records article")).to_have_count(1)
            expect(page.locator(".records article")).to_contain_text("원본 25분")
            print("presets, sound request, mute, countdown excluded, midnight 10+15 OK", flush=True)
            nav("할 일")
            page.locator(".taskRow").filter(has_text="NCS").locator(".startItem").click()
            expect(page.locator("nav .clockDigits")).to_have_count(1)
            clock.add(380)
            db.pulse()
            db.interrupt("절전 또는 전원 복귀")
            clock.add(900)
            refresh()
            expect(result).to_contain_text("06:20")
            shot("recovery")
            click("이어서 시작")
            expect(result).to_have_count(0)
            clock.add(100)
            page.locator("h1").click()
            page.keyboard.press("e")
            expect(result).to_contain_text("08:00")
            click("폐기")
            click("확인")
            expect(result).to_have_count(0)
            click("할 일 추가")
            draft = page.locator(".composer")
            draft.get_by_label("제목", exact=True).fill("반복 연습")
            draft.get_by_label("목표 수량").fill("12")
            draft.get_by_label("단위", exact=True).select_option("custom")
            draft.get_by_label("사용자 지정 단위").fill("세트")
            draft.locator("footer .primary").click()
            expect(page.locator(".taskRow").filter(has_text="반복 연습")).to_contain_text(
                "0/12세트"
            )
            nav("오늘")
            page.set_viewport_size({"width": 620, "height": 720})
            expect(timer).to_be_in_viewport()
            assert page.evaluate(
                "document.querySelector('main').scrollWidth<=document.querySelector('main').clientWidth"
            )
            assert not errors, errors
            print("task start, recovery, resume, discard, narrow and offline OK", flush=True)
            browser.close()
        db.close()


if __name__ == "__main__":
    run()
