"""How much of the call graph is reachable from an entry point.

The global edge count says how much the layer resolved. It does not say whether
a function can be reached from anywhere a program starts, and that second
question is the one a report asks: can this sink, or this secret, be reached
from an exposed path.

This module answers it over the resolved edges only, so its answer is a lower
bound and it says so. Entry points are the functions a Go or Python program
starts from: a function named `main` or `init`. Everything reachable from those
is counted; every call the layer refused on a reachable function is reported as
the frontier, by reason, because that is what cut the walk short and it is the
thing a reader can act on.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Mapping

ENTRY_NAMES = ("main", "init")

METHOD = (
    "Reachability over resolved call edges only, from the functions named main or "
    "init. A lower bound: a function counted unreachable may still be reached by a "
    "call this layer refused. The frontier is every refused call whose caller is "
    "reachable, counted by the reason it was refused."
)


def _directory(path: str) -> str:
    return path.rsplit("/", 1)[0] if "/" in path else "."


def reachability(call_graph: Mapping[str, Any]) -> dict[str, Any]:
    nodes = {node["id"]: node for node in call_graph.get("nodes", [])}
    outgoing: dict[str, list[str]] = defaultdict(list)
    for edge in call_graph.get("edges", []):
        outgoing[edge["source"]].append(edge["target"])

    entries = sorted(
        identifier
        for identifier, node in nodes.items()
        if node.get("kind") == "function" and identifier.rsplit(".", 1)[-1] in ENTRY_NAMES
    )

    seen: set[str] = set(entries)
    stack = list(entries)
    while stack:
        current = stack.pop()
        for target in outgoing.get(current, ()):
            if target not in seen:
                seen.add(target)
                stack.append(target)

    frontier = Counter()
    for item in (call_graph.get("unresolved") or {}).get("items", []):
        if item.get("caller") in seen:
            frontier[str(item.get("reason"))] += 1

    by_directory: dict[str, dict[str, int]] = {}
    for identifier, node in nodes.items():
        directory = _directory(str(node.get("path") or ""))
        row = by_directory.setdefault(directory, {"definitions": 0, "reachable": 0})
        row["definitions"] += 1
        if identifier in seen:
            row["reachable"] += 1

    for row in by_directory.values():
        row["reachable_percent"] = (
            round(100.0 * row["reachable"] / row["definitions"], 2) if row["definitions"] else 0.0
        )

    total = len(nodes)
    return {
        "method": METHOD,
        "entry_point_count": len(entries),
        "entry_points": entries,
        "definitions": total,
        "reachable": len(seen),
        "reachable_percent": round(100.0 * len(seen) / total, 2) if total else 0.0,
        "unreachable": total - len(seen),
        "frontier": {
            "count": sum(frontier.values()),
            "by_reason": dict(sorted(frontier.items())),
        },
        "by_directory": dict(sorted(by_directory.items())),
    }
