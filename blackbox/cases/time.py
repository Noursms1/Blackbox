"""When an item may speak to a claim's date, and what it may not claim.

Three times per item, not two. `observed_at` is when it was collected, `content_at`
is the date inside the evidence, and `covers_from`/`covers_until` is the interval
the rule permits the item to cover, with `temporal_basis` naming where that comes
from.

`content_at` is a fact, not a coverage. An item read today that carries a 2019 date
covers today, not 2019. That is the whole correction this module exists to hold:
a content date is not continuity, and a collector cannot widen an item's reach by
typing a date.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from blackbox.cases.rules import (
    ARCHIVE,
    ARCHIVE_TOLERANCE_HOURS,
    BASES,
    BOUND_HOURS,
    CONTENT_DATE,
    CONTINUITY_BASES,
    DIRECT_OBSERVATION,
    PROVEN_CONTINUITY,
    RESERVED_BASES,
)


def parse(value: str) -> datetime:
    """One ISO instant, in UTC. The case format is fixed, so a bad one is a refusal."""

    text = str(value)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def basis_problem(item: Mapping[str, Any]) -> str | None:
    """A refusal name when the item's basis cannot carry the interval it declares."""

    basis = item.get("temporal_basis")
    if basis in RESERVED_BASES:
        return "inferred_continuity_not_admitted"
    if basis not in BASES:
        return "unknown_temporal_basis"
    until = item.get("covers_until")
    start = item.get("covers_from")
    if until and start and str(until) < str(start):
        return "coverage_exceeds_basis"
    if basis == CONTENT_DATE:
        content = item.get("content_at")
        if until and content and str(until) > str(content):
            return "coverage_exceeds_basis"
        return None
    if basis == DIRECT_OBSERVATION:
        observed = item.get("observed_at")
        if until and observed and str(until) > str(observed):
            return "coverage_exceeds_basis"
        return None
    if basis == ARCHIVE:
        # A capture is a moment. It may carry the same tolerance as an observation,
        # and no more: a span wider than that is continuity, and continuity has to
        # prove the span rather than declare it.
        observed = item.get("observed_at")
        if not observed:
            return "coverage_exceeds_basis"
        moment = parse(observed)
        window = timedelta(hours=ARCHIVE_TOLERANCE_HOURS)
        for edge in (start, until):
            if edge and abs(parse(edge) - moment) > window:
                return "coverage_exceeds_basis"
        return None
    if basis == PROVEN_CONTINUITY:
        if not start or not until:
            return "coverage_exceeds_basis"
        if not item.get("raw"):
            return "coverage_exceeds_basis"
        return None
    return None


def covers_directly(item: Mapping[str, Any], claim: datetime) -> bool:
    """A direct observation covers a claim within the rule's declared tolerance."""

    if item.get("temporal_basis") != DIRECT_OBSERVATION:
        return False
    gap = abs(parse(item["observed_at"]) - claim)
    return gap <= timedelta(hours=BOUND_HOURS)


def covers_by_interval(item: Mapping[str, Any], claim: datetime) -> bool:
    """An archive covers its moment and the tolerance around it; continuity covers its span."""

    basis = item.get("temporal_basis")
    if basis == ARCHIVE:
        observed = item.get("observed_at")
        if not observed:
            return False
        gap = abs(parse(observed) - claim)
        return gap <= timedelta(hours=ARCHIVE_TOLERANCE_HOURS)
    if basis != PROVEN_CONTINUITY:
        return False
    start = item.get("covers_from")
    until = item.get("covers_until")
    if not start or not until:
        return False
    return parse(start) <= claim <= parse(until)


def covers(item: Mapping[str, Any], claim: datetime) -> bool:
    return covers_directly(item, claim) or covers_by_interval(item, claim)


def basis_of(items: list[Mapping[str, Any]]) -> str:
    """The basis that carries a decision: the decisive items', when they agree."""

    bases = {str(item.get("temporal_basis")) for item in items}
    if len(bases) == 1:
        return bases.pop()
    return sorted(bases)[0] if bases else ""
