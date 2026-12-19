from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from blackbox.models import CompatibilityFinding, Evidence
from blackbox.reader import excerpt_at, line_number

# Languages the rule set is written and tested for. Every other analysed
# language only gets the language-agnostic signatures below, which is why a
# zero count for those languages is reported as limited rule coverage instead
# of being presented as a clean compatibility result.
VB6_LANGUAGES = frozenset(
    {
        "Visual Basic 6 Project",
        "Visual Basic 6 Module",
        "Visual Basic 6 Form",
        "Visual Basic Class",
        "Visual Basic 6 Control",
    }
)

TARGETED_LANGUAGES = VB6_LANGUAGES

RULE_COVERAGE_NOTE = (
    "Compatibility rules are written for Visual Basic 6 source, forms and "
    "project files. Every other language is only checked by the "
    "language-agnostic signatures (ADO/COM, 32-bit assumptions, legacy "
    "encodings, older .NET targets). A zero count for a language listed under "
    "limited or uncovered is a gap in the rule set, not evidence that the code "
    "is compatible."
)


@dataclass(frozen=True)
class Signal:
    """One compatibility signature.

    ``family`` scopes a rule to the languages it was written for. ``"any"``
    means the signature is meaningful in any text file. ``collapse`` keeps one
    finding per file for signatures that repeat on almost every line of a real
    VB6 project, with the first occurrence's line and a total count, instead of
    one row per occurrence.
    """

    pattern: str
    title: str
    technology: str
    severity: str
    consequence: str
    recommendation: str
    family: str = "any"
    collapse: bool = False


