"""Call edges from Go, read from the parse tree, with the boundary stated.

Go's boundary is wider than Ruby's because Go's own rules are stricter, and it
is still a boundary. Both halves are written here, because the number this
module produces is worth exactly what its boundary is worth.

**Taken, inside a package:** a package is one compilation unit. A bare name
resolves to a package-level function of that name in the same package, across
files, because the compiler resolves it the same way and nothing at run time can
change which function that name means.

**Taken, across packages, through the module:** an import path names a package
directory through `go.mod`'s module path, and nothing at run time rebinds it. A
call written `alias.Name(...)` resolves to the package-level function `Name` in
the directory that import path names, when all of these hold: the path belongs
to a module in this tree, the directory is in the tree, the directory is not
vendored, the path is not replaced by a `replace` directive, the name has one
definition there, and that definition is not generated code.

**Refused, each with its own reason:** a selector on a value (`attribute_call`),
a path that is not a package of a module here, including the standard library
(`outside_module`), a vendored package (`vendor_package`), a path `go.mod`
replaces (`replaced_package`), a definition that is generated code
(`generated_target`), a name with more than one definition such as build-tag
variants (`ambiguous_definition`), a name bound locally in the function
(`local_binding`), a Go builtin (`builtin`), a function value, type assertion,
index expression or reflection (`dynamic_callee`), and a file that does not
parse (`unparsed`).

**What a resolved edge means:** this package-level function is called by name
from this file and line, and the import path that names it is the one this
module builds. It does not mean the call is reached at run time, and it says
nothing about methods, interfaces or function values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Mapping

import tree_sitter
import tree_sitter_go

from blackbox.callgraph import (
    REASON_AMBIGUOUS,
    REASON_ATTRIBUTE,
    REASON_BUILTIN,
    REASON_DYNAMIC,
    REASON_GENERATED,
    REASON_LOCAL,
    REASON_OUTSIDE,
    REASON_REPLACED,
    REASON_UNKNOWN,
    REASON_UNPARSED,
    REASON_VENDOR,
    CallSite,
    Definition,
)

LANGUAGE = "Go"

BUILTINS = frozenset(
    {
        "len", "cap", "make", "new", "append", "copy", "delete", "close",
        "panic", "recover", "print", "println", "complex", "real", "imag",
        "min", "max", "clear", "error", "string", "int", "int32", "int64",
        "uint", "uint32", "uint64", "byte", "rune", "bool", "float64", "float32",
    }
)

_LOCAL_DECLARATIONS = {
    "parameter_declaration",
    "variadic_parameter_declaration",
    "short_var_declaration",
    "var_spec",
    "const_spec",
    "range_clause",
    "receive_statement",
}

_GENERATED = re.compile(r"^// Code generated .* DO NOT EDIT\.$", re.MULTILINE)


@dataclass
class Module:
    """One go.mod in the tree: the path it declares and what it replaces."""

    path: str
    root: str  # directory of go.mod, "." for the tree root
    replaces: dict[str, str] = field(default_factory=dict)


def parse_go_mod(text: str, root: str = ".") -> Module | None:
    module = ""
    replaces: dict[str, str] = {}
    in_replace_block = False
    for raw in text.splitlines():
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        if line.startswith("module "):
            module = line.split(None, 1)[1].strip().strip('"')
            continue
        if line.startswith("replace ("):
            in_replace_block = True
            continue
        if in_replace_block and line == ")":
            in_replace_block = False
            continue
        if line.startswith("replace "):
            line = line.split(None, 1)[1]
        elif not in_replace_block:
            continue
        if "=>" in line:
            old, new = (part.strip() for part in line.split("=>", 1))
            replaces[old.split()[0]] = new.split()[0]
    if not module:
        return None
    return Module(path=module, root=root, replaces=replaces)


@lru_cache(maxsize=1)
def _parser() -> tree_sitter.Parser:
    return tree_sitter.Parser(tree_sitter.Language(tree_sitter_go.language()))


def _text(node: Any, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", "replace")


def _package_name(root: Any, source: bytes) -> str:
    for child in root.children:
        if child.type == "package_clause":
            for inner in child.children:
                if inner.type in {"package_identifier", "identifier"}:
                    return _text(inner, source)
    return ""


def _receiver_type(method: Any, source: bytes) -> str:
    receiver = method.child_by_field_name("receiver")
    if receiver is None:
        return ""
    for parameter in receiver.children:
        if parameter.type != "parameter_declaration":
            continue
        declared = parameter.child_by_field_name("type")
        if declared is None:
            continue
        return _text(declared, source).lstrip("*").strip()
    return ""


def _names_in(declaration: Any, source: bytes) -> set[str]:
    names: set[str] = set()
    for field_name in ("name", "left"):
        node = declaration.child_by_field_name(field_name)
        if node is None:
            continue
        if node.type == "identifier":
            names.add(_text(node, source))
        elif node.type in {"expression_list", "identifier_list"}:
            for child in node.children:
                if child.type == "identifier":
                    names.add(_text(child, source))
    return names


def _locals(function: Any, source: bytes) -> set[str]:
    """Every name bound inside this function, wherever it is bound.

    Collected over the whole body rather than per block, which can only refuse
    more edges, never fewer.
    """

    found: set[str] = set()

    def walk(node: Any) -> None:
        if node.type in _LOCAL_DECLARATIONS:
            found.update(_names_in(node, source))
        for child in node.children:
            walk(child)

    walk(function)
    return found


def _imports(root: Any, source: bytes) -> dict[str, str]:
    """Alias to import path, for the packages this file may name."""

    aliases: dict[str, str] = {}

    def walk(node: Any) -> None:
        if node.type == "import_spec":
            path_node = node.child_by_field_name("path")
            if path_node is not None:
                path = _text(path_node, source).strip('"')
                name_node = node.child_by_field_name("name")
                alias = _text(name_node, source) if name_node is not None else path.rsplit("/", 1)[-1]
                if alias not in {"_", "."}:
                    aliases[alias] = path
        for child in node.children:
            walk(child)

    walk(root)
    return aliases


class _GoWalker:
    def __init__(self, path: str, package: str, imports: dict[str, str] | None = None) -> None:
        self.path = path
        self.package = package
        self.imports = imports or {}
        # A Go package is a directory, and the package name alone is not unique:
        # several commands are all `package main`. The directory qualifies the
        # name, so two files never share a node id.
        directory = path.rsplit("/", 1)[0] if "/" in path else "."
        self.prefix = directory.replace("/", ".")
        self.generated = bool(_GENERATED.search(_decode_head(path)))
        self.definitions: list[Definition] = []
        self.calls: list[CallSite] = []

    def walk(self, root: Any, source: bytes) -> None:
        self._visit(root, source, None, set())

    def _visit(self, node: Any, source: bytes, caller: str | None, locals_: set[str]) -> None:
        if node.type == "function_declaration":
            name = _text(node.child_by_field_name("name"), source)
            qname = f"{self.prefix}.{name}"
            self.definitions.append(
                Definition(
                    qname=qname,
                    name=name,
                    file=self.path,
                    line=node.start_point[0] + 1,
                    kind="function",
                    language=LANGUAGE,
                    generated=self.generated,
                )
            )
            body = node.child_by_field_name("body")
            inner = _locals(node, source)
            if body is not None:
                for child in body.children:
                    self._visit(child, source, qname, inner)
            return

        if node.type == "method_declaration":
            name = _text(node.child_by_field_name("name"), source)
            receiver = _receiver_type(node, source)
            qname = f"{self.prefix}.{receiver}.{name}" if receiver else f"{self.prefix}.{name}"
            self.definitions.append(
                Definition(
                    qname=qname,
                    name=name,
                    file=self.path,
                    line=node.start_point[0] + 1,
                    kind="method",
                    language=LANGUAGE,
                    generated=self.generated,
                )
            )
            body = node.child_by_field_name("body")
            inner = _locals(node, source)
            if body is not None:
                for child in body.children:
                    self._visit(child, source, qname, inner)
            return

        if node.type == "call_expression":
            target = node.child_by_field_name("function")
            callee = ""
            attribute = False
            dynamic = False
            target_path = ""
            if target is not None:
                if target.type == "identifier":
                    callee = _text(target, source)
                elif target.type == "selector_expression":
                    attribute = True
                    field_node = target.child_by_field_name("field")
                    callee = _text(field_node, source) if field_node is not None else ""
                    operand = target.child_by_field_name("operand")
                    if operand is not None and operand.type == "identifier":
                        name = _text(operand, source)
                        target_path = self.imports.get(name, "")
                        if name == "reflect":
                            dynamic = True
                else:
                    dynamic = True
            self.calls.append(
                CallSite(
                    caller=caller or self.prefix,
                    callee_name=callee,
                    file=self.path,
                    line=node.start_point[0] + 1,
                    attribute=attribute,
                    language=LANGUAGE,
                    owner=self.prefix,
                    dynamic=dynamic,
                    local=bool(callee) and callee in locals_,
                    target_path=target_path,
                )
            )

        for child in node.children:
            self._visit(child, source, caller, locals_)


def _decode_head(path: str) -> str:
    """The header of the file, for the generated-code marker.

    The marker is a convention the Go toolchain reads from the first lines of a
    file, so it is read from the text the walker was given rather than from the
    filesystem.
    """

    return _HEADERS.get(path, "")


_HEADERS: dict[str, str] = {}


def extract(
    texts: Mapping[str, str],
) -> tuple[list[Definition], list[CallSite], list[dict[str, Any]]]:
    definitions: list[Definition] = []
    calls: list[CallSite] = []
    unparsed: list[dict[str, Any]] = []

    _HEADERS.clear()
    _HEADERS.update(texts)

    for path in sorted(texts):
        source = texts[path].encode("utf-8")
        tree = _parser().parse(source)
        if tree.root_node.has_error:
            first = _first_error(tree.root_node)
            unparsed.append(
                {
                    "file": path,
                    "line": first.start_point[0] + 1 if first is not None else 0,
                    "error": "SyntaxError: the Go grammar could not parse this file",
                    "reason": REASON_UNPARSED,
                }
            )
            continue
        package = _package_name(tree.root_node, source) or path.rsplit("/", 1)[0]
        walker = _GoWalker(path, package, _imports(tree.root_node, source))
        walker.walk(tree.root_node, source)
        definitions.extend(walker.definitions)
        calls.extend(walker.calls)

    return definitions, calls, unparsed


def _first_error(node: Any) -> Any:
    if node.type == "ERROR" or node.is_missing:
        return node
    for child in node.children:
        found = _first_error(child)
        if found is not None:
            return found
    return None


def _directory(path: str) -> str:
    return path.rsplit("/", 1)[0] if "/" in path else "."


def build_index(
    definitions: list[Definition],
) -> dict[str, dict[str, list[Definition]]]:
    """Directory to name to the definitions that carry it.

    A Go package is a directory, so the directory is the whole key. A name can
    appear more than once there (build-tag variants), so the value is a list and
    the resolver decides what an ambiguous name means.
    """

    index: dict[str, dict[str, list[Definition]]] = {}
    for definition in definitions:
        if definition.kind != "function":
            continue
        index.setdefault(_directory(definition.file), {}).setdefault(definition.name, []).append(definition)
    return index


def _module_directory(import_path: str, modules: list[Module], directories: set[str]) -> tuple[str, str | None]:
    """The directory an import path names, or the reason it names none."""

    for module in modules:
        if import_path == module.path:
            candidate = module.root
        elif import_path.startswith(module.path + "/"):
            rest = import_path[len(module.path) + 1 :]
            candidate = rest if module.root in {"", "."} else f"{module.root}/{rest}"
        else:
            continue
        if import_path in module.replaces:
            return "", REASON_REPLACED
        # A vendored copy sits at vendor/<import path> and is what the build
        # uses, so the package in the tree is not necessarily the one compiled.
        if f"vendor/{import_path}" in directories:
            return "", REASON_VENDOR
        if "vendor" in candidate.split("/"):
            return "", REASON_VENDOR
        if candidate not in directories:
            return "", REASON_OUTSIDE
        return candidate, None
    return "", REASON_OUTSIDE


def resolve(
    call: CallSite,
    index: Mapping[str, Mapping[str, list[Definition]]],
    modules: list[Module] | None = None,
) -> tuple[str | None, str | None]:
    """The package-level function a Go call names, or why it names none."""

    if call.dynamic or not call.callee_name:
        return None, REASON_DYNAMIC
    if call.local:
        return None, REASON_LOCAL

    if call.attribute:
        if not call.target_path:
            return None, REASON_ATTRIBUTE
        directory, reason = _module_directory(call.target_path, modules or [], set(index))
        if reason is not None:
            return None, reason
        candidates = index.get(directory, {}).get(call.callee_name, [])
    else:
        candidates = index.get(_directory(call.file), {}).get(call.callee_name, [])

    if not candidates:
        if not call.attribute and call.callee_name in BUILTINS:
            return None, REASON_BUILTIN
        return None, REASON_UNKNOWN
    if len(candidates) > 1:
        return None, REASON_AMBIGUOUS
    if candidates[0].generated:
        return None, REASON_GENERATED
    return candidates[0].qname, None
