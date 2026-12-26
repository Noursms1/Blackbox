from __future__ import annotations

from typing import Any, Mapping

from blackbox.impact import analyse_impact
from blackbox.models import CompatibilityFinding, Dependency, Risk, serialise

SEVERITY_ORDER = {"high": 3, "medium": 2, "low": 1}
BAND_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1}
BANDS = ("critical", "high", "medium", "low")


def priority_band(
    *,
    severity: str,
    likelihood: str,
    category: str,
    impact_level: str = "high",
) -> str:
    """One band, computed from a condition that is either met or not.

    Critical is not a label: it is met only when a risk that can stop the
    system or destroy data is both high severity and confirmed by the
    evidence. Change any input and the band changes with it.
    """

    severity = severity.lower()
    likelihood = likelihood.lower()
    category = category.lower()

    if (
        severity == "high"
        and likelihood == "confirmed"
        and impact_level == "high"
        and category in {"secret", "integrity", "security"}
    ):
        return "critical"
    if severity == "high":
        return "high"
    if severity == "medium":
        return "medium"
    return "low"


CRITICAL_CATEGORIES = ("secret", "integrity", "security")


def justification(
    *,
    priority: str,
    severity: str,
    likelihood: str,
    category: str,
    impact_level: str,
    finding_count: int,
    impact_status: str = "",
) -> str:
    """One line naming the factors that produced the band, with their values.

    ``impact_status`` is the business impact's own source state, and it is printed
    because the level is never attested: it is inferred from what the analysis
    read, and conditional where it rests on owner facts nobody has supplied. A
    line that said "business impact high" and stopped there presented an
    inference as a fact, and on a critical band it did so while claiming all four
    conditions held. The band is unchanged; only the sentence says what the level
    rests on.
    """

    severity = severity.lower()
    likelihood = likelihood.lower()
    category = category.lower()
    findings = f"{finding_count} finding" + ("" if finding_count == 1 else "s")
    impact = f"business impact {impact_level}"
    if impact_status == "conditional":
        impact += " (inferred, conditional on owner facts not supplied)"
    elif impact_status:
        impact += f" ({impact_status})"
    factors = (
        f"severity {severity}, likelihood {likelihood}, "
        f"{impact}, category {category}, {findings}"
    )

    if priority == "critical":
        if impact_status == "conditional":
            return (
                f"Critical: {factors} - critical needs all four conditions, and "
                "all four hold; the business impact is inferred and conditional on "
                "owner facts not supplied, so it is not attested."
            )
        return (
            f"Critical: {factors} - critical needs all four conditions, and all "
            "four hold; the business impact is inferred from what the analysis "
            "read, not attested by the owner."
        )

    failed = []
    if severity != "high":
        failed.append(f"severity is {severity}, not high")
    if likelihood != "confirmed":
        failed.append(f"likelihood is {likelihood}, not confirmed")
    if impact_level != "high":
        failed.append(f"business impact is {impact_level}, not high")
    if category not in CRITICAL_CATEGORIES:
        failed.append(
            f"category {category} is not one of "
            f"{', '.join(CRITICAL_CATEGORIES)}"
        )

    band = priority.capitalize()
    if not failed:
        return f"{band}: {factors}."
    return f"{band}: {factors} - not critical because " + "; ".join(failed) + "."


def line_excerpt(texts: Mapping[str, str], file: str, line: Any) -> str:
    """The text at a line, or a plain statement that it is not available."""

    body = (texts or {}).get(file)
    if body is None:
        return "The analysed text of this file is not part of this report."
    lines = body.splitlines()
    try:
        number = int(line)
    except (TypeError, ValueError):
        return f"Line {line!r} is not a line number in the analysed text."
    if number < 1 or number > len(lines):
        return (
            f"Line {number} is not present in the analysed text "
            f"({len(lines)} lines)."
        )
    text = lines[number - 1].strip()
    if not text:
        return f"Line {number} is blank in the analysed text."
    return text[:180]


