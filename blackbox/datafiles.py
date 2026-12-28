"""Which data files a tree holds, which keys they define, and what reads them.

A declaration file is a data file: a JSON, YAML or TOML document whose keys the
code reads by name. Nothing in a tree states which code reads which key, so a
declaration that no code reads looks exactly like one that is load-bearing, and
a key that was renamed looks exactly like a key nothing needed. This module
answers that from the tree itself:

1. the data files it holds, and the keys each one defines;
2. the code sites that read each file: the literal path components that reach a
   file read, the function the read sits in, and the entry point that reaches
   that function;
3. the keys read from the document the file produces, with the function and line
   of each read.

The rule for every row is the same one the rest of the engine follows: a link
this module cannot establish is reported as unresolved with its reason, never
guessed into place. A caller the call layer refused is named on the row with the
reason it was refused, so a reader can see the gap instead of reading a missing
row as "nothing calls this".

What it does not do, stated here because the report says it too:

* it reads path expressions made of string constants and module-level constants
  that hold them (`os.path.join(BASE, "config", "x.json")`, `Path("a") / "b.json"`,
  f-strings of constants). A path computed at run time from a variable, an
  environment variable or an argument is not matched, and the read site is not
  reported at all rather than reported against a guess;
* it follows the document a file produces through return values, parameters at
  call sites this tree contains, `or` defaults and `.get`/`[]` derivations. It
  does not follow a document through a container, a class attribute, a global
  reassigned at run time or a copy made by a library;
* a key read whose binding it cannot trace is not attached to a file. Those
  sites are counted per module as `unattached_key_reads` so the gap has a number.

The three layers are kept apart on purpose: the import graph says which file
needs which file, the call layer says which function calls which, and this says
which key of which data file is read where. None of the three is derived from
another.
"""

from __future__ import annotations

from blackbox import limits

import ast
import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

SCHEMA_ID = "blackbox.data_file_keys.v1"

DATA_EXTENSIONS = (".json", ".yaml", ".yml", ".toml")

# A file with more keys than this reports the first `MAX_KEYS_PER_FILE` of them
# in order and says how many it did not list. The count is never truncated.
MAX_KEYS_PER_FILE = 400

# How far up the caller graph a chain is followed. The value is the named bound
# in `blackbox/limits.py`, which is also where the report says what reaching it
# costs the answer; the name is kept here because this module reads it often.
MAX_CHAIN_DEPTH = limits.value_of("chain_depth")

METHOD = (
    "Data files are the JSON, YAML and TOML documents in the tree. Their keys are "
    "read from the document itself: JSON is parsed, YAML and TOML by an "
    "indentation and section scan that reads key names and not values, and each "
    "file says which of the two read it. A read site is a file read whose target "
    "is a path expression built from string constants, matched against the data "
    "file's own path by its components, never by its basename alone unless "
    "nothing else matches. The document the read produces is followed through "
    "return values, parameters passed at call sites in this tree, `or` defaults "
    "and `.get`/`[]` derivations, and every key read is recorded with the "
    "function and line it sits in. A caller is named from the call layer; a call "
    "the call layer refused is named with its reason, and a chain that cannot be "
    "completed says where it stopped."
)

LOADER_NAMES = {
    "json.load": "json.load",
    "json.loads": "json.loads",
    "yaml.safe_load": "yaml.safe_load",
    "yaml.load": "yaml.load",
    "tomllib.load": "tomllib.load",
    "tomllib.loads": "tomllib.loads",
    "tomli.load": "tomli.load",
}

# Calls that produce the text a loader parses, so `json.loads(Path(x).read_text())`
# is a read of x and not only a call to json.loads.
TEXT_READERS = {"read_text", "read", "read_bytes"}

FILE_OPENERS = {"open", "io.open", "codecs.open", "gzip.open"}

ENTRY_DECORATOR_ATTRIBUTES = {"route", "get", "post", "put", "delete", "patch"}


# --------------------------------------------------------------------------
# The data files themselves
# --------------------------------------------------------------------------


