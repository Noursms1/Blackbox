"""Which code paths a guard actually covers, and which are outside its reach.

A guard that refuses a connection is only useful where it is installed, and an
install is not always a call. Two shapes reach a running process:

1. a call to the install function, which the call layer can follow when the
   receiver is a module of this tree (`from engine import net_guard` then
   `net_guard.install()`);
2. a bootstrap: a string constant holding `import <module>` and
   `<module>.install()`, written to a `sitecustomize` or startup path that the
   child's interpreter imports before it builds its first request. No call
   expression in the tree contains this, so a coverage check built on call
   edges alone reports the guard missing while it is demonstrably installed.

This module reports both, per install function, and it says which of the two
carries the guard to the process that sends. It never turns "I could not see an
install" into "there is no install": a path with no install on it is reported as
not covered only when the tree also shows nothing that could install it there,
and otherwise as unknown with the reason.
"""

from __future__ import annotations

import ast
import bisect
import json
import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from blackbox import limits, memory

SCHEMA_ID = "blackbox.guard_coverage.v1"

METHOD = (
    "For each install function, the direct callers come from the call layer, "
    "which resolves a call through an imported module of this tree. A bootstrap "
    "is a string constant that imports a module and calls its install, found by "
    "reading the constants of every Python file, with the functions that write "
    "that constant named. A process boundary is a call that starts another "
    "process. A path is covered by a call when an entry point reaches a direct "
    "caller, covered by a bootstrap when the module that starts the child is the "
    "module that writes the bootstrap, not covered when neither is true and the "
    "tree shows nothing that could install the guard there, and unknown "
    "otherwise with the reason named."
)

BOOTSTRAP_HINTS = ("sitecustomize", "usercustomize", "PYTHONSTARTUP")

SPAWN_CALLS = {
    "subprocess.run",
    "subprocess.Popen",
    "subprocess.call",
    "subprocess.check_call",
    "subprocess.check_output",
    "os.system",
    "os.spawnv",
    "os.execv",
    "os.execvp",
}

ENTRY_DECORATOR_ATTRIBUTES = {"route", "get", "post", "put", "delete", "patch"}


def _dotted(node: ast.AST) -> str:
    parts: list[str] = []
    current: Any = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        parts.append(current.id)
        return ".".join(reversed(parts))
    return ""


def _module_prefix(path: str) -> str:
    parts = path[:-3].split("/") if path.endswith(".py") else path.split("/")
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(part for part in parts if part)


@dataclass
class _Bootstrap:
    module: str
    install: str
    source_file: str
    source_line: int
    constant: str
    writes: list[dict[str, Any]]

    def as_dict(self) -> dict[str, Any]:
        return {
            "installs": self.install,
            "imported_module": self.module,
            "source_file": self.source_file,
            "source_line": self.source_line,
            "constant": self.constant,
            "written_by": self.writes,
            "why_static_call_analysis_misses_it": (
                "the install is inside a string constant that is written to a "
                "startup file, not a call expression in the tree"
            ),
        }


def _bootstraps_in(text: str, install_names: Mapping[str, str]) -> list[tuple[str, str]]:
    """Every (module, install qname) a bootstrap string installs.

    One bootstrap can install more than one guard: the tool child's carries the
    program headers and the scope guard, and reading only the first hid the one
    that decides whether a connection may leave.
    """

    imported = re.findall(r"^\s*import\s+([A-Za-z_][\w.]*)", text, re.M)
    called = re.findall(r"\b([A-Za-z_][\w.]*)\.install\s*\(", text)
    found: list[tuple[str, str]] = []
    for name in called:
        if name in imported or any(item.endswith(name) for item in imported):
            target = install_names.get(name)
            if target and (name, target) not in found:
                found.append((name, target))
    return found


