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

The one case the content cannot settle, stated rather than hidden: two findings
that have the same shape - the same kind, the same enclosing definition and the
same template - are the same content, so nothing inside the content can tell
them apart. They are still two findings, and merging them into one id would make
a lost finding look like a fixed one. Each copy therefore keeps an id built from
its own place: the file, and, when one file holds more than one copy, the order
of the copies in that file. That id is marked `identity_status: collision`, it
counts the copies that share the shape in `identity_occurrences`, and
`identity_note` names every place involved. A reader can then see that the id
rests on a place and not on the content: renaming a file, or moving a copy into
another file, changes the id of a copy, and the note says so. What the engine
will not do is pick one of the copies and stay silent about it.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Iterable, Mapping

# The name of this identity rule, stored beside every id the ledger writes so a
# row can be read years later without guessing which rule produced it.
SHAPE_SCHEME = "blackbox-shape-1"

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


def place_of(finding: Mapping[str, Any]) -> str:
    """Where an item sits, for a note. Never part of a unique shape's identity."""

    path = str(finding.get("file") or "")
    line = finding.get("line")
    if isinstance(line, int):
        return f"{path}:{line}"
    return path or "<unknown>"


def collision_note(places: list[str]) -> str:
    """One sentence naming what the id rests on when the content cannot decide."""

    return (
        f"{len(places)} copies of this shape are in the project and their content does not "
        "separate them: " + ", ".join(places) + ". The id carries the place - the file, and the "
        "order of a copy in a file that holds more than one - because nothing in the content can. "
        "So renaming a file, moving a copy into another file, or deleting an earlier copy changes "
        "that copy's id."
    )


def assign(findings: list[dict[str, Any]], symbols: Iterable[Mapping[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Give every finding a fingerprint, and an id that is unique in this project.

    One shape in one place keeps the bare fingerprint, which is the identity the
    engine can defend: it is the content and nothing else. A shape that appears
    more than once keeps one id per copy, built from the copy's place, marked as
    a collision and counted, because two findings must never share an id.
    """

    material = list(symbols or ())
    for finding in findings:
        finding["fingerprint"] = fingerprint_of(finding, material)

    groups: dict[str, list[dict[str, Any]]] = {}
    for finding in findings:
        groups.setdefault(finding["fingerprint"], []).append(finding)

    for fingerprint, members in groups.items():
        if len(members) == 1:
            member = members[0]
            member["stable_id"] = fingerprint
            member["identity_collision"] = False
            member["identity_status"] = "unique"
            member["identity_occurrences"] = 1
            member["identity_note"] = ""
            continue

        ordered = sorted(
            members,
            key=lambda item: (
                str(item.get("file") or ""),
                item.get("line") if isinstance(item.get("line"), int) else -1,
            ),
        )
        places = [place_of(member) for member in ordered]
        note = collision_note(places)
        in_path: dict[str, int] = {}
        for member in ordered:
            path = str(member.get("file") or "")
            in_path[path] = in_path.get(path, 0) + 1
        ordinal_in_path: dict[str, int] = {}
        for member in ordered:
            path = str(member.get("file") or "")
            ordinal_in_path[path] = ordinal_in_path.get(path, 0) + 1
            suffix = hashlib.sha256(path.encode("utf-8")).hexdigest()[:8]
            identifier = f"{fingerprint}-{suffix}"
            if in_path[path] > 1:
                # Copies in one file are told apart by their order in it, which
                # survives a line being inserted above them and does not survive
                # one of the copies being deleted. The note says the id rests on
                # the place either way.
                ordinal = ordinal_in_path[path]
                identifier = f"{identifier}-{ordinal}"
            member["stable_id"] = identifier
            member["identity_collision"] = True
            member["identity_status"] = "collision"
            member["identity_occurrences"] = len(members)
            member["identity_note"] = note

    return findings