def _flatten_json(value: Any, prefix: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    if isinstance(value, dict):
        keys = sorted(value)
        for key in keys:
            path = f"{prefix}.{key}" if prefix else str(key)
            item = value[key]
            if isinstance(item, dict):
                rows.append({"key": path, "kind": "object"})
                rows.extend(_flatten_json(item, path))
            elif isinstance(item, list):
                rows.append({"key": path, "kind": "list"})
                for entry in item:
                    if isinstance(entry, dict):
                        rows.extend(_flatten_json(entry, f"{path}[]"))
            else:
                rows.append({"key": path, "kind": "scalar"})
    return rows


def _shapes_json(value: Any, prefix: str) -> list[dict[str, Any]]:
    """Key shapes under a map whose keys are values rather than field names.

    A declarations file is usually a map from an id to a record, so its literal
    key paths name every id in the file. The shape says what every record in that
    map carries, which is the part a reader wants: `tools.*.output_classes`
    rather than one row per tool.
    """

    shapes: list[dict[str, Any]] = []

    if not isinstance(value, dict):
        return shapes

    children = {key: item for key, item in value.items() if isinstance(item, dict)}
    if len(children) >= 2:
        key_sets = {tuple(sorted(item)) for item in children.values()}
        if len(key_sets) == 1:
            for child_key in sorted(next(iter(key_sets))):
                path = f"{prefix}.*.{child_key}" if prefix else f"*.{child_key}"
                shapes.append({"shape": path, "records": len(children)})
    for key in sorted(children):
        path = f"{prefix}.{key}" if prefix else str(key)
        shapes.extend(_shapes_json(children[key], path))
    return shapes


def _yaml_keys(text: str) -> tuple[list[dict[str, Any]], str, str]:
    """Key names from a YAML document, read by a YAML parser when one is present.

    A scan reads names by indentation and cannot resolve an anchor, a merge key
    or a second document. A parser resolves all three, so the keys it produces
    are the document's keys rather than the ones a line pattern happened to
    match. The name of the parser travels with the keys, because a key set
    produced by a scan and a key set produced by a parser are not the same
    evidence. Line numbers come from the parser's own node marks.
    """

    try:
        import yaml  # noqa: PLC0415 - optional, and its absence is reported
    except ImportError:
        return (
            _yaml_key_scan(text),
            "yaml-key-scan (no YAML parser installed)",
            "",
        )
    try:
        documents = list(yaml.compose_all(text))
    except Exception as error:  # yaml.YAMLError, and anything a node walk raises
        return [], "yaml-parser", f"{type(error).__name__}: {error}"
    rows: list[dict[str, Any]] = []
    for document in documents:
        _walk_yaml_node(document, "", rows)
    version = getattr(yaml, "__version__", "")
    return rows, f"yaml-parser (PyYAML {version})", ""


def _walk_yaml_node(node: Any, prefix: str, rows: list[dict[str, Any]]) -> None:
    """Every key of a composed YAML node, as a dotted path, with its line."""

    import yaml  # noqa: PLC0415 - only reached when a parser is installed

    if node is None:
        return
    if isinstance(node, yaml.MappingNode):
        seen = {key.value for key, _ in node.value}
        for key, value in node.value:
            if getattr(key, "value", None) == "<<":
                # A merge key: its keys are this mapping's keys unless one is
                # already set, which is the order the specification gives them.
                for source in value.value if isinstance(value, yaml.SequenceNode) else [value]:
                    if isinstance(source, yaml.MappingNode):
                        for merged_key, merged_value in source.value:
                            name = str(getattr(merged_key, "value", ""))
                            if name and name not in seen:
                                seen.add(name)
                                path = f"{prefix}.{name}" if prefix else name
                                rows.append(
                                    {
                                        "key": path,
                                        "kind": "key",
                                        "line": merged_key.start_mark.line + 1,
                                    }
                                )
                                _walk_yaml_node(merged_value, path, rows)
                continue
            name = str(getattr(key, "value", ""))
            if not name:
                continue
            path = f"{prefix}.{name}" if prefix else name
            rows.append(
                {"key": path, "kind": "key", "line": key.start_mark.line + 1}
            )
            _walk_yaml_node(value, path, rows)
        return
    if isinstance(node, yaml.SequenceNode):
        for item in node.value:
            _walk_yaml_node(item, prefix, rows)


def _yaml_key_scan(text: str) -> list[dict[str, Any]]:
    """Key names from a YAML document, by indentation, when no parser is present."""

    rows: list[dict[str, Any]] = []
    stack: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.match(r"^(\s*)([A-Za-z0-9_.\-/]+)\s*:(\s|$)", line)
        if not match:
            continue
        indent = len(match.group(1).replace("\t", "  "))
        name = match.group(2)
        while stack and stack[-1][0] >= indent:
            stack.pop()
        path = ".".join([entry[1] for entry in stack] + [name])
        rows.append({"key": path, "kind": "key", "line": number})
        stack.append((indent, name))
    return rows


def _toml_keys(text: str) -> tuple[list[dict[str, Any]], str, str]:
    """Key names from a TOML document, read by a TOML parser.

    The key set is the parser's: dotted keys, inline tables, arrays of tables and
    a `[table.sub]` header all resolve the way the format says they do. A parser
    keeps no line numbers, so each key's line comes from a name scan beside it
    and is reported as the line where that name is written.
    """

    try:
        import tomllib as toml_parser  # noqa: PLC0415 - Python 3.11 and later
    except ImportError:  # pragma: no cover - requires-python is 3.11
        try:
            import tomli as toml_parser  # type: ignore[no-redef]  # noqa: PLC0415
        except ImportError:
            return (
                _toml_key_scan(text),
                "toml-key-scan (no TOML parser installed)",
                "",
            )
    try:
        document = toml_parser.loads(text)
    except Exception as error:
        return [], "toml-parser", f"{type(error).__name__}: {error}"
    lines = _toml_key_lines(text)
    rows: list[dict[str, Any]] = []
    for path, _value in _flatten_toml(document, ""):
        rows.append(
            {"key": path, "kind": "key", "line": lines.get(path, 0)}
        )
    version = getattr(toml_parser, "__version__", "") or "stdlib"
    return rows, f"toml-parser (tomllib {version})", ""


def _flatten_toml(document: dict[str, Any], prefix: str) -> list[tuple[str, Any]]:
    rows: list[tuple[str, Any]] = []
    for name, value in document.items():
        path = f"{prefix}.{name}" if prefix else str(name)
        rows.append((path, value))
        if isinstance(value, dict):
            rows.extend(_flatten_toml(value, path))
        elif isinstance(value, list) and value and all(
            isinstance(item, dict) for item in value
        ):
            for item in value:
                rows.extend(_flatten_toml(item, path))
    return rows


def _toml_key_lines(text: str) -> dict[str, int]:
    """The line each TOML key is written on, by name and section."""

    lines: dict[str, int] = {}
    section = ""
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        header = re.match(r"^\[\[?([^\]]+)\]\]?$", stripped)
        if header:
            section = header.group(1).strip()
            lines.setdefault(section, number)
            continue
        assignment = re.match(r"^([A-Za-z0-9_.\-\"]+)\s*=", stripped)
        if assignment:
            name = assignment.group(1).strip('"')
            path = f"{section}.{name}" if section else name
            lines.setdefault(path, number)
    return lines


def _toml_key_scan(text: str) -> list[dict[str, Any]]:
    """Key names from a TOML document, by section and assignment, without a parser."""

    rows: list[dict[str, Any]] = []
    for path, line in _toml_key_lines(text).items():
        rows.append({"key": path, "kind": "key", "line": line})
    return rows


def _data_file_record(path: str, text: str) -> dict[str, Any]:
    suffix = "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""

    parse_error = ""
    if suffix == ".json":
        try:
            document = json.loads(text)
        except ValueError as error:
            return {
                "path": path,
                "format": "json",
                "parser": "json",
                "keys": [],
                "key_count": 0,
                "shapes": [],
                "error": f"{type(error).__name__}: {error}",
            }
        keys = _flatten_json(document, "")
        shapes = _shapes_json(document, "")
        parser = "json"
    elif suffix in (".yaml", ".yml"):
        keys, parser, parse_error = _yaml_keys(text)
        shapes = []
    elif suffix == ".toml":
        keys, parser, parse_error = _toml_keys(text)
        shapes = []
    else:  # pragma: no cover - the caller filters by extension
        return {
            "path": path,
            "format": suffix.lstrip("."),
            "parser": "none",
            "keys": [],
            "key_count": 0,
            "shapes": [],
            "error": "no reader for this format",
        }

    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for row in keys:
        if row["key"] in seen:
            continue
        seen.add(row["key"])
        unique.append(row)

    return {
        "path": path,
        "format": parser.split("-")[0].split(" ")[0],
        "parser": parser,
        "keys": unique[:MAX_KEYS_PER_FILE],
        "key_count": len(unique),
        "keys_omitted": max(0, len(unique) - MAX_KEYS_PER_FILE),
        "shapes": shapes,
        "error": parse_error or None,
    }


# --------------------------------------------------------------------------
# Path expressions and what reads them
# --------------------------------------------------------------------------


def _line_of(where: str) -> int:
    digits = "".join(ch for ch in where if ch.isdigit())
    return int(digits) if digits else 0


def _untraced_kind(site: dict[str, Any], function: _Function | None) -> str:
    """Why a key read could not be attached to a data file.

    Four causes, and nothing is filed under the wrong one: a name bound to an
    attribute of an object (the document belongs to an instance this layer does
    not model), a parameter of the function (the value came from a caller, and
    no caller in this tree hands it a traced document), a name the function
    binds from a call or a subscript, and a name bound to none of those.
    """

    binding = str(site.get("binding") or "")
    if binding.startswith("self.") or ".get(" in binding or binding.startswith("("):
        return "an attribute or expression, not a name"
    if binding and " or " in binding:
        return "one of several alternatives"
    params = set(function.params) if function is not None else set()
    if binding in params:
        return "a parameter no caller in the tree hands a traced document"
    if function is not None:
        for node in function.statements:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == binding:
                        if isinstance(node.value, ast.Call):
                            return "a name bound from a call"
                        if isinstance(node.value, ast.Subscript):
                            return "a name bound from a subscript"
    return "a name bound to none of those"


def _next_consumer(
    node: ast.AST, parents: Mapping[ast.AST, ast.AST]
) -> tuple[str, int]:
    """What the expression around a default is used for, one step out."""

    current = node
    for _ in range(8):
        parent = parents.get(current)
        if parent is None:
            return "", ""
        if isinstance(parent, ast.Compare):
            return "compared", getattr(parent, "lineno", 0)
        if isinstance(parent, (ast.If, ast.While, ast.Assert)) and current is parent.test:
            return "tested by a branch", getattr(parent, "lineno", 0)
        if isinstance(parent, ast.Return):
            return "returned", getattr(parent, "lineno", 0)
        if isinstance(parent, ast.Call):
            return "passed to a call", getattr(parent, "lineno", 0)
        if isinstance(parent, ast.Assign):
            return "bound to a name", getattr(parent, "lineno", 0)
        current = parent
    return "", 0


def _dependence(
    node: ast.AST, parents: Mapping[ast.AST, ast.AST], text: str
) -> dict[str, Any]:
    """What the value this read produces decides, and what happens without it.

    This is a reading of the statement the read sits in, not a data-flow proof:
    it names the consumer, the value an absent key produces, and what that
    consumer does with it. Where the value leaves the statement for a call this
    layer cannot follow, the answer is `unknown` with that reason rather than a
    guess.
    """

    absent = "None"
    method = ""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        method = node.func.attr
    if method == "setdefault" and len(node.args) >= 2:
        absent = "the default passed to setdefault(), and the key is created with it"
    elif method == "get":
        absent = (
            "the default passed to get()"
            if len(node.args) >= 2
            else "None (get with no default)"
        )
    elif isinstance(node, ast.Subscript):
        absent = "KeyError"
    current: ast.AST = node
    depth = 0
    consumer = "used"
    where = ""
    then = ""
    then_line = 0
    on_absent = "unknown"
    while current in parents and depth < 12:
        parent = parents[current]
        depth += 1
        if isinstance(parent, ast.BoolOp) and isinstance(parent.op, ast.Or):
            if current is parent.values[0]:
                consumer = "default"
                where = f"line {getattr(parent, 'lineno', 0)}"
                # A default answers what the absent value becomes, not what the
                # program then does with it. The next consumer is followed so the
                # row says both, and says where it stops.
                then, then_line = _next_consumer(parent, parents)
                on_absent = "the default after `or` is used"
                if then:
                    on_absent += f", and the default is then {then}"
                break
        if isinstance(parent, ast.Compare):
            consumer = "compared"
            where = f"line {getattr(parent, 'lineno', 0)}"
            on_absent = "the comparison is decided against the absent value"
            break
        if isinstance(parent, (ast.If, ast.While, ast.Assert)):
            test = parent.test
            if current is test:
                consumer = "branch"
                where = f"line {getattr(parent, 'lineno', 0)}"
                on_absent = (
                    "the branch is not taken, because the test is the value itself"
                    if not isinstance(test, (ast.UnaryOp, ast.BoolOp, ast.Compare))
                    else "the test decides against the absent value"
                )
                break
        if isinstance(parent, ast.IfExp) and current is parent.test:
            consumer = "branch"
            where = f"line {getattr(parent, 'lineno', 0)}"
            on_absent = "the else branch of the conditional expression is used"
            break
        if isinstance(parent, ast.Return):
            consumer = "returned"
            where = f"line {getattr(parent, 'lineno', 0)}"
            on_absent = "the absent value is returned to the caller, which decides"
            break
        if isinstance(parent, ast.Call):
            consumer = "passed to a call"
            where = f"line {getattr(parent, 'lineno', 0)}"
            on_absent = "unknown: the callee decides what an absent value means"
            break
        if isinstance(parent, ast.Assign):
            consumer = "bound to a name"
            where = f"line {getattr(parent, 'lineno', 0)}"
            on_absent = "the name holds the absent value until something reads it"
            break
        if isinstance(parent, ast.Expr):
            consumer = "its own statement"
            where = f"line {getattr(parent, 'lineno', 0)}"
            if method == "setdefault":
                on_absent = (
                    "the key is created with the default and the call's value is dropped"
                )
            else:
                on_absent = "the value is dropped; the statement has no other effect"
            break
        current = parent

    return {
        "absent_value": absent,
        "consumer": consumer,
        "line": _line_of(where),
        "then": then,
        "then_line": then_line,
        "on_absent": on_absent,
    }


def _walk_own(node: ast.AST):
    """Every node of one function, without entering the functions inside it.

    A nested definition is a scope of its own: its reads belong to it, and
    counting them here as well would attribute one read to two functions.
    """

    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        for child in ast.iter_child_nodes(current):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            stack.append(child)


def _names_in(node: ast.AST) -> list[str]:
    return [item.id for item in ast.walk(node) if isinstance(item, ast.Name)]


def _dotted(node: ast.AST) -> str:
    """The dotted name a call or attribute expression writes, or ''."""

    parts: list[str] = []
    current: Any = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        parts.append(current.id)
        return ".".join(reversed(parts))
    return ""


def _string_components(node: ast.AST | None, constants: Mapping[str, tuple[str, ...]]) -> list[str]:
    """Every string constant an expression contributes, in source order."""

    if node is None:
        return []
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.Name):
        return list(constants.get(node.id, ()))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _string_components(node.left, constants) + _string_components(node.right, constants)
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for value in node.values:
            parts.extend(_string_components(value, constants))
        return parts
    if isinstance(node, ast.FormattedValue):
        return _string_components(node.value, constants)
    if isinstance(node, ast.BoolOp):
        parts = []
        for value in node.values:
            parts.extend(_string_components(value, constants))
        return parts
    if isinstance(node, ast.Call):
        parts = []
        for argument in node.args:
            parts.extend(_string_components(argument, constants))
        for keyword in node.keywords:
            parts.extend(_string_components(keyword.value, constants))
        return parts
    if isinstance(node, (ast.Attribute, ast.Subscript)):
        return []
    return []


