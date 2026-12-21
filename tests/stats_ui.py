"""Render the local production bundle using isolated records and an artificial date."""

from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from playwright.sync_api import sync_playwright, expect

from pop import focus, study, schedule, planner
from pop.config import BASE, UI
from pop.server import Listener
from pop.storage import Store, connection, verify

DAY = "2026-12-25"


def uid():
    return str(uuid4())


def span(day, clock, minutes):
    stamp = datetime.fromisoformat(str(day) + "T" + clock + ":00+09:00")
    return focus.Span(start=int(stamp.timestamp() * 1000), ms=60000 * minutes, offset=540)


def populate(db):
    school, dev, life = db.state()["study"]["entries"]

    def register(n):
        db.manage(db.epoch, db.state()["serial"], uid(), study.Edit(entry=n))
        return n.id

    def subject(name, color):
        return register(
            study.Entry(id=uid(), name=name, parent=school, kind="subject", color=color)
        )

    english = subject("영어", "#517eae")
    ncs = subject("NCS", "#42876e")
    os = subject("운영체제", "#9077ad")
    book = study.Entry(
        id=uid(),
        name="운영체제 기본서",
        parent=os,
        kind="book",
        unit="쪽",
        size=300,
        color="#9077ad",
    )
    register(book)

    def item(kind, title, **kw):
        n = planner.Item(kind=kind, title=title, id=uid(), **kw)
        db.plan(db.epoch, 0, item=n, request=uid())
        return n

    def task(title, **kw):
        return item("task", title, **kw)

    def block(t, d, a, b, **kw):
        return item("event", t.title, start=str(d) + "T" + a, end=str(d) + "T" + b, link=t.id, **kw)

    def add(title, subject, day, clock, minutes, block=None, **kw):
        r = focus.Record(
            id=uid(),
            mode="manual",
            title=title,
            studyId=subject,
            spans=[span(day, clock, minutes)],
            block=block.id if block else "",
            task=block.link if block else "",
            **kw,
        )
        db.control(
            db.epoch, db.state()["focus"]["revision"], uid(), focus.Command(action="edit", record=r)
        )
        return r

    t = task("영어 독해 연습", start=DAY, status="done")
    a = block(t, DAY, "08:00", "09:00")
    b = block(task("NCS 자료해석 20문제"), DAY, "10:00", "11:00")
    item("event", "저녁 약속", fixed=True, start=DAY + "T18:00", end=DAY + "T19:00")
    task("이번 주 오답 정리", start=DAY)
    item(
        "note",
        "비공개제목",
        body="자동노출금지",
        note=planner.NoteInfo(sensitive=True, excluded=True),
    )
    item(
        "note",
        "문맥 교환",
        body="학습한 개념을 예시와 연결",
        note=planner.NoteInfo(
            refs=[planner.NoteReference(kind="item", id=i) for i in [t.id, a.id, b.id, b.link]]
        ),
    )
    add("영어 독해 연습", english, DAY, "08:30", 80, a)
    add("NCS 자료해석", ncs, DAY, "11:30", 30, b)
    r = add(
        "운영체제 복습",
        book.id,
        DAY,
        "13:00",
        20,
        quantity=20,
        unit="쪽",
        ranges=[[41, 60]],
        review=True,
    )
    db.manage(
        db.epoch,
        db.state()["serial"],
        uid(),
        study.Edit(goal=study.Goal(kind="time", week="2026-12-21", value=900)),
    )
    return (english, ncs, os, dev, life, book, r)


