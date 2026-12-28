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


def _impact(
    computed: Mapping[str, Any] | None,
    risk: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The business impact, as the probability view decided it.

    It is not recomputed here. `known` means the owner's answers made the level
    known, and `blackbox.probability.impact_state` is the one place that decides
    it; this block used to call a finding "known" whenever a risk aggregated it,
    which reported criterion 4 as met for findings whose level was UNKNOWN while
    the answer panel, reading the same finding, said it was not answered.
    """

    if computed:
        return dict(computed)
    if risk:
        # A risk aggregates the finding and the probability view still computed
        # no impact for it: the level is not stated rather than assumed known.
        return {
            "state": UNKNOWN,
            "level": UNKNOWN,
            "risk_id": risk.get("id"),
            "risk_title": risk.get("title"),
            "reason": (
                "the probability view computed no business impact for this "
                "finding, so no level is stated"
            ),
        }
    return {
        "state": UNKNOWN,
        "level": UNKNOWN,
        "reason": (
            "no risk aggregates this finding, so it has no business impact "
            "and no priority band"
        ),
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
                "impact": _impact(row.get("impact"), risk),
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


SIX_QUESTIONS = (
    ("problem", "the problem"),
    ("evidence", "the evidence and its location"),
    ("probability", "the probability and what it rests on"),
    ("impact", "the business impact"),
    ("priority", "the severity and priority"),
    ("justification", "the justification for that priority"),
)


def _answers(row: Mapping[str, Any]) -> dict[str, bool]:
    impact = row.get("impact") or {}
    probability = row.get("probability") or {}
    priority = row.get("priority") or {}
    evidence = row.get("evidence") or {}
    return {
        "problem": bool(str(row.get("problem") or "").strip())
        and str(row.get("problem")) != UNKNOWN,
        "evidence": bool(str(evidence.get("location") or ""))
        and str(evidence.get("location")) != UNKNOWN
        and bool(str(evidence.get("excerpt") or ""))
        and str(evidence.get("excerpt")) != UNKNOWN,
        "probability": probability.get("value") is not None
        and bool(probability.get("rests_on")),
        "impact": impact.get("state") == "known",
        "priority": str(priority.get("value") or UNKNOWN) != UNKNOWN,
        "justification": str(priority.get("justification") or "").strip()
        not in {"", UNKNOWN}
        and not str(priority.get("justification") or "").startswith(UNKNOWN),
    }


def _missing(row: Mapping[str, Any], answers: Mapping[str, bool]) -> list[dict[str, str]]:
    impact = row.get("impact") or {}
    priority = row.get("priority") or {}
    probability = row.get("probability") or {}
    missing: list[dict[str, str]] = []
    for key, label in SIX_QUESTIONS:
        if answers.get(key):
            continue
        if key in {"impact", "priority", "justification"}:
            reason = str(
                impact.get("reason")
                or priority.get("justification")
                or "no reason recorded"
            )
            if key != "impact" and priority.get("value") == UNKNOWN:
                reason = str(priority.get("justification") or reason)
        elif key == "probability":
            reason = str(
                " ".join(probability.get("rests_on") or [])
                or "no estimate was produced"
            )
        else:
            reason = "not stated for this finding"
        missing.append({"field": label, "reason": reason})
    return missing


def six_question_check(report: Mapping[str, Any]) -> dict[str, Any]:
    """One row per finding: which of the six it answers, and what is UNKNOWN."""

    rows = []
    for row in report.get("finding_review") or []:
        answers = _answers(row)
        rows.append(
            {
                "finding_id": row.get("finding_id"),
                "answers": answers,
                "answered": sum(1 for value in answers.values() if value),
                "missing": _missing(row, answers),
            }
        )
    return {
        "total": len(rows),
        "all_six": sum(1 for row in rows if row["answered"] == len(SIX_QUESTIONS)),
        "rows": rows,
    }


def criteria_status(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The six criteria, each met, partial or not met, with the measured reason."""

    check = report.get("six_question_check") or six_question_check(report)
    rows = check.get("rows") or []
    total = check.get("total") or 0
    claims = {}
    for item in (report.get("probability") or {}).get("items") or []:
        claims[str(item.get("claim"))] = claims.get(str(item.get("claim")), 0) + 1

    def count(key: str) -> int:
        return sum(1 for row in rows if (row.get("answers") or {}).get(key))

    def status_for(key: str) -> str:
        answered = count(key)
        if total and answered == total:
            return "met"
        if answered == 0:
            return "not met"
        return "partial"

    trace = (report.get("analysis") or {}).get("execution_trace") or None
    observed = sum(
        1
        for item in (report.get("probability") or {}).get("items") or []
        if (item.get("observation") or {}).get("observed")
    )
    criteria = []
    for number, (key, label) in enumerate(SIX_QUESTIONS, start=1):
        if key == "probability":
            if trace:
                status = "met" if observed and observed == total else "partial"
                reason = (
                    f"An execution trace was supplied ({trace.get('path')}, "
                    f"{trace.get('records')} record(s)). It records execution for "
                    f"{observed} of {total} findings, and those are reported as "
                    "execution with the trace as the evidence. The rest keep the "
                    "claim their static evidence supports: structure or "
                    "reachability. The criterion reports what this run proves, not "
                    "what the code might do."
                    if status == "met"
                    else f"An execution trace was supplied ({trace.get('path')}, "
                    f"{trace.get('records')} record(s)) and it records execution "
                    f"for {observed} of {total} findings. The other "
                    f"{total - observed} keep the claim their static evidence "
                    "supports, so the criterion is met only for the paths the "
                    "trace shows and stays partial for the rest."
                )
                criteria.append(
                    {
                        "number": number,
                        "criterion": label,
                        "status": status,
                        "answered": f"{observed} of {total} observed",
                        "reason": reason,
                    }
                )
                continue
            criteria.append(
                {
                    "number": number,
                    "criterion": label,
                    "status": "partial",
                    "answered": f"{count('probability')} of {total}",
                    "reason": (
                        "A path in the structure is not evidence that the path is "
                        "taken. The estimate separates structure, reachability, "
                        "execution and occurrence, and it can only reach the "
                        "probability of execution where something shows the path is "
                        "used: the startup screen, a screen the user can open, or an "
                        "observed occurrence. This analysis collects no trace and no "
                        "log, so a theoretical path cannot become an execution "
                        "probability without evidence, and the criterion stays "
                        "partial. No execution trace was supplied, so nothing shows "
                        "a path was taken. Measured on this project: "
                        + ", ".join(
                            f"{value} finding(s) {name}"
                            for name, value in sorted(claims.items())
                        )
                        + "."
                    ),
                }
            )
            continue
        status = status_for(key)
        if status == "met":
            reason = f"answered for all {total} findings"
        else:
            unknown = total - count(key)
            reason = (
                f"{unknown} finding(s) answer UNKNOWN: no risk aggregates them, so "
                "there is nothing to state and nothing was borrowed from a neighbour"
            )
        criteria.append(
            {
                "number": number,
                "criterion": label,
                "status": status,
                "answered": f"{count(key)} of {total}",
                "reason": reason,
            }
        )
    return criteria
