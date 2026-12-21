"""Offline Edge checks of the shipping UI, two views and a synthetic focus clock."""

from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
from uuid import uuid4
from playwright.sync_api import sync_playwright, expect

from pop.config import BASE, UI
from pop.server import Listener
from pop.storage import Store
from pop import focus, study, planner
from tests.test_focus import FakeTime


def uid():
    return str(uuid4())


def seed(db):
    school = next(iter(db.state()["study"]["entries"]))

    def add(n):
        db.manage(db.epoch, db.state()["serial"], uid(), study.Edit(entry=n))
        return n

    subject = add(
        study.Entry(id=uid(), kind="subject", parent=school, name="운영체제", group="전공 공부")
    )
    book = add(
        study.Entry(id=uid(), kind="book", parent=subject.id, name="운영체제 기본서", unit="쪽")
    )

    def make(kind, title, **kw):
        n = planner.Item(id=uid(), kind=kind, title=title, **kw)
        db.plan(db.epoch, 0, item=n, request=uid())
        return n

    for title, body, tag in [
        ("주말에 챙길 것", "도서관 회원증과 반납할 책. 비가 오면 우산도 챙기기.", "생활"),
        ("자료해석 오답 정리", "표의 단위부터 확인하고 계산할 것. 12번 다시 풀기.", "NCS"),
        ("영어 표현 모음", "꾸준하게 읽는 연습, 하루 한 문단부터 시작하기.", "영어"),
        ("동기화 문제", "공유 자원과 임계 영역을 예제로 설명해 보기.", "운영체제"),
        ("프로세스와 스레드", "스레드는 같은 프로세스 안에서 메모리 공간을 공유한다.", "전공"),
        ("이번 주 공부 계획", "월요일에 전공 강의 듣고, 수요일에는 기출문제 복습하기.", "계획"),
    ]:
        make("note", title, body=body, pin=tag == "계획", note=planner.NoteInfo(tags=[tag]))
    t = make("task", "운영체제 4장 정리", studyId=book.id)
    block = make("event", "전공 공부", start="2026-12-21T10:00", end="2026-12-21T11:00", link=t.id)
    db.control(db.epoch, 0, uid(), focus.Command(action="start", target=block.id))
    return subject, book