def enrich(db, seed):
    english, ncs, os, dev, life, book, _ = seed
    today = date.fromisoformat(DAY)

    def task(title, **kw):
        t = planner.Item(kind="task", title=title, id=uid(), **kw)
        db.plan(db.epoch, 0, item=t, request=uid())
        return t

    def block(t, d, h, length, status="open"):
        stamp = datetime.combine(d, datetime.min.time()) + timedelta(hours=h)
        i = planner.Item(
            id=uid(),
            kind="event",
            title=t.title,
            start=stamp.isoformat(timespec="minutes"),
            end=(stamp + timedelta(minutes=length)).isoformat(timespec="minutes"),
            link=t.id,
            status=status,
        )
        db.plan(db.epoch, 0, item=i, request=uid())
        return i

    entries = []

    def add(d, h, n, subject, event=None, **kw):
        entries.append(
            focus.Record(
                id=uid(),
                studyId=subject,
                title=event.title if event else "자유 집중",
                task=event.link if event else "",
                block=event.id if event else "",
                mode="watch",
                spans=[span(d, h, n)],
                **kw,
            )
        )

    for k in range(1, 25):
        day = today - timedelta(days=k)
        if day.weekday() == 6:
            continue
        first = task("NCS 수리 능력", status="done" if k % 3 else "open")
        a = block(first, day, 8, 60)
        b = block(first, day, 10, 30)
        c = block(task("전공 기출 분석", status="done"), day, 14, 90 if k % 2 else 60)
        add(day, "08:10", 30 + k * 11 % 57, ncs, a)
        add(day, "10:00", 20 + k % 15, ncs, b)
        add(
            day,
            "14:00",
            45 + 7 * k % 60,
            book.id if k == 1 else os,
            c,
            **(dict(quantity=60, unit="쪽", ranges=[[1, 60]]) if k == 1 else {}),
        )
        add(day, "17:00", 30 + (k * 17) % 78, english)
        if k % 2:
            add(day, "20:00", 40 + k % 22, dev)
        if k % 3 == 1:
            add(day, "22:00", 15, life)
    add(today - timedelta(days=2), "19:00", 10, "")
    add(today - timedelta(days=4), "23:50", 25, os)
    for k in (1, 2):
        block(task("다음 학습 준비"), today + timedelta(days=k), 10, 60)
    moved = block(task("스터디 자료 읽기"), today - timedelta(days=3), 12, 60)
    db.batch(
        db.epoch,
        db.state()["serial"],
        schedule.Batch(kind="tomorrow", ids=[moved.id]),
        uid(),
        False,
    )
    cancel = block(task("일정 취소 예시"), today - timedelta(days=2), 16, 30)
    db.plan(db.epoch, 1, item=cancel.model_copy(update={"status": "cancel"}), request=uid())
    for i in range(26, 1461):
        if i % 7 == 0 or i % 13 == 0:
            continue
        for j, h in enumerate(["07:20", "12:10", "18:30"][: 1 + i % 3]):
            add(today - timedelta(days=i), h, 10 + (i * 37 + j * 41) % 120, [ncs, english, os][j])
    with connection(db.live) as conn, conn:
        lib = study.load(conn)
        for r in entries:
            study.bind(lib, r)
            conn.execute("INSERT INTO focus_record VALUES(?,?)", (r.id, r.model_dump_json()))
    db.manage(
        db.epoch,
        db.state()["serial"],
        uid(),
        study.Edit(entry=book.model_copy(update={"archived": True})),
    )
    verify(db.live)
    return len(entries) + 3