def _writes_of(
    constant: str,
    module_prefix: str,
    references: Mapping[str, list[dict[str, Any]]],
    source_file: str,
    line_of: int,
) -> list[dict[str, Any]]:
    """The functions that take the bootstrap string and write it somewhere.

    A reference inside the module that defines the constant is the definition's
    own name, not a writer, and a reference outside any function cannot write a
    file for a run. Both are dropped rather than reported as writers.
    """

    found = list(references.get(f"{module_prefix}.{constant}") or [])
    found.extend(references.get(constant) or [])
    writers: list[dict[str, Any]] = []
    seen: set[tuple[Any, Any]] = set()
    for item in found:
        # The constant's own name at its definition is not a writer; a function in
        # the same module that writes it is.
        if item["file"] == source_file and item["line"] == line_of:
            continue
        if not item.get("function"):
            continue
        key = (item["file"], item["line"])
        if key in seen:
            continue
        seen.add(key)
        writers.append(item)
    return writers


def _owner_intervals(tree: ast.AST) -> list[tuple[int, int, str]]:
    """One interval per function: the lines it owns, and its qualified name.

    `_enclosing` built a dictionary entry for every source line of every
    function, which on a large tree is a dictionary larger than the tree it
    describes. A function owns a contiguous range of lines, so the range is what
    is kept, and the innermost range covering a line is that line's owner.
    """

    found: list[tuple[int, int, str]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = f"{prefix}.{child.name}" if prefix else child.name
                found.append((child.lineno, child.end_lineno or child.lineno, name))
                visit(child, name)
            elif isinstance(child, ast.ClassDef):
                name = f"{prefix}.{child.name}" if prefix else child.name
                visit(child, name)
            else:
                visit(child, prefix)

    visit(tree, "")
    return found


class _Owners:
    """The innermost function that covers a line, from the interval list."""

    def __init__(self, intervals: list[tuple[int, int, str]]) -> None:
        self.intervals = sorted(intervals)
        self.starts = [item[0] for item in self.intervals]

    def at(self, line: int) -> str:
        index = bisect.bisect_right(self.starts, line) - 1
        while index >= 0:
            _start, end, name = self.intervals[index]
            if end >= line:
                return name
            index -= 1
        return ""


def _file_facts(
    path: str,
    text: str,
    install_names: Mapping[str, str],
    wanted: set[str] | None = None,
) -> dict[str, Any]:
    """What the coverage answer needs from one file, and nothing else.

    The file is parsed, read once, and its tree is released when this returns:
    the caller holds one file's facts, never the tree. `wanted` restricts the
    reference rows to the constant names a bootstrap actually asks about; `None`
    collects every name, for the pass that does not yet know which constants are
    bootstraps.
    """

    tree = ast.parse(text, filename=path)
    prefix = _module_prefix(path)
    intervals = _Owners(_owner_intervals(tree))

    def owner_at(line: int) -> str:
        # Qualified with the module, because a call edge names the definition
        # that way; a node outside every function belongs to the module itself.
        name = intervals.at(line)
        return f"{prefix}.{name}" if name else prefix

    facts: dict[str, Any] = {
        "prefix": prefix,
        "install": "",
        "entry_points": [],
        "spawns": [],
        "constants": {},
        "references": {},
        "bootstraps": [],
    }

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == "install" and not facts["install"]:
                facts["install"] = f"{prefix}.install"
            for decorator in node.decorator_list:
                try:
                    rendered = ast.unparse(decorator).lower()
                except Exception:  # pragma: no cover - unparse is exact on parsed trees
                    continue
                if any(f".{attribute}(" in rendered for attribute in ENTRY_DECORATOR_ATTRIBUTES):
                    facts["entry_points"].append(f"{prefix}.{node.name}")
                    break
        elif isinstance(node, ast.Assign):
            value = node.value
            # A bootstrap is often a template: `SOURCE = '''...''' % {...}`, so
            # the text to read is the left side of the `%`, not the whole node.
            if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Mod):
                value = value.left
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                if len(value.value) > 40:
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            facts["constants"][target.id] = (value.value, node.lineno)
        elif isinstance(node, ast.Call):
            name = _dotted(node.func)
            short = name.split(".")[-1]
            if name in SPAWN_CALLS or (
                name.startswith("subprocess.") and short in {"run", "Popen", "call"}
            ):
                line = getattr(node, "lineno", 0)
                facts["spawns"].append(
                    {
                        "file": path,
                        "line": line,
                        "function": owner_at(line),
                        "call": name,
                    }
                )
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            line = getattr(node, "lineno", 0)
            keys = (f"{node.value.id}.{node.attr}", node.attr)
            if wanted is None or any(key in wanted for key in keys):
                record = {"file": path, "line": line, "function": owner_at(line)}
                for key in keys:
                    facts["references"].setdefault(key, []).append(record)
        elif isinstance(node, ast.Name):
            if wanted is None or node.id in wanted:
                line = getattr(node, "lineno", 0)
                facts["references"].setdefault(node.id, []).append(
                    {"file": path, "line": line, "function": owner_at(line)}
                )

    for name, (value, line) in facts["constants"].items():
        for module, target in _bootstraps_in(value, install_names):
            facts["bootstraps"].append(
                _Bootstrap(
                    module=module,
                    install=target,
                    source_file=path,
                    source_line=line,
                    constant=name,
                    writes=[],
                )
            )

    return facts