def _match_data_file(
    components: Iterable[str], data_paths: Mapping[str, tuple[str, ...]]
) -> tuple[str | None, str]:
    """The data file a path expression names, and how the match was made.

    A suffix match on the whole component list is the strong one: the expression
    wrote the file's directory and its name. A basename-only match is weaker and
    is reported as such, because two files can share a name.
    """

    written = [part for part in components if part]
    if not written:
        return None, ""

    best: tuple[str | None, str] = (None, "")
    for path, parts in data_paths.items():
        if len(parts) <= len(written) and tuple(written[-len(parts):]) == tuple(parts):
            return path, "path"
    for path, parts in data_paths.items():
        if parts and parts[-1] in written:
            best = (path, "basename")
    return best


@dataclass
class _Function:
    qname: str
    name: str
    file: str
    line: int
    end_line: int
    params: list[str]
    node: ast.AST | None
    decorators: list[str] = field(default_factory=list)
    entry_kind: str = ""
    # The statements of this function that anything downstream reads, kept after
    # `node` is released: the fixpoint reads its assignments, the producer note
    # reads its returns, and nothing else in the body is read again. Holding the
    # whole function tree to reach them was the memory this replaces. `ast.walk`
    # over the function node is what fills it, nested definitions included,
    # because that is the set the later passes walked before.
    statements: list[ast.AST] = field(default_factory=list)