SIGNALS: tuple[Signal, ...] = (
    # --- language-agnostic signatures ---
    Signal(
        r"(?i)(?:CreateObject\s*\(\s*[\"']ADODB\.|New\s+ADODB\.\w+)",
        "Classic ADO database access",
        "Windows COM/ADO",
        "high",
        "The application may depend on installed COM components and old providers.",
        "Inventory providers and test supported 64-bit database drivers.",
    ),
    Signal(
        r"(?i)\bVB6\.OLB\b|\bMSVBVM60\b",
        "Visual Basic 6 runtime dependency",
        "VB6 Runtime",
        "high",
        "Deployment may depend on the unsupported VB6 development ecosystem.",
        "Record runtime files, COM registrations and installer behaviour.",
    ),
    Signal(
        r"(?i)\bBDE\b|\bBorland Database Engine\b",
        "Borland Database Engine dependency",
        "Delphi BDE",
        "high",
        "Modern Windows and 64-bit environments can present compatibility problems.",
        "Map BDE aliases and plan migration to a supported database layer.",
    ),
    Signal(
        r"(?i)\b32-bit\b|\bWin32\b|\bx86\b",
        "Explicit 32-bit assumption",
        "Windows 32-bit",
        "medium",
        "The application may not run correctly as a native 64-bit process.",
        "Identify COM, drivers, native libraries and pointer-size assumptions.",
    ),
    Signal(
        r"(?i)\bISO-8859-1\b|\bWindows-1252\b|\bCP1256\b",
        "Legacy character encoding",
        "Text encoding",
        "medium",
        "Migration may alter Arabic or international text.",
        "Create encoding fixtures and compare converted data byte-by-byte.",
    ),
    Signal(
        r"(?i)<targetFramework[^>]*version=[\"']v?([1-4]\.[0-9.]+)",
        "Older .NET Framework target",
        ".NET Framework",
        "high",
        "Framework and dependency upgrades may be required on current systems.",
        "Run compatibility assessment before targeting current .NET.",
    ),
    Signal(
        r"(?i)\bActiveXObject\b|\bCreateObject\b|\bGetObject\b",
        "COM or ActiveX dependency",
        "COM/ActiveX",
        "high",
        "The dependency may require Windows, registration and 32-bit compatibility.",
        "Identify ProgIDs, CLSIDs, installers and replacement options.",
    ),
    # --- Visual Basic 6 signatures ---
    Signal(
        r"(?i)\bProvider\s*=\s*(?:SQLOLEDB|MSOLEDBSQL|SQLNCLI\d*|MSDAORA|MSDASQL|Microsoft\.Jet\.OLEDB)",
        "Legacy OLEDB provider in a connection string",
        "Windows COM/ADO",
        "high",
        "The provider ships with old Windows data-access stacks and may not exist or be supported on the target platform.",
        "Record every provider string and confirm a supported driver for the target runtime.",
        family="vb6",
        collapse=True,
    ),
    Signal(
        r"(?i)\bApp\.(?:Path|ExeName)\b",
        "App.Path / App.ExeName relative file IO",
        "VB6 Runtime",
        "medium",
        "File locations are resolved relative to the executable, which breaks when the deployment layout changes.",
        "Map every App.Path target and make the location configurable.",
        family="vb6",
        collapse=True,
    ),
    Signal(
        r"(?i)\bEnviron\$?\s*\(",
        "Environment variable read (Environ$)",
        "Windows environment",
        "low",
        "Behaviour depends on the logged-in Windows user's environment rather than explicit configuration.",
        "Replace machine- or user-specific environment reads with explicit configuration.",
        family="vb6",
        collapse=True,
    ),
    Signal(
        r"(?i)\bOn\s+Error\s+Resume\s+Next\b",
        "Error suppression (On Error Resume Next)",
        "VB6 error handling",
        "medium",
        "Failures continue silently, so a migration cannot tell a working path from a swallowed error.",
        "Convert each suppressed region into explicit error handling with a captured baseline.",
        family="vb6",
        collapse=True,
    ),
    Signal(
        r"(?i)\bDeclare\s+(?:PtrSafe\s+)?(?:Function|Sub)\b[^\n]*?\bLib\s+[\"'][^\"']+[\"']",
        "Win32 API declaration (Declare Function)",
        "Windows API",
        "high",
        "Calls into system DLLs depend on calling convention, pointer size and API availability on the target platform.",
        "Inventory each declaration, its library and its call sites before migration.",
        family="vb6",
        collapse=True,
    ),
    Signal(
        r"(?i)\bAs\s+ADODB\.Recordset\b",
        "Classic ADO recordset usage",
        "Windows COM/ADO",
        "high",
        "Recordsets are COM objects with cursor and locking behaviour that a modern data layer does not reproduce by default.",
        "Replace recordset usage with an explicit data-access layer and compare results.",
        family="vb6",
        collapse=True,
    ),
    Signal(
        r"(?i)\b(?:adOpenKeyset|adOpenDynamic|adOpenStatic|adOpenForwardOnly|adLockOptimistic|adLockBatchOptimistic|adLockPessimistic)\b",
        "ADO cursor and locking constants",
        "Windows COM/ADO",
        "medium",
        "Cursor and locking modes carry concurrency behaviour that is easy to lose in a rewrite.",
        "Record the cursor and lock mode of every query and reproduce it deliberately.",
        family="vb6",
        collapse=True,
    ),
    Signal(
        r"(?i)\bSet\s+\w+\s*=\s*New\s+(?!(?:ADODB|Collection)\b)[A-Za-z_]\w*(?:\.\w+)?",
        "COM object instantiation (Set ... = New ...)",
        "COM/ActiveX",
        "high",
        "Objects are created from COM classes that must be registered and available on the target machine.",
        "List each instantiated class and its registration and bitness requirements.",
        family="vb6",
        collapse=True,
    ),
)

