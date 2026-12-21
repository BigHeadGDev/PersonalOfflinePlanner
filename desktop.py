import ctypes
import multiprocessing
import sys

from pop.config import profile
from pop.startup import LaunchError, claim, prepare
from pop.storage import log_failure


def main():
    selected = None
    try:
        claim()
        prepare()
        selected = profile()
        from pop.desktop import run

        run(selected)
        return 0
    except Exception as exc:
        if selected:
            log_failure(selected.root, "startup", exc)
        if selected and selected.name == "test":
            print(type(exc).__name__, file=sys.stderr)
        else:
            ctypes.windll.user32.MessageBoxW(
                None,
                str(exc)
                if isinstance(exc, LaunchError)
                else "POP를 시작할 수 없습니다. WebView2와 데이터 폴더의 권한, DB 버전을 확인하세요. "
                "데이터 파일을 삭제하지 마세요.",
                "Personal Offline Planner",
                0x10,
            )
        return 1


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
