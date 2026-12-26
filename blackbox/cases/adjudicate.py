"""The adjudicator: a pure function from a case document to verdicts and refusals.

No network, no execution, no writes. The same case and the same rule set give the
same answer, which is what makes a verdict replayable.

The dispatch is per predicate, in this order: does any item cover the claim's date
for this predicate - a direct observation inside the bound, an archive whose
interval contains the date, or proven continuity whose interval contains it? If
yes, the predicate is judged on those items. If no, it is `cannot_determine` and
the measurement that would settle it is named. Non-covering items stay considered
and neutral, with the reason they are. `content_date` never covers a service
predicate.

The claim's verdict is the three-valued conjunction of its predicates: contradicted
if any is contradicted, supported if all are, otherwise `cannot_determine`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

from blackbox.cases import rules
from blackbox.cases.model import CaseDocument
from blackbox.cases.time import basis_of, continuity_gap, covers, covers_directly, gap_reason, parse
from blackbox.trace import (
    INSUFFICIENT_COVERAGE,
    NOT_OBSERVED,
    OBSERVED_EXECUTION,
    OBSERVED_NOT_EXECUTED,
)
from blackbox.verdicts import CANNOT_DETERMINE, SUPPORTED, UNSUPPORTED, verdict_for

PROVENANCE = ("instrument", "observed_at", "collected_by", "target", "raw", "raw_sha256")
KNOWN_KINDS = ("dns_record", "http_get", "http_headers", "api_get", "file_fact")

CONTENT_ONLY = "content_date_covers_content_not_service"
OUTSIDE = "observed_outside_claim_date"
# Honest insufficiency, not an overclaim: the record is genuine and its checks are
# real, they just do not reach this moment. The item stays neutral.
GAP = "monitoring_gap_exceeds_bound"
SCOPE = "scope_does_not_cover_subject"
NOT_DECISIVE = "not_decisive_for_this_predicate"


def _provenance_problem(item: Mapping[str, Any]) -> str | None:
    missing = [field for field in PROVENANCE if not item.get(field)]
    if missing:
        return f"missing {', '.join(missing)}"
    return None


def _basis_reason(item: Mapping[str, Any], problem: str) -> str:
    if problem == "unknown_temporal_basis":
        return f"temporal_basis {item.get('temporal_basis')!r} is not one of {', '.join(rules.BASES)}"
    if item.get("temporal_basis") == rules.PROVEN_CONTINUITY and problem == "coverage_exceeds_basis":
        checks = [str(row.get("at")) for row in item.get("checks") or [] if isinstance(row, Mapping)]
        run = f"{checks[0]} to {checks[-1]}" if checks else "no recorded checks"
        return (
            f"the record declares {item.get('covers_from')} to {item.get('covers_until')}, "
            f"but its own checks run {run}: the collector is claiming a period the "
            f"record does not support"
        )
    return (
        f"the item declares coverage to {item.get('covers_until')}, which its basis "
        f"{item.get('temporal_basis')!r} cannot carry"
    )


def _admit(evidence: list[Mapping[str, Any]]) -> tuple[list[dict], list[dict], list[str]]:
    """Every item is read, admitted or refused by name. Nothing is dropped silently."""

    from blackbox.cases.time import basis_problem

    admitted: list[dict] = []
    refusals: list[dict] = []
    refused: list[str] = []
    for item in evidence:
        identifier = str(item.get("id"))
        problem = _provenance_problem(item)
        if problem:
            refusals.append(
                {
                    "evidence_id": identifier,
                    "refusal": "evidence_without_provenance",
                    "reason": problem,
                }
            )
            refused.append(identifier)
            continue
        if item.get("kind") not in KNOWN_KINDS:
            refusals.append(
                {
                    "evidence_id": identifier,
                    "refusal": "unknown_evidence_kind",
                    "reason": f"kind {item.get('kind')!r} is not one the rule set reads",
                }
            )
            refused.append(identifier)
            continue
        problem = basis_problem(item)
        if problem:
            refusals.append(
                {
                    "evidence_id": identifier,
                    "refusal": problem,
                    "reason": _basis_reason(item, problem),
                }
            )
            refused.append(identifier)
            continue
        admitted.append(dict(item))
    return admitted, refusals, refused


def _coverage_reason(item: Mapping[str, Any], claim) -> str:
    """Why a real item does not cover the claim's date."""

    if item.get("temporal_basis") == rules.PROVEN_CONTINUITY:
        reason = gap_reason(item, claim)
        if reason:
            return reason
    return OUTSIDE


