from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable, Mapping

from blackbox.models import Dependency
from blackbox.ownerfacts import OwnerFacts, entry, open_questions

LEVEL_ORDER = {"high": 3, "medium": 2, "low": 1}


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


def _table_references(
    table: str, tree_texts: Mapping[str, str] | None, affected: set[str]
) -> list[str]:
    """Files outside the affected set that name the table.

    The old search looked only at the files the findings cite, so a table used by
    a report generator three directories away was invisible. This reads the whole
    tree. It matches the name, which is evidence that the file mentions the table
    and not proof that it queries it, and the report says so beside the count.
    """

    if not tree_texts:
        return []
    pattern = re.compile(rf"\b{re.escape(table)}\b", re.I)
    return sorted(
        path
        for path, body in tree_texts.items()
        if path not in affected and body and pattern.search(body)
    )


def _paths_from(start: str, edges: Iterable[tuple[str, str]]) -> dict[str, list[str]]:
    """Every node reachable from ``start``, with one path to each.

    ``start`` is where the walk begins, not a destination, so it is never in the
    result. A screen that is itself one of the affected files has not been
    reached by anything: counting it would turn "this file is a screen" into "a
    screen reaches this file", which is the claim, not the evidence for it.
    """

    forward: dict[str, set[str]] = {}
    for source, target in edges:
        forward.setdefault(source, set()).add(target)

    paths: dict[str, list[str]] = {}
    stack: list[tuple[str, list[str]]] = [(start, [start])]
    seen = {start}
    while stack:
        node, path = stack.pop()
        for neighbour in sorted(forward.get(node, set())):
            if neighbour in seen:
                continue
            seen.add(neighbour)
            paths[neighbour] = path + [neighbour]
            stack.append((neighbour, paths[neighbour]))
    return paths


