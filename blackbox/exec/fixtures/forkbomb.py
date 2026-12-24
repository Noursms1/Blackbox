"""Fixture: a run that spawns processes until the pids cap stops it."""
from __future__ import annotations

import os
import sys
import time

started = 0
try:
    for _ in range(10_000):
        pid = os.fork()
        if pid == 0:
            time.sleep(60)
            os._exit(0)
        started += 1
except OSError as error:
    print(f"fork stopped after {started} children: {type(error).__name__}: {error}")
    print(f"forkbomb started {started} children")
    sys.exit(3)
print(f"forkbomb started {started} children")
sys.exit(4)
