from __future__ import annotations

import re
from typing import Any

from blackbox.reader import excerpt_at, line_number
from blackbox.vb6 import VB6_CODE_LANGUAGES

SQL_VERB_RE = re.compile(r"(?i)\b(?:SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM)\b")
AGGREGATE_READ_RE = re.compile(r"(?i)(?:\bGetStockBalance\b|SELECT\s+SUM\s*\()")
WRITE_RE = re.compile(r"(?i)\b(?:INSERT\s+INTO|UPDATE\s+\w+\s+SET)\b")
TRANSACTION_RE = re.compile(
    r"(?i)\b(?:BeginTrans|CommitTrans|RollbackTrans|BEGIN\s+TRANSACTION|COMMIT\b|ROLLBACK\b)"
)


def _sql_concatenation(relative_path: str, text: str) -> list[dict[str, Any]]:
    """A statement built by joining literals and variables.

    Only lines that carry both a SQL verb and a concatenation are reported,
    so a static statement passed to the same function is not flagged.
    """

    findings: list[dict[str, Any]] = []

    for offset_line, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("'"):
            continue
        if "&" not in line or '"' not in line:
            continue
        if not SQL_VERB_RE.search(line):
            continue

        findings.append(
            {
                "category": "security",
                "title": "SQL built by string concatenation",
                "severity": "high",
                "impact": "high",
                "likelihood": "likely",
                "confidence": 0.8,
                "consequence": (
                    "A value from a form, a request or another record becomes "
                    "part of the statement, so it can read, change or delete "
                    "rows the screen never meant to touch."
                ),
                "recommendation": (
                    "Use parameterised commands for every statement that "
                    "carries a value, and re-test each affected query."
                ),
                "file": relative_path,
                "line": offset_line,
                "excerpt": " ".join(stripped.split())[:180],
            }
        )

    return findings


def _transaction_gap(relative_path: str, text: str) -> list[dict[str, Any]]:
    """A read that decides a write, with no transaction around both."""

    if TRANSACTION_RE.search(text):
        return []

    read = AGGREGATE_READ_RE.search(text)
    write = WRITE_RE.search(text)
    if not (read and write):
        return []

    return [
        {
            "category": "integrity",
            "title": "Balance read and written without a transaction",
            "severity": "high",
            "impact": "high",
            "likelihood": "likely",
            "confidence": 0.6,
            "consequence": (
                "A failure between the check and the write leaves the stored "
                "balance wrong, and two users acting at once can both pass the "
                "same check."
            ),
            "recommendation": (
                "Wrap the check and the write in one transaction and re-read "
                "the value inside it."
            ),
            "file": relative_path,
            "line": line_number(text, write.start()),
            "excerpt": excerpt_at(text, write.start()),
        }
    ]


def analyse_quality(
    relative_path: str,
    language: str,
    text: str,
) -> list[dict[str, Any]]:
    """Security and data-integrity findings for the report's risk register."""

    if language not in VB6_CODE_LANGUAGES:
        return []

    findings = _sql_concatenation(relative_path, text)
    findings.extend(_transaction_gap(relative_path, text))
    return findings