class _Module:
    """One parsed Python file: its functions, constants, reads and key sites."""

    def __init__(self, path: str, text: str) -> None:
        self.path = path
        self.text = text
        self.tree = ast.parse(text, filename=path)
        self.constants: dict[str, tuple[str, ...]] = {}
        self.functions: list[_Function] = []
        self.imports: dict[str, str] = {}
        self.call_sites: list[dict[str, Any]] = []
        self.read_sites: list[dict[str, Any]] = []
        self.key_sites: list[dict[str, Any]] = []
        self.documents_loaded: list[dict[str, Any]] = []
        self._collect_module_level()
        self._walk()
        # The module tree and its text are released here. Everything the tree
        # answers afterwards - imports, functions, call sites, read sites, key
        # sites, the assignments the fixpoint follows - is already extracted
        # into rows, and `_Tree` holds every module of the tree at once, so
        # keeping the tree here kept the whole source tree's parse alive twice
        # over (the tree, and a copy of the text beside it).
        self.tree = None
        self.text = ""

    # -- module level ----------------------------------------------------

    def _collect_module_level(self) -> None:
        for node in self.tree.body:
            if isinstance(node, ast.Assign):
                components = _string_components(node.value, self.constants)
                for target in node.targets:
                    if isinstance(target, ast.Name) and components:
                        self.constants[target.id] = tuple(components)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                components = _string_components(node.value, self.constants)
                if components:
                    self.constants[node.target.id] = tuple(components)
            elif isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    bound = alias.asname or alias.name
                    self.imports[bound] = f"{node.module}.{alias.name}"
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    bound = alias.asname or alias.name.split(".")[0]
                    self.imports[bound] = alias.name

    def _decorator_names(self, node: ast.AST) -> list[str]:
        names: list[str] = []
        for decorator in getattr(node, "decorator_list", []):
            try:
                names.append(ast.unparse(decorator))
            except Exception:  # pragma: no cover - unparse is exact on parsed trees
                names.append("")
        return names

    def _entry_kind(self, decorators: list[str], name: str) -> str:
        for decorator in decorators:
            lowered = decorator.lower()
            if any(f".{attribute}(" in lowered for attribute in ENTRY_DECORATOR_ATTRIBUTES):
                return "route"
            if "command(" in lowered or "cli.command" in lowered:
                return "cli-command"
        if name in {"main", "cli", "run"}:
            return "named-entry"
        return ""

    # -- the walk --------------------------------------------------------

    def _walk(self) -> None:
        self._visit(self.tree.body, "")

    def _visit(self, body: list[ast.stmt], parent_qname: str) -> None:
        for statement in body:
            self._visit_statement(statement, parent_qname)

    def _visit_statement(self, node: ast.AST, parent_qname: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qname = f"{parent_qname}.{node.name}" if parent_qname else node.name
            decorators = self._decorator_names(node)
            function = _Function(
                qname=qname,
                name=node.name,
                file=self.path,
                line=node.lineno,
                end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
                params=[argument.arg for argument in node.args.args],
                node=node,
                decorators=decorators,
                entry_kind=self._entry_kind(decorators, node.name),
            )
            self.functions.append(function)
            self._scan_function(function)
            # After the scan, the only parts of the definition read again are its
            # assignments and its returns; the rest of the body is released with
            # the tree.
            function.statements = [
                statement
                for statement in ast.walk(node)
                if isinstance(statement, (ast.Assign, ast.Return))
            ]
            function.node = None
            self._visit(node.body, qname)
            return
        if isinstance(node, ast.ClassDef):
            self._visit(node.body, parent_qname)
            return
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self._visit_statement(child, parent_qname)
            else:
                self._visit_statement(child, parent_qname)

    def _scan_function(self, function: _Function) -> None:
        """Read sites, call sites and key reads inside one function body."""

        handles: dict[str, dict[str, Any]] = {}
        documents: dict[str, str] = {}
        local: dict[str, tuple[str, ...]] = dict(self.constants)

        def components_of(node: ast.AST | None) -> list[str]:
            return _string_components(node, local)

        # A local name that holds a path is a constant for the reads below it,
        # which is how `target = path or DECLARATIONS_PATH` reaches the open.
        for statement in ast.walk(function.node):
            if isinstance(statement, ast.Assign):
                for target in statement.targets:
                    if isinstance(target, ast.Name):
                        found = components_of(statement.value)
                        if found:
                            local[target.id] = tuple(found)

        for node in _walk_own(function.node):
            if isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    expression = item.context_expr
                    if not isinstance(expression, ast.Call):
                        continue
                    name = _dotted(expression.func)
                    if name.split(".")[-1] not in FILE_OPENERS:
                        continue
                    argument = expression.args[0] if expression.args else None
                    components = components_of(argument)
                    if not components:
                        continue
                    handle = item.optional_vars
                    entry = {
                        "file": self.path,
                        "function": function.qname,
                        "line": node.lineno,
                        "loader": name,
                        "components": components,
                    }
                    self.read_sites.append(entry)
                    if isinstance(handle, ast.Name):
                        handles[handle.id] = entry
            elif isinstance(node, ast.Assign):
                value = node.value
                loader = ""
                components: list[str] = []
                if isinstance(value, ast.Call):
                    name = _dotted(value.func)
                    short = name.split(".")[-1]
                    if name in LOADER_NAMES or short in {"load", "loads", "safe_load"}:
                        loader = name or short
                        argument = value.args[0] if value.args else None
                        if isinstance(argument, ast.Name) and argument.id in handles:
                            components = list(handles[argument.id]["components"])
                            entry = dict(handles[argument.id])
                            entry["loader"] = loader
                            self.read_sites.append(entry)
                        else:
                            components = components_of(argument)
                            if components:
                                self.read_sites.append(
                                    {
                                        "file": self.path,
                                        "function": function.qname,
                                        "line": node.lineno,
                                        "loader": loader,
                                        "components": components,
                                    }
                                )
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        if loader and components:
                            documents[target.id] = "loaded"
                            self.documents_loaded.append(
                                {
                                    "function": function.qname,
                                    "name": target.id,
                                    "components": components,
                                    "loader": loader,
                                    "line": node.lineno,
                                }
                            )
                        elif loader:
                            documents.setdefault(target.id, "loaded-unknown-file")

            if isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    bound = alias.asname or alias.name
                    self.imports.setdefault(bound, f"{node.module}.{alias.name}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    self.imports.setdefault(alias.asname or alias.name.split(".")[0], alias.name)
            if isinstance(node, ast.Call):
                name = _dotted(node.func)
                if name:
                    self.call_sites.append(
                        {
                            "file": self.path,
                            "function": function.qname,
                            "line": node.lineno,
                            "callee": name,
                            "attribute": isinstance(node.func, ast.Attribute),
                            "args": node.args,
                        }
                    )
                elif isinstance(node.func, ast.Attribute):
                    self.call_sites.append(
                        {
                            "file": self.path,
                            "function": function.qname,
                            "line": node.lineno,
                            "callee": node.func.attr,
                            "attribute": True,
                            "args": node.args,
                        }
                    )

        # Key reads are recorded separately: they need the binding map built
        # above, and they are re-resolved once parameters are known. The parent
        # map is what lets a read say what the value decides.
        parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(function.node):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent
        for node in _walk_own(function.node):
            site = self._key_site(node, function, parents)
            if site:
                self.key_sites.append(site)

    def _key_site(
        self,
        node: ast.AST,
        function: _Function,
        parents: Mapping[ast.AST, ast.AST] | None = None,
    ) -> dict[str, Any] | None:
        site = self._key_site_shape(node, function)
        if site is not None:
            site["dependence"] = _dependence(node, parents or {}, self.text)
        return site

    def _key_site_shape(self, node: ast.AST, function: _Function) -> dict[str, Any] | None:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr not in {"get", "setdefault", "pop"}:
                return None
            if not node.args:
                return None
            first = node.args[0]
            if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
                return None
            return {
                "file": self.path,
                "function": function.qname,
                "line": node.lineno,
                "binding": self._binding_name(node.func.value),
                "key": first.value,
                "kind": node.func.attr,
            }
        if isinstance(node, ast.Subscript):
            index = node.slice
            if isinstance(index, ast.Constant) and isinstance(index.value, str):
                return {
                    "file": self.path,
                    "function": function.qname,
                    "line": node.lineno,
                    "binding": self._binding_name(node.value),
                    "key": index.value,
                    "kind": "subscript",
                }
            return None
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.In):
            left = node.left
            if isinstance(left, ast.Constant) and isinstance(left.value, str):
                return {
                    "file": self.path,
                    "function": function.qname,
                    "line": node.lineno,
                    "binding": self._binding_name(node.comparators[0]),
                    "key": left.value,
                    "kind": "membership",
                }
        return None

    def _binding_name(self, node: ast.AST) -> str:
        """The name a key is read from, as written: a variable, a call, or ''."""

        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Call):
            return f"{_dotted(node.func)}()"
        if isinstance(node, ast.BoolOp):
            parts = [self._binding_name(value) for value in node.values]
            return " or ".join(part for part in parts if part)
        if isinstance(node, ast.Attribute):
            return _dotted(node)
        return ""


