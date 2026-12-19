from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from blackbox.models import Dependency

LEVEL_ORDER = {"high": 3, "medium": 2, "low": 1}


def _reachable(start: str, edges: Iterable[tuple[str, str]]) -> set[str]:
    forward: dict[str, set[str]] = {}
    for source, target in edges:
        forward.setdefault(source, set()).add(target)

    seen = {start}
    stack = [start]
    while stack:
        node = stack.pop()
        for neighbour in forward.get(node, set()):
            if neighbour not in seen:
                seen.add(neighbour)
                stack.append(neighbour)
    return seen


def analyse_impact(
    *,
    affected_files: list[str],
    screens: list[dict[str, Any]],
    tables: list[dict[str, Any]],
    dependencies: list[Dependency],
    entry_point: dict[str, Any] | None,
    texts: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Business impact inferred from what the analysis read, and nothing more.

    No cost or downtime figure is ever produced. Where the answer needs a fact
    only the owner has, it becomes a question in ``needs``.
    """

    edges = [(dep.source, dep.target) for dep in dependencies]
    table_names = [table["name"] for table in tables]
    affected = [path for path in affected_files if path]
    affected_set = set(affected)

    touched_screens = sorted(
        {
            screen["file"]
            for screen in screens
            if screen["file"] in affected_set
            or bool(_reachable(screen["file"], edges) & affected_set)
        }
    )

    touched_tables = {
        dep.target
        for dep in dependencies
        if dep.source in affected_set and dep.target in table_names
    }
    if texts:
        for path in affected:
            body = texts.get(path, "")
            for table in table_names:
                if body and re.search(rf"\b{re.escape(table)}\b", body, re.I):
                    touched_tables.add(table)
    touched_tables = sorted(touched_tables)

    startup_screen = ""
    startup_reached = False
    if entry_point:
        startup = str(entry_point.get("startup") or "")
        for screen in screens:
            if screen.get("name") == startup:
                startup_screen = screen["file"]
        if startup_screen:
            startup_reached = bool(affected_set & _reachable(startup_screen, edges))

    no_basis = not screens and not tables

    if no_basis:
        level = "unknown"
        operation = (
            "The project has no screens and no tables to measure reach against, so "
            "business operation cannot be inferred from the code."
        )
        continuity = (
            "Business continuity cannot be inferred: the analysis found no screens or "
            "tables to measure reach against."
        )
    elif startup_reached or (screens and len(touched_screens) == len(screens)):
        level = "high"
    elif touched_screens or touched_tables:
        level = "medium"
    else:
        level = "low"

    if no_basis:
        pass
    elif startup_reached:
        operation = (
            f"On the startup path of {startup_screen}: "
            f"{len(touched_screens)} of {len(screens)} screens and "
            f"{len(touched_tables)} of {len(tables)} tables reach these files."
        )
        continuity = "The system cannot start without this code."
    elif touched_screens or touched_tables:
        operation = (
            f"{len(touched_screens)} of {len(screens)} screens and "
            f"{len(touched_tables)} of {len(tables)} tables reach these files."
        )
        continuity = "Not on the startup path; a failure stops the work listed here."
    else:
        operation = "No screen or table in this project reaches these files."
        continuity = (
            "No screen or table reaches these files, so continuity impact cannot "
            "be established from the code."
        )

    basis = [
        f"{len(affected)} affected file(s)",
        f"{len(touched_screens)} screen(s) reach them: {', '.join(touched_screens) or 'none'}",
        f"{len(touched_tables)} table(s) are read or written: {', '.join(touched_tables) or 'none'}",
        f"startup path: {'yes' if startup_reached else 'no'}",
    ]

    needs: list[str] = []
    for screen_file in touched_screens[:5]:
        screen = next(item for item in screens if item["file"] == screen_file)
        label = screen.get("caption") or screen.get("name") or screen_file
        needs.append(
            f"How many people use {label} each day, and what happens to their work "
            "when it is unavailable?"
        )
    for table in touched_tables[:5]:
        needs.append(f"Which reports or obligations depend on the {table} table?")
    needs.append(
        "What does one hour of this system being unavailable cost, and is there a "
        "deadline it must not miss?"
    )

    return {
        "level": level,
        "inferred": True,
        "operation": operation,
        "continuity": continuity,
        "cost": "Not derivable from the code. Needs the owner's answer.",
        "time": "Not derivable from the code. Needs the owner's answer.",
        "basis": basis,
        "screens": touched_screens,
        "tables": touched_tables,
        "startup_path": startup_reached,
        "needs": needs,
    }
