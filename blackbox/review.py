"""Every finding answers the six questions, or says UNKNOWN.

The six are fixed: the problem, the evidence and its location, the probability
and what it rests on, the business impact, the severity and priority, and the
justification for that priority. A finding that cannot fill one says UNKNOWN and
gives the reason. Nothing is filled by inference from a neighbour.
"""

from __future__ import annotations

from typing import Any, Mapping

UNKNOWN = "UNKNOWN"

_REST_KEYS = (
    "structure:",
    "reachability:",
    "execution evidence",
    "recurrence:",
)


def _short(line: str) -> str:
    """The recurrence line carries its full reasoning; the review needs the fact."""

    if not line.startswith("recurrence:"):
        return line
    head = line.split(" Independence by dimension")[0].rstrip(". ")
    if "Occurrence weight" in line:
        weight = line.split("Occurrence weight", 1)[1].strip()
        return head + "; occurrence weight " + weight
    return head


def _claim_text(row: Mapping[str, Any]) -> str:
    claim = str(row.get("claim") or "")
    kind = str((row.get("structure") or {}).get("entry_kind") or "")
    if claim == "execution":
        return (
            "execution, from a startup path"
            if kind == "startup"
            else "execution, from a call a screen can make"
        )
    if claim == "structure":
        return (
            "structure only: a path exists in the graph, but no entry point "
            "reaches it, so execution is unproven"
        )
    if claim == "none":
        return "no path found: unproven, not disproved"
    return UNKNOWN


def _impact(risk: Mapping[str, Any] | None) -> dict[str, Any]:
    if not risk:
        return {
            "state": UNKNOWN,
            "reason": (
                "no risk aggregates this finding, so it has no business impact "
                "and no priority band"
            ),
        }
    impact = risk.get("business_impact") or {}
    return {
        "state": "known",
        "level": impact.get("level") or UNKNOWN,
        "level_basis": impact.get("level_basis") or UNKNOWN,
        "proven": [entry.get("statement") for entry in impact.get("proven") or []],
        "inferred": [
            entry.get("statement") for entry in impact.get("inferred_from") or []
        ],
        "unknown": [entry.get("field") for entry in impact.get("owner") or []],
        "risk_id": risk.get("id"),
        "risk_title": risk.get("title"),
    }


def finding_review(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One row per finding, with all six questions answered or marked UNKNOWN."""

    probability = report.get("probability") or {}
    rows_by_id = {
        str(row.get("finding_id")): row for row in probability.get("items") or []
    }
    risk_by_finding: dict[str, Mapping[str, Any]] = {}
    for risk in report.get("risks") or []:
        for finding_id in risk.get("finding_ids") or []:
            risk_by_finding[str(finding_id)] = risk

    # The excerpt lives on the compatibility finding; the index carries the
    # location. Join them on (title, file, line) so the review shows the code.
    excerpts: dict[tuple[str, str, Any], str] = {}
    for item in report.get("compatibility") or []:
        evidence = item.get("evidence") or {}
        key = (
            str(item.get("title") or ""),
            str(evidence.get("file") or ""),
            evidence.get("line"),
        )
        excerpts[key] = str(evidence.get("excerpt") or "")
    # Secret findings reach the report through a risk's evidence list.
    for risk in report.get("risks") or []:
        for item in risk.get("evidence") or []:
            key = (
                str(item.get("title") or risk.get("title") or ""),
                str(item.get("file") or ""),
                item.get("line"),
            )
            excerpts.setdefault(key, str(item.get("excerpt") or ""))

    review: list[dict[str, Any]] = []
    for finding in report.get("findings") or []:
        finding_id = str(finding.get("id"))
        row = rows_by_id.get(finding_id) or {}
        risk = risk_by_finding.get(finding_id)
        evidence = finding.get("evidence") or {}
        file = str(evidence.get("file") or finding.get("file") or "")
        line = evidence.get("line", finding.get("line"))
        title = str(finding.get("title") or "")

        problem = title.strip() or UNKNOWN
        location = f"{file}:{line}" if file else UNKNOWN
        excerpt = (
            str(evidence.get("excerpt") or "").strip()
            or excerpts.get((title, file, line), "").strip()
        )

        rests_on = [
            _short(str(item))
            for item in row.get("basis") or []
            if str(item).startswith(_REST_KEYS)
        ]

        review.append(
            {
                "finding_id": finding_id,
                "problem": problem,
                "evidence": {
                    "location": location,
                    "excerpt": excerpt or UNKNOWN,
                    "finding_id": finding_id,
                },
                "probability": {
                    "value": row.get("probability"),
                    "claim": _claim_text(row) if row else UNKNOWN,
                    "confidence": row.get("confidence"),
                    "rests_on": rests_on
                    or [
                        "UNKNOWN: this finding has no probability estimate, because "
                        "the text at the cited line was not part of the analysis"
                    ],
                },
                "impact": _impact(risk),
                "severity": {
                    "value": finding.get("severity") or UNKNOWN,
                    "risk_id": (risk or {}).get("id") or UNKNOWN,
                },
                "priority": {
                    "value": (risk or {}).get("priority") or UNKNOWN,
                    "justification": (risk or {}).get("justification")
                    or (
                        UNKNOWN
                        + ": no risk aggregates this finding, so no priority band "
                        "was assigned"
                    ),
                },
                "scores": {
                    "current": row.get("current_score"),
                    "probability": row.get("probability"),
                    "confidence": row.get("confidence"),
                    "proposed": row.get("proposed_score"),
                    "change": row.get("change") or UNKNOWN,
                    "change_reason": row.get("change_reason") or UNKNOWN,
                },
            }
        )
    return review
