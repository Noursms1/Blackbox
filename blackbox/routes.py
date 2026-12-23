"""Which routes start a tool with the scope they authorised, and which do not.

A run authorises a scope, and the guard refuses a connection outside it - but
only if the scope reaches the process that sends. The scope travels as an
argument to the function that starts the child, so the decisive fact is at the
call site that starts the tool: either it passes a scope, or the child is
started unscoped and the guard is never installed there.

This module reads that call site and the routes that reach it. It does not
guess: a call site it cannot see, or a route whose chain the call layer refused,
is reported as unknown with the reason, never as unscoped.
"""

from __future__ import annotations

import ast
from typing import Any, Mapping

SCHEMA_ID = "blackbox.route_scope.v1"

METHOD = (
    "The process boundaries come from the call layer's spawn sites; the call "
    "sites of the function that starts a child are read from the AST, with the "
    "keyword arguments it is given; the routes that reach those call sites come "
    "from the call layer's reverse edges and its entry points. A route is "
    "covered when the call site that starts the tool passes the scope argument, "
    "unscoped when it does not, and unknown when the call site or the chain "
    "could not be resolved."
)

ENTRY_DECORATOR_ATTRIBUTES = ("route", "get", "post", "put", "delete", "patch", "websocket")


def _module_prefix(path: str) -> str:
    return path[:-3].replace("/", ".") if path.endswith(".py") else path.replace("/", ".")


def _enclosing(tree: ast.AST) -> dict[int, str]:
    owners: dict[int, str] = {}

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            name = getattr(child, "name", None)
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qualified = f"{prefix}.{name}" if prefix else str(name)
                for inner in ast.walk(child):
                    owners.setdefault(getattr(inner, "lineno", 0), qualified)
                visit(child, qualified)
            elif isinstance(child, ast.ClassDef):
                qualified = f"{prefix}.{name}" if prefix else str(name)
                visit(child, qualified)
            else:
                visit(child, prefix)

    visit(tree, "")
    return owners


