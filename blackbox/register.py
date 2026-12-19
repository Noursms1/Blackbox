from __future__ import annotations

from typing import Any

from blackbox.models import CompatibilityFinding, Risk, serialise

SEVERITY_ORDER = {"high": 3, "medium": 2, "low": 1}


def build_register(
    *,
    compatibility: list[CompatibilityFinding],
    risks: list[Risk],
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

    rows.sort(
        key=lambda row: (
            -SEVERITY_ORDER.get(str(row.get("severity")), 0),
            str(row.get("title", "")),
        )
    )
    for index, row in enumerate(rows, start=1):
        row["id"] = f"R-{index:03d}"

    return findings, rows
