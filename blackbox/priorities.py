from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping

from blackbox.scoring import (
    centrality_for,
    exposure_for,
    has_executable_content,
    priority_score,
)
from blackbox.ledger.mapping import map_compatibility_finding
from blackbox.ledger.reasons import get_reason_def
from blackbox.models import CompatibilityFinding, Dependency, FileRecord

METHOD = (
    "Ranked with the ledger's formula: score = severity x exposure x "
    "centrality x confidence. Severity comes from the finding's reason code, "
    "exposure from the file's language and category, centrality from inbound "
    "dependency edges, confidence from the finding. This ranks compatibility "
    "findings; scan and ledger mode also rank secrets and injection findings."
)


def _code_tier(path: str, executable: Mapping[str, bool]) -> int:
    """0 for a file that can run, 1 for one that cannot.

    The tier leads every sort key. A documentation, configuration or data file
    is listed after the code whatever its score, because a score built out of
    reachability is not comparable to one from a file that cannot be reached at
    all: a README that mentions a credential is worth reporting and is not worth
    reading first. A path the map does not know keeps the code tier, so a
    caller that passes no file records changes nothing.
    """

    return 0 if executable.get(path, True) else 1


def rank_compatibility_findings(
    compatibility: Iterable[CompatibilityFinding],
    files: Iterable[FileRecord],
    dependencies: Iterable[Dependency],
) -> dict[str, Any]:
    """Rank compatibility findings the same way the ledger ranks its items."""

    file_list = list(files)
    by_path = {record.path: record for record in file_list}
    in_degree = Counter(
        dependency.target
        for dependency in dependencies
        if dependency.target in by_path
    )
    in_degree_map = dict(in_degree)

    executable = {
        record.path: has_executable_content(record.language, record.category)
        for record in file_list
    }

    items: list[dict[str, Any]] = []

    for finding in compatibility:
        reason = map_compatibility_finding({"title": finding.title})
        if reason is None:
            continue

        record = by_path.get(finding.evidence.file)
        language = record.language if record else "Unknown"
        category = record.category if record else "unknown"

        severity = get_reason_def(reason).default_severity
        exposure = exposure_for(language, category)
        centrality = centrality_for(finding.evidence.file, in_degree_map)
        score = priority_score(severity, exposure, centrality, finding.confidence)

        items.append(
            {
                "score": score,
                "file": finding.evidence.file,
                "line": finding.evidence.line,
                "finding": finding.title,
                "severity": finding.severity,
                "severity_value": severity,
                "exposure": exposure,
                "centrality": centrality,
                "confidence": finding.confidence,
                "reason_code": reason.value,
                "occurrences": finding.occurrences,
            }
        )

    items.sort(
        key=lambda item: (
            _code_tier(item["file"], executable),
            -item["score"],
            item["file"].lower(),
            item["line"] or 0,
            item["finding"],
        )
    )

    for rank, item in enumerate(items, start=1):
        item["rank"] = rank

    files_view: list[dict[str, Any]] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        grouped.setdefault(item["file"], []).append(item)

    for path, group in grouped.items():
        worst = group[0]
        files_view.append(
            {
                "score": worst["score"],
                "file": path,
                "findings": len(group),
                "worst_finding": worst["finding"],
                "worst_line": worst["line"],
                "reason_code": worst["reason_code"],
            }
        )

    files_view.sort(
        key=lambda item: (
            _code_tier(item["file"], executable),
            -item["score"],
            item["file"].lower(),
        )
    )

    for rank, item in enumerate(files_view, start=1):
        item["rank"] = rank

    return {
        "method": METHOD,
        "scored_findings": len(items),
        "items": items,
        "files": files_view,
    }


BAND_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1, "unranked": 0}

UNIFIED_METHOD = (
    "One ordering, used by the findings table, the risk register and this list: "
    "the priority band of the risk that carries the finding, then the proposed "
    "score, then the finding id. A finding that no risk carries is listed as "
    "unranked rather than dropped, so the list is never empty while a risk "
    "exists. The score is severity x exposure x centrality x the probability of "
    "execution."
)


def rank_all_findings(
    *,
    findings: Iterable[Mapping[str, Any]],
    probability_view: Mapping[str, Any],
    risks: Iterable[Mapping[str, Any]],
    files: Iterable[FileRecord] | None = None,
) -> dict[str, Any]:
    """Every finding, in the one order the report uses everywhere."""

    executable = {
        record.path: has_executable_content(record.language, record.category)
        for record in (files or [])
    }
    rows = {
        str(row.get("finding_id")): row
        for row in probability_view.get("items") or []
    }
    risk_by_finding: dict[str, Mapping[str, Any]] = {}
    for risk in risks:
        for finding_id in risk.get("finding_ids") or []:
            risk_by_finding[str(finding_id)] = risk

    items: list[dict[str, Any]] = []
    for finding in findings:
        finding_id = str(finding.get("id"))
        row = rows.get(finding_id) or {}
        risk = risk_by_finding.get(finding_id)
        band = str((risk or {}).get("priority") or "unranked")
        score = row.get("proposed_score")
        items.append(
            {
                "id": finding_id,
                "rank": 0,
                "band": band,
                "score": score,
                "finding": finding.get("title"),
                "file": finding.get("file"),
                "line": finding.get("line"),
                "severity": finding.get("severity"),
                "risk_id": (risk or {}).get("id"),
                "probability": row.get("probability"),
                "claim": row.get("claim"),
            }
        )

    items.sort(
        key=lambda item: (
            _code_tier(str(item["file"]), executable),
            -BAND_ORDER.get(str(item["band"]), 0),
            -(float(item["score"]) if item["score"] is not None else -1.0),
            str(item["id"]),
        )
    )
    for rank, item in enumerate(items, start=1):
        item["rank"] = rank

    files_view: list[dict[str, Any]] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        grouped.setdefault(str(item["file"]), []).append(item)
    for path, group in grouped.items():
        worst = group[0]
        files_view.append(
            {
                "score": worst["score"],
                "file": path,
                "band": worst["band"],
                "findings": len(group),
                "worst_finding": worst["finding"],
                "worst_line": worst["line"],
                "id": worst["id"],
            }
        )
    files_view.sort(
        key=lambda item: (
            _code_tier(str(item["file"]), executable),
            -BAND_ORDER.get(str(item["band"]), 0),
            -(float(item["score"]) if item["score"] is not None else -1.0),
            str(item["file"]).lower(),
        )
    )
    for rank, item in enumerate(files_view, start=1):
        item["rank"] = rank

    return {
        "method": UNIFIED_METHOD,
        "scored_findings": len(items),
        "items": items,
        "files": files_view,
    }