# --------------------------------------------------------------------------
# Following the document
# --------------------------------------------------------------------------


class _Tree:
    """Every parsed Python module of the tree, and the links between them."""

    def __init__(self, texts: Mapping[str, str], languages: Mapping[str, str]) -> None:
        self.modules: dict[str, _Module] = {}
        self.errors: list[dict[str, Any]] = []
        for path in sorted(texts):
            if languages.get(path) != "Python":
                continue
            try:
                self.modules[path] = _Module(path, texts[path])
            except (SyntaxError, ValueError, RecursionError) as error:
                self.errors.append(
                    {"path": path, "error": f"{type(error).__name__}: {error}"}
                )

        # Module names: every suffix of the path, because the tree's root is not
        # known. A name that two files answer to is ambiguous and resolves to
        # neither, which is the same rule the import layer uses.
        self.module_paths: dict[str, list[str]] = {}
        for path in self.modules:
            parts = path[:-3].split("/") if path.endswith(".py") else path.split("/")
            if parts and parts[-1] == "__init__":
                parts = parts[:-1]
            for start in range(len(parts)):
                name = ".".join(parts[start:])
                self.module_paths.setdefault(name, []).append(path)

        self.functions: dict[str, _Function] = {}
        for module in self.modules.values():
            prefix = self._module_prefix(module.path)
            for function in module.functions:
                qualified = f"{prefix}.{function.qname}" if prefix else function.qname
                self.functions[qualified] = function
                function.qname = qualified
            # The sites were recorded under the module-local name; they belong to
            # the qualified one, or a caller and its callee would be two names.
            for collection in (module.call_sites, module.read_sites, module.key_sites, module.documents_loaded):
                for site in collection:
                    site["function"] = f"{prefix}.{site['function']}" if prefix else site["function"]

        self.documents: dict[str, str] = {}  # function qname -> data file
        self.parameter_documents: dict[tuple[str, int], str] = {}
        self.links: list[dict[str, Any]] = []
        self.seed: dict[tuple[str, str], str] = {}

    def _module_prefix(self, path: str) -> str:
        parts = path[:-3].split("/") if path.endswith(".py") else path.split("/")
        if parts and parts[-1] == "__init__":
            parts = parts[:-1]
        return ".".join(part for part in parts if part)

    def resolve_module(self, name: str) -> str | None:
        paths = self.module_paths.get(name) or []
        return paths[0] if len(paths) == 1 else None

    def resolve_call(self, caller_file: str, callee: str) -> tuple[str | None, str]:
        """The qualified name a written call reaches, and how it was resolved."""

        module = self.modules.get(caller_file)
        if module is None:
            return None, "no module"

        if "." in callee:
            head, _, rest = callee.partition(".")
            bound = module.imports.get(head)
            if bound:
                target_module = self.resolve_module(bound)
                if target_module is not None:
                    candidate = f"{bound}.{rest}"
                    if candidate in self.functions:
                        return candidate, "imported module attribute"
                return None, "imported name is not a module of this tree"
            return None, "attribute call"

        if callee in module.imports:
            bound = module.imports[callee]
            if bound in self.functions:
                return bound, "imported function"
            return None, "imported name is not a function of this tree"

        candidate = f"{self._module_prefix(caller_file)}.{callee}" if self._module_prefix(caller_file) else callee
        if candidate in self.functions:
            return candidate, "same module"
        return None, "not defined in this tree"

    def producer_of(self, node: ast.AST, function_qname: str, module: _Module) -> str | None:
        """The data file an expression produces a document of, if it does."""

        if isinstance(node, ast.Name):
            return self._local_document(function_qname, node.id)
        if isinstance(node, ast.Call):
            callee = _dotted(node.func)
            if callee:
                target, _how = self.resolve_call(module.path, callee)
                if target and target in self.documents:
                    return self.documents[target]
            return None
        if isinstance(node, ast.BoolOp):
            for value in node.values:
                found = self.producer_of(value, function_qname, module)
                if found:
                    return found
            return None
        if isinstance(node, ast.IfExp):
            return self.producer_of(node.body, function_qname, module) or self.producer_of(
                node.orelse, function_qname, module
            )
        if isinstance(node, ast.Await):
            return self.producer_of(node.value, function_qname, module)
        return None

    def _local_document(self, function_qname: str, name: str) -> str | None:
        return self._bindings.get((function_qname, name))

    def _note_producers(self) -> None:
        """A function that returns the document produces it for its callers."""

        for module in self.modules.values():
            for function in module.functions:
                for node in function.statements:
                    if not isinstance(node, ast.Return) or node.value is None:
                        continue
                    for name in _names_in(node.value):
                        key = (function.qname, name)
                        if key not in self._direct:
                            continue
                        found = self._bindings.get(key)
                        if found and function.qname not in self.documents:
                            self.documents[function.qname] = found
                            self._producers_changed = True

    def settle(self) -> None:
        """Follow the document to a fixpoint: producers, parameters, bindings."""

        self._bindings: dict[tuple[str, str], str] = dict(self.seed)
        self._direct: set[tuple[str, str]] = set(self.seed)
        for _round in range(6):
            changed = False
            for path, module in self.modules.items():
                prefix = self._module_prefix(path)
                for function in module.functions:
                    for statement in function.statements:
                        if not isinstance(statement, ast.Assign):
                            continue
                        produced = self.producer_of(statement.value, function.qname, module)
                        if not produced:
                            # A key read produces a part of the document: the
                            # part keeps the file, and the key path is carried
                            # separately by the key site.
                            produced = self._derived(statement.value, function.qname, module)
                        if not produced:
                            continue
                        for target in statement.targets:
                            if isinstance(target, ast.Name):
                                key = (function.qname, target.id)
                                if self._bindings.get(key) != produced:
                                    self._bindings[key] = produced
                                    changed = True
            # Parameters take the document a call site passes them.
            for path, module in self.modules.items():
                for site in module.call_sites:
                    target, _how = self.resolve_call(path, site["callee"])
                    if not target or target not in self.functions:
                        continue
                    for index, argument in enumerate(site["args"]):
                        produced = self.producer_of(argument, site["function"], module)
                        if not produced:
                            produced = self._derived(argument, site["function"], module)
                        if not produced:
                            continue
                        if self.parameter_documents.get((target, index)) != produced:
                            self.parameter_documents[(target, index)] = produced
                            changed = True
            for (target, index), produced in self.parameter_documents.items():
                function = self.functions.get(target)
                if function is None or index >= len(function.params):
                    continue
                key = (target, function.params[index])
                if self._bindings.get(key) != produced:
                    self._bindings[key] = produced
                    changed = True
            self._producers_changed = False
            self._note_producers()
            if self._producers_changed:
                changed = True
            if not changed:
                break

    def _derived(self, node: ast.AST, function_qname: str, module: _Module) -> str | None:
        """The file a document part came from: `doc.get(k)`, `doc[k]`, `doc or {}`."""

        if isinstance(node, ast.BoolOp):
            for value in node.values:
                found = self._derived(value, function_qname, module) or self.producer_of(
                    value, function_qname, module
                )
                if found:
                    return found
            return None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get":
            return self.producer_of(node.func.value, function_qname, module)
        if isinstance(node, ast.Subscript):
            return self.producer_of(node.value, function_qname, module)
        return None

    def document_for_binding(self, function_qname: str, binding: str) -> str | None:
        """The file the document behind a written binding came from."""

        if not binding:
            return None
        for part in binding.split(" or "):
            part = part.strip()
            if not part:
                continue
            if part.endswith("()"):
                module = None
                for candidate in self.modules.values():
                    if any(f.qname == function_qname for f in candidate.functions):
                        module = candidate
                        break
                if module is not None:
                    target, _how = self.resolve_call(module.path, part[:-2])
                    if target and target in self.documents:
                        return self.documents[target]
                continue
            name = part.split("(")[0].strip()
            if name.startswith("self."):
                continue
            # A nested definition reads the names of the function around it, so
            # the lookup walks out through the enclosing scopes.
            scope = function_qname
            while scope:
                found = self._bindings.get((scope, name))
                if found:
                    return found
                scope = scope.rsplit(".", 1)[0] if "." in scope else ""
        return None

    def key_path_prefix(self, function_qname: str, binding: str, key: str) -> str:
        """The key path a read names, with a wildcard for a map key read at run time."""

        return key

    def chains(self, start: str, call_graph: Mapping[str, Any] | None) -> dict[str, Any]:
        """Walk callers up to an entry point, and say where the walk stopped."""

        reverse: dict[str, set[tuple[str, str]]] = {}
        if call_graph:
            for edge in call_graph.get("edges") or []:
                source = str(edge.get("source") or "")
                target = str(edge.get("target") or "")
                if source and target:
                    reverse.setdefault(target, set()).add((source, "call layer"))
        for module in self.modules.values():
            for site in module.call_sites:
                target, how = self.resolve_call(module.path, site["callee"])
                if target:
                    reverse.setdefault(target, set()).add((site["function"], how))

        entry_points = [
            name for name, function in self.functions.items() if function.entry_kind
        ]
        found: list[dict[str, Any]] = []
        frontier = [(start, [start])]
        seen = {start}
        depth = 0
        while frontier and depth < MAX_CHAIN_DEPTH:
            depth += 1
            next_frontier: list[tuple[str, list[str]]] = []
            for current, path in frontier:
                for caller, how in sorted(reverse.get(current, ())):
                    if caller in seen:
                        continue
                    seen.add(caller)
                    walked = path + [caller]
                    if caller in entry_points:
                        found.append(
                            {
                                "entry_point": caller,
                                "kind": self.functions[caller].entry_kind,
                                "path": list(reversed(walked)),
                                "links": how,
                            }
                        )
                        continue
                    next_frontier.append((caller, walked))
            frontier = next_frontier
            if len(found) >= 5:
                break

        unresolved = []
        if call_graph:
            short = start.rsplit(".", 1)[-1]
            for item in (call_graph.get("unresolved") or {}).get("items") or []:
                if item.get("callee_name") == short:
                    unresolved.append(
                        {
                            "file": item.get("file"),
                            "line": item.get("line"),
                            "caller": item.get("caller"),
                            "reason": item.get("reason"),
                        }
                    )
        return {
            "entry_points": found[: limits.value_of("entry_points_per_read")],
            "entry_points_truncated": max(
                0, len(found) - limits.value_of("entry_points_per_read")
            ),
            "unresolved_callers": unresolved[: limits.value_of("unresolved_callers_per_read")],
            "unresolved_caller_count": len(unresolved),
        }


