"""Exercise a real import into a fresh synthetic profile, without any desktop profile."""

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

from pop import planner, focus, review
from pop.config import BASE, UI
from pop.server import Listener
from pop.storage import Store, connection
from tests.stats_ui import populate, DAY, uid, span


def source(folder):
    db = Store(folder)
    db.open()
    with patch("pop.storage.utc", return_value=DAY + "T04:30:00+00:00"):
        seed = populate(db)
    record = focus.Record(
        id=uid(),
        mode="manual",
        title="운영체제 기초",
        studyId=seed[5].id,
        spans=[span("2026-12-18", "10:00", 40)],
        quantity=40,
        unit="쪽",
        ranges=[[1, 40]],
    )
    db.control(
        db.epoch,
        db.state()["focus"]["revision"],
        uid(),
        focus.Command(action="edit", record=record),
    )
    db.plan(db.epoch, db.state()["serial"], display=planner.Display(weekStart=0))
    db.reflect(
        db.epoch,
        0,
        uid(),
        review.Reflection(
            week="2026-12-21", good="오전 독해를 꾸준히 이어 갔다.", adjust="복습 시간 확보"
        ),
    )
    data = db.state()
    db.close()
    # Simulate a Step 08 profile with real pre-existing settings and history.
    with connection(db.live) as sql, sql:
        sql.execute("PRAGMA user_version=8")
        sql.execute("UPDATE display SET body=json_remove(body,'$.autoBackup','$.autoKeep')")
    db.open()
    assert db.preflight(db.list_backups()[0])["schema"] == 8
    for key in ("items", "records", "reviews", "display", "study", "history"):
        assert data[key] == db.state()[key], key
    path = db.backups / db.backup()
    db.close()
    return path, seed[0], data


