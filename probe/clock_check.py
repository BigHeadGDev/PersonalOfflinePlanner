"""Compare a minute on the A05 timer against perf_counter, including a real pause."""
from desktop import Clock, simulated
import time
import json

simulated()
timer = Clock()
start = time.perf_counter()
timer.step("start")
time.sleep(30)
timer.step("pause")
paused = time.perf_counter()
time.sleep(2)
resumed = time.perf_counter()
timer.step("start")
time.sleep(30)
status, recorded = timer.step("pause")
target = time.perf_counter()-resumed+paused-start
assert status == "paused"
print(json.dumps(dict(expected=target, seconds=recorded, abs_diff_ms=abs(recorded-target)*1000)))
