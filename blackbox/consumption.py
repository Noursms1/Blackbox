"""Whether a recorded value is ever read, and by whom.

A record that nothing reads is worse than no record: it says a decision was
taken - "that part is suppressed and the rest is reported" - while the code that
would have to honour it never looks. This module finds where a key is written
into a mapping, and every place a value bound to that producer's result is read
by that key.

It stops at one hop on purpose. A value handed to another function is reported
as passed on, not followed, because following it is a data-flow question this
layer cannot answer without pretending.
"""

from __future__ import annotations

import ast
from typing import Any, Mapping

SCHEMA_ID = "blackbox.consumption.v1"

METHOD = (
    "A producer is a function whose body builds a mapping with the key. A reader "
    "is a function that binds a name to a call of a producer and then reads that "
    "key from the name, by subscript or by .get. A read of the key on an object "
    "not bound to a producer is listed separately and not counted as consuming "
    "the producer's value."
)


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
            else:
                visit(child, prefix)

    visit(tree, "")
    return owners


def _dict_has_key(node: ast.Dict, key: str) -> bool:
    for item in node.keys:
        if isinstance(item, ast.Constant) and item.value == key:
            return True
    return False


def _reads_key(node: ast.AST, name: str, key: str) -> bool:
    if isinstance(node, ast.Subscript):
        if isinstance(node.value, ast.Name) and node.value.id == name:
            index = node.slice
            return isinstance(index, ast.Constant) and index.value == key
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr == "get" and isinstance(node.func.value, ast.Name):
            if node.func.value.id == name and node.args:
                first = node.args[0]
                return isinstance(first, ast.Constant) and first.value == key
    return False


def analyse_consumption(
    texts: Mapping[str, str],
    languages: Mapping[str, str],
    key: str,
    producer_names: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Where the key is written, and every read of it that traces to a writer."""

    python_texts = {
        path: text for path, text in texts.items() if languages.get(path) == "Python"
    }
    parsed: dict[str, ast.Module] = {}
    errors: list[dict[str, Any]] = []
    for path in sorted(python_texts):
        try:
            parsed[path] = ast.parse(python_texts[path], filename=path)
        except (SyntaxError, ValueError, RecursionError) as error:
            errors.append({"path": path, "error": f"{type(error).__name__}: {error}"})

    owners = {
        path: {
            line: (f"{_module_prefix(path)}.{name}" if name else _module_prefix(path))
            for line, name in _enclosing(tree).items()
        }
        for path, tree in parsed.items()
    }

    producers: list[dict[str, Any]] = []
    producer_functions: set[str] = set()
    for path, tree in parsed.items():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict) or not _dict_has_key(node, key):
                continue
            line = getattr(node, "lineno", 0)
            function = owners[path].get(line, _module_prefix(path))
            if producer_names and not any(
                function == name or function.endswith("." + name.split(".")[-1])
                for name in producer_names
            ):
                continue
            producers.append({"file": path, "line": line, "function": function})
            producer_functions.add(function)

    traced_readers: list[dict[str, Any]] = []
    other_reads: list[dict[str, Any]] = []
    for path, tree in parsed.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                call = node.value
                try:
                    callee = ast.unparse(call.func)
                except Exception:  # pragma: no cover
                    continue
                short = callee.split(".")[-1]
                matched = [
                    name
                    for name in producer_functions
                    if name.split(".")[-1] == short or name == callee
                ]
                if not matched:
                    continue
                for target in node.targets:
                    if not isinstance(target, ast.Name):
                        continue
                    for inner in ast.walk(tree):
                        if _reads_key(inner, target.id, key):
                            line = getattr(inner, "lineno", 0)
                            traced_readers.append(
                                {
                                    "file": path,
                                    "line": line,
                                    "function": owners[path].get(line, ""),
                                    "reads": f"{target.id} bound to {callee}",
                                    "producer": matched[0],
                                }
                            )
            elif isinstance(node, (ast.Subscript, ast.Call)):
                if _reads_key(node, getattr(getattr(node, "value", None), "id", ""), key):
                    line = getattr(node, "lineno", 0)
                    other_reads.append(
                        {"file": path, "line": line, "function": owners[path].get(line, "")}
                    )
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr == "get" and node.args:
                        first = node.args[0]
                        if isinstance(first, ast.Constant) and first.value == key:
                            line = getattr(node, "lineno", 0)
                            other_reads.append(
                                {
                                    "file": path,
                                    "line": line,
                                    "function": owners[path].get(line, ""),
                                }
                            )

    def is_test(entry: dict[str, Any]) -> bool:
        path = str(entry.get("file") or "")
        return path.startswith("tests/") or "/tests/" in path or path.startswith("test_")

    readers_in_tests = [entry for entry in traced_readers if is_test(entry)]
    readers_outside_tests = [entry for entry in traced_readers if not is_test(entry)]
    if readers_outside_tests:
        verdict = "consumed"
    elif readers_in_tests:
        verdict = "recorded, read only by tests"
    else:
        verdict = "recorded and not consumed"
    return {
        "schema": SCHEMA_ID,
        "method": METHOD,
        "key": key,
        "verdict": verdict,
        "stats": {
            "producers": len(producers),
            "producer_functions": len(producer_functions),
            "traced_readers": len(traced_readers),
            "readers_outside_tests": len(readers_outside_tests),
            "readers_in_tests": len(readers_in_tests),
            "other_reads_of_the_key": len(other_reads),
            "python_files_unparsed": len(errors),
        },
        "producers": producers,
        "readers": readers_outside_tests,
        "readers_in_tests": readers_in_tests,
        "other_reads": other_reads,
        "unparsed_files": errors,
        "limits": [
            "One hop: a value handed to another function is not followed, so a "
            "reader reached through a parameter is not counted as a reader.",
            "A mapping built outside a dict literal - dict(), a comprehension, a "
            "dataclass - is not a producer here.",
            "The verdict is about this key of this producer's result, not about "
            "whether the behaviour it describes is honoured somewhere else.",
        ],
    }
