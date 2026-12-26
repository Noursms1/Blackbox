"""The verdict vocabulary, and the four evidence states it is a projection of.

A verdict is not a second vocabulary beside the recorder's four states. It is
their projection: `supported` is what `OBSERVED_EXECUTION` says about a claim,
`unsupported` is what `OBSERVED_NOT_EXECUTED` says, and both `NOT_OBSERVED` and
`INSUFFICIENT_COVERAGE` say that nothing here settles it. Every verdict row keeps
the state it came from, so a reader can tell an absence from a measurement of the
wrong subject, and so no report can state a verdict the states do not support.

`tests/test_v185_verdict_projection.py` fails if the projection stops covering the
four states, if a verdict is produced by no state, or if the two drift apart.
"""

from __future__ import annotations

from blackbox.trace import (
    INSUFFICIENT_COVERAGE,
    NOT_OBSERVED,
    OBSERVED_EXECUTION,
    OBSERVED_NOT_EXECUTED,
    STATES,
)

SUPPORTED = "supported"
UNSUPPORTED = "unsupported"
CANNOT_DETERMINE = "cannot_determine"

# Order is deliberate: strongest first.
VERDICTS: tuple[str, ...] = (SUPPORTED, UNSUPPORTED, CANNOT_DETERMINE)

PROJECTION: dict[str, str] = {
    OBSERVED_EXECUTION: SUPPORTED,
    OBSERVED_NOT_EXECUTED: UNSUPPORTED,
    NOT_OBSERVED: CANNOT_DETERMINE,
    INSUFFICIENT_COVERAGE: CANNOT_DETERMINE,
}

MEANINGS: dict[str, str] = {
    SUPPORTED: "the evidence records the predicate holding, at a time that covers the claim",
    UNSUPPORTED: "the evidence records its negation, at a time that covers the claim",
    CANNOT_DETERMINE: "the evidence set does not settle it, and the measurement that would is named",
}


def verdict_for(state: str) -> str:
    """The verdict a state projects to, or a refusal to invent one."""

    try:
        return PROJECTION[state]
    except KeyError:
        raise ValueError(f"no verdict for evidence state {state!r}") from None


def states_for(verdict: str) -> tuple[str, ...]:
    """The states that can produce a verdict; empty when the word is not ours."""

    return tuple(state for state, word in PROJECTION.items() if word == verdict)


def is_verdict(value: object) -> bool:
    return str(value) in VERDICTS


def check_projection() -> list[str]:
    """The invariant, as data: every state maps, every verdict is reachable."""

    problems: list[str] = []
    for state in STATES:
        if state not in PROJECTION:
            problems.append(f"state {state} has no verdict")
    for verdict in VERDICTS:
        if not states_for(verdict):
            problems.append(f"verdict {verdict} is produced by no state")
    for state, verdict in PROJECTION.items():
        if state not in STATES:
            problems.append(f"projection names a state that is not one of the four: {state}")
        if verdict not in VERDICTS:
            problems.append(f"projection emits a word that is not a verdict: {verdict}")
    return problems