def run():
    out = BASE / "docs" / "step09"
    out.mkdir(exist_ok=True)
    (BASE / ".test").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=BASE / ".test") as tmp, sync_playwright() as pw:
        path, english, before = source(Path(tmp) / "from")
        db = Store(Path(tmp) / "to")
        db.open()
        db.automatic()
        browser = pw.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(
            locale="ko-KR", timezone_id="Asia/Seoul", viewport={"width": 1380, "height": 965}
        )
        p = ctx.new_page()
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.set_default_timeout(5000)
        p.clock.set_fixed_time(datetime.fromisoformat(DAY + "T21:00:00+09:00"))

        def click(label, root=p):
            root.get_by_role("button", name=label, exact=True).first.click()

        def nav(label):
            click(label, p.locator("nav"))

        def shot(name):
            p.mouse.move(0, 0)
            p.evaluate("document.fonts.ready")
            assert p.locator("main").evaluate("e=>e.scrollWidth<=e.clientWidth"), name
            assert "자동노출금지" not in p.locator("main").inner_text()
            p.screenshot(
                path=out / (name + ".png"),
                animations="disabled",
                mask=[p.locator(".vaultFolder p,.vaultPath")],
                mask_color="#b9cdc4",
            )

        def check(css, text):
            expect(p.locator(css)).to_contain_text(text, timeout=4000)

        def preview(value):
            click("출력 미리보기")
            check(".exportPreview pre", value)
            return p.locator(".exportPreview pre").text_content()

        def save(text, kind):
            click("파일 저장")
            check(".savedFile", "POP-" + kind)
            (file,) = (db.root / "exports").glob("POP-" + kind + "-*")
            assert file.read_bytes() == text.encode(
                "utf-8-sig" if file.suffix == ".csv" else "utf8"
            )

        with Listener(db, UI, "test", lambda _: True) as api:

            def local(route):
                if route.request.url.startswith(api.origin + "/"):
                    route.continue_()
                else:
                    errors.append("external")
                    route.abort()

            p.route("**/*", local)
            p.goto(api.url(False))
            nav("백업 및 복원")
            with patch("pop.archive.pack", side_effect=PermissionError):
                click("수동 백업")
                check(".backupStatus", "권한")
            click("수동 백업 재시도")
            check(".vaultStats", "2개")
            click("검사 및 복원")
            check(".vaultDialog", "0건")
            click("취소", p.locator(".vaultDialog"))
            picker = p.get_by_label("백업 파일 선택")
            picker.set_input_files(
                dict(name="wrong.popbak", mimeType="application/octet-stream", buffer=b"broken")
            )
            check("body", "손상")
            assert not db.state()["items"]
            picker.set_input_files(path)
            check(".vaultDialog", "4건")
            shot("check")
            click("확인하고 복원")
            check("body", "복원했습니다")
            check(".vaultStats", "4개")
            for key in ("items", "records", "reviews", "display", "study", "history"):
                assert before[key] == db.state()[key], key
            print("Fresh profile, import, preflight, readback OK", flush=True)
            p.reload()
            nav("통계와 회고")
            check(".weekScope", "2026-12-20 – 2026-12-26")
            check(".weekScope", "2026-12-21 – 2026-12-27")
            check(".statNumbers", "2시간 10분")
            check(".statNumbers", "75%")
            shot("period")
            p.get_by_title("이전 기간", exact=True).click()
            check(".statNumbers", "40분")
            check(".weekScope", "2026-12-14 – 2026-12-20")
            p.get_by_title("다음 기간", exact=True).click()
            click("일간")
            check(".statNumbers", "2시간 10분")
            click("주간 회고")
            check("dialog", "월요일부터 일요일까지")
            p.keyboard.press("Escape")
            nav("공부 관리")
            check("main", "다음 61쪽")
            check("main", "고유 60/300쪽")
            nav("백업 및 복원")
            shot("main")
            p.get_by_label("자동 사본 보관").select_option("7")
            expect(p.get_by_label("자동 사본 보관")).to_have_value("7")
            click("선택 내보내기")
            p.get_by_label("시작일", exact=True).fill("2026-12-21")
            p.get_by_label("제목과 분류명 포함").check()
            text = preview("영어 독해")
            assert "운영체제 기초" not in text and "운영체제 복습" in text
            shot("csv")
            p.get_by_label("과목 필터").select_option(english)
            expect(p.get_by_role("button", name="파일 저장")).to_be_disabled()
            text = preview("영어 독해")
            assert "운영체제" not in text and "NCS" not in text
            save(text, "sessions")
            click("할 일 CSV")
            click("전체 해제")
            expect(p.get_by_role("button", name="출력 미리보기")).to_be_disabled()
            click("전체 선택")
            save(preview("마감"), "tasks")
            click("메모 Markdown")
            p.get_by_label("메모 제목 포함").check()
            text = preview("문맥 교환")
            assert "비공개" not in p.locator("main").inner_text()
            shot("notes")
            save(text, "notes")
            click("회고 Markdown")
            save(preview("복습 시간 확보"), "reviews")
            click("AI용 주간 요약")
            p.get_by_label("요일별 집중 시간").check()
            text = preview("130분")
            for name in ["운영체제", "복습 시간", "영어", "비공개", "문맥", "2026", "http", "경로"]:
                assert name not in text, name
            assert "75%" in text and "금요일 · 130분" in text
            shot("weekly")
            save(text, "weekly")
            print("Totals, next start, periods, filters and five previews match files", flush=True)
            p.get_by_title("차콜 테마").click()
            p.locator(".dark").wait_for()
            click("전체 백업")
            shot("dark")
            nav("설정")
            p.get_by_label("글자 크기").select_option("17")
            expect(p.get_by_label("글자 크기")).to_have_value("17")
            nav("백업 및 복원")
            p.set_viewport_size({"width": 650, "height": 930})
            shot("narrow")
            click("선택 내보내기")
            preview("시작")
            shot("narrow-export")
            p.locator(".exportPreview").scroll_into_view_if_needed()
            assert p.locator(".exportPreview").evaluate("e=>e.scrollWidth<=e.clientWidth")
            assert not errors, errors
        browser.close()
        db.close()
        db = Store(db.root)
        db.open()
        assert db.state()["display"]["autoKeep"] == 7
        assert db.state()["items"] == before["items"]
        db.close()
        print("Narrow 17px, restart and offline checks passed")


if __name__ == "__main__":
    run()