def analyse_guard_coverage(
    texts: Mapping[str, str],
    languages: Mapping[str, str],
    call_graph: Mapping[str, Any] | None = None,
    install: str | None = None,
) -> dict[str, Any]:
    """The install shapes, the callers, the process boundaries and the verdicts."""

    python_paths = sorted(
        path for path, _text in texts.items() if languages.get(path) == "Python"
    )

    # Every definition named install, so a bootstrap string can name one.
    install_names: dict[str, str] = {}
    for node in (call_graph or {}).get("nodes") or []:
        if str(node.get("label")) != "install":
            continue
        identifier = str(node.get("id"))
        module = identifier.rsplit(".", 1)[0]
        # A bootstrap imports the module, so the lookup is keyed by the name the
        # import writes: `import net_guard` then `net_guard.install()`.
        install_names[module.rsplit(".", 1)[-1]] = identifier

    # With no call layer to read, the fallback is the tree's own `install`
    # definitions, and a bootstrap has to know them before the pass that reads
    # bootstrap strings. It is found by reading files one at a time and stopping
    # at the first definition, which is the same definition the whole-tree walk
    # settled on: the first file in path order.
    if not install_names:
        for path in python_paths:
            try:
                tree = ast.parse(texts[path], filename=path)
            except (SyntaxError, ValueError, RecursionError):
                continue
            found = ""
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "install":
                    found = f"{_module_prefix(path)}.install"
                    break
            del tree
            if found:
                install_names["install"] = found
                break

    errors: list[dict[str, Any]] = []
    entry_points: set[str] = set()
    spawns: list[dict[str, Any]] = []
    bootstraps: list[_Bootstrap] = []
    parsed_files = 0

    # One file at a time, its tree released before the next one is opened. The
    # tree is the large object here, and holding every one of them was how this
    # pass turned a tree's size into the process's memory.
    for index, path in enumerate(python_paths, start=1):
        try:
            facts = _file_facts(path, texts[path], install_names)
        except (SyntaxError, ValueError, RecursionError) as error:
            errors.append({"path": path, "error": f"{type(error).__name__}: {error}"})
            continue
        parsed_files += 1
        entry_points.update(facts["entry_points"])
        spawns.extend(facts["spawns"])
        bootstraps.extend(facts["bootstraps"])
        if memory.should_check(index):
            memory.check(f"guard coverage, reading {index} of {len(python_paths)}")

    targets = [install] if install else sorted(set(install_names.values()))

    # The reference rows, restricted to the constant names a bootstrap asks
    # about. Collecting every name in the tree built a row per name occurrence
    # for a lookup that only ever reads one key.
    wanted = {item.constant for item in bootstraps}
    wanted |= {f"{_module_prefix(item.source_file)}.{item.constant}" for item in bootstraps}
    references: dict[str, list[dict[str, Any]]] = {}
    if wanted:
        for index, path in enumerate(python_paths, start=1):
            try:
                facts = _file_facts(path, texts[path], install_names, wanted)
            except (SyntaxError, ValueError, RecursionError):
                continue
            for key, rows in facts["references"].items():
                references.setdefault(key, []).extend(rows)
            if memory.should_check(index):
                memory.check(
                    f"guard coverage references, reading {index} of {len(python_paths)}"
                )

    for bootstrap in bootstraps:
        bootstrap.writes = _writes_of(
            bootstrap.constant,
            _module_prefix(bootstrap.source_file),
            references,
            bootstrap.source_file,
            bootstrap.source_line,
        )

    # Callers and entry points, from the call layer.
    edges = (call_graph or {}).get("edges") or []
    nodes = {str(node.get("id")): node for node in (call_graph or {}).get("nodes") or []}
    reverse: dict[str, list[dict[str, Any]]] = {}
    for edge in edges:
        reverse.setdefault(str(edge.get("target")), []).append(
            {
                "caller": str(edge.get("source")),
                "file": edge.get("file"),
                "line": edge.get("line"),
            }
        )

    def paths_to_entry(start: str, limit: int = limits.value_of("entry_paths_per_install")) -> tuple[list[list[str]], bool]:
        """The paths that reach an entry point, and whether the walk stopped short.

        The second value is the explicit unknown: a row whose walk ended because
        it had found the number of paths this bound allows is a sample, and it
        says so rather than looking like every path there is.
        """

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
        return found, bool(frontier)

    rows: list[dict[str, Any]] = []
    for target in targets:
        callers = reverse.get(target, [])
        target_bootstraps = [item for item in bootstraps if item.install == target]
        spawn_files = {item["file"] for item in spawns}
        # A child is guarded when the process that starts it comes from a module
        # that writes the bootstrap, or from one that calls into the module which
        # does. Anything else is judged on its own.
        bootstrap_files = {
            write["file"] for item in target_bootstraps for write in item.writes
        } | {item.source_file for item in target_bootstraps}
        bootstrap_functions = {
            write["function"] for item in target_bootstraps for write in item.writes
        } | {
            name
            for name, node in nodes.items()
            if str(node.get("path")) in bootstrap_files
        }
        forward: dict[str, set[str]] = {}
        for edge in edges:
            forward.setdefault(str(edge.get("source")), set()).add(str(edge.get("target")))
        children = [item for item in spawns if item["file"] in bootstrap_files]

        for caller in callers:
            caller_paths = paths_to_entry(caller["caller"])
            rows.append(
                {
                    "install": target,
                    "path": "call",
                    "verdict": "covered",
                    "reason": (
                        f"{caller['caller']} calls {target} at "
                        f"{caller['file']}:{caller['line']}"
                    ),
                    "site": f"{caller['file']}:{caller['line']}",
                    "entry_points": caller_paths[0],
                    "entry_points_truncated": caller_paths[1],
                    "crosses_a_process_boundary": caller["file"] in spawn_files,
                }
            )

        for bootstrap in target_bootstraps:
            for write in bootstrap.writes:
                bootstrap_paths = paths_to_entry(write["function"])
                rows.append(
                    {
                        "install": target,
                        "path": "bootstrap",
                        "verdict": "covered",
                        "reason": (
                            f"{bootstrap.source_file}:{bootstrap.source_line} writes a "
                            f"bootstrap that runs {bootstrap.module}.install(), and "
                            f"{write['function']} at {write['file']}:{write['line']} "
                            "writes it into the child's startup path"
                        ),
                        "site": f"{bootstrap.source_file}:{bootstrap.source_line}",
                        "entry_points": bootstrap_paths[0],
                        "entry_points_truncated": bootstrap_paths[1],
                        "crosses_a_process_boundary": True,
                    }
                )

        if not callers and not target_bootstraps:
            rows.append(
                {
                    "install": target,
                    "path": "none",
                    "verdict": "not covered",
                    "reason": (
                        "no call to this install and no bootstrap that runs it: "
                        "the tree shows nothing that installs it anywhere"
                    ),
                    "site": "",
                    "entry_points": [],
                    "crosses_a_process_boundary": False,
                }
            )

        # Every process this tree starts is a path that has to be judged, not
        # only the ones started from a module that happens to write a bootstrap:
        # a route that spawns a tool with no bootstrap is exactly the case this
        # section exists to report.
        for spawn in spawns:
            site = f"{spawn['file']}:{spawn['line']}"
            if any(row["site"] == site for row in rows):
                continue
            guarded = spawn["file"] in bootstrap_files or any(
                target in bootstrap_functions
                for target in forward.get(spawn["function"], ())
            )
            reachable, reachable_truncated = paths_to_entry(spawn["function"])
            if guarded:
                verdict = "covered"
            elif reachable:
                verdict = "not covered"
            else:
                # Nothing in this tree starts this process from an entry point,
                # so whether it runs inside a guarded child is not a fact this
                # analysis holds. Saying "not covered" here would be the false
                # negative this section exists to prevent.
                verdict = "unknown"
            rows.append(
                {
                    "install": target,
                    "path": "child-process",
                    "verdict": verdict,
                    "reason": (
                        f"{spawn['function']} starts a process at {site} from the module "
                        "that writes the bootstrap, so the child imports the guard at start up"
                        if guarded
                        else (
                            f"{spawn['function']} starts a process at {site}, it is reached "
                            "from an entry point, and nothing in this module writes a "
                            "bootstrap that installs the guard"
                            if reachable
                            else (
                                f"{spawn['function']} starts a process at {site}, no entry "
                                "point in this tree reaches it, and whether it runs inside a "
                                "guarded child is not established here"
                            )
                        )
                    ),
                    "site": site,
                    "entry_points": reachable,
                    "entry_points_truncated": reachable_truncated,
                    "crosses_a_process_boundary": True,
                }
            )

    covered = [row for row in rows if row["verdict"] == "covered"]
    stats = {
        "install_functions": len(targets),
        "direct_callers": sum(len(reverse.get(target, [])) for target in targets),
        "bootstraps": len(bootstraps),
        "process_boundaries": len(spawns),
        "rows": len(rows),
        "covered": len(covered),
        "not_covered": sum(1 for row in rows if row["verdict"] == "not covered"),
        "unknown": sum(1 for row in rows if row["verdict"] == "unknown"),
        "python_files_parsed": parsed_files,
        "python_files_unparsed": len(errors),
    }

    return {
        "schema": SCHEMA_ID,
        "method": METHOD,
        "stats": stats,
        "installs": [
            {
                "install": target,
                "direct_callers": reverse.get(target, []),
                "bootstraps": [
                    item.as_dict() for item in bootstraps if item.install == target
                ],
                "process_boundaries": [
                    item
                    for item in spawns
                    if item["file"]
                    in {write["file"] for b in bootstraps if b.install == target for write in b.writes}
                ],
            }
            for target in targets
        ],
        "rows": rows,
        "unparsed_files": errors,
        "limits": [
            "A bootstrap is found by reading string constants. A guard installed by "
            "a shell wrapper, a container entrypoint or a build step outside this "
            "tree is not seen, and a path that depends on one is reported as "
            "unknown only when the tree shows a process boundary.",
            "A process boundary is a call to subprocess or os.exec*. A tool that "
            "sends from inside the app process, or one started by a mechanism not "
            "in this tree, is not counted as a boundary.",
            "Whether the child's environment actually carries the bootstrap path is "
            "read from the same module that writes the bootstrap, not from the "
            "process's own environment at run time.",
        ],
    }
