from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from blackbox.models import Dependency

LEVEL_ORDER = {"high": 3, "medium": 2, "low": 1}


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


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

    screen_route: dict[str, str] = {}
    for screen in screens:
        if screen["file"] in affected_set:
            screen_route[screen["file"]] = "calls one of these files directly"
        elif _reachable(screen["file"], edges) & affected_set:
            screen_route[screen["file"]] = "reaches them through the dependency graph"
    touched_screens = sorted(screen_route)

    tables_by_edge = {
        dep.target
        for dep in dependencies
        if dep.source in affected_set and dep.target in table_names
    }
    tables_by_text: set[str] = set()
    if texts:
        for path in affected:
            body = texts.get(path, "")
            for table in table_names:
                if body and re.search(rf"\b{re.escape(table)}\b", body, re.I):
                    tables_by_text.add(table)
    touched_tables = sorted(tables_by_edge | tables_by_text)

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
    elif startup_reached or (screens and len(touched_screens) == len(screens)):
        level = "high"
    elif touched_screens or touched_tables:
        level = "medium"
    else:
        level = "low"

    # What the analysis established, with the reference that establishes it.
    proven: list[dict[str, str]] = [
        {
            "statement": f"the risk sits in {_plural(len(affected), 'file')}: "
            + (", ".join(affected) or "none"),
            "evidence": "the files the findings for this risk cite",
        }
    ]
    if screens:
        proven.append(
            {
                "statement": f"{len(touched_screens)} of "
                f"{_plural(len(screens), 'screen')} reach these files"
                + (
                    ": "
                    + "; ".join(
                        f"{path} ({screen_route[path]})" for path in touched_screens
                    )
                    if touched_screens
                    else ""
                ),
                "evidence": "the dependency graph built from the project file and "
                "the code",
            }
        )
    if tables:
        if touched_tables:
            how = []
            for table in touched_tables:
                ways = []
                if table in tables_by_edge:
                    ways.append("a dependency edge from an affected file")
                if table in tables_by_text:
                    ways.append("named in the affected file's source")
                how.append(f"{table} ({', '.join(ways)})")
            statement = (
                f"{len(touched_tables)} of {_plural(len(tables), 'table')} are "
                "read or written: " + "; ".join(how)
            )
        else:
            statement = (
                f"0 of {_plural(len(tables), 'table')} are read or written by "
                "these files"
            )
        proven.append(
            {
                "statement": statement,
                "evidence": "dependency edges and the table names in the code",
            }
        )
    if entry_point and startup_screen:
        proven.append(
            {
                "statement": (
                    f"the files are on the startup path from {startup_screen}"
                    if startup_reached
                    else f"the files are not on the startup path from {startup_screen}"
                ),
                "evidence": "the startup screen named in the project file",
            }
        )

    # What follows from those facts about the business, stated as inference.
    inferred: list[dict[str, str]] = []
    if no_basis:
        level_basis = (
            "unknown: the analysis found no screens and no tables, so there is "
            "nothing to measure reach against"
        )
    elif level == "high" and startup_reached:
        level_basis = (
            "high: the affected files are on the startup path, so the system "
            "depends on them from the moment it opens"
        )
    elif level == "high":
        level_basis = (
            f"high: all {len(screens)} screens reach the affected files"
        )
    elif level == "medium":
        level_basis = (
            f"medium: {len(touched_screens)} of {_plural(len(screens), 'screen')} "
            f"and {len(touched_tables)} of {_plural(len(tables), 'table')} are "
            "affected, not all of them"
        )
    else:
        level_basis = (
            "low: no screen and no table in the project reaches the affected files"
        )
    inferred.append(
        {"statement": f"business impact is rated {level}", "basis": level_basis}
    )

    if no_basis:
        continuity = (
            "Business continuity cannot be inferred: the analysis found no screens "
            "or tables to measure reach against."
        )
    elif startup_reached:
        continuity = (
            "Inferred, not proven: a failure here would be met when the system "
            f"starts, because the startup screen {startup_screen} reaches these "
            "files. A path in the graph is not proof that the code runs: it could "
            "sit behind a condition the analysis did not read."
        )
        inferred.append(
            {
                "statement": "a failure here would be met when the system starts, "
                "not only in a secondary screen",
                "basis": f"the startup screen {startup_screen} reaches the affected "
                "files, and the project starts there; the graph shows a path, not "
                "that the path is always taken",
            }
        )
    elif touched_screens or touched_tables:
        continuity = (
            "Inferred, not proven: a failure here stops the work done on the "
            "screens and tables listed above; the code is not on the startup path."
        )
        inferred.append(
            {
                "statement": "a failure here stops the work done on the affected "
                "screens and tables",
                "basis": f"{_plural(len(touched_screens), 'screen')} and "
                f"{_plural(len(touched_tables), 'table')} reach the affected "
                "files, and the code is not on the startup path",
            }
        )
    else:
        continuity = (
            "No screen or table reaches these files, so continuity impact cannot "
            "be established from the code."
        )

    if no_basis:
        operation = (
            "The project has no screens and no tables to measure reach against, so "
            "business operation cannot be inferred from the code."
        )
    else:
        operation = (
            (
                f"On the startup path of {startup_screen}: "
                if startup_reached
                else ""
            )
            + f"{len(touched_screens)} of {_plural(len(screens), 'screen')} and "
            f"{len(touched_tables)} of {_plural(len(tables), 'table')} reach these "
            "files."
        )

    basis = [item["statement"] for item in proven] + [
        item["basis"] for item in inferred
    ]

    # What only the owner can supply. The value stays empty; the question is
    # stated instead, so the report never fills a figure it was not given.
    owner: list[dict[str, Any]] = []
    for screen_file in touched_screens[:5]:
        screen = next(item for item in screens if item["file"] == screen_file)
        label = screen.get("caption") or screen.get("name") or screen_file
        owner.append(
            {
                "field": f"usage of {label}",
                "value": None,
                "question": f"How many people use {label} each day, and what "
                "happens to their work when it is unavailable?",
            }
        )
    for table in touched_tables[:5]:
        owner.append(
            {
                "field": f"dependents of {table}",
                "value": None,
                "question": f"Which reports or obligations depend on the {table} "
                "table?",
            }
        )
    owner.append(
        {
            "field": "cost of unavailability",
            "value": None,
            "question": "What does one hour of this system being unavailable cost, "
            "and is there a deadline it must not miss?",
        }
    )
    owner.append(
        {
            "field": "tolerable downtime",
            "value": None,
            "question": "How long may this system be unavailable before the "
            "business is affected?",
        }
    )
    needs = [item["question"] for item in owner]

    return {
        "level": level,
        "level_class": "inferred",
        "level_basis": level_basis,
        "inferred": True,
        "proven": proven,
        "inferred_from": inferred,
        "owner": owner,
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