def _neutral(item: Mapping[str, Any], default: str) -> str:
    if item.get("temporal_basis") == rules.CONTENT_DATE:
        return CONTENT_ONLY
    return default


def _status(item: Mapping[str, Any]) -> Any:
    return (item.get("observed") or {}).get("status")


def _settle(for_ids: list[str], against: list[str], neutral: list[tuple[str, str]]) -> str:
    if against:
        return OBSERVED_NOT_EXECUTED
    if for_ids:
        return OBSERVED_EXECUTION
    if any(reason in (OUTSIDE, CONTENT_ONLY, GAP) for _, reason in neutral):
        return INSUFFICIENT_COVERAGE
    return NOT_OBSERVED


def _row(predicate, state, for_ids, against, neutral, covering) -> dict:
    return {
        "predicate": predicate,
        "state": state,
        "for": for_ids,
        "against": against,
        "neutral": neutral,
        "covering": covering,
    }


def _cname_points_at(case, claim_at, pred, items) -> dict:
    subject = str((case.subject or {}).get("name") or "")
    target = str(pred.get("target") or "")
    for_ids, against, neutral, covering = [], [], [], []
    for item in items:
        if item.get("kind") != "dns_record" or item.get("subject") != subject:
            neutral.append((item["id"], _neutral(item, NOT_DECISIVE)))
            continue
        observed = item.get("observed") or {}
        if "CNAME" not in observed:
            neutral.append((item["id"], _neutral(item, NOT_DECISIVE)))
            continue
        if item.get("temporal_basis") == rules.CONTENT_DATE:
            neutral.append((item["id"], CONTENT_ONLY))
            continue
        if not covers(item, claim_at):
            neutral.append((item["id"], _coverage_reason(item, claim_at)))
            continue
        covering.append(item["id"])
        if str(observed.get("CNAME")) == target:
            for_ids.append(item["id"])
        else:
            against.append(item["id"])
    return _row("cname_points_at", _settle(for_ids, against, neutral), for_ids, against, neutral, covering)


def _target_serves_no_content(case, claim_at, pred, items) -> dict:
    url = str(pred.get("subject") or "")
    for_ids, against, neutral, covering = [], [], [], []
    for item in items:
        if item.get("kind") not in ("http_get", "http_headers"):
            neutral.append((item["id"], _neutral(item, NOT_DECISIVE)))
            continue
        if item.get("subject") != url or item.get("scope") != "exact":
            neutral.append((item["id"], _neutral(item, SCOPE)))
            continue
        if item.get("temporal_basis") == rules.CONTENT_DATE:
            neutral.append((item["id"], CONTENT_ONLY))
            continue
        if not covers(item, claim_at):
            neutral.append((item["id"], _coverage_reason(item, claim_at)))
            continue
        covering.append(item["id"])
        status = _status(item)
        if status == 200:
            against.append(item["id"])
        elif isinstance(status, int) and status >= 400:
            for_ids.append(item["id"])
        else:
            neutral.append((item["id"], NOT_DECISIVE))
    return _row(
        "target_serves_no_content",
        _settle(for_ids, against, neutral),
        for_ids,
        against,
        neutral,
        covering,
    )


