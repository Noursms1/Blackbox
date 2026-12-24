"""Fixture: a run that allocates until the memory cap kills it."""
from __future__ import annotations

import sys

CHUNK = 64 * 1024 * 1024
held = []
try:
    for step in range(1, 10_000):
        held.append(bytearray(CHUNK))
        if step % 8 == 0:
            print(f"allocated {step * CHUNK // (1024 * 1024)} MiB", flush=True)
except MemoryError:
    print("allocator refused: MemoryError")
sys.exit(0)