def analyse_route_scope(
    texts: Mapping[str, str],
    languages: Mapping[str, str],
    call_graph: Mapping[str, Any] | None = None,
    spawns: list[dict[str, Any]] | None = None,
    scope_argument: str = "scope_hosts",
) -> dict[str, Any]:
    """The call sites that start a tool, and the routes that reach each one."""

    python_texts = {
        path: text for path, text in texts.items() if languages.get(path) == "Python"
    }
    parsed: dict[str, ast.Module] = {}
    for path in sorted(python_texts):
        try:
            parsed[path] = ast.parse(python_texts[path], filename=path)
        except (SyntaxError, ValueError, RecursionError):
            continue

    owners: dict[str, dict[int, str]] = {}
    for path, tree in parsed.items():
        prefix = _module_prefix(path)
        owners[path] = {
            line: (f"{prefix}.{name}" if name else prefix)
            for line, name in _enclosing(tree).items()
        }

    # Every call that passes the scope argument, and every call to a spawn
    # function, keyed by the qualified caller.
    scope_calls: dict[str, list[dict[str, Any]]] = {}
    all_calls: dict[str, list[dict[str, Any]]] = {}
    for path, tree in parsed.items():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            line = getattr(node, "lineno", 0)
            caller = owners[path].get(line, "")
            callee = ""
            try:
                callee = ast.unparse(node.func)
            except Exception:  # pragma: no cover
                continue
            keywords = {item.arg for item in node.keywords if item.arg}
            record = {
                "file": path,
                "line": line,
                "caller": caller,
                "callee": callee,
                "keywords": sorted(keywords),
            }
            all_calls.setdefault(caller, []).append(record)
            if scope_argument in keywords:
                scope_calls.setdefault(caller, []).append(record)

    # The functions that start a process: the ones the guard layer named, and any
    # this module finds itself, so the answer does not depend on an install name.
    spawn_functions = {
        str(item.get("function")) for item in (spawns or []) if item.get("function")
    }
    # Only when the guard layer named no boundary does this module look for one
    # itself: a tree can be asked the route question without naming a guard.
    for path, tree in parsed.items() if not spawn_functions else []:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            try:
                name = ast.unparse(node.func)
            except Exception:  # pragma: no cover
                continue
            if name.startswith("subprocess.") or name.startswith("os.exec") or name.startswith("os.spawn"):
                if name.endswith(".__init__"):
                    continue
                line = getattr(node, "lineno", 0)
                function = owners[path].get(line, "")
                if function:
                    spawn_functions.add(function)
    spawn_functions = sorted(spawn_functions)

    edges = (call_graph or {}).get("edges") or []
    reverse: dict[str, list[dict[str, Any]]] = {}
    for edge in edges:
        reverse.setdefault(str(edge.get("target")), []).append(
            {"caller": str(edge.get("source")), "file": edge.get("file"), "line": edge.get("line")}
        )

    entry_points: set[str] = set()
    for path, tree in parsed.items():
        prefix = _module_prefix(path)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                try:
                    text = ast.unparse(decorator).lower()
                except Exception:  # pragma: no cover
                    continue
                if any(f".{attribute}(" in text for attribute in ENTRY_DECORATOR_ATTRIBUTES):
                    entry_points.add(f"{prefix}.{node.name}")

    def routes_to(start: str, limit: int = 4) -> list[list[str]]:
        found: list[list[str]] = []
        frontier = [[start]]
        seen = {start}
        while frontier and len(found) < limit:
            path = frontier.pop(0)
            current = path[-1]
            if current in entry_points:
                found.append(list(reversed(path)))
                continue
            for caller in reverse.get(current, []):
                name = caller["caller"]
                if name in seen:
                    continue
                seen.add(name)
                frontier.append(path + [name])
        return found

    rows: list[dict[str, Any]] = []
    by_site: dict[tuple[str, int], dict[str, Any]] = {
        (call["file"], call["line"]): call
        for calls in all_calls.values()
        for call in calls
    }
    for function in spawn_functions:
        # The call sites are the call layer's edges into the function that starts
        # the child, so a call to some other `.run` is not mistaken for it.
        edge_sites = [
            (str(edge.get("file")), int(edge.get("line") or 0))
            for edge in edges
            if str(edge.get("target")) == function
        ]
        call_sites = [by_site[site] for site in edge_sites if site in by_site]
        if not call_sites:
            rows.append(
                {
                    "starts": function,
                    "site": "",
                    "passes_the_scope": None,
                    "verdict": "unknown",
                    "reason": (
                        "no call to this function was found in the tree, so the "
                        "scope it is given cannot be read"
                    ),
                    "routes": [],
                }
            )
            continue
        for call in call_sites:
            passes = scope_argument in call["keywords"]
            routes = routes_to(call["caller"])
            rows.append(
                {
                    "starts": function,
                    "site": f"{call['file']}:{call['line']}",
                    "caller": call["caller"],
                    "passes_the_scope": passes,
                    "verdict": "covered" if passes else "unscoped",
                    "reason": (
                        f"{call['caller']} calls {call['callee']} at "
                        f"{call['file']}:{call['line']} "
                        + (f"passing {scope_argument}" if passes else f"without {scope_argument}")
                    ),
                    "routes": routes,
                }
            )

    covered = sum(1 for row in rows if row["verdict"] == "covered")
    unscoped = sum(1 for row in rows if row["verdict"] == "unscoped")
    unknown = sum(1 for row in rows if row["verdict"] == "unknown")
    route_names = {path[0] for row in rows for path in row["routes"]}

    return {
        "schema": SCHEMA_ID,
        "method": METHOD,
        "scope_argument": scope_argument,
        "stats": {
            "start_sites": len(rows),
            "covered": covered,
            "unscoped": unscoped,
            "unknown": unknown,
            "routes_reaching_a_start": len(route_names),
            "entry_points": len(entry_points),
        },
        "start_sites": rows,
        "limits": [
            f"A call site is covered when it passes {scope_argument}. Whether the "
            "value it passes is the scope the run authorised, and whether the "
            "guard enforces it in the child, are separate questions: the first is "
            "a reading of the expression, the second is the guard-coverage section.",
            "A route is named only when the call layer resolves the chain from an "
            "entry point to the call site; a chain it refused leaves the call site "
            "with no route and the verdict unchanged, which is stated by the "
            "empty route list rather than by a guess.",
            "A child started by a string that is not a call in the tree - a shell "
            "command built at run time - is not seen here.",
        ],
    }
