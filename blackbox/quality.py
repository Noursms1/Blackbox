from __future__ import annotations

import re
from typing import Any

from blackbox.families import (
    environment_reads,
    rounding_before_calculation,
    sql_construction,
    unguarded_division,
)
from blackbox.reader import excerpt_at, line_number
from blackbox.vb6 import VB6_CODE_LANGUAGES

SQL_VERB_RE = re.compile(r"(?i)\b(?:SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM)\b")
AGGREGATE_READ_RE = re.compile(r"(?i)(?:\bGetStockBalance\b|SELECT\s+SUM\s*\()")
WRITE_RE = re.compile(r"(?i)\b(?:INSERT\s+INTO|UPDATE\s+\w+\s+SET)\b")
TRANSACTION_RE = re.compile(
    r"(?i)\b(?:BeginTrans|CommitTrans|RollbackTrans|BEGIN\s+TRANSACTION|COMMIT\b|ROLLBACK\b)"
)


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

    findings = sql_construction(relative_path, language, text)
    findings.extend(environment_reads(relative_path, language, text))
    findings.extend(unguarded_division(relative_path, language, text))
    findings.extend(rounding_before_calculation(relative_path, language, text))

    if language in VB6_CODE_LANGUAGES:
        findings.extend(_transaction_gap(relative_path, text))
    return findings