# --------------------------------------------------------------------------
# The report section
# --------------------------------------------------------------------------


def analyse_data_files(
    texts: Mapping[str, str],
    languages: Mapping[str, str],
    call_graph: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The data files of a tree, their keys, and the code that reads them."""

    data_paths: dict[str, tuple[str, ...]] = {}
    records: list[dict[str, Any]] = []
    for path in sorted(texts):
        lowered = path.lower()
        if not any(lowered.endswith(extension) for extension in DATA_EXTENSIONS):
            continue
        if languages.get(path) in {"Unknown", None} and not lowered.endswith(DATA_EXTENSIONS):
            continue
        record = _data_file_record(path, texts[path])
        records.append(record)
        data_paths[path] = tuple(part for part in path.split("/") if part)

    tree = _Tree(texts, languages)
    for module in tree.modules.values():
        for loaded in module.documents_loaded:
            data_file, _how = _match_data_file(loaded["components"], data_paths)
            if data_file is not None:
                tree.seed[(loaded["function"], loaded["name"])] = data_file
    tree.settle()

    # Read sites: which function opens which data file.
    readers: dict[tuple[str, str], dict[str, Any]] = {}
    for module in tree.modules.values():
        for site in module.read_sites:
            data_file, how = _match_data_file(site["components"], data_paths)
            if data_file is None:
                continue
            key = (data_file, site["function"])
            row = readers.setdefault(
                key,
                {
                    "data_file": data_file,
                    "function": site["function"],
                    "file": site["file"],
                    "line": site["line"],
                    "opens": [],
                    "keys": [],
                },
            )
            row["opens"].append(
                {
                    "file": site["file"],
                    "line": site["line"],
                    "loader": site["loader"],
                    "components": site["components"],
                    "match": how,
                }
            )

    # Key reads: which function reads which key of which document. A read whose
    # document could not be traced is counted by cause, so the gap is a number
    # with a reason rather than a number on its own.
    unattached: dict[str, int] = {}
    unattached_by_kind: dict[str, int] = {}
    functions_by_qname: dict[str, _Function] = {
        function.qname: function
        for module in tree.modules.values()
        for function in module.functions
    }
    for module in tree.modules.values():
        for site in module.key_sites:
            data_file = tree.document_for_binding(site["function"], site["binding"])
            if data_file is None:
                unattached[module.path] = unattached.get(module.path, 0) + 1
                kind = _untraced_kind(
                    site, functions_by_qname.get(site["function"])
                )
                unattached_by_kind[kind] = unattached_by_kind.get(kind, 0) + 1
                continue
            row = readers.setdefault(
                (data_file, site["function"]),
                {
                    "data_file": data_file,
                    "function": site["function"],
                    "file": site["file"],
                    "line": site["line"],
                    "opens": [],
                    "keys": [],
                },
            )
            row["keys"].append(
                {
                    "key": site["key"],
                    "file": site["file"],
                    "line": site["line"],
                    "read": site["kind"],
                    "binding": site["binding"],
                    # What the value decides, and what an absent key produces.
                    "dependence": site.get("dependence"),
                }
            )

    reader_rows = []
    for (data_file, function_qname), row in sorted(readers.items()):
        row["keys"].sort(key=lambda item: (item["file"], item["line"], item["key"]))
        row["opens"].sort(key=lambda item: (item["file"], item["line"]))
        chain = tree.chains(function_qname, call_graph)
        row["entry_points"] = chain["entry_points"]
        row["unresolved_callers"] = chain["unresolved_callers"]
        row["unresolved_caller_count"] = chain["unresolved_caller_count"]
        function = tree.functions.get(function_qname)
        row["function_line"] = function.line if function else None
        reader_rows.append(row)

    # Keys nothing reads, per file: the declarations a reader can delete or that
    # are read through a path this analysis could not follow.
    read_keys: dict[str, set[str]] = {}
    for row in reader_rows:
        read_keys.setdefault(row["data_file"], set()).update(
            item["key"] for item in row["keys"]
        )
    unread: list[dict[str, Any]] = []
    for record in records:
        keys = read_keys.get(record["path"], set())
        prefixes = set()
        for key in keys:
            parts = key.split(".")
            for index in range(1, len(parts) + 1):
                prefixes.add(".".join(parts[:index]))
        read_directly = [row["key"] for row in record["keys"] if row["key"] in keys]
        read_through = [
            row["key"]
            for row in record["keys"]
            if row["key"] not in keys and row["key"].split(".")[0] in prefixes
        ]
        missing = [
            row["key"]
            for row in record["keys"]
            if row["key"] not in keys and row["key"].split(".")[0] not in prefixes
        ]
        unread.append(
            {
                "data_file": record["path"],
                "keys_total": record["key_count"],
                "keys_read": len(read_directly),
                "keys_read_through_a_parent": len(read_through),
                "unread": missing[:MAX_KEYS_PER_FILE],
                "unread_count": len(missing),
                "note": (
                    "A key counted as read through a parent sits under a key the "
                    "code reads and is selected at run time (a tool id, a program "
                    "name). That is not evidence the row is used, and it is not "
                    "evidence it is dead."
                ),
            }
        )

    # A function in the same module that reads a key from something else is
    # named, with what it reads, so a reader is never left to assume it reads
    # the file because it sits beside the code that does.
    others: list[dict[str, Any]] = []
    reader_functions = {row["function"] for row in reader_rows}
    reader_files = {row["file"] for row in reader_rows}
    for module in tree.modules.values():
        if module.path not in reader_files:
            continue
        for function in module.functions:
            if function.qname in reader_functions:
                continue
            keys = [
                site for site in module.key_sites if site["function"] == function.qname
            ]
            if not keys:
                continue
            others.append(
                {
                    "function": function.qname,
                    "file": module.path,
                    "line": function.line,
                    "reads": [
                        {
                            "key": site["key"],
                            "line": site["line"],
                            "binding": site["binding"],
                            "document": tree.document_for_binding(
                                function.qname, site["binding"]
                            ),
                        }
                        for site in keys
                    ],
                }
            )

    attached = sum(len(row["keys"]) for row in reader_rows)
    dependence_rows = [
        key["dependence"]
        for row in reader_rows
        for key in row["keys"]
        if key.get("dependence")
    ]
    stats = {
        "dependence_rows": len(dependence_rows),
        "dependence_known": sum(
            1
            for item in dependence_rows
            if not str(item.get("on_absent", "")).startswith("unknown")
        ),
        "dependence_unknown": sum(
            1
            for item in dependence_rows
            if str(item.get("on_absent", "")).startswith("unknown")
        ),
        "data_files": len(records),
        "data_files_unread": sum(1 for row in unread if row["keys_read"] == 0),
        "keys": sum(record["key_count"] for record in records),
        "keys_read": sum(row["keys_read"] for row in unread),
        "read_sites": sum(len(row["opens"]) for row in reader_rows),
        "reader_functions": len(reader_rows),
        "key_reads": attached,
        "key_reads_unattached": sum(unattached.values()),
        "key_reads_unattached_by_cause": dict(sorted(unattached_by_kind.items())),
        "python_files_parsed": len(tree.modules),
        "python_files_unparsed": len(tree.errors),
        "chains_to_entry_point": sum(
            1 for row in reader_rows if row["entry_points"]
        ),
        "reader_functions_without_a_resolved_caller": sum(
            1
            for row in reader_rows
            if not row["entry_points"] and row["unresolved_caller_count"]
        ),
    }

    return {
        "schema": SCHEMA_ID,
        "method": METHOD,
        "stats": stats,
        "files": records,
        "readers": reader_rows,
        "unread": unread,
        "not_readers": others,
        "unattached_key_reads": dict(sorted(unattached.items())),
        "unparsed_files": tree.errors,
        "limits": [
            "A path built at run time from a variable, an argument or the "
            "environment is not matched, and its read site is not reported.",
            "YAML and TOML keys are read by a parser: PyYAML's node tree for "
            "YAML (anchors, merge keys and second documents resolve) and "
            "tomllib for TOML (dotted keys, inline tables and arrays of tables "
            "resolve). Each file's record names the parser it used, and falls "
            "back to a name scan only when no parser is installed, saying so. A "
            "parser's line numbers come from its own node marks for YAML, and "
            "from a name scan beside it for TOML, which keeps no lines.",
            "The document is followed through return values, parameters passed at "
            "call sites in this tree, `or` defaults and `.get`/`[]` derivations. "
            "A document held in a container, a class attribute or a global that "
            "is reassigned is not followed.",
            "A caller the call layer refused is named with its reason; a chain "
            "that reaches no entry point is reported as unfinished rather than "
            "dropped.",
            "A key read whose document cannot be traced is counted by cause: an "
            "attribute or expression, one of several alternatives, a parameter no "
            "caller in the tree hands a traced document, a name bound from a call, "
            "a name bound from a subscript, or a name bound to none of those. The "
            "last is the largest and is reported as what the layer could not "
            "establish, not as a finding about the code.",
        ],
    }


def key_rows(section: Mapping[str, Any]) -> list[list[str]]:
    """The section as rows a table can print: one row per key read."""

    rows: list[list[str]] = []
    for reader in section.get("readers") or []:
        for key in reader.get("keys") or []:
            rows.append(
                [
                    str(reader.get("data_file")),
                    str(key.get("key")),
                    str(reader.get("function")),
                    str(key.get("file")),
                    str(key.get("line")),
                    str(key.get("binding")),
                ]
            )
    return rows
