"""A finding's identity: the shape that produced it, not where it sits.

A finding that changes its identity when a line is inserted above it cannot be
tracked across scans, so it cannot be compared, baselined or handed to anyone
who will look at it again next week. This module gives a finding an identity that
survives the source moving.

What is in the identity:

- the kind: the rule or family that produced the finding, by its title;
- the method: the nearest definition at or above the line in the same file, or
  the module when the tree has no symbol there;
- the template: the finding's own excerpt with comments removed, whitespace
  collapsed, and every literal value replaced by a placeholder.

What is deliberately not in it: the file path, the line number, and every
literal value. A value in an identity splits one finding into one per value: a
statement that joins a name into a query would become a different finding for
every name it is tested with, and a secret would become a different finding each
time it is rotated. The path is not in it either, so a file that is renamed or
moved keeps its findings.

The cost of that, stated rather than hidden: two copies of the same shape in two
files have the same fingerprint. They are still two findings, and each gets a
suffix derived from its path so the pair stays distinct and each keeps its id
under unrelated changes. A rename of one of a duplicated pair does change that
suffix, and that is the one case where the engine cannot tell a move from a copy.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Iterable, Mapping

_LITERAL = re.compile(r"""(?P<string>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|(?P<number>\b\d+(?:\.\d+)?\b)""")
_SPACE = re.compile(r"\s+")


def _without_comment(text: str) -> str:
    """The line up to its comment, with a quote inside a string respected.

    `'` starts a comment in VB6 and also appears inside a SQL string, so the
    quote only ends the line when it is not inside one.
    """

    quote = ""
    index = 0
    while index < len(text):
        character = text[index]
        if quote:
            if character == "\\":
                index += 2
                continue
            if character == quote:
                quote = ""
        elif character == '"':
            quote = character
        elif character == "'":
            # A single quote opens a string only when it closes again on this
            # line; otherwise it starts a comment, which is what it means in VB6
            # and in a shell line.
            if "'" in text[index + 1 :]:
                quote = character
            else:
                return text[:index]
        elif character == "#":
            return text[:index]
        elif text.startswith("//", index):
            return text[:index]
        elif text[index : index + 3].lower() == "rem" and (index == 0 or not text[index - 1].isalnum()):
            return text[:index]
        index += 1
    return text


def template_of(excerpt: str) -> str:
    """The finding's shape: no comment, no whitespace runs, no literal values."""

    text = _without_comment(excerpt or "")
    text = _LITERAL.sub(lambda match: "<str>" if match.group("string") else "<num>", text)
    return _SPACE.sub(" ", text).strip()


def method_of(finding: Mapping[str, Any], symbols: Iterable[Mapping[str, Any]] | None) -> str:
    """The nearest definition at or above the finding's line, in its file.

    A tree with no symbol there gives the module, which is a fact about what the
    engine knows, not a guess about where the code lives.
    """

    file = str(finding.get("file") or "")
    line = finding.get("line")
    if not isinstance(line, int):
        return "<module>"

    best: tuple[int, str] | None = None
    for symbol in symbols or ():
        if str(symbol.get("file") or "") != file:
            continue
        symbol_line = symbol.get("line")
        if not isinstance(symbol_line, int) or symbol_line > line:
            continue
        if best is None or symbol_line > best[0]:
            best = (symbol_line, str(symbol.get("name") or ""))
    return best[1] if best and best[1] else "<module>"


def fingerprint_of(finding: Mapping[str, Any], symbols: Iterable[Mapping[str, Any]] | None = None) -> str:
    """The identity of the finding's shape, as 16 hex characters."""

    payload = "|".join(
        (
            str(finding.get("title") or ""),
            method_of(finding, symbols),
            template_of(str(finding.get("excerpt") or "")),
        )
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def assign(findings: list[dict[str, Any]], symbols: Iterable[Mapping[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Give every finding a fingerprint, and an id that is unique in this project.

    One shape in one place keeps the bare fingerprint. A shape that appears more
    than once is marked, and each copy carries a suffix from its own path, so two
    copies stay two findings.
    """

    material = list(symbols or ())
    for finding in findings:
        finding["fingerprint"] = fingerprint_of(finding, material)

    counts: dict[str, int] = {}
    for finding in findings:
        counts[finding["fingerprint"]] = counts.get(finding["fingerprint"], 0) + 1

    for finding in findings:
        fingerprint = finding["fingerprint"]
        if counts[fingerprint] == 1:
            finding["stable_id"] = fingerprint
            finding["identity_collision"] = False
            continue
        path = str(finding.get("file") or "")
        suffix = hashlib.sha256(path.encode("utf-8")).hexdigest()[:8]
        finding["stable_id"] = f"{fingerprint}-{suffix}"
        finding["identity_collision"] = True

    return findings
