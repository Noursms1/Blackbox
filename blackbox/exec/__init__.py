"""Contained execution: run a command under caps and record what actually happened.

This engine may run and record. It may not analyse and it may not decide, the
same boundary `docs/REMEDIATION_POLICY.md` draws between the other engines.

The record is the product: a run that is not recorded is a run that cannot
support a verdict.
"""

from __future__ import annotations

from blackbox.exec.limits import Limits, DEFAULT_LIMITS
from blackbox.exec.record import (
    SCHEMA,
    RecordIncomplete,
    RecordRejected,
    build,
    reconcile,
    validate,
    write,
)
from blackbox.exec.runner import RunError, run

__all__ = [
    "SCHEMA",
    "DEFAULT_LIMITS",
    "Limits",
    "RecordIncomplete",
    "RecordRejected",
    "RunError",
    "build",
    "reconcile",
    "run",
    "validate",
    "write",
]