def evidence_ids(
    findings: list[dict[str, Any]], rows: list[dict[str, Any]]
) -> dict[str, Any]:
    """Resolve every finding id and risk id inside the evidence index."""

    # The same objects the report carries, so a field added here is visible to
    # every later reader of report["findings"].
    finding_map = {finding["id"]: finding for finding in findings}
    for row in rows:
        for finding_id in row.get("finding_ids") or []:
            if finding_id in finding_map:
                finding_map[finding_id].setdefault("risk_ids", [])
                if row["id"] not in finding_map[finding_id]["risk_ids"]:
                    finding_map[finding_id]["risk_ids"].append(row["id"])

    risk_map: dict[str, Any] = {}
    for row in rows:
        risk_map[row["id"]] = {
            "id": row["id"],
            "title": row["title"],
            "priority": row.get("priority"),
            "severity": row.get("severity"),
            "likelihood": row.get("likelihood"),
            "match_confidence": row.get("confidence"),
            "category": row.get("category"),
            "finding_ids": list(row.get("finding_ids") or []),
            "evidence": [
                {
                    "file": item.get("file"),
                    "line": item.get("line"),
                    "excerpt": item.get("excerpt"),
                }
                for item in row.get("evidence") or []
                if isinstance(item, dict) and item.get("file")
            ],
        }

    for finding_id, finding in finding_map.items():
        finding.setdefault("risk_ids", [])
        if finding.get("risk_ids"):
            continue
        if finding.get("source") == "compatibility finding":
            finding["unlinked_reason"] = (
                "Not linked to a risk: compatibility findings are aggregated into a "
                "risk only at high severity, and this one is "
                f"{finding.get('severity')}."
            )
        else:
            finding["unlinked_reason"] = "Not linked to a risk: no risk names it."

    ids = {finding_id: f"findings/{finding_id}" for finding_id in finding_map}
    ids.update({risk_id: f"risks/{risk_id}" for risk_id in risk_map})
    return {
        "finding_count": len(finding_map),
        "risk_count": len(risk_map),
        "id_count": len(ids),
        "findings": finding_map,
        "risks": risk_map,
        "ids": ids,
    }


