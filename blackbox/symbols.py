from __future__ import annotations

import re

from blackbox.models import Symbol
from blackbox.reader import line_number

SYMBOL_PATTERNS: dict[str, list[tuple[str, str]]] = {
    "Python": [
        (r"(?m)^\s*class\s+([A-Za-z_]\w*)", "class"),
        (r"(?m)^\s*def\s+([A-Za-z_]\w*)", "function"),
    ],
    "JavaScript": [
        (r"(?m)^\s*(?:export\s+)?class\s+([A-Za-z_$]\w*)", "class"),
        (r"(?m)^\s*(?:export\s+)?function\s+([A-Za-z_$]\w*)", "function"),
    ],
    "TypeScript": [
        (r"(?m)^\s*(?:export\s+)?class\s+([A-Za-z_$]\w*)", "class"),
        (r"(?m)^\s*(?:export\s+)?interface\s+([A-Za-z_$]\w*)", "interface"),
        (r"(?m)^\s*(?:export\s+)?function\s+([A-Za-z_$]\w*)", "function"),
    ],
    "C#": [
        (r"\bclass\s+([A-Za-z_]\w*)", "class"),
        (r"\binterface\s+([A-Za-z_]\w*)", "interface"),
    ],
    "Java": [
        (r"\bclass\s+([A-Za-z_]\w*)", "class"),
        (r"\binterface\s+([A-Za-z_]\w*)", "interface"),
    ],
    "PHP": [
        (r"(?i)\bclass\s+([A-Za-z_]\w*)", "class"),
        (r"(?i)\bfunction\s+([A-Za-z_]\w*)", "function"),
    ],
    "Delphi / Object Pascal": [
        (r"(?i)\b(?:procedure|function)\s+([A-Za-z_][\w.]*)", "routine"),
        (r"(?i)\b([A-Za-z_]\w*)\s*=\s*class\b", "class"),
    ],
    "Visual Basic 6 Module": [
        (r"(?im)^\s*(?:Public|Private|Friend)?\s*(?:Sub|Function)\s+(\w+)",
         "routine"),
    ],
    "Visual Basic 6 Form": [
        (r"(?im)^\s*(?:Public|Private|Friend)?\s*(?:Sub|Function)\s+(\w+)",
         "event-or-routine"),
    ],
    "COBOL": [
        (r"(?im)^\s*PROGRAM-ID\.\s+([A-Z0-9_-]+)", "program"),
        (r"(?im)^\s*([A-Z0-9_-]+)\s+SECTION\.", "section"),
    ],
    "Oracle PL/SQL Package Body": [
        (r"(?i)\b(?:PROCEDURE|FUNCTION)\s+([A-Za-z_]\w*)", "routine"),
    ],
    "SQL": [
        (r"(?i)\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:PROCEDURE|FUNCTION)\s+([\w.$#]+)",
         "routine"),
    ],
}

def extract_symbols(
    relative_path: str,
    language: str,
    text: str,
) -> list[Symbol]:
    findings: list[Symbol] = []

    for pattern, symbol_type in SYMBOL_PATTERNS.get(language, []):
        for match in re.finditer(pattern, text):
            findings.append(
                Symbol(
                    file=relative_path,
                    name=match.group(1),
                    symbol_type=symbol_type,
                    line=line_number(text, match.start()),
                    language=language,
                    confidence=0.76,
                )
            )

    return findings
