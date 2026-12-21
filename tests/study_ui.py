"""Step 06 product build, synthetic Korean data and clock on a temporary loopback origin."""

from datetime import datetime
from pathlib import Path
import tempfile
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright
from pop import focus, planner, study
from pop.config import BASE, UI
from pop.server import Listener
from pop.storage import Store
from tests.test_focus import FakeTime


def uid():
    return str(uuid4())


def stamp(day, hour):
    return datetime.fromisoformat(f"2026-12-{day:02d}T{hour:02d}:00:00+09:00")


def seed(db):
    def write(**kw):
        db.manage(db.epoch, db.state()["serial"], uid(), study.Edit(**kw))

    def node(name, parent, color, group="", unit="", size=0):
        n = study.Entry(
            id=uid(),
            kind="book" if unit else "subject",
            name=name,
            parent=parent,
            color=color,
            group=group,
            unit=unit,
            size=size,
        )
        write(entry=n)
        return n.id

    def item(title, kind="task", **kw):
        i = planner.Item(id=uid(), title=title, kind=kind, **kw)
        db.plan(db.epoch, 0, item=i, request=uid())
        return i.id

    def log(title, key, day, hour, minutes, **kw):
        r = focus.Record(
            id=uid(),
            mode="manual",
            title=title,
            studyId=key,
            spans=[
                focus.Span(
                    start=int(stamp(day, hour).timestamp() * 1000), ms=minutes * 60000, offset=540
                )
            ],
            **kw,
        )
        db.control(
            db.epoch, db.state()["focus"]["revision"], uid(), focus.Command(action="edit", record=r)
        )

    school, dev, _ = db.state()["study"]["entries"]
    ncs = node("NCS 자료해석", school, "#397960", "공기업 준비")
    book = node("자료해석 실전 20제", ncs, "#397960", unit="문제", size=20)
    major = node("운영체제", school, "#4c77ae", "전공 공부")
    os = node("운영체제 기본서", major, "#4c77ae", unit="쪽", size=300)
    lectures = node("핵심 개념 강의", major, "#8371af", unit="강의")
    task = item("NCS 자료해석 20문제", goal=20, unit="문제", studyId=book, estimate=90)
    item("자료구조 복습", start="2026-12-16")
    item("오답 노트 정리", start="2026-12-16")
    for title, a, b, color in [
        ("운영체제 기본서", "08:00", "10:40", "blue"),
        ("게임 프로토타입 개발", "11:00", "16:00", "purple"),
        ("오후 산책", "16:30", "17:30", "gold"),
        ("전공 복습", "18:00", "18:30", "green"),
        ("자료해석 마무리", "19:00", "19:45", "green"),
    ]:
        item(
            title,
            "event",
            start="2026-12-16T" + a,
            end="2026-12-16T" + b,
            color=color,
            link=task if a == "19:00" else "",
        )
    log("강의 정리", lectures, 9, 9, 60, unit="강의", ranges=[[1, 3], [6, 7]], quantity=5)
    log(
        "자료해석 연습",
        book,
        15,
        14,
        60,
        task=task,
        unit="문제",
        ranges=[[1, 14]],
        quantity=14,
        nextAuto=True,
        next="15번 문제",
    )
    log("프로세스와 스레드", os, 16, 8, 160, unit="쪽", ranges=[[1, 60]], quantity=60)
    log("게임 프로토타입", dev, 16, 11, 300)
    write(goal=study.Goal(week="2026-12-07", kind="time", value=120))
    write(goal=study.Goal(week="2026-12-14", subject=major, kind="time", value=150))
    write(goal=study.Goal(week="2026-12-14", subject=major, kind="amount", unit="쪽", value=100))
    write(goal=study.Goal(week="2026-12-14", subject=ncs, kind="amount", unit="문제", value=20))
    return task, book, os