def build_register(
    *,
    compatibility: list[CompatibilityFinding],
    risks: list[Risk],
    system: dict[str, Any] | None = None,
    dependencies: list[Dependency] | None = None,
    texts: dict[str, str] | None = None,
    tree_texts: dict[str, str] | None = None,
    facts: Any = None,
    project: Any = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Give every finding and every risk a stable id, and link them.

    The chain is finding id -> risk id -> work item, so a reader can follow a
    single finding from the code to the work that fixes it.
    """

    findings = serialise(compatibility)
    for index, finding in enumerate(findings, start=1):
        finding["id"] = f"F-{index:04d}"

    by_key = {
        (finding["title"], finding["evidence"]["file"], finding["evidence"]["line"]): finding
        for finding in findings
    }

    finding_index = [
        {
            "id": finding["id"],
            "title": finding["title"],
            "file": finding["evidence"]["file"],
            "line": finding["evidence"]["line"],
            "severity": finding.get("severity"),
            "category": "compatibility",
            "source": "compatibility finding",
        }
        for finding in findings
    ]
    assigned = len(findings)

    rows = serialise(risks)
    for row in rows:
        linked: list[str] = []
        for item in row.get("evidence") or []:
            if not isinstance(item, dict):
                continue
            if not item.get("file"):
                # An evidence entry with no file describes the analysis, not a
                # line of code. It stays on the risk and does not become a
                # finding, because there is nothing to point at.
                continue
            key = (item.get("title"), item.get("file"), item.get("line"))
            if key in by_key:
                linked.append(by_key[key]["id"])
                continue
            if key not in by_key:
                assigned += 1
                by_key[key] = {"id": f"F-{assigned:04d}"}
                finding_index.append(
                    {
                        "id": by_key[key]["id"],
                        "title": item.get("title") or row.get("title"),
                        "file": item.get("file"),
                        "line": item.get("line"),
                        "severity": item.get("severity") or row.get("severity"),
                        "category": row.get("category"),
                        "source": "risk evidence",
                    }
                )
            linked.append(by_key[key]["id"])
        row["finding_ids"] = sorted(set(linked))

    system = system or {}
    dependencies = dependencies or []

    for row in rows:
        impact = analyse_impact(
            affected_files=list(row.get("affected_components") or []),
            screens=system.get("screens") or [],
            tables=system.get("data_model") or [],
            dependencies=dependencies,
            entry_point=system.get("entry_point"),
            texts=texts,
            tree_texts=tree_texts,
            owner_facts=facts,
            project=project,
        )
        row["business_impact"] = impact
        row["impact"] = impact["level"]
        row["needs"] = impact["needs"]
        row["priority"] = priority_band(
            severity=str(row.get("severity", "")),
            likelihood=str(row.get("likelihood", "")),
            category=str(row.get("category", "")),
            impact_level=impact["level"],
        )
        row["justification"] = justification(
            priority=row["priority"],
            severity=str(row.get("severity", "")),
            likelihood=str(row.get("likelihood", "")),
            category=str(row.get("category", "")),
            impact_level=impact["level"],
            finding_count=len(row.get("finding_ids") or []),
            impact_status=str(impact.get("level_status") or ""),
        )

    rows.sort(
        key=lambda row: (
            -BAND_ORDER.get(str(row.get("priority")), 0),
            -SEVERITY_ORDER.get(str(row.get("severity")), 0),
            str(row.get("title", "")),
        )
    )
    for position, row in enumerate(rows, start=1):
        row["id"] = f"R-{position:03d}"

    for row in rows:
        for item in row.get("evidence") or []:
            if not isinstance(item, dict) or not item.get("file"):
                continue
            if not str(item.get("excerpt") or "").strip():
                item["excerpt"] = line_excerpt(
                    texts or {}, str(item["file"]), item.get("line")
                )

    return findings, rows, finding_index


def owner_facts(rows: list[dict[str, Any]]) -> list[str]:
    """The facts only the owner can supply, one line each, deduplicated."""

    seen: list[str] = []
    for row in rows:
        for need in row.get("needs") or []:
            if need not in seen:
                seen.append(need)
    return seen

LIKELIHOOD_ORDER = {"confirmed": 4, "likely": 3, "possible": 2, "unlikely": 1}

# How strongly the evidence supports the claim that the code runs. Likelihood of
# materialising can never be stronger than this, however the rule was written.
_EVIDENCE_CAP = {
    "observed": "confirmed",
    # The startup path runs on every launch: the code is reached without the
    # user doing anything, which is the strongest static evidence there is.
    "startup": "confirmed",
    # A screen call runs only if that screen is opened.
    "screen": "likely",
    "": "possible",
}


def evidence_likelihood(rows: list[Mapping[str, Any]]) -> tuple[str, str]:
    """The strongest likelihood the evidence allows, and why."""

    if not rows:
        return "possible", "no finding carries this risk, so nothing supports it"
    best = ""
    for row in rows:
        kind = str(row.get("execution_kind") or "")
        if kind == "observed":
            best = "observed"
            break
        if kind in {"startup", "screen"} and best != "observed":
            best = kind
    cap = _EVIDENCE_CAP.get(best, "possible")
    if best == "observed":
        reason = "an execution trace records this code running"
    elif best == "startup":
        reason = (
            "the code is on the startup path, so it runs when the system starts; "
            "no trace was needed to establish that, and none was supplied"
        )
    elif best == "screen":
        reason = (
            "a screen can call this code, but nothing observed it running, and "
            "the screen has to be opened"
        )
    else:
        reason = (
            "no execution evidence: the code is linked at most, and no path from "
            "an entry point was shown"
        )
    return cap, reason


def apply_evidence_likelihood(
    risk_rows: list[dict[str, Any]], probability_view: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Cap each risk's likelihood at what the evidence supports, then re-band it.

    A rule may say a condition is present; that is presence, not likelihood of
    materialising. Likelihood comes from the execution evidence, so a risk whose
    code has never been shown to run cannot be reported as confirmed.
    """

    by_id = {
        str(row.get("finding_id")): row
        for row in probability_view.get("items") or []
    }
    for row in risk_rows:
        rows = [
            by_id[finding_id]
            for finding_id in row.get("finding_ids") or []
            if finding_id in by_id
        ]
        cap, reason = evidence_likelihood(rows)
        stated = str(row.get("likelihood") or "possible").lower()
        effective = (
            stated
            if LIKELIHOOD_ORDER.get(stated, 0) <= LIKELIHOOD_ORDER.get(cap, 0)
            else cap
        )
        row["presence_likelihood"] = stated
        row["likelihood"] = effective
        if effective == cap and stated != cap:
            # The rule claimed more than the evidence supports; the cap is why
            # this value, and not the stated one, is in the report.
            basis = reason
        elif effective == stated and stated != cap:
            basis = (
                f"stated as {stated} by the rule; the evidence allows up to "
                f"{cap}, so nothing was reduced: {reason}"
            )
        else:
            basis = f"stated as {stated} by the rule, which the evidence allows: " + reason
        row["likelihood_basis"] = basis
        row["priority"] = priority_band(
            severity=str(row.get("severity", "")),
            likelihood=effective,
            category=str(row.get("category", "")),
            impact_level=str((row.get("business_impact") or {}).get("level") or "high"),
        )
        row["justification"] = justification(
            priority=row["priority"],
            severity=str(row.get("severity", "")),
            likelihood=effective,
            category=str(row.get("category", "")),
            impact_level=str((row.get("business_impact") or {}).get("level") or "high"),
            finding_count=len(row.get("finding_ids") or []),
            impact_status=str(
                (row.get("business_impact") or {}).get("level_status") or ""
            ),
        )
    risk_rows.sort(
        key=lambda row: (
            -BAND_ORDER.get(str(row.get("priority")), 0),
            -SEVERITY_ORDER.get(str(row.get("severity")), 0),
            str(row.get("title")),
        )
    )
    return risk_rows
