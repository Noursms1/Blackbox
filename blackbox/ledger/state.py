from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class UpdateStatus(str, Enum):
    DETECTED = "DETECTED"
    TRIAGED = "TRIAGED"
    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    PATCH_READY = "PATCH_READY"
    VERIFIED = "VERIFIED"
    APPROVED = "APPROVED"
    MERGED = "MERGED"
    CLOSED = "CLOSED"
    WONT_CHANGE = "WONT_CHANGE"
    BLOCKED = "BLOCKED"
    NEEDS_RECHECK = "NEEDS_RECHECK"
    RESOLVED_EXTERNALLY = "RESOLVED_EXTERNALLY"
    FILE_REMOVED = "FILE_REMOVED"
    FAILED_VERIFICATION = "FAILED_VERIFICATION"


ALL_STATES: frozenset[str] = frozenset(s.value for s in UpdateStatus)

# Manual transitions only. Scan-driven transitions are handled by the engine.
ALLOWED: dict[str, frozenset[str]] = {
    UpdateStatus.DETECTED.value: frozenset({UpdateStatus.TRIAGED.value, UpdateStatus.WONT_CHANGE.value, UpdateStatus.BLOCKED.value}),
    UpdateStatus.TRIAGED.value: frozenset({UpdateStatus.PLANNED.value, UpdateStatus.WONT_CHANGE.value, UpdateStatus.BLOCKED.value}),
    UpdateStatus.PLANNED.value: frozenset({UpdateStatus.IN_PROGRESS.value, UpdateStatus.BLOCKED.value, UpdateStatus.WONT_CHANGE.value}),
    UpdateStatus.IN_PROGRESS.value: frozenset({UpdateStatus.PATCH_READY.value, UpdateStatus.BLOCKED.value}),
    UpdateStatus.PATCH_READY.value: frozenset({UpdateStatus.VERIFIED.value, UpdateStatus.FAILED_VERIFICATION.value}),
    UpdateStatus.FAILED_VERIFICATION.value: frozenset({UpdateStatus.IN_PROGRESS.value}),
    UpdateStatus.VERIFIED.value: frozenset({UpdateStatus.APPROVED.value}),
    UpdateStatus.APPROVED.value: frozenset({UpdateStatus.MERGED.value}),
    UpdateStatus.MERGED.value: frozenset({UpdateStatus.CLOSED.value}),
    UpdateStatus.BLOCKED.value: frozenset({UpdateStatus.TRIAGED.value, UpdateStatus.DETECTED.value, UpdateStatus.PLANNED.value, UpdateStatus.IN_PROGRESS.value}),
    UpdateStatus.NEEDS_RECHECK.value: frozenset({UpdateStatus.TRIAGED.value, UpdateStatus.CLOSED.value}),
    UpdateStatus.RESOLVED_EXTERNALLY.value: frozenset({UpdateStatus.CLOSED.value, UpdateStatus.TRIAGED.value}),
    UpdateStatus.WONT_CHANGE.value: frozenset({UpdateStatus.TRIAGED.value}),
    UpdateStatus.CLOSED.value: frozenset(),
    UpdateStatus.FILE_REMOVED.value: frozenset(),
}

TERMINAL_STATES: frozenset[str] = frozenset({UpdateStatus.CLOSED.value, UpdateStatus.FILE_REMOVED.value})
NOTE_REQUIRED_TARGETS: frozenset[str] = frozenset({
    UpdateStatus.WONT_CHANGE.value,
    UpdateStatus.BLOCKED.value,
    UpdateStatus.FAILED_VERIFICATION.value,
})


class TransitionError(ValueError):
    def __init__(self, message: str, *, code: int = 4):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class TransitionResult:
    from_status: str
    to_status: str
    action: str  # "transition" | "reopened" | "auto"


def validate_manual_transition(
    from_status: str,
    to_status: str,
    *,
    note: str | None,
    actor_explicit: bool,
) -> TransitionResult:
    if from_status not in ALL_STATES:
        raise TransitionError(f"Unknown source status: {from_status}")
    if to_status not in ALL_STATES:
        raise TransitionError(f"Unknown target status: {to_status}")

    allowed = ALLOWED.get(from_status, frozenset())
    if to_status not in allowed:
        allowed_list = ", ".join(sorted(allowed)) or "(none)"
        raise TransitionError(
            f"Transition {from_status} -> {to_status} is not allowed. "
            f"Allowed from {from_status}: {allowed_list}"
        )

    if to_status in NOTE_REQUIRED_TARGETS and not (note and note.strip()):
        raise TransitionError(
            f"Transition to {to_status} requires --note with a non-empty reason."
        )

    if to_status == UpdateStatus.APPROVED.value and not actor_explicit:
        raise TransitionError(
            "Transition to APPROVED requires explicit --actor (not default)."
        )

    return TransitionResult(from_status=from_status, to_status=to_status, action="transition")


def can_auto_reopen(status: str) -> bool:
    return status in TERMINAL_STATES