def _namespace_claimable(case, claim_at, pred, items) -> dict:
    namespace = str(pred.get("namespace") or "")
    owner = namespace.split(".")[0]
    suffix = "/users/" + owner
    for_ids, against, neutral, covering = [], [], [], []
    for item in items:
        subject = str(item.get("subject") or "").rstrip("/")
        if item.get("kind") != "api_get" or not subject.endswith(suffix):
            neutral.append((item["id"], _neutral(item, NOT_DECISIVE)))
            continue
        status = _status(item)
        if status is None:
            neutral.append((item["id"], _neutral(item, NOT_DECISIVE)))
            continue
        if item.get("temporal_basis") == rules.CONTENT_DATE:
            neutral.append((item["id"], CONTENT_ONLY))
            continue
        if not covers(item, claim_at):
            neutral.append((item["id"], _coverage_reason(item, claim_at)))
            continue
        covering.append(item["id"])
        if status == 200:
            against.append(item["id"])
        elif isinstance(status, int) and status >= 400:
            for_ids.append(item["id"])
        else:
            neutral.append((item["id"], NOT_DECISIVE))
    return _row(
        "namespace_claimable_by_third_party",
        _settle(for_ids, against, neutral),
        for_ids,
        against,
        neutral,
        covering,
    )


HANDLERS = {
    "cname_points_at": _cname_points_at,
    "target_serves_no_content": _target_serves_no_content,
    "namespace_claimable_by_third_party": _namespace_claimable,
}


def _missing_text(rule, case, pred, date: str) -> str:
    subject = str(pred.get("subject") or (case.subject or {}).get("name") or "")
    owner = str(pred.get("namespace") or "").split(".")[0]
    try:
        return str(rule.get("missing") or "").format(subject=subject, date=date, owner=owner)
    except (KeyError, IndexError):
        return str(rule.get("missing") or "")


def _witnesses(items, question_by_id: dict[str, str]) -> list[dict]:
    """One entry per group, and the question each group answers.

    E3 sits in two groups: with E2 by response identity, and with E4 by creation
    event. Those are two witnesses about two different questions - one about the 200,
    one about the 2019 date - and a count that did not say which question it
    answered could be read as something it is not.
    """

    groups: dict[tuple[str, str], list[str]] = {}
    for item in items:
        if item.get("creation_event"):
            groups.setdefault(("creation", str(item["creation_event"])), []).append(str(item["id"]))
        if item.get("response_id"):
            groups.setdefault(("response", str(item["response_id"])), []).append(str(item["id"]))
    out = []
    for (kind, group), ids in groups.items():
        if kind == "creation":
            question = "content_date"
        else:
            asked = {question_by_id.get(identifier) for identifier in ids}
            asked.discard(None)
            question = ", ".join(sorted(asked)) if asked else "unstated"
        out.append(
            {
                "kind": kind,
                "group_id": group,
                "question": question,
                "evidence_ids": ids,
                "counts_as": 1,
            }
        )
    return out


REASON_PRIORITY = (GAP, OUTSIDE, SCOPE, CONTENT_ONLY, NOT_DECISIVE)


def _best_reason(reasons: set[str]) -> str:
    for reason in REASON_PRIORITY:
        if reason in reasons:
            return reason
    return sorted(reasons)[0]


def _edges(item: Mapping[str, Any], claim_at: str) -> tuple[str, str]:
    """The two times a predicate row may report for an item.

    For a monitoring record the edges that matter are the checks either side of the
    claim, because those are what the predicate was judged on. Reporting the record's
    own start beside a claim dated later would put a number in the row that
    contradicts the number the verdict rests on.
    """

    if item.get("temporal_basis") == rules.PROVEN_CONTINUITY:
        gap = continuity_gap(item, parse(claim_at))
        if gap is not None:
            return str(gap["check_before"]), str(gap["check_after"])
    stamp = str(item.get("observed_at"))
    return stamp, stamp


def _scope(rows, claim_at: str, admitted=()) -> dict:
    out = []
    within = False
    continuity: list[dict] = []
    by_id = {str(item["id"]): item for item in admitted}
    for row in rows:
        stamps = [str(value) for value in row.get("stamps") or []]
        if by_id:
            stamps = [
                edge
                for identifier in row.get("covering") or []
                for edge in _edges(by_id.get(str(identifier)) or {}, claim_at)
            ]
        if row.get("direct_cover"):
            within = True
        for identifier in row.get("covering") or []:
            item = by_id.get(str(identifier)) or {}
            if item.get("temporal_basis") != rules.PROVEN_CONTINUITY:
                continue
            gap = continuity_gap(item, parse(claim_at))
            if gap is None:
                continue
            continuity.append(
                {
                    "evidence_id": str(identifier),
                    "predicate": row["predicate"],
                    "bound_hours": rules.BOUND_HOURS,
                    "check_before": gap["check_before"],
                    "check_after": gap["check_after"],
                    "gap_hours": gap["gap_hours"],
                    "result": gap["result_before"],
                }
            )
        out.append(
            {
                "predicate": row["predicate"],
                "covering_items": [str(value) for value in row["covering"]],
                "observed_from": min(stamps) if stamps else None,
                "observed_through": max(stamps) if stamps else None,
            }
        )
    return {
        "claim_date": claim_at,
        "bound_hours": rules.BOUND_HOURS,
        "bound_reason": rules.BOUND_REASON,
        "direct_observation_within_bound": within,
        "continuity": continuity,
        "predicates": out,
    }


