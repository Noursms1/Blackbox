"""One occurrence table per report, referenced by every consumer.

A finding's contexts are the places its construct occurs in the project. Every
finding used to carry its own copy of that list, so a project of N findings with
N occurrences each produced N*N entries: at 1,000 files that was a 672 MB report
for the same information.

The table stores each distinct list once, under a content-addressed id, and a
finding carries the id plus its counts. Nothing is dropped: `contexts_for`
returns exactly the list the finding carried before, and `hydrate` rebuilds a
report with every reference resolved, which is how the equivalence test compares
this build against the previous one.

Every consumer resolves through this module, so the page, the JSON, the CSV
export and any API cannot disagree about what a finding's contexts are.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable, Mapping

TABLE_KEY = "occurrence_table"
REF_KEY = "contexts_ref"


def signature(contexts: Iterable[Mapping[str, Any]]) -> str:
    """A stable id for a contexts list: same content, same id."""
    payload = json.dumps(list(contexts), sort_keys=True, ensure_ascii=False, default=str)
    return "O-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class OccurrenceTable:
    """Collects distinct context lists once, in the order they first appear."""

    def __init__(self) -> None:
        self._by_id: dict[str, dict[str, Any]] = {}

    def add(self, contexts: list[dict[str, Any]]) -> str:
        identifier = signature(contexts)
        if identifier not in self._by_id:
            occurrences = sum(len(item.get("occurrences") or []) for item in contexts)
            self._by_id[identifier] = {
                "id": identifier,
                "count": len(contexts),
                "occurrences": occurrences,
                "items": contexts,
            }
        return identifier

    def rows(self) -> list[dict[str, Any]]:
        return list(self._by_id.values())


def table(view: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The occurrence table of a probability view, keyed by id."""
    return {row["id"]: row for row in (view.get(TABLE_KEY) or [])}


def contexts_for(view: Mapping[str, Any], item: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The contexts of one finding, resolved from the table.

    A view written before this change carries the list inline; both shapes
    resolve here, so a reader never has to know which one it holds.
    """
    if "contexts" in item and item["contexts"]:
        return list(item["contexts"])
    identifier = item.get(REF_KEY)
    if not identifier:
        return []
    row = table(view).get(identifier)
    if row is None:
        raise KeyError(f"no occurrence entry {identifier!r} in this report")
    return row["items"]


def hydrate(view: Mapping[str, Any]) -> dict[str, Any]:
    """A view with every reference resolved and no table, as the old build wrote it."""
    resolved = {key: value for key, value in view.items() if key != TABLE_KEY}
    resolved["items"] = [
        {**item, "contexts": contexts_for(view, item)}
        for item in view.get("items") or []
    ]
    return resolved


def check(view: Mapping[str, Any]) -> dict[str, int]:
    """Reference health, for the tests and for a report that wants to say it."""
    known = table(view)
    total = resolved = missing = 0
    for item in view.get("items") or []:
        identifier = item.get(REF_KEY)
        if not identifier:
            continue
        total += 1
        if identifier in known:
            resolved += 1
        else:
            missing += 1
    return {
        "references": total,
        "resolved": resolved,
        "missing": missing,
        "table_entries": len(known),
    }
