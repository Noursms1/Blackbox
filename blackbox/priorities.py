from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping

from blackbox.scoring import centrality_for, exposure_for, priority_score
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

    files_view.sort(key=lambda item: (-item["score"], item["file"].lower()))

    for rank, item in enumerate(files_view, start=1):
        item["rank"] = rank

    return {
        "method": METHOD,
        "scored_findings": len(items),
        "items": items,
        "files": files_view,
    }