def _resolve(case, claim, admitted, refused, refusals, decided):
    claim_id = str(claim.get("id"))
    family = str(claim.get("family") or "")
    claim_at = str(claim.get("claimed_as_of") or case.assessed_at)
    date_assumed = not claim.get("claimed_as_of")

    if claim.get("depends_on"):
        parts = []
        for part in claim["depends_on"]:
            if part not in decided:
                refusals.append(
                    {
                        "claim_id": claim_id,
                        "refusal": "dependency_unresolved",
                        "reason": f"the composite names {part}, which has no verdict",
                    }
                )
                return None
            parts.append(decided[part])
        return _composite(case, claim, parts, admitted, refused, claim_at, date_assumed)

    if not family or not rules.family_supported(family) or family == "composite":
        refusals.append(
            {
                "claim_id": claim_id,
                "refusal": "no_rule_for_claim_family",
                "reason": (
                    f"family {family!r} has no rule in {rules.RULESET}; the claim is refused, "
                    "not guessed at"
                ),
            }
        )
        return None

    predicates = list((claim.get("asserts") or {}).get("all_of") or [])
    if not predicates:
        refusals.append(
            {
                "claim_id": claim_id,
                "refusal": "claim_not_structured",
                "reason": "the claim carries no asserts.all_of, so no rule can read it",
            }
        )
        return None

    moment = parse(claim_at)
    rows = []
    for pred in predicates:
        name = str(pred.get("predicate") or "")
        handler = HANDLERS.get(name)
        if handler is None:
            refusals.append(
                {
                    "claim_id": claim_id,
                    "refusal": "no_rule_for_claim_family",
                    "reason": f"predicate {name!r} has no rule in {rules.RULESET}",
                }
            )
            return None
        row = handler(case, moment, pred, admitted)
        row["rule"] = rules.rule_for_predicate(name)
        row["pred"] = pred
        row["stamps"] = [str(item["observed_at"]) for item in admitted if item["id"] in row["covering"]]
        row["direct_cover"] = any(
            covers_directly(item, moment) for item in admitted if item["id"] in row["covering"]
        )
        rows.append(row)

    return _claim_row(case, claim_id, claim_at, date_assumed, rows, admitted, refused)


def _claim_basis(verdict: str, state: str, rows, admitted) -> Any:
    """The basis of the predicate that decided the verdict, or the list when several did.

    One string would hide a claim whose predicates rest on different bases, and the
    basis is the fact a reader checks first.
    """

    if verdict == CANNOT_DETERMINE:
        return rules.NONE_COVERING
    if state == OBSERVED_NOT_EXECUTED:
        deciding = [row for row in rows if row["against"]]
    elif state == OBSERVED_EXECUTION:
        deciding = [row for row in rows if row["for"]]
    else:
        deciding = []
    wanted = {value for row in deciding for value in (row["against"] or row["for"])}
    items = [item for item in admitted if item["id"] in wanted]
    bases = sorted({str(item.get("temporal_basis")) for item in items})
    if len(bases) == 1:
        return bases[0]
    return bases