def run():
    root = BASE / ".test"
    root.mkdir(exist_ok=True)
    out = BASE / "docs" / "step06"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp, sync_playwright() as pw:
        db = Store(Path(tmp))
        clock = FakeTime()
        clock.at[0] = int(stamp(16, 18).timestamp() * 1000)
        db.clock = focus.Clock(clock)
        db.open()
        task, book, os = seed(db)
        errors = []
        with Listener(db, UI, "test", lambda action: True) as api:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            ctx = browser.new_context(
                locale="ko-KR", timezone_id="Asia/Seoul", viewport={"width": 1360, "height": 960}
            )
            p = ctx.new_page()
            p.clock.set_fixed_time(stamp(16, 18))
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.on(
                "request",
                lambda r: errors.append("external")
                if not r.url.startswith(api.origin + "/")
                else None,
            )
            p.set_default_timeout(5000)
            p.goto(api.url(False))
            form = p.locator("dialog[open]")
            study_page = p.locator(".studyPage")
            compare = p.locator(".compare")

            def click(name, parent=p):
                parent.get_by_role("button", name=name, exact=True).first.click()

            def nav(name):
                click(name, p.locator("nav"))

            def shot(name):
                p.mouse.move(0, 0)
                p.evaluate("document.fonts.ready")
                assert p.evaluate(
                    "document.querySelector('main').scrollWidth<=document.querySelector('main').clientWidth"
                ), name
                p.screenshot(path=out / (name + ".png"), animations="disabled")

            def field(name):
                return form.get_by_label(name, exact=True)

            def book_detail(title="운영체제 기본서"):
                p.locator(".bookName").filter(has_text=title).click()

            def saved(name="기록 저장"):
                click(name, form)
                expect(form).to_have_count(0)

            nav("오늘")
            expect(p.locator(".continueStudy")).to_contain_text("15번 문제")
            shot("today")
            nav("집중 타이머")
            p.get_by_label("활동·과목·교재").select_option(os)
            click("바로 집중")
            expect(p.locator(".studio")).to_contain_text("마치기")
            clock.add(1200)
            click("마치기")
            field("학습 범위").fill("41-60")
            field("복습").check()
            field("한 줄 메모").fill("스레드 전환 과정 다시 확인")
            expect(field("이번 수행량")).to_have_value("20")
            expect(form).to_contain_text("다음 61쪽")
            shot("review")
            saved()
            nav("실제 기록")
            expect(compare).to_contain_text("8시간")
            expect(compare).to_contain_text("3시간")
            assert len(db.state()["records"]) == 5
            print("Study 3h + development 5h, one review saved", flush=True)

            nav("공부 관리")
            expect(study_page).to_contain_text("14/20문제")
            expect(study_page).to_contain_text("누적 80쪽")
            shot("main")
            book_detail()
            detail = p.locator(".bookDetails")
            for text in (
                "고유 완료60/300쪽",
                "20%",
                "다음 시작점61쪽",
                "누적 수행80쪽",
                "복습 20쪽",
            ):
                expect(detail).to_contain_text(text)
            shot("progress")
            click("교재 목록")
            book_detail("핵심 개념 강의")
            expect(detail).to_contain_text("다음 시작점4강의")
            expect(detail).to_contain_text("미정")
            click("주간 목표")
            global_row = p.locator(".goalRow").filter(has_text="전체 순공")
            expect(global_row).to_contain_text("200%")
            click("변경", global_row)
            field("목표 시간 (분)").fill("360")
            saved("목표 저장")
            expect(global_row).to_contain_text("66%")
            expect(study_page).to_contain_text("120%")
            expect(study_page).to_contain_text("80쪽 / 100쪽")
            expect(study_page).to_contain_text("14문제 / 20문제")
            shot("goals")
            p.get_by_title("이전 주", exact=True).click()
            expect(global_row).to_contain_text("50%")
            p.get_by_title("이전 주", exact=True).click()
            expect(study_page).to_contain_text("설정된 목표가 없습니다")
            print(
                "Weekly 200 to 66%, prior week 50%, independent time/amount and no goal OK",
                flush=True,
            )
            click("과목과 교재")
            click("과목 등록")
            field("과목 이름").fill("영어 독해")
            field("그룹 (선택)").fill("공무원 준비")
            shot("subject")
            saved("등록")
            click("교재 추가", p.locator(".subjectList").filter(has_text="영어 독해"))
            field("교재 이름").fill("독해 연습 노트")
            field("전체 학습량").fill("120")
            field("단위").select_option("custom")
            field("사용자 지정 단위").fill("지문")
            click("#bf793a", form)
            shot("book")
            saved("등록")
            expect(study_page).to_contain_text("독해 연습 노트")
            nav("설정")
            click("차콜")
            expect(p.get_by_role("button", name="차콜", exact=True)).to_have_attribute(
                "aria-pressed", "true"
            )
            nav("공부 관리")
            shot("dark")
            nav("설정")
            p.get_by_label("글자 크기").select_option("17")
            nav("공부 관리")
            p.set_viewport_size({"width": 620, "height": 820})
            shot("narrow")
            p.set_viewport_size({"width": 1360, "height": 960})
            book_detail()
            p.locator(".studyHistory button").first.click()
            field("학습 범위").fill("41-65, 70-80")
            field("마지막 위치").fill("75")
            field("교재 다음 위치").fill("83")
            saved()
            for text in (
                "고유 완료76/300쪽",
                "누적 수행96쪽",
                "마지막 위치75쪽",
                "다음 시작점83쪽",
            ):
                expect(detail).to_contain_text(text)
            p.locator(".studyHistory button").first.click()
            click("삭제", form)
            saved("확인")
            expect(detail).to_contain_text("누적 수행60쪽")
            expect(detail).to_contain_text("다음 시작점61쪽")
            nav("실제 기록")
            click("삭제한 기록")
            click("복구")
            expect(p.locator(".records article")).to_have_count(0)
            nav("공부 관리")
            book_detail()
            expect(detail).to_contain_text("누적 수행96쪽")
            expect(detail).to_contain_text("다음 시작점83쪽")
            print(
                "Overlap, gaps, independent last & next, edit, delete, restore, custom unit and narrow UI OK",
                flush=True,
            )
            click("분류 관리")
            p.get_by_title("운영체제 편집", exact=True).click()
            saved("보관")
            click("과목과 교재")
            expect(p.locator(".bookRow")).to_have_count(2)
            nav("실제 기록")
            expect(compare).to_contain_text("3시간")
            nav("설정")
            click("공부 관리 숨기기")
            expect(p.locator("nav")).not_to_contain_text("공부 관리")
            nav("오늘")
            expect(p.locator(".continueStudy")).to_have_count(0)
            nav("집중 타이머")
            expect(p.locator(".studyPicker")).to_have_count(0)
            click("바로 집중")
            expect(p.locator(".studio")).to_contain_text("마치기")
            clock.add(60)
            click("마치기")
            expect(form.locator(".studyPicker")).to_have_count(0)
            saved()
            nav("설정")
            click("공부 관리 표시")
            nav("공부 관리")
            click("분류 관리")
            click("보관한 항목")
            p.get_by_title("운영체제 편집", exact=True).click()
            saved("보관 해제")
            click("과목과 교재")
            expect(study_page).to_contain_text("누적 96쪽")
            nav("오늘")
            click("시작", p.locator(".continueStudy>div").filter(has_text="15번 문제"))
            expect(p.locator(".studio")).to_contain_text("마치기")
            record = db.focused().session.record
            assert record.task == task and record.studyId == book
            clock.add(60)
            click("마치기")
            field("이번 수행량").fill("6")
            click("순차 입력")
            expect(field("학습 범위")).to_have_value("15–20")
            saved()
            nav("공부 관리")
            expect(study_page).to_contain_text("고유 20/20문제")
            assert sum(r["quantity"] for r in db.state()["records"] if r["task"] == task) == 20
            click("주간 목표")
            click("목표 설정")
            form.get_by_label("목표 대상").select_option(label="공부 · 영어 독해")
            click("학습량", form)
            field("목표 학습량").fill("18")
            field("적용 시작 주간").fill("2026-12-25")
            saved("목표 저장")
            expect(study_page).to_contain_text("0지문 / 18지문")
            click("이번 주")
            expect(study_page).not_to_contain_text("18지문")
            click("분류 관리")
            click("활동 등록")
            field("활동 이름").fill("개인 연습")
            field("순공 시간에 포함").check()
            saved("등록")
            expect(study_page).to_contain_text("개인 연습")
            nav("오늘")
            row = p.locator(".taskRow").filter(has_text="자료구조 복습")
            row.locator(".itemTitle").click()
            field("활동·과목·교재").select_option(label="개인 연습")
            form.locator("footer .primary").click()
            expect(form).to_have_count(0)
            row.locator(".startItem").click()
            expect(p.locator(".quickTimer")).to_contain_text("마치기")
            record = db.focused().session.record
            assert record.studyName == "개인 연습" and record.studyCredit
            clock.add(90)
            click("마치기")
            saved()
            assert not db.state()["records"][-1]["quantity"]
            print(
                "Future custom goal, new credited activity, task association, time only OK",
                flush=True,
            )
            assert not errors, errors
            print(
                "Archive, hide, time only, restore visibility, NCS 14+6 without duplicate, offline OK",
                flush=True,
            )
            browser.close()
        db.close()


if __name__ == "__main__":
    run()
