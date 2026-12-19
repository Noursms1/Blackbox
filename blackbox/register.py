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
) -> str:
    """One line naming the factors that produced the band, with their values."""

    severity = severity.lower()
    likelihood = likelihood.lower()
    category = category.lower()
    findings = f"{finding_count} finding" + ("" if finding_count == 1 else "s")
    factors = (
        f"severity {severity}, likelihood {likelihood}, "
        f"business impact {impact_level}, category {category}, {findings}"
    )

    if priority == "critical":
        return (
            f"Critical: {factors} - critical needs all four conditions, and all "
            "four hold."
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
