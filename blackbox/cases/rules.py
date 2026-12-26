"""The rule set: what this engine can adjudicate, and the bound it tolerates.

A rule is a promise. Each one names a family, the predicate it can settle, the
kinds of measurement it reads, the basis it needs to reach a claim's date, and the
measurement that would settle the predicate when nothing does. A claim whose
family is absent is refused by name; there is no fallback, and no rule is inferred
from a similar one.

The bound is a declared policy tolerance, not a physical fact. A DNS record can
change a minute after it is read, whatever its TTL says, and a page can change
between two requests. So the rule does not pretend to know how long a state lasts:
it tolerates one day between a claim and the observation offered as evidence,
prints that tolerance on the verdict as an assumption, and assumes nothing outside
it.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

RULESET = "evidence-cases@1"
VERSION = 1

BOUND_HOURS = 24
ARCHIVE_TOLERANCE_HOURS = 24
BOUND_REASON = (
    "policy tolerance: the rule tolerates one day between a claim and the observation "
    "offered as evidence, and outside one day it assumes nothing"
)

# An archive is a moment, not an open interval. It covers the capture and the same
# declared tolerance around it; a wider span is continuity, and continuity needs its
# own evidence - two captures that bracket the date, with their digests recorded.
ARCHIVE_REASON = (
    "policy tolerance: an archive covers the moment it was captured and one day around "
    "it; a wider interval is continuity, not an archive"
)

# The four bases, and what each may cover.
DIRECT_OBSERVATION = "direct_observation"
CONTENT_DATE = "content_date"
ARCHIVE = "archive"
PROVEN_CONTINUITY = "proven_continuity"
# Reserved, not admitted. Two captures that bracket a date are two moments, not a
# period: they do not prove the state held between them. If the owner ever accepts a
# bracketing inference as policy, its name is this one, with its assumption printed.
INFERRED_CONTINUITY = "inferred_continuity"
BASES: tuple[str, ...] = (
    DIRECT_OBSERVATION,
    CONTENT_DATE,
    ARCHIVE,
    PROVEN_CONTINUITY,
    INFERRED_CONTINUITY,
)
RESERVED_BASES: tuple[str, ...] = (INFERRED_CONTINUITY,)
CONTINUITY_BASES: tuple[str, ...] = (ARCHIVE, PROVEN_CONTINUITY)
NONE_COVERING = "none_covering"

RULE_TABLE: tuple[dict[str, Any], ...] = (
    {
        "id": "dns_target_state/cname_points_at@1",
        "family": "dns_target_state",
        "predicate": "cname_points_at",
        "kinds": ("dns_record",),
        "bound_hours": BOUND_HOURS,
        "bound_reason": BOUND_REASON,
        "missing": (
            "a DNS read of {subject} CNAME within one day of {date}, an archive capture "
            "within a day of it, or a recorded period that contains it"
        ),
    },
    {
        "id": "dns_target_state/target_serves_no_content@1",
        "family": "dns_target_state",
        "predicate": "target_serves_no_content",
        "kinds": ("http_get", "http_headers"),
        "bound_hours": BOUND_HOURS,
        "bound_reason": BOUND_REASON,
        "missing": (
            "GET {subject} within one day of {date}, an archive capture within a day of "
            "it, or a recorded period that contains it"
        ),
    },
    {
        "id": "namespace_ownership/namespace_claimable_by_third_party@1",
        "family": "namespace_ownership",
        "predicate": "namespace_claimable_by_third_party",
        "kinds": ("api_get",),
        "bound_hours": BOUND_HOURS,
        "bound_reason": BOUND_REASON,
        "missing": (
            "a read of https://api.github.com/users/{owner} within one day of {date}, an "
            "archive capture within a day of it, or a recorded period that contains it"
        ),
    },
    {
        "id": "composite/all_of@1",
        "family": "composite",
        "predicate": None,
        "kinds": (),
        "bound_hours": BOUND_HOURS,
        "bound_reason": "the weakest bound of the claims it is built from",
        "missing": "",
    },
)

BY_PREDICATE: dict[str, dict[str, Any]] = {
    rule["predicate"]: rule for rule in RULE_TABLE if rule["predicate"]
}
BY_FAMILY: dict[str, dict[str, Any]] = {rule["family"]: rule for rule in RULE_TABLE}

COMPOSITE_RULE = "composite/all_of@1"


def rule_for_predicate(predicate: str) -> dict[str, Any] | None:
    return BY_PREDICATE.get(predicate)


def family_supported(family: str) -> bool:
    return family in BY_FAMILY


# The policy the rules are read with. The table alone is not the rule set: the bound,
# the tolerance an archive gets, which bases are admitted and which are reserved are
# all part of what a verdict rested on, so the hash covers them too. A hash over the
# table alone would let the bound move without the hash moving.
RULE_SET_POLICY: dict[str, Any] = {
    "bound_hours": BOUND_HOURS,
    "bound_reason": BOUND_REASON,
    "archive_tolerance_hours": ARCHIVE_TOLERANCE_HOURS,
    "archive_reason": ARCHIVE_REASON,
    "bases": list(BASES),
    "reserved_bases": list(RESERVED_BASES),
    "continuity_gap": "the check before the claim and the check after it, at most bound_hours apart, carrying the same result",
    "continuity_overclaim": "coverage_exceeds_basis",
    "continuity_insufficient": "monitoring_gap_exceeds_bound",
}


def rule_set_sha256() -> str:
    """The hash of the rules and the policy they are read with, so a verdict replays."""

    canonical = json.dumps(
        {"rules": RULE_TABLE, "policy": RULE_SET_POLICY},
        sort_keys=True,
        separators=(",", ":"),
        default=list,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


RULE_SET_SHA256 = rule_set_sha256()
