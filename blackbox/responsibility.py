"""What each file is doing, from its own text, with the line that shows it.

This is the first step toward business-rule extraction: before a rule can be
named, the file it lives in has to be readable by role. It is a map of signals,
not a judgement about people. A file that shows a query is doing data access; it
does not mean anyone is responsible for it, and the report must never read the
map as ownership.

Every role carries the line and the signal that produced it, so a reader can
check the reading instead of trusting it. A file with no signal is `unknown`,
which is a result, not a gap: the engine says it could not tell rather than
choosing the nearest role.
"""

from __future__ import annotations

import re
from typing import Any

# Roles, in the order a tie is broken: the first role with the most signals is
# the file's primary role.
ROLES = (
    "entry_point",
    "data_access",
    "business_rule",
    "configuration",
    "ui",
    "unknown",
)

_COMMENT = re.compile(r"^\s*(?:'|//|#|\*|REM\b|rem\b)")


def _signals() -> list[tuple[str, re.Pattern[str], str]]:
    """Role, pattern, what the pattern shows."""

    return [
        (
            "entry_point",
            re.compile(r"(?i)^\s*(?:public\s+)?sub\s+main\b|\bsub\s+main\s*\("),
            "a Sub Main procedure",
        ),
        (
            "entry_point",
            re.compile(r"(?i)^\s*(?:private\s+)?sub\s+form_load\b|\bform_load\s*\("),
            "a form's load handler, which runs when the screen opens",
        ),
        (
            "entry_point",
            re.compile(r"""if\s+__name__\s*==\s*['"]__main__['"]"""),
            "the module's own entry point",
        ),
        (
            "entry_point",
            re.compile(r"(?m)^\s*func\s+main\s*\("),
            "a Go main function",
        ),
        (
            "entry_point",
            re.compile(r"public\s+static\s+void\s+main\s*\("),
            "a Java main method",
        ),
        (
            "data_access",
            re.compile(r"(?i)\b(?:select\s+[\w*]+|insert\s+into|update\s+\w+\s+set|delete\s+from)"),
            "a SQL statement",
        ),
        (
            "data_access",
            re.compile(r"(?i)\b(?:recordset|adodb\.connection|commandtext|openrecordset)\b"),
            "a database object",
        ),
        (
            "data_access",
            re.compile(r"""(?i)\bopen\s+(?:["'][^"']*["']|[\w.]+)\s+for\s+(?:input|output|append|binary)\b"""),
            "a file opened for reading or writing",
        ),
        (
            "data_access",
            re.compile(r"\bopen\s*\(|\bsqlite3\b|\bpsycopg2\b"),
            "a file or database opened by the code",
        ),
        (
            "business_rule",
            re.compile(r"(?i)^\s*if\b.+\b(?:then|=|<|>)\b"),
            "a decision the code makes",
        ),
        (
            "business_rule",
            re.compile(r"(?i)\b(?:round|format)\s*\(|[*\/]\s*[\w.]+\s*(?:'|$)"),
            "a calculation the code performs",
        ),
        (
            "configuration",
            re.compile(r"(?i)\benviron\b|\bgetsetting\b|\bgetenvironmentvariable\b|\bos\.environ\b|\bos\.getenv\b"),
            "a value read from outside the program",
        ),
        (
            "configuration",
            re.compile(r"(?i)\b(?:connectionstring|data\s+source|file\s+name)\s*="),
            "a connection configured from a string or file",
        ),
        (
            "ui",
            re.compile(r"(?i)\b(?:msgbox|inputbox|\.show\b|me\.controls|document\.write)\b"),
            "a screen or a prompt",
        ),
        (
            "ui",
            re.compile(r"(?i)<\s*(?:html|body|form|div|input|table)\b"),
            "page markup",
        ),
    ]


def map_file(relative_path: str, language: str, text: str) -> dict[str, Any]:
    """The roles this file shows, each with the line and signal behind it."""

    roles: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    for index, line in enumerate(text.splitlines(), start=1):
        if _COMMENT.match(line):
            continue
        for role, pattern, signal in _signals():
            if not pattern.search(line):
                continue
            if (role, index) in seen:
                continue
            seen.add((role, index))
            roles.append(
                {
                    "role": role,
                    "line": index,
                    "signal": signal,
                    "basis": "text",
                }
            )
            break  # one role per line: the first that matches is the reading

    counts: dict[str, int] = {}
    for item in roles:
        counts[item["role"]] = counts.get(item["role"], 0) + 1
    primary = "unknown"
    for role in ROLES:
        if counts.get(role):
            primary = role
            break

    return {
        "file": relative_path,
        "language": language,
        "primary": primary,
        "roles": roles,
    }


def map_project(entries: list[tuple[str, str, str]]) -> list[dict[str, Any]]:
    """The map for a project, from (path, language, text) triples, sorted by path."""

    return [map_file(path, language, text) for path, language, text in sorted(entries)]
