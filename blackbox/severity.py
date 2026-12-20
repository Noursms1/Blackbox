"""One severity vocabulary for the export, the advisories and the delta.

The engine already ranks in five bands. This module names them once, says what
each one means, and provides the only mapping from a number to a band, so a CVSS
score, a detector's severity and an advisory's severity cannot end up in
different vocabularies with the same word meaning different things.
"""

from __future__ import annotations

from typing import Any

# The order is the ranking. `unranked` is not a severity: it is the absence of
# one, and it sorts below `low` so a finding without a band never outranks one.
LEVELS: tuple[str, ...] = ("critical", "high", "medium", "low", "unranked")

MEANING = {
    "critical": "exploitable without preconditions, or it removes a control the system depends on",
    "high": "exploitable with ordinary access, or it silently corrupts data",
    "medium": "a real weakness whose exploitation needs a condition the code does not guarantee",
    "low": "a weakness with limited effect, or one that needs an unlikely position",
    "unranked": "no severity was established; this is not a low severity",
}

# The engine's own numeric weight per band. Kept identical so nothing moves.
ENGINE_SEVERITY_VALUE = {"critical": 7, "high": 5, "medium": 3, "low": 2, "unranked": 1}

# CVSS v3 base score to band. The thresholds are the ones CVSS itself uses for
# its qualitative rating, so a score and a band cannot disagree.
CVSS_THRESHOLDS = ((9.0, "critical"), (7.0, "high"), (4.0, "medium"), (0.1, "low"))


def band_for_cvss(score: float | None) -> str:
    """The band a CVSS base score falls in, or `unranked` when there is no score."""
    if score is None:
        return "unranked"
    value = float(score)
    for threshold, band in CVSS_THRESHOLDS:
        if value >= threshold:
            return band
    return "unranked"


def band_for_severity(value: Any) -> str:
    """Normalise a severity word from any source into this vocabulary."""
    if value is None:
        return "unranked"
    text = str(value).strip().lower()
    if text in LEVELS:
        return text
    if text in ("moderate",):
        return "medium"
    if text in ("info", "informational", "none", ""):
        return "unranked"
    return "unranked"


def value_for(band: str) -> int:
    """The numeric weight the engine uses for a band."""
    return ENGINE_SEVERITY_VALUE.get(band_for_severity(band), 1)


def describe(band: str) -> str:
    """The sentence that says what a band means, for a report or an export."""
    return MEANING[band_for_severity(band)]


def vocabulary() -> dict[str, Any]:
    """The whole vocabulary, for an export to carry with its findings."""
    return {
        "levels": list(LEVELS),
        "meaning": dict(MEANING),
        "engine_value": dict(ENGINE_SEVERITY_VALUE),
        "cvss_thresholds": [{"at_or_above": at, "band": band} for at, band in CVSS_THRESHOLDS],
        "note": (
            "`unranked` means no severity was established, not that the severity is low. "
            "A band is derived from a score where one exists, and from a detector's own "
            "severity otherwise."
        ),
    }
