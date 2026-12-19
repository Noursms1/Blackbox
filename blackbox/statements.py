"""Where a statement starts and ends, so a construct is read as a whole.

The analysis cites one line per finding. A construct can span several lines -
a VB6 line continuation, or a call whose arguments run past the end of the
line - and reading only the cited line can make the same construct look
different depending on which of its lines was cited. This module joins the
lines of one statement using the language's own rules, and keeps every
original line number so evidence still points at the code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CONTINUATION = re.compile(r"_\s*$")
COMMENT = re.compile(r"^\s*(?:'|\bRem\b)", re.I)


@dataclass(frozen=True)
class Statement:
    start: int
    end: int
    lines: list[int] = field(default_factory=list)
    line_texts: list[str] = field(default_factory=list)
    text: str = ""

    def describe(self) -> str:
        if self.start == self.end:
            return f"line {self.start}"
        return f"lines {self.start}-{self.end}"


def _without_strings(text: str) -> str:
    return re.sub(r'"[^"]*"', '""', text)


def _open_parens(text: str) -> int:
    bare = _without_strings(text)
    return bare.count("(") - bare.count(")")


def _continues(text: str) -> bool:
    if CONTINUATION.search(text):
        return True
    return _open_parens(text) > 0


def logical_statement(body: str, line: int) -> Statement | None:
    """The statement that contains ``line``, joined by the language's rules.

    Returns None when the line does not exist or is a comment.
    """

    if not body:
        return None
    lines = body.splitlines()
    if line < 1 or line > len(lines):
        return None
    if COMMENT.match(lines[line - 1]):
        return None

    start = line
    while start > 1:
        previous = lines[start - 2]
        if COMMENT.match(previous):
            break
        if _continues(previous):
            start -= 1
            continue
        break

    end = start
    while end < len(lines) and _continues(lines[end - 1]):
        end += 1

    parts = []
    for number in range(start, end + 1):
        text = lines[number - 1]
        if number < end:
            text = CONTINUATION.sub("", text)
        parts.append(text.strip())

    return Statement(
        start=start,
        end=end,
        lines=list(range(start, end + 1)),
        line_texts=[lines[number - 1] for number in range(start, end + 1)],
        text=" ".join(part for part in parts if part),
    )


PROCEDURE = re.compile(r"^\s*(?:Public\s+|Private\s+|Friend\s+|Static\s+)*(?:Sub|Function|Property\s+(?:Get|Let|Set))\s+(\w+)", re.I)


def enclosing_procedure(body: str, line: int) -> str:
    """The name of the procedure that contains ``line``, or an empty string."""

    if not body:
        return ""
    lines = body.splitlines()
    if line < 1 or line > len(lines):
        return ""
    for number in range(min(line, len(lines)), 0, -1):
        match = PROCEDURE.match(lines[number - 1])
        if match:
            return match.group(1)
    return ""