def _claim_row(case, claim_id, claim_at, date_assumed, rows, admitted, refused) -> dict:
    states = [row["state"] for row in rows]
    if OBSERVED_NOT_EXECUTED in states:
        state = OBSERVED_NOT_EXECUTED
    elif all(value == OBSERVED_EXECUTION for value in states):
        state = OBSERVED_EXECUTION
    elif INSUFFICIENT_COVERAGE in states:
        state = INSUFFICIENT_COVERAGE
    else:
        state = NOT_OBSERVED
    verdict = verdict_for(state)

    for_ids = [value for row in rows for value in row["for"]]
    against = [value for row in rows for value in row["against"]]
    decisive = for_ids + against
    decisive_items = [item for item in admitted if item["id"] in decisive]
    if decisive_items and all(
        item.get("temporal_basis") == rules.PROVEN_CONTINUITY for item in decisive_items
    ):
        # A monitoring record's start is not the moment the verdict speaks to. The
        # claim's date is, because the gap that was measured is the one around it.
        as_of = claim_at
    else:
        as_of = max((str(item["observed_at"]) for item in decisive_items), default=claim_at)
    basis = _claim_basis(verdict, state, rows, admitted)

    considered = [str(item["id"]) for item in admitted] + list(refused)
    # One note per item, carrying the most informative reason any predicate gave it:
    # a real time mismatch says more than a scope mismatch, which says more than a
    # content date, which says more than "this predicate does not read it".
    collected: dict[str, set[str]] = {}
    order: list[str] = []
    for row in rows:
        for identifier, reason in row["neutral"]:
            if identifier in decisive:
                continue
            if identifier not in collected:
                collected[identifier] = set()
                order.append(identifier)
            collected[identifier].add(reason)
    notes = [
        {"evidence_id": identifier, "role": "neutral", "reason": _best_reason(collected[identifier])}
        for identifier in order
    ]
    admitted_by_id = {str(item["id"]): item for item in admitted}
    for note in notes:
        if note["reason"] != GAP:
            continue
        gap = continuity_gap(admitted_by_id.get(note["evidence_id"]) or {}, parse(claim_at))
        if gap:
            note["gap_hours"] = gap["gap_hours"]
            note["bound_hours"] = rules.BOUND_HOURS
            note["check_before"] = gap["check_before"]
            note["check_after"] = gap["check_after"]

    missing = []
    if verdict == CANNOT_DETERMINE:
        for row in rows:
            if row["state"] == OBSERVED_EXECUTION:
                continue
            missing.append(
                {
                    "predicate": row["predicate"],
                    "measurement": _missing_text(row["rule"] or {}, case, row["pred"], claim_at[:10]),
                    "why": (
                        f"no item covers {claim_at} for this predicate"
                        if row["state"] == INSUFFICIENT_COVERAGE
                        else "no item speaks to this predicate at all"
                    ),
                }
            )

    question_by_id: dict[str, str] = {}
    for row in rows:
        for identifier in row["for"] + row["against"]:
            question_by_id.setdefault(identifier, row["predicate"])
    # A neutral item belongs to the predicate that could have read its kind, not to
    # whichever predicate happened to be listed first.
    kind_by_id = {item["id"]: item.get("kind") for item in admitted}
    for row in rows:
        kinds = tuple((row["rule"] or {}).get("kinds") or ())
        for identifier, _reason in row["neutral"]:
            if kind_by_id.get(identifier) in kinds:
                question_by_id.setdefault(identifier, row["predicate"])
    for row in rows:
        for identifier, _reason in row["neutral"]:
            question_by_id.setdefault(identifier, row["predicate"])

    scope = _scope(rows, claim_at, admitted)
    assumptions = []
    if scope["direct_observation_within_bound"] and as_of != claim_at:
        assumptions.append(
            f"the claim falls inside the {rules.BOUND_HOURS}-hour bound, so this verdict states "
            f"the state at the observation time {as_of} and not at the claim's date {claim_at}"
        )

    rule_id = ""
    for row in rows:
        if row["against"] or row["state"] == state:
            rule_id = str((row["rule"] or {}).get("id") or "")
            break
    if not rule_id:
        rule_id = str((rows[0]["rule"] or {}).get("id") or "")

    return {
        "claim_id": claim_id,
        "verdict": verdict,
        "verdict_text": f"{verdict} as of {as_of[:10]}",
        "as_of": as_of,
        "date_assumed": date_assumed,
        "temporal_basis": basis,
        "temporal_scope": scope,
        "evidence_state": state,
        "basis": "rule",
        "rule_id": rule_id,
        "evidence_class": case.evidence_class,
        "predicates": [{"predicate": row["predicate"], "evidence_state": row["state"]} for row in rows],
        "depends_on": [],
        "evidence_considered": considered,
        "evidence_for": for_ids,
        "evidence_against": against,
        "evidence_refused": list(refused),
        "evidence_notes": notes,
        "witnesses": _witnesses(
            [item for item in admitted if item["id"] in considered], question_by_id
        ),
        "missing_measurements": missing,
        "assumptions": assumptions,
    }


