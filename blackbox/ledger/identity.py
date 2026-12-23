"""The identity the ledger stores for an update item.

The ledger is where a finding is remembered from one scan to the next, so it is
where an identity that moves with the source costs the most: a finding that
changes its key is written as a new item, and the item it used to be is closed
as resolved. The scan then reports a fix nobody made and a defect nobody
introduced, and a baseline taken from it is wrong in both directions.

So the ledger stores the same identity the report shows, from one rule:
`blackbox.identity`. This module is the adapter, not a second rule. It turns the
findings the ledger collects into the rows that rule reads, and writes back the
four facts the schema keeps:

- `fingerprint`: the item's id in this project, unique per item;
- `identity_shape`: the shape alone, with no place in it, so a row can be
  regrouped if the scheme ever changes;
- `identity_status`: `unique` when the id is the shape and nothing else,
  `collision` when the content could not separate this item from another and the
  id therefore carries the place;
- `identity_occurrences`: how many items in this project share the shape.

A collision is not a defect in the identity. It is the identity saying what it
cannot do, which is the difference between a documented ambiguity and a silently
chosen resolution.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from blackbox.identity import SHAPE_SCHEME
from blackbox.identity import assign as assign_shapes

# Stored on every row this module writes. A row without it was written by the
# previous rule and is re-keyed once, by `rekey`, rather than read as resolved.
IDENTITY_SCHEME = SHAPE_SCHEME


def assign(
    findings: list[Any],
    symbols: Iterable[Mapping[str, Any]] | None = None,
) -> list[Any]:
    """Give every ledger finding the identity the schema stores."""

    rows = [
        {
            "title": finding.title,
            "file": finding.file_path,
            "line": finding.line,
            "excerpt": finding.excerpt,
        }
        for finding in findings
    ]
    assign_shapes(rows, symbols)
    for finding, row in zip(findings, rows):
        finding.fingerprint = row["stable_id"]
        finding.identity_shape = row["fingerprint"]
        finding.identity_status = row["identity_status"]
        finding.identity_occurrences = row["identity_occurrences"]
    return findings


def unique_or_raise(findings: list[Any]) -> None:
    """Refuse to reconcile two findings under one id.

    Two items with one id is the defect this module exists to prevent: the
    second write would overwrite the first and a lost finding would read as a
    fixed one. `assign` cannot produce it, so reaching this is a bug in the
    rule, and the ledger fails loudly rather than quietly keeping one.
    """

    seen: dict[str, str] = {}
    for finding in findings:
        key = str(finding.fingerprint or "")
        place = f"{finding.file_path}:{finding.line}"
        if key in seen:
            raise ValueError(
                "identity collision inside one project: "
                f"{key} was assigned to {seen[key]} and {place}"
            )
        seen[key] = place
