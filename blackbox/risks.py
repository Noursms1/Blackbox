from __future__ import annotations

from collections import Counter

from blackbox.models import CompatibilityFinding, Dependency, FileRecord, Risk
from blackbox.redact import SECRET_OWNER_ACTION

def assess_risks(
    files: list[FileRecord],
    dependencies: list[Dependency],
    compatibility: list[CompatibilityFinding],
    unreadable: list[dict[str, str]],
    secrets: list[dict[str, object]] | None = None,
    quality: list[dict[str, object]] | None = None,
) -> list[Risk]:
    risks: list[Risk] = []
    legacy_files = [item for item in files if item.legacy]
    unknown_files = [item for item in files if item.language == "Unknown"]
    binary_legacy = [item for item in files if item.legacy and item.binary]

    if legacy_files:
        technologies = Counter(item.language for item in legacy_files)
        risks.append(
            Risk(
                title="Legacy technology footprint",
                severity="high",
                likelihood="confirmed",
                confidence=1.0,
                consequence="Runtime, compiler and specialist-maintenance constraints may affect continuity.",
                recommendation="Baseline every legacy runtime and prioritise evidence extraction before change.",
                affected_components=[item.path for item in legacy_files[:100]],
                evidence=[
                    {"technology": name, "files": count}
                    for name, count in technologies.most_common()
                ],
            )
        )

    if binary_legacy:
        risks.append(
            Risk(
                title="Opaque proprietary or binary legacy artefacts",
                severity="high",
                likelihood="confirmed",
                confidence=1.0,
                consequence="Source-level business logic may be inaccessible without vendor tools or export steps.",
                recommendation="Obtain authorised text/XML exports and preserve hashes of original artefacts.",
                affected_components=[item.path for item in binary_legacy[:100]],
                evidence=[{"binary_legacy_files": len(binary_legacy)}],
                impact="high",
                category="compatibility",
            )
        )

    if unreadable:
        risks.append(
            Risk(
                title="Unreadable source files",
                severity="medium",
                likelihood="confirmed",
                confidence=1.0,
                consequence="The inventory and dependency graph may be incomplete.",
                recommendation="Check permissions, corruption, encryption and character encoding.",
                affected_components=[item["path"] for item in unreadable[:100]],
                evidence=unreadable[:20],
                impact="medium",
                category="evidence",
            )
        )

    if unknown_files:
        ratio = len(unknown_files) / max(len(files), 1)
        severity = "high" if ratio >= 0.25 else "medium"
        risks.append(
            Risk(
                title="Unclassified project artefacts",
                severity=severity,
                likelihood="confirmed",
                confidence=1.0,
                consequence="Generated code or proprietary formats may be missing from deeper analysis.",
                recommendation="Review extensions and add adapters for relevant proprietary formats.",
                affected_components=[item.path for item in unknown_files[:100]],
                evidence=[
                    {
                        "unknown_files": len(unknown_files),
                        "total_files": len(files),
                        "ratio": round(ratio, 3),
                    }
                ],
            )
        )

    if secrets:
        affected = sorted(
            {
                str(item.get("file", ""))
                for item in secrets
                if item.get("file")
            }
        )
        risks.append(
            Risk(
                title="Hardcoded credential in source",
                severity="high",
                likelihood="confirmed",
                confidence=1.0,
                consequence=(
                    "The value is readable by anyone with repository or report "
                    "access, and rotating it needs a code change and a redeploy."
                ),
                recommendation=(
                    "Remove the value from source, rotate the credential, and "
                    "load it from configuration or a secret store."
                ),
                affected_components=affected[:100],
                evidence=[
                    {
                        "file": item.get("file"),
                        "line": item.get("line"),
                        "excerpt": item.get("excerpt"),
                    }
                    for item in secrets[:50]
                ],
                impact="high",
                category="secret",
                owner_action=SECRET_OWNER_ACTION,
            )
        )

    if quality:
        grouped: dict[str, list[dict[str, object]]] = {}
        for item in quality:
            grouped.setdefault(str(item["title"]), []).append(item)

        for title in sorted(grouped):
            items = grouped[title]
            first = items[0]
            risks.append(
                Risk(
                    title=title,
                    severity=str(first["severity"]),
                    likelihood=str(first["likelihood"]),
                    confidence=float(first["confidence"]),
                    consequence=str(first["consequence"]),
                    recommendation=str(first["recommendation"]),
                    affected_components=sorted(
                        {str(item["file"]) for item in items}
                    )[:100],
                    evidence=[
                        {
                            "file": item["file"],
                            "line": item["line"],
                            "excerpt": item["excerpt"],
                        }
                        for item in items[:50]
                    ],
                    impact=str(first["impact"]),
                    category=str(first["category"]),
                )
            )

    high_compatibility = [
        finding for finding in compatibility if finding.severity == "high"
    ]

    if high_compatibility:
        risks.append(
            Risk(
                title="High-severity runtime compatibility constraints",
                severity="high",
                likelihood="likely",
                confidence=0.86,
                consequence="The application may fail on current operating systems or deployment architectures.",
                recommendation="Build a compatibility matrix and reproduce the current runtime before migration.",
                affected_components=sorted(
                    {finding.evidence.file for finding in high_compatibility}
                )[:100],
                impact="high",
                category="compatibility",
                evidence=[
                    {
                        "title": finding.title,
                        "file": finding.evidence.file,
                        "line": finding.evidence.line,
                        "excerpt": finding.evidence.excerpt,
                    }
                    for finding in high_compatibility[:50]
                ],
            )
        )

    if len(files) >= 10 and not dependencies:
        risks.append(
            Risk(
                title="No dependencies extracted",
                severity="medium",
                likelihood="possible",
                confidence=0.6,
                consequence="The graph may be incomplete because current adapters do not parse the detected formats.",
                recommendation="Add parser-backed adapters before making architecture decisions.",
                affected_components=[],
                evidence=[{"files_scanned": len(files)}],
                impact="medium",
                category="analysis",
            )
        )

        # Two findings were generated for every project regardless of its content:
    # a restatement of the language inventory, and a file-count of everything
    # the detector did not recognise. Both read as risks without saying anything
    # about the code, and the second listed LICENSE and README as artefacts
    # needing adapters. The underlying facts stay in summary.languages and
    # summary.unknown_files.
    GENERIC_TITLES = {
        "Legacy technology footprint",
        "Unclassified project artefacts",
    }
    kept = [risk for risk in risks if risk.title not in GENERIC_TITLES]

    impact_rank = {"high": 3, "medium": 2, "low": 1}
    severity_rank = {"high": 3, "medium": 2, "low": 1}
    kept.sort(
        key=lambda risk: (
            -impact_rank.get(risk.impact, 0),
            -severity_rank.get(risk.severity, 0),
            risk.title,
        )
    )
    return kept