# Languages whose file format is itself a compatibility fact. Applied from the
# detected language rather than a text pattern, with the first line as evidence.
FORMAT_SIGNALS: dict[str, tuple[str, str, str, str, str]] = {
    "Visual Basic 6 Form": (
        "VB6 form definition (.frm)",
        "VB6 Forms",
        "high",
        "Form layout, the control tree and event wiring live in the VB6 form format and cannot be consumed by a modern UI stack as-is.",
        "Inventory controls and event handlers per form before choosing a UI target.",
    ),
    "Visual Basic 6 Project": (
        "VB6 project file (.vbp)",
        "VB6 Project",
        "high",
        "Build type, references and component registration live in the .vbp; the project cannot be built outside the VB6 IDE.",
        "Capture references, components and build settings from the .vbp before migration.",
    ),
}


def _applies(signal: Signal, language: str) -> bool:
    if signal.family == "any":
        return True
    if signal.family == "vb6":
        return language in VB6_LANGUAGES
    return False


def _first_line(text: str, limit: int = 180) -> str:
    for line in text.splitlines():
        stripped = " ".join(line.strip().split())
        if stripped:
            return stripped[:limit]
    return ""


def _finding(
    signal: Signal,
    relative_path: str,
    text: str,
    match: re.Match[str],
    occurrences: int,
    method: str,
) -> CompatibilityFinding:
    return CompatibilityFinding(
        title=signal.title,
        technology=signal.technology,
        severity=signal.severity,
        confidence=0.82,
        consequence=signal.consequence,
        recommendation=signal.recommendation,
        evidence=Evidence(
            file=relative_path,
            line=line_number(text, match.start()),
            excerpt=excerpt_at(text, match.start()),
            method=method,
        ),
        occurrences=occurrences,
    )


def analyse_compatibility(
    relative_path: str,
    language: str,
    text: str,
) -> list[CompatibilityFinding]:
    findings: list[CompatibilityFinding] = []

    format_signal = FORMAT_SIGNALS.get(language)
    if format_signal is not None:
        title, technology, severity, consequence, recommendation = format_signal
        findings.append(
            CompatibilityFinding(
                title=title,
                technology=technology,
                severity=severity,
                confidence=1.0,
                consequence=consequence,
                recommendation=recommendation,
                evidence=Evidence(
                    file=relative_path,
                    line=1,
                    excerpt=_first_line(text),
                    method="file format",
                ),
            )
        )

    for signal in SIGNALS:
        if not _applies(signal, language):
            continue

        matches = list(re.finditer(signal.pattern, text))
        if not matches:
            continue

        if signal.collapse:
            findings.append(
                _finding(
                    signal,
                    relative_path,
                    text,
                    matches[0],
                    occurrences=len(matches),
                    method="compatibility signature",
                )
            )
            continue

        for match in matches:
            findings.append(
                _finding(
                    signal,
                    relative_path,
                    text,
                    match,
                    occurrences=1,
                    method="compatibility signature",
                )
            )

    return findings


def _entries(counts: Mapping[str, int]) -> list[dict[str, Any]]:
    return [
        {"language": language, "files": count}
        for language, count in sorted(counts.items())
        if count
    ]


def rule_coverage(
    analysed_languages: Mapping[str, int] | Counter[str],
    unanalysed_languages: Mapping[str, int] | Counter[str],
) -> dict[str, Any]:
    """State which detected languages the compatibility rules actually cover."""

    targeted: list[dict[str, Any]] = []
    limited: list[dict[str, Any]] = []

    for entry in _entries(analysed_languages):
        if entry["language"] in TARGETED_LANGUAGES:
            targeted.append(entry)
        else:
            limited.append(entry)

    return {
        "targeted": targeted,
        "limited": limited,
        "uncovered": _entries(unanalysed_languages),
        "note": RULE_COVERAGE_NOTE,
    }


def coverage_summary(coverage: Mapping[str, Any] | None) -> dict[str, int]:
    """File counts per coverage level, for the report summary and the CLI."""

    coverage = coverage or {}
    return {
        "targeted_files": sum(item["files"] for item in coverage.get("targeted", [])),
        "limited_files": sum(item["files"] for item in coverage.get("limited", [])),
        "uncovered_files": sum(item["files"] for item in coverage.get("uncovered", [])),
    }
