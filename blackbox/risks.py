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

    sample = [item for item in secrets if item.get("sample_configuration")]
    if sample:
        # A confirmed placeholder is not an exposed credential. The risk is the
        # pattern: a real value can be dropped into the same constant later.
        # Likelihood measures whether the risk materialises, and nothing shows a
        # real secret replacing this one, so it is stated as unlikely rather than
        # possible. Confidence is confidence in this assessment, which is high
        # because the value itself says it is not real.
        risks.append(
            Risk(
                title="Sample configuration value in source",
                severity="low",
                likelihood="unlikely",
                confidence=1.0,
                consequence=(
                    "The detected value is a confirmed placeholder, not an exposed "
                    "credential. The risk concerns future replacement with a real "
                    "secret without appropriate protection."
                ),
                recommendation=(
                    "Keep real credentials out of source and out of demo "
                    "configuration, so a later edit cannot turn this constant into "
                    "a live secret."
                ),
                affected_components=sorted(
                    {str(item.get("file", "")) for item in sample if item.get("file")}
                )[:100],
                evidence=sample[:20],
                impact="low",
                category="secret-sample",
                owner_action=(
                    "Prevent storing real secrets in demo configuration files. No "
                    "rotation is needed for the placeholder itself."
                ),
            )
        )

    live = [item for item in secrets if not item.get("sample_configuration")]
    if live:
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
                        # Where the same value is used again. A use site is not
                        # a second secret, so it travels with the finding that
                        # holds the literal rather than becoming one.
                        "uses": item.get("uses") or [],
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
                            # The other lines on the path: where the value came
                            # from, where it went, or the later calculation.
                            **(
                                {"trace": item["trace"]}
                                if item.get("trace")
                                else {}
                            ),
                            **(
                                {"claim": item["claim"]}
                                if item.get("claim")
                                else {}
                            ),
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


    # Four compatibility findings had no risk aggregating them, so their business
    # impact, priority and justification were UNKNOWN. Each of these rules earns
    # its place: it names a consequence that follows from the code, and it cites
    # the lines that show it. A finding that no rule can honestly cover stays
    # UNKNOWN rather than being swept into a bucket.
    NAMED_RULES = (
        {
            "finding": "Environment variable read (Environ$)",
            "title": "Configuration read from the process environment",
            "severity": "medium",
            "likelihood": "likely",
            "confidence": 0.72,
            "category": "configuration",
            "consequence": (
                "The value comes from the machine the process runs on. On a "
                "different host, under a service account or inside a container the "
                "variable may be absent or hold a different value, and the code "
                "continues with an empty string instead of failing."
            ),
            "recommendation": (
                "Move the value into explicit configuration and state what happens "
                "when it is missing."
            ),
        },
        {
            "finding": "Error suppression (On Error Resume Next)",
            "title": "Errors suppressed instead of handled",
            "severity": "high",
            "likelihood": "confirmed",
            "confidence": 0.9,
            "category": "integrity",
            "consequence": (
                "A failing statement is skipped and execution continues, so a failed "
                "write or a failed query leaves a state nothing reports. The damage "
                "appears later as wrong data rather than as an error."
            ),
            "recommendation": (
                "Replace the suppression with handling that fails at the point of "
                "failure, and audit every statement currently under it."
            ),
        },
        {
            "finding": "ADO cursor and locking constants",
            "title": "Cursor and locking modes pinned to the old provider",
            "severity": "medium",
            "likelihood": "likely",
            "confidence": 0.7,
            "category": "integrity",
            "consequence": (
                "Cursor and lock types are provider-specific. On another provider "
                "the same constants can mean a different level of concurrency, so "
                "two users can overwrite each other's rows where the old provider "
                "serialised them."
            ),
            "recommendation": (
                "Re-verify each cursor and lock choice against the target provider "
                "and test concurrent writes before migration."
            ),
        },
        {
            "finding": "App.Path / App.ExeName relative file IO",
            "title": "File locations derived from where the executable was started",
            "severity": "medium",
            "likelihood": "likely",
            "confidence": 0.74,
            "category": "integrity",
            "consequence": (
                "App.Path is the directory the executable was started from. Under a "
                "service, a shortcut, a mapped drive or a new deployment layout it "
                "resolves somewhere else, so a read or write lands in a directory "
                "that may not exist or may not be writable."
            ),
            "recommendation": (
                "Resolve the directory explicitly and make it configurable, with a "
                "stated failure when it is not writable."
            ),
        },
    )

    for rule in NAMED_RULES:
        matches = [
            finding for finding in compatibility if finding.title == rule["finding"]
        ]
        if not matches:
            continue
        risks.append(
            Risk(
                title=str(rule["title"]),
                severity=str(rule["severity"]),
                likelihood=str(rule["likelihood"]),
                confidence=float(rule["confidence"]),
                consequence=str(rule["consequence"]),
                recommendation=str(rule["recommendation"]),
                affected_components=sorted(
                    {finding.evidence.file for finding in matches}
                )[:100],
                impact=str(rule["severity"]),
                category=str(rule["category"]),
                evidence=[
                    {
                        "title": finding.title,
                        "file": finding.evidence.file,
                        "line": finding.evidence.line,
                        "excerpt": finding.evidence.excerpt,
                    }
                    for finding in matches[:50]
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
