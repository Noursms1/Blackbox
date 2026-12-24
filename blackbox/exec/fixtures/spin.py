"""Fixture: a run that never finishes, so the wall clock has to stop it."""
from __future__ import annotations

import itertools

total = 0
for _ in itertools.count():
    total += 1