def analyse_impact(
    *,
    affected_files: list[str],
    screens: list[dict[str, Any]],
    tables: list[dict[str, Any]],
    dependencies: list[Dependency],
    entry_point: dict[str, Any] | None,
    texts: Mapping[str, str] | None = None,
    tree_texts: Mapping[str, str] | None = None,
    owner_facts: OwnerFacts | None = None,
    project: str | Path | None = None,
) -> dict[str, Any]:
    """Business impact inferred from what the analysis read, and nothing more.

    No cost or downtime figure is ever produced. Where the answer needs a fact
    only the owner has, it becomes a question in ``needs``.
    """

    edges = [(dep.source, dep.target) for dep in dependencies]
    table_names = [table["name"] for table in tables]
    affected = [path for path in affected_files if path]
    affected_set = set(affected)

    screen_files = [str(screen.get("file") or "") for screen in screens]
    screen_files = [path for path in screen_files if path]

    # A screen counts as reaching an affected file only when a path leads from
    # the screen to a different file that carries a finding. The path is kept so
    # the claim can be checked instead of taken on trust.
    screen_hits: dict[str, list[str]] = {}
    screen_paths: dict[str, list[str]] = {}
    for screen_file in screen_files:
        reached = _paths_from(screen_file, edges)
        hits = sorted(set(reached) & affected_set)
        if hits:
            screen_hits[screen_file] = hits
            screen_paths[screen_file] = reached[hits[0]]
    touched_screens = sorted(screen_hits)
    # A screen that is one of the affected files is not reach evidence, and the
    # report says so rather than leaving the reader to notice it is missing.
    screens_that_are_affected = sorted(
        path for path in screen_files if path in affected_set
    )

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
    startup_is_affected = False
    if entry_point:
        startup = str(entry_point.get("startup") or "")
        for screen in screens:
            if screen.get("name") == startup:
                startup_screen = str(screen.get("file") or "")
        if startup_screen:
            # Two different facts, kept apart: a path from the startup screen to
            # another affected file, and the affected file being the startup
            # screen itself. The second is not a path and is not reported as one.
            startup_is_affected = startup_screen in affected_set
            startup_reached = bool(set(_paths_from(startup_screen, edges)) & affected_set)

    no_basis = not screens and not tables

    if no_basis:
        level = "unknown"
    elif startup_is_affected or startup_reached:
        level = "high"
    elif screen_files and len(touched_screens) == len(screen_files):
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
        if touched_screens:
            reached = "; ".join(
                f"{screen} reaches {', '.join(screen_hits[screen])} via "
                + " -> ".join(screen_paths[screen])
                for screen in touched_screens
            )
            screen_statement = (
                "screens that reach a file other than themselves: "
                f"{len(touched_screens)} of {len(screen_files)}, {reached}"
            )
        else:
            screen_statement = (
                "screens that reach a file other than themselves: 0 of "
                f"{len(screen_files)}"
            )
        if screens_that_are_affected:
            screen_statement += (
                ". A screen that is itself one of these files is not counted as "
                "reaching them: "
                + ", ".join(screens_that_are_affected)
            )
        proven.append(
            {
                "statement": screen_statement,
                "evidence": "one path per screen in the dependency graph, with the "
                "screen itself excluded as a destination",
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
        if startup_is_affected:
            startup_statement = (
                f"the affected files include the startup screen {startup_screen} "
                "itself, so the code runs when the system starts; this is the "
                "file being the entry point, not a path reaching it"
            )
        elif startup_reached:
            startup_statement = (
                f"the files are on the startup path from {startup_screen}"
            )
        else:
            startup_statement = (
                f"the files are not on the startup path from {startup_screen}"
            )
        proven.append(
            {
                "statement": startup_statement,
                "evidence": "the startup screen named in the project file, and the "
                "graph path from it, with the startup screen excluded as a "
                "destination",
            }
        )

    # What follows from those facts about the business, stated as inference.
    inferred: list[dict[str, str]] = []
    if no_basis:
        level_basis = (
            "unknown: the analysis found no screens and no tables, so there is "
            "nothing to measure reach against"
        )
    elif level == "high" and startup_is_affected:
        level_basis = (
            "high: the risk sits in the startup screen itself, so it is met the "
            "moment the system opens"
        )
    elif level == "high" and startup_reached:
        level_basis = (
            "high: the affected files are on the startup path, so the system "
            "depends on them from the moment it opens"
        )
    elif level == "high":
        level_basis = (
            f"high: every one of the {len(screen_files)} screens reaches an "
            "affected file other than itself"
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
    elif startup_is_affected:
        continuity = (
            "Proven for the startup path: the affected files include the startup "
            f"screen {startup_screen} itself, so a failure here is met when the "
            "system starts. That is the file being the entry point, not a path "
            "reaching it, and no other screen or table reaches these files."
        )
        inferred.append(
            {
                "statement": "a failure here would be met when the system starts, "
                "because the affected file is the startup screen",
                "basis": f"the project file names {startup_screen} as the startup "
                "screen and it is one of the affected files",
            }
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
                else (
                    f"In the startup screen {startup_screen} itself, which is one "
                    "of the affected files: "
                    if startup_is_affected
                    else ""
                )
            )
            + f"screens reaching a file other than themselves: "
            f"{len(touched_screens)} of {len(screen_files)}; tables reached: "
            f"{len(touched_tables)} of {len(tables)}."
        )

    basis = [item["statement"] for item in proven] + [
        item["basis"] for item in inferred
    ]

    # What only the owner can supply. The value stays empty; the question is
    # stated instead, so the report never fills a figure it was not given.
    # Each question is one of the six facts, asked of one subject, and answered
    # only from a record that names the project, the source and the date. What is
    # not recorded stays NOT PROVIDED: it is never filled with a zero, an empty
    # string or an estimate.
    def asked(fact: str, subject: str = "", derived: str | None = None, source: str = ""):
        answer = (
            owner_facts.answer_for(project, fact, subject)
            if owner_facts is not None
            else None
        )
        return entry(
            fact,
            subject=subject,
            answer=answer,
            derived=derived,
            derived_source=source,
            project=project,
        )

    owner: list[dict[str, Any]] = []
    for screen_file in touched_screens[:5]:
        screen = next(item for item in screens if item["file"] == screen_file)
        label = screen.get("caption") or screen.get("name") or screen_file
        owner.append(asked("screen_usage", label))
        owner.append(asked("downtime_effect", label))
    for table in touched_tables[:5]:
        # The technical half is established here, from the whole tree; the
        # obligation half is not in the code and is asked for by name.
        references = _table_references(table, tree_texts, affected_set)
        derived = (
            f"{len(references)} file(s) outside the affected set name the table"
            + (": " + ", ".join(references[:5]) if references else "")
            + ("" if len(references) <= 5 else f", and {len(references) - 5} more")
        )
        owner.append(
            asked(
                "table_dependents_technical",
                table,
                derived=derived,
                source=(
                    "the analysed tree, matched by table name; a name match is not "
                    "proof of a SQL reference"
                ),
            )
        )
        owner.append(asked("table_dependents_obligations", table))
    owner.append(asked("cost_of_unavailability"))
    owner.append(asked("hard_deadline"))
    owner.append(asked("tolerable_downtime"))
    needs = open_questions(owner)

    # A level that rests on proven technical facts but whose business weight
    # needs facts nobody has supplied yet is conditional, not settled. The report
    # says so rather than leaving the number looking decided.
    unanswered = [
        row["field"] for row in owner if row.get("status") != "provided"
    ]
    level_status = (
        "conditional"
        if level in {"high", "medium"} and unanswered
        else "inferred"
    )
    level_condition = (
        "conditional on the owner facts still NOT PROVIDED: "
        + ", ".join(unanswered[:6])
        + ("" if len(unanswered) <= 6 else f", and {len(unanswered) - 6} more")
        if level_status == "conditional"
        else ""
    )

    return {
        "level": level,
        "level_class": "inferred",
        "level_status": level_status,
        "level_condition": level_condition,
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
        "screens_that_are_affected": screens_that_are_affected,
        "tables": touched_tables,
        "startup_path": startup_reached,
        "startup_is_affected": startup_is_affected,
        "needs": needs,
    }
