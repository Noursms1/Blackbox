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
        # The declared period is checked against the checks inside the record, not
        # trusted: a record that says it ran to a date its own last check never
        # reached is the collector overclaiming, which is a refusal. A record whose
        # checks are honest but whose gap around one moment is too wide is not an
        # overclaim - it is a record that does not reach that moment, and it stays a
        # neutral item with the gap named.
        checks = checks_of(item)
        if len(checks) < 2:
            return "coverage_exceeds_basis"
        if checks[0][0] > parse(start) or checks[-1][0] < parse(until):
            return "coverage_exceeds_basis"
        return None
    return None


def checks_of(item: Mapping[str, Any]) -> list[tuple[datetime, str]]:
    """The recorded checks inside a monitoring record, in time order."""

    rows = []
    for row in item.get("checks") or []:
        if isinstance(row, Mapping) and row.get("at"):
            rows.append((parse(row["at"]), str(row.get("result"))))
    rows.sort(key=lambda pair: pair[0])
    return rows


def declared_span(item: Mapping[str, Any]) -> tuple[datetime, datetime] | None:
    start, until = item.get("covers_from"), item.get("covers_until")
    if not start or not until:
        return None
    return parse(start), parse(until)


def continuity_gap(item: Mapping[str, Any], claim: datetime) -> dict[str, Any] | None:
    """The check before the claim and the check after it, and the distance between.

    The condition is on the gap that contains the claim, not on the widest gap in the
    record: a two-day gap at the start of a ten-day record says nothing about a claim
    dated in its middle. Both checks have to carry the same result, because two checks
    that disagree do not establish one state across the gap between them.
    """

    checks = checks_of(item)
    before = [row for row in checks if row[0] <= claim]
    after = [row for row in checks if row[0] >= claim]
    if not before or not after:
        return None
    left, right = before[-1], after[0]
    gap = (right[0] - left[0]).total_seconds() / 3600.0
    return {
        "check_before": left[0].isoformat().replace("+00:00", "Z"),
        "check_after": right[0].isoformat().replace("+00:00", "Z"),
        "gap_hours": round(gap, 3),
        "result_before": left[1],
        "result_after": right[1],
        "same_result": left[1] == right[1],
        "within_bound": gap <= BOUND_HOURS and left[1] == right[1],
    }


def gap_reason(item: Mapping[str, Any], claim: datetime) -> str | None:
    """Why a monitoring record does not reach this claim, when it declares it does."""

    span = declared_span(item)
    if span is None or not (span[0] <= claim <= span[1]):
        return None
    gap = continuity_gap(item, claim)
    if gap is None:
        return "monitoring_gap_exceeds_bound"
    if not gap["same_result"]:
        return "monitoring_gap_exceeds_bound"
    if not gap["within_bound"]:
        return "monitoring_gap_exceeds_bound"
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
    span = declared_span(item)
    if span is None or not (span[0] <= claim <= span[1]):
        return False
    gap = continuity_gap(item, claim)
    return bool(gap and gap["within_bound"])


def covers(item: Mapping[str, Any], claim: datetime) -> bool:
    return covers_directly(item, claim) or covers_by_interval(item, claim)


def basis_of(items: list[Mapping[str, Any]]) -> str:
    """The basis that carries a decision: the decisive items', when they agree."""

    bases = {str(item.get("temporal_basis")) for item in items}
    if len(bases) == 1:
        return bases.pop()
    return sorted(bases)[0] if bases else ""