def run():
    out = BASE / "docs" / "step07"
    out.mkdir(exist_ok=True)
    (BASE / ".test").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=BASE / ".test") as temp, sync_playwright() as pw:
        root = Path(temp)
        db = Store(root)
        clock = FakeTime()
        at = datetime.fromisoformat("2026-12-21T10:00:00+09:00")
        clock.at[0] = int(at.timestamp() * 1000)
        db.clock = focus.Clock(clock)
        db.open()
        subject, book = seed(db)
        errors = []
        browser = pw.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(
            locale="ko-KR", timezone_id="Asia/Seoul", viewport={"width": 1380, "height": 920}
        )

        def page(api, mini=False):
            p = ctx.new_page()
            if mini:
                p.set_viewport_size({"width": 354, "height": 240})
            p.set_default_timeout(5000)
            p.on("pageerror", lambda exc: errors.append(str(exc)))
            p.clock.set_fixed_time(at)

            def offline(route):
                if route.request.url.startswith(api.origin + "/"):
                    route.continue_()
                else:
                    errors.append("external")
                    route.abort()

            p.route("**/*", offline)
            p.goto(api.url(mini))
            return p

        def click(p, name):
            p.get_by_role("button", name=name, exact=True).first.click()

        def nav(p, name):
            click(p.locator("nav"), name)

        def shot(p, name):
            p.mouse.move(0, 0)
            p.evaluate("document.fonts.ready")
            assert p.evaluate(
                "document.querySelector('main').scrollWidth<=document.querySelector('main').clientWidth"
            ), name
            p.screenshot(path=out / (name + ".png"), animations="disabled")

        def saved(p):
            expect(p.locator(".noteWriter .status")).to_have_text("저장됨")

        with Listener(db, UI, "test", lambda x: True) as api:
            p = page(api)
            mini = page(api, True)
            mini.get_by_title("메모 보기").click()
            mini.locator("textarea").fill(
                "문맥 교환\n다음 프로세스를 실행하기 전에 현재 상태부터 저장한다."
            )
            saved(mini)
            clock.add(240)
            db.pulse()
            shot(mini, "mini")
            mini.get_by_title("타이머 보기").click()
            expect(mini.locator(".miniClock")).to_contain_text("일시정지")
            assert db.focused().session.elapsed == 240000
            row = next(v for v in db.state()["items"] if "문맥" in v["value"]["body"])
            assert row["value"]["id"]
            assert len(row["value"]["note"]["refs"]) == 6
            nav(p, "메모")
            p.locator(".noteResult").filter(has_text="문맥 교환").click()
            area = p.get_by_label("메모 내용")
            expect(area).to_have_value(row["value"]["body"])
            p.get_by_title("할 일 만들기").click()
            expect(p.get_by_label("새 할 일 제목")).to_have_value("문맥 교환")
            click(p, "생성 및 연결")
            expect(p.get_by_label("새 할 일 제목")).to_have_count(0)
            task = next(v for v in db.state()["items"] if v["value"]["title"] == "문맥 교환")
            nav(p, "오늘")
            p.locator(".taskRow").filter(has_text="문맥 교환").locator(".itemTitle").click()
            expect(p.locator("dialog .relatedNotes")).to_contain_text("관련 메모 1개")
            p.keyboard.press("Escape")
            nav(p, "집중 타이머")
            click(p, "마치기")
            click(p, "기록 저장")
            expect(p.locator("dialog[open]")).to_have_count(0)
            assert len(db.state()["records"]) == 1
            nav(p, "실제 기록")
            expect(p.locator(".relatedNotes")).to_contain_text("관련 메모 1개")
            p.close()
            mini.close()
        db.close()
        db = Store(root)
        db.clock = focus.Clock(clock)
        db.open()
        t = planner.Item(**task["value"])
        t.deleted = True
        db.plan(db.epoch, task["revision"], item=t, request=uid())
        for n in (book, subject):
            n.archived = True
            db.manage(db.epoch, db.state()["serial"], uid(), study.Edit(entry=n))
        with Listener(db, UI, "test", lambda x: True) as api:
            p = page(api)
            nav(p, "메모")
            results = p.locator(".noteResult")
            find = p.get_by_label("메모 검색")
            area = p.get_by_label("메모 내용")
            for term in ("문맥", "교환"):
                find.fill(term)
                expect(results).to_have_count(1)
                expect(results.locator("mark").first).to_have_text(term)
            results.click()
            expect(area).to_have_value(row["value"]["body"])
            folded = p.locator('.links button[aria-expanded="false"]')
            if folded.count():
                folded.click()
            expect(p.locator(".links")).to_contain_text("삭제됨")
            expect(p.locator(".links")).to_contain_text("보관")
            click(p, "초기화")
            print(
                "mini → 4 minutes → task → restart → search → archive and deletion OK", flush=True
            )
            tag = p.get_by_label("태그 추가")
            for text in ("운영체제", "복습"):
                tag.fill(text)
                tag.press("Enter")
            p.get_by_title("고정", exact=True).click()
            p.get_by_label("제목", exact=True).fill("문맥 교환과 프로세스 상태")
            body = """## 문맥 교환이란?
CPU가 실행 중인 프로세스의 상태를 **PCB**에 저장하고, 다음 프로세스의 상태를 불러오는 과정이다.

### 복습할 내용
- [x] 프로세스 상태 전이 그려 보기
- [ ] 스케줄러와 디스패처의 역할 비교
- [ ] 전환 비용이 생기는 이유 정리

> 문맥 교환 중에는 사용자 작업을 처리할 수 없다.

### 상태 저장 순서
1. 현재 프로세스의 레지스터 저장
2. 다음 프로세스의 실행 상태 복원
"""
            area.fill(body)
            saved(p)
            shot(p, "main")
            click(p, "미리보기")
            expect(p.locator(".notePreview strong")).to_have_text("PCB")
            p.get_by_role("checkbox", name="스케줄러와 디스패처의 역할 비교").check()
            saved(p)
            shot(p, "markdown")
            click(p, "편집")
            body = body.replace("[ ] 스케줄러", "[x] 스케줄러")
            expect(area).to_have_value(body)
            p.get_by_title("연결 관리").click()
            shot(p, "links")
            p.get_by_title("연결 관리").click()
            long = (
                body
                + "\n~~~\n".replace("~", chr(96))
                + "sample\n"
                + chr(96) * 3
                + "\n"
                + ("긴 본문과 줄바꿈 " * 10 + "\n") * 550
                + "\n확인 끝\n"
            )
            area.focus()
            area.press("Control+a")
            p.keyboard.insert_text(long)
            assert area.input_value() == long
            saved(p)
            click(p, "미리보기")
            expect(p.locator(".notePreview pre")).to_have_text("sample")
            assert "확인 끝" in p.locator(".notePreview").text_content()
            click(p, "편집")
            assert area.input_value() == long
            area.focus()
            area.press("Control+a")
            p.keyboard.insert_text(body)
            saved(p)
            find.fill("cpu")
            p.get_by_title("검색 필터").click()
            p.get_by_label("수정일 시작").fill("2026-01-01")
            p.get_by_label("수정일 끝").fill("2027-12-31")
            p.get_by_label("과목 필터").select_option(subject.id)
            p.get_by_label("태그 필터").select_option("복습")
            expect(results).to_have_count(1)
            expect(results.locator("mark")).to_have_text("CPU")
            shot(p, "filters")
            click(p, "초기화")
            p.get_by_title("검색 필터").click()
            p.get_by_title("복습 태그 제거").click()
            saved(p)
            p.get_by_title("고정 해제").click()
            saved(p)
            assert len(db.state()["records"]) == 1
            print("Markdown, long Korean, source checkbox, filters, tags and pin OK", flush=True)

            nav(p, "오늘")
            p.locator("h1").click()
            p.keyboard.press("m")
            form = p.locator("dialog[open]")
            text = form.locator("textarea")
            text.focus()
            cdp = ctx.new_cdp_session(p)
            cdp.send(
                "Input.imeSetComposition", {"text": "비", "selectionStart": 1, "selectionEnd": 1}
            )
            text.press("Enter")
            cdp.send("Input.insertText", {"text": "비"})
            expect(text).to_have_value("비")
            secret = "비공개 예시 내용"
            text.fill(secret)
            form.get_by_title("민감 및 공유 설정").click()
            form.get_by_label("민감한 메모").check()
            saved(p)
            shot(p, "private")
            text.press("Control+Enter")
            expect(form).to_have_count(0)
            expect(p.locator(".today")).not_to_contain_text(secret)
            nav(p, "메모")
            expect(p.locator(".results")).not_to_contain_text(secret)
            expect(results.filter(has_text="민감한 메모")).to_have_count(1)
            info = next(v["value"] for v in db.state()["items"] if v["value"]["body"] == secret)[
                "note"
            ]
            assert info["sensitive"] and info["excluded"]
            click(p, "새 메모")
            unsafe = """![원격](https://example.invalid/p.png)
<img src="https://example.invalid/x" onerror="window.bad=1">
<script>window.bad=2</script>
[위험](javascript:alert)
[정상](https://example.invalid/help)"""
            area.fill(unsafe)
            click(p, "미리보기")
            expect(p.locator(".notePreview img,.notePreview script,.notePreview a")).to_have_count(
                0
            )
            expect(p.locator(".textLink")).to_have_count(1)
            p.locator(".textLink").click()
            expect(p.locator(".openUrl")).to_contain_text("https://example.invalid/help")
            click(p, "취소")
            assert not p.evaluate("window.bad")
            saved(p)
            p.get_by_title("메모 삭제").click()
            click(p, "삭제")
            find.fill("example.invalid")
            expect(results).to_have_count(0)
            nav(p, "휴지통")
            p.locator(".backup").filter(has_text="메모").get_by_role("button", name="복구").click()
            expect(p.locator(".backup").filter(has_text="메모")).to_have_count(0)
            print("IME, private body, no remote resources, trash and restore OK", flush=True)
            nav(p, "메모")
            find.fill("example.invalid")
            expect(results).to_have_count(1)
            results.click()
            area.fill("이번 주말에는 기출문제를 다시 풀고 오답을 정리하기.")
            saved(p)
            expect(results).to_have_count(0)
            nav(p, "설정")
            click(p, "차콜")
            expect(p.get_by_role("button", name="차콜", exact=True)).to_have_attribute(
                "aria-pressed", "true"
            )
            nav(p, "메모")
            results.filter(has_text="문맥 교환").click()
            click(p, "미리보기")
            shot(p, "dark")
            p.set_viewport_size({"width": 620, "height": 800})
            shot(p, "narrow")
            click(p, "목록")
            expect(find).to_be_visible()
            results.filter(has_text="문맥 교환").click()
            expect(p.locator(".noteWriter")).to_be_visible()
            p.set_viewport_size({"width": 1380, "height": 920})
            click(p, "편집")
            p.locator(".noteTools").get_by_title("미니 창 열기", exact=True).click()
            mini = page(api, True)
            both = mini.locator("textarea")
            expect(both).to_have_value(body)
            area.focus()
            area.dispatch_event("compositionstart")
            area.fill("메인 창에서 보관할 초안")
            both.fill("미니 창의 최신 원문")
            saved(mini)
            area.dispatch_event("compositionend")
            expect(p.locator(".status")).to_have_text("변경 충돌")
            expect(area).to_have_value("메인 창에서 보관할 초안")
            expect(p.locator(".problem pre")).to_contain_text("미니 창의 최신 원문")
            click(p, "둘 다 보관")
            saved(p)
            bodies = {v["value"]["body"] for v in db.state()["items"]}
            assert {"메인 창에서 보관할 초안", "미니 창의 최신 원문"} <= bodies
            click(p, "새 메모")
            p.locator(".noteTools").get_by_title("미니 창 열기", exact=True).click()
            expect(both).to_have_value("")
            both.fill("새 메모 공유 확인")
            saved(mini)
            expect(area).to_have_value("새 메모 공유 확인")
            nav(p, "설정")
            click(p, "공부 관리 숨기기")
            expect(p.locator("nav")).not_to_contain_text("공부 관리")
            nav(p, "메모")
            results.filter(has_text="문맥 교환").first.click()
            expect(p.locator(".links")).not_to_contain_text("운영체제 기본서")
            area.fill("공부 메뉴 숨김 상태에서 일반 메모")
            saved(p)
            assert not errors, errors
            print("Responsive views, concurrent drafts kept separately, offline OK", flush=True)
            browser.close()
        db.close()


if __name__ == "__main__":
    run()