def _composite(case, claim, parts, admitted, refused, claim_at, date_assumed) -> dict:
    verdicts = [part["verdict"] for part in parts]
    if UNSUPPORTED in verdicts:
        verdict, state = UNSUPPORTED, OBSERVED_NOT_EXECUTED
    elif all(value == SUPPORTED for value in verdicts):
        verdict, state = SUPPORTED, OBSERVED_EXECUTION
    else:
        verdict = CANNOT_DETERMINE
        states = [part["evidence_state"] for part in parts]
        state = INSUFFICIENT_COVERAGE if INSUFFICIENT_COVERAGE in states else NOT_OBSERVED

    for_ids, against, considered, notes = [], [], [], []
    witnesses: dict[tuple[str, str], dict] = {}
    assumptions, missing, scope_rows, continuity = [], [], [], []
    within = False
    as_of = claim_at
    for part in parts:
        for value in part["evidence_for"]:
            if value not in for_ids:
                for_ids.append(value)
        for value in part["evidence_against"]:
            if value not in against:
                against.append(value)
        for value in part["evidence_considered"]:
            if value not in considered:
                considered.append(value)
        for note in part["evidence_notes"]:
            if note not in notes:
                notes.append(note)
        for group in part["witnesses"]:
            witnesses[(group["kind"], group["group_id"])] = group
        for line in part["assumptions"]:
            if line not in assumptions:
                assumptions.append(line)
        missing.extend(part["missing_measurements"])
        scope_rows.extend(part["temporal_scope"]["predicates"])
        for gap in part["temporal_scope"].get("continuity") or []:
            if gap not in continuity:
                continuity.append(gap)
        within = within or part["temporal_scope"]["direct_observation_within_bound"]
        as_of = max(as_of, part["as_of"])

    decisive_items = [item for item in admitted if item["id"] in for_ids + against]
    basis = rules.NONE_COVERING if verdict == CANNOT_DETERMINE else basis_of(decisive_items)

    return {
        "claim_id": str(claim["id"]),
        "verdict": verdict,
        "verdict_text": f"{verdict} as of {as_of[:10]}",
        "as_of": as_of,
        "date_assumed": date_assumed,
        "temporal_basis": basis,
        "temporal_scope": {
            "claim_date": claim_at,
            "bound_hours": rules.BOUND_HOURS,
            "bound_reason": "the weakest bound of the claims it is built from",
            "direct_observation_within_bound": within,
            "continuity": continuity,
            "predicates": scope_rows,
        },
        "evidence_state": state,
        "basis": "dependency",
        "rule_id": rules.COMPOSITE_RULE,
        "evidence_class": case.evidence_class,
        "predicates": [],
        "depends_on": list(claim["depends_on"]),
        "evidence_considered": considered,
        "evidence_for": for_ids,
        "evidence_against": against,
        "evidence_refused": list(refused),
        "evidence_notes": notes,
        "witnesses": list(witnesses.values()),
        "missing_measurements": missing,
        "assumptions": assumptions,
    }


def adjudicate(case: CaseDocument) -> tuple[list[dict], list[dict]]:
    """Every claim gets one verdict, or a refusal by name. Nothing is dropped."""

    admitted, refusals, refused = _admit(case.evidence)
    verdicts: list[dict] = []
    decided: dict[str, dict] = {}
    for claim in case.claims:
        row = _resolve(case, claim, admitted, refused, refusals, decided)
        if row is None:
            continue
        verdicts.append(row)
        decided[str(claim["id"])] = row
    return verdicts, refusals
