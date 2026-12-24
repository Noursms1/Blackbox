"""Fixture: a run that is supposed to succeed."""
from __future__ import annotations

import sys

print("clean fixture ran")
print("python", sys.version.split()[0])
raise SystemExit(0)
