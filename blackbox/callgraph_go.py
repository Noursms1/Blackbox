"""Call edges from Go, read from the parse tree, with the boundary stated.

Go's boundary is friendlier than Ruby's in one place and no better in another,
and both halves are written down here because the number this module produces is
only worth what its boundary is worth.

**Sound, and taken:** a package in Go is one compilation unit. A call to a bare
name resolves to a package-level function of that name in the same package,
across files, because the compiler resolves it the same way and nothing at run
time can change which function that name means. No monkey patching, no reopen.

**Not taken, and refused:** a call through a selector is not resolved, whatever
the receiver looks like. `x.Method()` may dispatch on an interface, `pkg.F()` is
another package, `f()` where `f` is a value is a function value: all of these
are decided at run time or in another package. `reflect` is dynamic by
definition. A local name that shadows a package function is never resolved to it,
because the compiler would not.

**What a resolved edge therefore means:** this package-level function is called
by name from this file and line. It does not mean the call is reached at run
time, and it says nothing about methods, interfaces or function values.

Every refusal is counted with its reason: `attribute_call` (a selector call),
`imported_alias` (a call into another package), `local_binding` (the name is a
local variable, parameter or receiver in this function), `builtin` (a Go builtin),
`dynamic_callee` (the callee is a literal, a type assertion, an index or reflect),
`unknown_name` (nothing in this package defines it), `unparsed` (the file did not
parse).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Mapping

import tree_sitter
import tree_sitter_go

from blackbox.callgraph import (
    REASON_ATTRIBUTE,
    REASON_BUILTIN,
    REASON_DYNAMIC,
    REASON_IMPORTED,
    REASON_LOCAL,
    REASON_UNKNOWN,
    REASON_UNPARSED,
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

# Nodes whose names are bindings inside the enclosing function.
_LOCAL_DECLARATIONS = {
    "parameter_declaration",
    "variadic_parameter_declaration",
    "short_var_declaration",
    "var_spec",
    "const_spec",
    "range_clause",
    "receive_statement",
}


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
        text = _text(declared, source)
        return text.lstrip("*").strip()
    return ""


def _names_in(declaration: Any, source: bytes) -> set[str]:
    names: set[str] = set()
    for field in ("name", "left"):
        node = declaration.child_by_field_name(field)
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
    more edges, never fewer: a name bound in a nested block is treated as bound
    for the whole function, so a shadowing binding is never resolved to a
    package function it hides.
    """

    found: set[str] = set()

    def walk(node: Any) -> None:
        if node.type in _LOCAL_DECLARATIONS:
            found.update(_names_in(node, source))
        for child in node.children:
            walk(child)

    walk(function)
    return found


def _imports(root: Any, source: bytes) -> set[str]:
    """The names this file may use for another package.

    Only these make a selector call a call into another package. Any other
    operand is a value, and a call on a value is a method call, which this layer
    does not resolve.
    """

    aliases: set[str] = set()

    def walk(node: Any) -> None:
        if node.type == "import_spec":
            name = node.child_by_field_name("name")
            if name is not None:
                aliases.add(_text(name, source))
            path = node.child_by_field_name("path")
            if path is not None:
                raw = _text(path, source).strip('"')
                aliases.add(raw.rsplit("/", 1)[-1])
        for child in node.children:
            walk(child)

    walk(root)
    aliases.discard("_")
    aliases.discard(".")
    return aliases


class _GoWalker:
    def __init__(self, path: str, package: str, imports: set[str] | None = None) -> None:
        self.path = path
        self.package = package
        self.imports = imports or set()
        # A Go package is a directory, and the package name alone is not unique:
        # several commands are all `package main`. The directory qualifies the
        # name, so two files never share a node id.
        directory = path.rsplit("/", 1)[0] if "/" in path else "."
        self.prefix = directory.replace("/", ".")
        self.definitions: list[Definition] = []
        self.calls: list[CallSite] = []

    def walk(self, root: Any, source: bytes) -> None:
        self._visit(root, source, None, set(), "")

    def _visit(
        self,
        node: Any,
        source: bytes,
        caller: str | None,
        locals_: set[str],
        owner_kind: str,
    ) -> None:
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
                )
            )
            body = node.child_by_field_name("body")
            inner = _locals(node, source)
            if body is not None:
                for child in body.children:
                    self._visit(child, source, qname, inner, "package")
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
                )
            )
            body = node.child_by_field_name("body")
            inner = _locals(node, source)
            if body is not None:
                for child in body.children:
                    self._visit(child, source, qname, inner, "method")
            return

        if node.type == "call_expression":
            target = node.child_by_field_name("function")
            callee = ""
            attribute = False
            imported = False
            dynamic = False
            if target is not None:
                if target.type == "identifier":
                    callee = _text(target, source)
                elif target.type == "selector_expression":
                    attribute = True
                    field = target.child_by_field_name("field")
                    callee = _text(field, source) if field is not None else ""
                    operand = target.child_by_field_name("operand")
                    if operand is not None and operand.type == "identifier":
                        # A qualifier from this file's imports is a call into
                        # another package; anything else is a value.
                        name = _text(operand, source)
                        imported = name in self.imports
                        # Reflection decides the target from a value at run time.
                        dynamic = name == "reflect"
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
                    owner=self.package,
                    owner_kind="attribute" if imported else "package",
                    dynamic=dynamic,
                    local=bool(callee) and callee in locals_,
                )
            )

        for child in node.children:
            self._visit(child, source, caller, locals_, owner_kind)


def extract(texts: Mapping[str, str]) -> tuple[
    list[Definition], list[CallSite], list[dict[str, Any]]
]:
    definitions: list[Definition] = []
    calls: list[CallSite] = []
    unparsed: list[dict[str, Any]] = []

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


def build_index(definitions: list[Definition]) -> dict[str, dict[str, str]]:
    """Directory to the package-level functions defined in it.

    A Go package is a directory, so the directory is the whole key. Methods are
    definitions in the report but not in this index: nothing in this layer
    resolves a method call, so indexing them would only invite an edge the
    boundary refuses.
    """

    index: dict[str, dict[str, str]] = {}
    for definition in definitions:
        if definition.kind != "function":
            continue
        directory = definition.file.rsplit("/", 1)[0] if "/" in definition.file else "."
        index.setdefault(directory, {})[definition.name] = definition.qname
    return index


def resolve(
    call: CallSite,
    index: Mapping[str, Mapping[str, str]],
) -> tuple[str | None, str | None]:
    """The package-level function a Go call names, or why it names none."""

    if call.dynamic or not call.callee_name:
        return None, REASON_DYNAMIC
    if call.owner_kind == "attribute":
        return None, REASON_IMPORTED
    if call.attribute:
        return None, REASON_ATTRIBUTE
    if call.local:
        return None, REASON_LOCAL

    directory = call.file.rsplit("/", 1)[0] if "/" in call.file else "."
    found = index.get(directory, {}).get(call.callee_name)
    if found is not None:
        return found, None
    if call.callee_name in BUILTINS:
        return None, REASON_BUILTIN
    return None, REASON_UNKNOWN
