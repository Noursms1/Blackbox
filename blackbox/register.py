from __future__ import annotations

from typing import Any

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


def build_register(
    *,
    compatibility: list[CompatibilityFinding],
    risks: list[Risk],
    system: dict[str, Any] | None = None,
    dependencies: list[Dependency] | None = None,
    texts: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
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

    rows = serialise(risks)
    for row in rows:
        linked = [
            by_key[(item["title"], item["file"], item["line"])]["id"]
            for item in row.get("evidence") or []
            if isinstance(item, dict)
            and (item.get("title"), item.get("file"), item.get("line")) in by_key
        ]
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

    rows.sort(
        key=lambda row: (
            -BAND_ORDER.get(str(row.get("priority")), 0),
            -SEVERITY_ORDER.get(str(row.get("severity")), 0),
            str(row.get("title", "")),
        )
    )
    for index, row in enumerate(rows, start=1):
        row["id"] = f"R-{index:03d}"

    return findings, rows


def owner_facts(rows: list[dict[str, Any]]) -> list[str]:
    """The facts only the owner can supply, one line each, deduplicated."""

    seen: list[str] = []
    for row in rows:
        for need in row.get("needs") or []:
            if need not in seen:
                seen.append(need)
    return seen