def run():
    out = BASE / "docs" / "step08"
    out.mkdir(exist_ok=True)
    (BASE / ".test").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=BASE / ".test") as tmp, sync_playwright() as pw:
        db = Store(Path(tmp))
        db.open()
        browser = pw.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(
            locale="ko-KR", timezone_id="Asia/Seoul", viewport={"width": 1440, "height": 1190}
        )
        p = ctx.new_page()
        errors = []
        p.on("pageerror", lambda exc: errors.append(str(exc)))
        p.set_default_timeout(4500)
        p.clock.set_fixed_time(datetime.fromisoformat(DAY + "T21:00:00+09:00"))

        def click(name, root=p):
            root.get_by_role("button", name=name, exact=True).first.click()

        def nav(name):
            click(name, p.locator("nav"))

        def shot(name):
            p.mouse.move(0, 0)
            p.evaluate("document.fonts.ready")
            assert p.evaluate(
                "document.querySelector('main').scrollWidth<=document.querySelector('main').clientWidth"
            ), name
            assert "자동노출금지" not in p.locator("main").inner_text()
            p.screenshot(path=out / (name + ".png"), animations="disabled")

        def check(css, content):
            expect(p.locator(css)).to_contain_text(content, timeout=3000)

        def refresh():
            p.reload()
            nav("통계와 회고")

        with Listener(db, UI, "test", lambda _: True) as api:

            def local(route):
                if route.request.url.startswith(api.origin + "/"):
                    route.continue_()
                else:
                    errors.append("external")
                    route.abort()

            p.route("**/*", local)
            p.goto(api.url(False))
            nav("통계와 회고")
            for text in ["집중 기록 없음", "목표 미설정", "계획 없음", "할 일 없음"]:
                check(".statNumbers", text)
            shot("empty")
            seed = populate(db)
            p.reload()
            check(".now", "오늘 집중 2시간 10분 · 순공 2시간 10분")
            nav("실제 기록")
            check(".compare", "2시간 10분")
            nav("공부 관리")
            click("주간 목표")
            check(".weekStudy", "2시간 10분")
            nav("통계와 회고")
            click("일간")
            check(".statNumbers", "75%")
            check(".statNumbers", "2시간 10분")
            check(".tally", "블록별 초과20분")
            check(".tally", "계획 외 집중20분")
            shot("daily")
            click("하루 마감")
            p.get_by_label("NCS 자료해석 20문제 처리").select_option("next")
            p.get_by_label("이번 주 오답 정리 처리").select_option("hold")
            click("변경 미리보기")
            p.get_by_role("button", name="선택 적용").wait_for()
            shot("close")
            click("선택 적용")
            check(".statNumbers", "100%")
            click("최근 마감·일괄 이동 실행 취소")
            check(".statNumbers", "75%")
            nav("메모")
            p.locator(".noteResult").filter(has_text="문맥 교환").first.click()
            click("연결 4개 · 펼치기")
            check(".links", "영어 독해 연습")
            click("연결 4개 · 접기")
            print("QA13, four screens, daily changes, undo and note fold passed", flush=True)

            # Correct, reclassify, remove and restore one study log through production commands.
            def correct(op, r, all_time, study_time):
                db.control(
                    db.epoch,
                    db.state()["focus"]["revision"],
                    uid(),
                    focus.Command(action=op, record=r),
                )
                refresh()
                expect(p.locator(".statNumbers strong").nth(0)).to_have_text(all_time)
                expect(p.locator(".statNumbers strong").nth(1)).to_have_text(study_time)

            row = seed[-1]
            changed = row.model_copy(update={"spans": [span(DAY, "13:00", 30)]})
            correct("edit", changed, "2시간 20분", "2시간 20분")
            correct(
                "edit",
                changed.model_copy(
                    update={
                        "studyId": seed[3],
                        "ranges": [],
                        "review": False,
                        "unit": "",
                        "quantity": 0,
                    }
                ),
                "2시간 20분",
                "1시간 50분",
            )
            correct("delete", row, "1시간 50분", "1시간 50분")
            correct("restore", row, "2시간 20분", "1시간 50분")
            correct("edit", row, "2시간 10분", "2시간 10분")
            count = enrich(db, seed)
            before = perf_counter()
            refresh()
            p.locator(".statNumbers").wait_for()
            print(
                count,
                "logs, reload through chart ms",
                round((perf_counter() - before) * 1000),
                flush=True,
            )
            for chart in (".barArea", ".hourly"):
                assert (
                    p.locator(chart + " button i").evaluate_all(
                        "nodes=>Math.max(...nodes.map(n=>n.clientHeight))"
                    )
                    > 100
                )
            check(".statNumbers", "8 / 14")
            check(".statNumbers", "112%")
            check(".tally", "최초 계획16시간 30분")
            check(".tally", "조정 후 계획16시간")
            shot("main")
            p.locator(".planHistory summary").click()
            check(".planHistory", "스터디 자료 읽기")
            check(".planHistory", "일정 취소 예시")
            shot("history")
            p.locator(".planHistory summary").click()
            p.evaluate("document.querySelector('main').scrollTop=0")
            click("월간")
            shot("monthly")
            click("주간")
            click("집중 분석")
            shot("subjects")
            p.locator(".statLegend button").filter(has_text="영어").click()
            check("dialog", "선택 합계 6시간 10분")
            p.keyboard.press("Escape")
            p.locator(".hourly button").first.click()
            check("dialog", "선택 합계 15분")
            p.keyboard.press("Escape")
            p.locator(".hourly button").last.click()
            check("dialog", "선택 합계 10분")
            p.keyboard.press("Escape")
            click("교재")
            check(".statLegend", "고유 60쪽 · 누적 80쪽")
            check(".statLegend", "보관")
            click("활동")
            shot("hours")
            click("집중 달력")
            cell = p.locator('[data-day="' + DAY + '"]')
            cell.focus()
            check(".year .chartCaption", "2시간 10분")
            cell.press("ArrowUp")
            check(".year .chartCaption", "2026-12-24")
            cell.hover()
            assert p.locator(".heatGrid button").count() == 365
            assert p.locator(".heatGrid .level-1").count() == 6
            shot("heatmap")
            cell.click()
            check("dialog", "선택 합계 2시간 10분")
            shot("detail")
            p.locator(".evidence").first.click()
            check("dialog", "운영체제 기본서")
            p.keyboard.press("Escape")
            cell.click()
            click("이날 실제 기록으로 이동")
            check(".compare", "2시간 10분")
            nav("통계와 회고")
            click("주간 회고")
            for name, value in [
                ("잘된 점", "아침에 NCS부터 풀어서 집중하기 쉬웠다."),
                ("계획이 밀린 이유", "영어 독해에 예상보다 시간이 더 걸렸다."),
                ("다음 주에 조정할 사항", "오전에 독해 시간을 20분 더 확보하기."),
            ]:
                p.get_by_label(name).fill(value)
            shot("week")
            click("회고 저장")
            p.locator("dialog").wait_for(state="hidden")
            refresh()
            click("주간 회고")
            expect(p.get_by_label("잘된 점")).to_have_value(
                "아침에 NCS부터 풀어서 집중하기 쉬웠다."
            )
            click("다음 주")
            p.get_by_label("저장된 회고").select_option("2026-12-21")
            expect(p.get_by_label("계획이 밀린 이유")).to_have_value(
                "영어 독해에 예상보다 시간이 더 걸렸다."
            )
            p.keyboard.press("Escape")
            p.get_by_title("차콜 테마").click()
            p.locator(".dark").wait_for()
            shot("dark")
            nav("설정")
            p.get_by_label("글자 크기").select_option("17")
            expect(p.get_by_label("글자 크기")).to_have_value("17")
            p.get_by_label("통계 주 시작 요일").select_option("0")
            expect(p.get_by_label("통계 주 시작 요일")).to_have_value("0")
            p.get_by_label("집중 합계 표시").select_option("clock")
            expect(p.get_by_label("집중 합계 표시")).to_have_value("clock")
            nav("통계와 회고")
            check(".period", "2026-12-20")
            check(".statNumbers", "12/21 – 12/27")
            check(".weekScope", "2026-12-20 – 2026-12-26")
            check(".weekScope", "2026-12-21 – 2026-12-27")
            p.set_viewport_size({"width": 650, "height": 930})
            shot("narrow")
            click("일간")
            check(".statNumbers", "02:10")
            click("집중 달력")
            click("순공", p.locator(".year"))
            shot("narrowHeat")
            nav("설정")
            click("공부 관리 숨기기")
            p.get_by_role("button", name="공부 관리 표시").wait_for()
            nav("통계와 회고")
            check(".statNumbers", "18:59")
            expect(p.locator(".statNumbers")).not_to_contain_text("순공")
            # No credit in the next week. Three appearances, one completed.
            repeat = planner.Item(id=uid(), kind="task", start="2026-12-28", title="복습 반복")
            db.plan(
                db.epoch,
                0,
                item=repeat,
                request=uid(),
                serial=db.state()["serial"],
                scope="create",
                pattern=schedule.Pattern(weekdays=[0, 1, 2], until="2026-12-30"),
            )
            db.plan(db.epoch, 1, item=repeat.model_copy(update={"status": "done"}), request=uid())
            refresh()
            p.get_by_title("다음 기간", exact=True).click()
            # The Sunday view still includes the separate plan on Dec 27.
            check(".statNumbers", "1 / 4")
            check(".statNumbers", "인정 00:00 / 01:00")
            nav("설정")
            p.get_by_label("통계 주 시작 요일").select_option("1")
            expect(p.get_by_label("통계 주 시작 요일")).to_have_value("1")
            nav("통계와 회고")
            p.get_by_title("다음 기간", exact=True).click()
            check(".statNumbers", "1 / 3")
            check(".statNumbers", "집중 기록 없음")
            check(".statNumbers", "계획 없음")
            assert not errors, errors
            print("Local Edge checks passed")
        browser.close()
        db.close()


if __name__ == "__main__":
    run()
