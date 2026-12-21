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
BACKSLASH = re.compile(r"\\\s*$")
COMMENT = re.compile(r"^\s*(?:'|\bRem\b)", re.I)
HASH_COMMENT = re.compile(r"^\s*#")

# How each supported language continues a statement across lines. A language in
# neither set is read one line at a time, and the caller says "line" rather than
# "statement" for it, so a join that was not performed is never implied. The
# list is deliberate: joining two statements that the language keeps separate
# would read a construct that is not there.
UNDERSCORE_LANGUAGES = frozenset(
    {
        "Visual Basic 6 Module",
        "Visual Basic 6 Form",
        "Visual Basic 6 Class",
        "Visual Basic 6 Control",
        "Visual Basic 6 Project",
        "Classic ASP",
        "Classic ASP Application",
        "VBScript",
    }
)
BRACKET_LANGUAGES = frozenset(
    {"Python", "Java", "JavaScript", "TypeScript", "PHP", "C#", "C", "C++"}
)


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


_QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'")


def _without_strings(text: str) -> str:
    return re.sub(r'"[^"]*"', '""', text)


def _open_parens(text: str) -> int:
    bare = _without_strings(text)
    return bare.count("(") - bare.count(")")


def joins_lines(language: str | None) -> bool:
    """Whether this language has a continuation rule here, so a join is real."""

    return (
        language is None
        or language in UNDERSCORE_LANGUAGES
        or language in BRACKET_LANGUAGES
    )


def _is_comment(text: str, language: str | None) -> bool:
    """Whether the line is a comment in this language.

    A leading apostrophe is a comment in VB6 and a string in Python, so the rule
    cannot be shared: reading a Python string as a comment would drop the line
    the finding is on.
    """

    if language in BRACKET_LANGUAGES:
        return bool(HASH_COMMENT.match(text))
    return bool(COMMENT.match(text))


def _trailing(text: str, language: str | None) -> bool:
    """Whether the line itself says the statement goes on to the next line."""

    if language in BRACKET_LANGUAGES:
        return bool(BACKSLASH.search(text))
    if joins_lines(language):
        return bool(CONTINUATION.search(text))
    return False


def _bracket_delta(text: str, language: str | None) -> int:
    """Open brackets minus closed ones on one line, for the language's rule.

    A comment cannot continue a statement and a bracket inside a string is not a
    bracket, so both are removed before counting.
    """

    if language in BRACKET_LANGUAGES:
        bare = _QUOTED.sub('""', text).split("#", 1)[0]
    elif joins_lines(language):
        bare = _without_strings(text)
    else:
        return 0
    return sum(bare.count(char) for char in "([{") - sum(
        bare.count(char) for char in ")]}"
    )


def _continues(text: str, language: str | None = None) -> bool:
    """Whether a statement that includes ``text`` runs on past the next line."""

    return _trailing(text, language) or _bracket_delta(text, language) > 0


def logical_statement(
    body: str, line: int, language: str | None = None
) -> Statement | None:
    """The statement that contains ``line``, joined by the language's rules.

    Returns None when the line does not exist or is a comment. A language with no
    rule here returns a single-line statement rather than guessing a join, and
    the caller reports it as a line.
    """

    if not body:
        return None
    lines = body.splitlines()
    if line < 1 or line > len(lines):
        return None
    if _is_comment(lines[line - 1], language):
        return None

    # Walk back to the line the statement starts on: the line before belongs to
    # it when a bracket is still open or that line says it continues.
    start = line
    depth = _bracket_delta(lines[start - 1], language)
    while start > 1:
        previous = lines[start - 2]
        if _is_comment(previous, language):
            break
        # A closing bracket without its opener earlier in the segment (depth
        # below zero), or a previous line that itself continues: either way the
        # previous line belongs to this statement. A segment that already has an
        # opener inside it needs nothing before that opener.
        if depth < 0 or _continues(previous, language):
            start -= 1
            depth += _bracket_delta(previous, language)
            continue
        break

    # Then forward until the brackets are closed and nothing says it continues.
    depth = sum(
        _bracket_delta(lines[number - 1], language) for number in range(start, line + 1)
    )
    end = line
    while end < len(lines):
        if depth <= 0 and not _trailing(lines[end - 1], language):
            break
        end += 1
        depth += _bracket_delta(lines[end - 1], language)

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
