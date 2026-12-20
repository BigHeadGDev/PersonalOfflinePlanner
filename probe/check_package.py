"""Reserve the reference app's default port without opening its data or process."""
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import psutil

base = Path(".lab").resolve()
exe = base/"bin/POP-A05/POP-A05.exe"
folder = base/"packaged"
folder.mkdir(exist_ok=True)
os.environ["POP_PROBE_DIR"] = str(folder)
size = sum(f.stat().st_size for f in exe.parent.rglob("*") if f.is_file())
with socket.socket() as reference:
    try:
        reference.bind(("127.0.0.1", 47821))
        reference.listen()
        port_test = "reserved by dummy"
    except OSError:
        port_test = "busy; untouched"
    for cycle in (1, 2):
        start = time.perf_counter()
        proc = psutil.Popen([str(exe)], cwd=folder)
        seen = set()
        while proc.is_running() and proc.poll() is None:
            if time.perf_counter()-start > 90:
                raise TimeoutError(proc.pid)
            try:
                seen.update(proc.children(recursive=True))
            except psutil.NoSuchProcess:
                break
            time.sleep(.4)
        rc = proc.wait(5)
        result = json.loads((folder/"result.json").read_text(encoding="utf8"))
        _, alive = psutil.wait_procs(list(seen), timeout=8)
        result.update(remaining=len(alive), package_bytes=size, port_47821=port_test, exit_code=rc)
        if "port" in result:
            with socket.socket() as check:
                check.settimeout(1)
                result["port_closed"] = check.connect_ex(("127.0.0.1",result["port"])) != 0
        output = json.dumps(result, indent=2)
        (folder/f"run-{cycle}.json").write_text(output, encoding="utf8")
        print(output, flush=True)
        assert result.get("test") == "ok" and not rc
        assert not alive and result["server_stopped"] and result["port_closed"]
        if cycle == 2:
            assert result["restored_from_disk"]
