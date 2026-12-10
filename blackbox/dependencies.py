from __future__ import annotations

import re
from pathlib import Path

from blackbox.models import Dependency, Evidence
from blackbox.reader import excerpt_at, line_number

PATTERNS: dict[str, list[tuple[str, str]]] = {
    "Python": [
        (r"(?m)^\s*import\s+([A-Za-z_][\w.]*)", "import"),
        (r"(?m)^\s*from\s+([A-Za-z_][\w.]*)\s+import", "import"),
    ],
    "JavaScript": [
        (r"""from\s+["']([^"']+)["']""", "module-import"),
        (r"""require\s*\(\s*["']([^"']+)["']\s*\)""", "module-import"),
    ],
    "JavaScript JSX": [
        (r"""from\s+["']([^"']+)["']""", "module-import"),
        (r"""require\s*\(\s*["']([^"']+)["']\s*\)""", "module-import"),
    ],
    "TypeScript": [
        (r"""from\s+["']([^"']+)["']""", "module-import"),
    ],
    "TypeScript TSX": [
        (r"""from\s+["']([^"']+)["']""", "module-import"),
    ],
    "C#": [
        (r"(?m)^\s*using\s+([\w.]+)\s*;", "namespace"),
    ],
    "Java": [
        (r"(?m)^\s*import\s+([\w.*]+)\s*;", "package"),
    ],
    "PHP": [
        (r"""(?i)\b(?:require|include)(?:_once)?\s*\(?\s*["']([^"']+)["']""",
         "include"),
        (r"(?im)^\s*use\s+([\w\\]+)", "namespace"),
    ],
    "Classic ASP": [
        (r"""(?i)<!--\s*#include\s+(?:file|virtual)\s*=\s*["']([^"']+)["']\s*-->""",
         "include"),
    ],
    "Classic ASP Application": [
        (r"""(?i)<!--\s*#include\s+(?:file|virtual)\s*=\s*["']([^"']+)["']\s*-->""",
         "include"),
    ],
    "Delphi / Object Pascal": [
        (r"(?is)\buses\s+([^;]+);", "unit"),
    ],
    "Delphi Project": [
        (r"(?is)\buses\s+([^;]+);", "unit"),
    ],
    "Visual Basic 6 Project": [
        (r"(?im)^(?:Form|Module|Class|UserControl)=(.+)$", "project-item"),
        (r"(?im)^Reference=.+#([^#\r\n]+)$", "com-reference"),
    ],
    "Visual Basic 6 Module": [
        (r"(?i)\bDeclare\s+(?:Function|Sub)\s+(\w+)", "external-call"),
    ],
    "Visual Basic 6 Form": [
        (r"(?i)\bDeclare\s+(?:Function|Sub)\s+(\w+)", "external-call"),
    ],
    "COBOL": [
        (r"(?im)^\s*COPY\s+([A-Z0-9_-]+)", "copybook"),
        (r"""(?im)^\s*CALL\s+["']?([A-Z0-9_-]+)""", "program-call"),
    ],
    "COBOL Copybook": [],
    "Oracle PL/SQL Package Body": [
        (r"(?i)\b(?:FROM|JOIN)\s+([\w.$#]+)", "database-object"),
        (r"(?i)\bEXECUTE\s+IMMEDIATE\s+['\"]([^'\"]+)", "dynamic-sql"),
    ],
    "Oracle PL/SQL": [
        (r"(?i)\b(?:FROM|JOIN)\s+([\w.$#]+)", "database-object"),
    ],
    "SQL": [
        (r"(?i)\b(?:FROM|JOIN|UPDATE|INTO)\s+([\w.$#]+)", "database-object"),
        (r"(?i)\bEXEC(?:UTE)?\s+([\w.$#]+)", "procedure-call"),
    ],
    "C": [
        (r"""(?m)^\s*#include\s*[<"]([^>"]+)[>"]""", "header"),
    ],
    "C++": [
        (r"""(?m)^\s*#include\s*[<"]([^>"]+)[>"]""", "header"),
    ],
    "C/C++ Header": [
        (r"""(?m)^\s*#include\s*[<"]([^>"]+)[>"]""", "header"),
    ],
    "C++ Header": [
        (r"""(?m)^\s*#include\s*[<"]([^>"]+)[>"]""", "header"),
    ],
}

def _targets(language: str, captured: str) -> list[str]:
    if language.startswith("Delphi"):
        targets = []
        for value in captured.replace("\n", " ").split(","):
            cleaned = re.sub(r"\bin\s+['\"].*?['\"]", "", value, flags=re.I).strip()
            if cleaned:
                targets.append(cleaned)
        return targets

    return [captured.strip()]

def extract_dependencies(
    relative_path: str,
    language: str,
    text: str,
) -> list[Dependency]:
    findings: list[Dependency] = []

    for pattern, dependency_type in PATTERNS.get(language, []):
        for match in re.finditer(pattern, text):
            for target in _targets(language, match.group(1)):
                if not target:
                    continue

                findings.append(
                    Dependency(
                        source=relative_path,
                        target=target,
                        dependency_type=dependency_type,
                        language=language,
                        confidence=0.72,
                        evidence=Evidence(
                            file=relative_path,
                            line=line_number(text, match.start()),
                            excerpt=excerpt_at(text, match.start()),
                            method="regular-expression heuristic",
                        ),
                    )
                )

    return findings
