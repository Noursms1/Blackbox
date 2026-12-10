from __future__ import annotations

import re

from blackbox.models import CompatibilityFinding, Evidence
from blackbox.reader import excerpt_at, line_number

SIGNALS = [
    (
        r"(?i)\bCreateObject\s*\(\s*[\"']ADODB\.",
        "Classic ADO database access",
        "Windows COM/ADO",
        "high",
        "The application may depend on installed COM components and old providers.",
        "Inventory providers and test supported 64-bit database drivers.",
    ),
    (
        r"(?i)\bVB6\.OLB\b|\bMSVBVM60\b",
        "Visual Basic 6 runtime dependency",
        "VB6 Runtime",
        "high",
        "Deployment may depend on the unsupported VB6 development ecosystem.",
        "Record runtime files, COM registrations and installer behaviour.",
    ),
    (
        r"(?i)\bBDE\b|\bBorland Database Engine\b",
        "Borland Database Engine dependency",
        "Delphi BDE",
        "high",
        "Modern Windows and 64-bit environments can present compatibility problems.",
        "Map BDE aliases and plan migration to a supported database layer.",
    ),
    (
        r"(?i)\b32-bit\b|\bWin32\b|\bx86\b",
        "Explicit 32-bit assumption",
        "Windows 32-bit",
        "medium",
        "The application may not run correctly as a native 64-bit process.",
        "Identify COM, drivers, native libraries and pointer-size assumptions.",
    ),
    (
        r"(?i)\bISO-8859-1\b|\bWindows-1252\b|\bCP1256\b",
        "Legacy character encoding",
        "Text encoding",
        "medium",
        "Migration may alter Arabic or international text.",
        "Create encoding fixtures and compare converted data byte-by-byte.",
    ),
    (
        r"(?i)<targetFramework[^>]*version=[\"']v?([1-4]\.[0-9.]+)",
        "Older .NET Framework target",
        ".NET Framework",
        "high",
        "Framework and dependency upgrades may be required on current systems.",
        "Run compatibility assessment before targeting current .NET.",
    ),
    (
        r"(?i)\bActiveXObject\b|\bCreateObject\b|\bGetObject\b",
        "COM or ActiveX dependency",
        "COM/ActiveX",
        "high",
        "The dependency may require Windows, registration and 32-bit compatibility.",
        "Identify ProgIDs, CLSIDs, installers and replacement options.",
    ),
]

def analyse_compatibility(
    relative_path: str,
    language: str,
    text: str,
) -> list[CompatibilityFinding]:
    findings: list[CompatibilityFinding] = []

    for pattern, title, technology, severity, consequence, recommendation in SIGNALS:
        for match in re.finditer(pattern, text):
            findings.append(
                CompatibilityFinding(
                    title=title,
                    technology=technology,
                    severity=severity,
                    confidence=0.82,
                    consequence=consequence,
                    recommendation=recommendation,
                    evidence=Evidence(
                        file=relative_path,
                        line=line_number(text, match.start()),
                        excerpt=excerpt_at(text, match.start()),
                        method="compatibility signature",
                    ),
                )
            )

    return findings
