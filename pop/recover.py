"""Offline recovery into a NEW folder only. Never replace a live or damaged profile."""

import argparse
import tempfile
from pathlib import Path

from .planner import restore_reminders
from .storage import connection, migrate_copy, promote, unpack, verify


def recover(archive: Path, output: Path):
    if output.exists():
        raise FileExistsError()
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        candidate = Path(temp) / "restored"
        unpack(archive, candidate)
        migrate_copy(candidate)
        with connection(candidate) as db, db:
            db.execute("UPDATE checkpoint SET phase='review' WHERE phase='active'")
            restore_reminders(db)
        verify(candidate)
        output.mkdir(exist_ok=False)
        promote(candidate, output / "pop.sqlite3")


def main():
    parser = argparse.ArgumentParser(description="POP 백업을 검증한 후 새 디렉터리에 복구합니다.")
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        recover(args.archive.resolve(), args.output.resolve())
    except FileExistsError:
        parser.error("이미 존재하는 폴더는 사용할 수 없습니다.")
    except Exception as exc:
        parser.error(f"복구 중단 ({type(exc).__name__}). 원본은 변경하지 않았습니다.")
    print("검증한 데이터베이스를 새 폴더에 복구했습니다.")


if __name__ == "__main__":
    main()
