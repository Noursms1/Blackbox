"""Call edges from Ruby, read from the parse tree rather than from a pattern.

The Python layer is exact because `ast` is exact. Ruby has no parser in the
standard library, so this module uses the grammar the project already depends on
for Java and JavaScript: `tree-sitter-ruby`, a parse tree with node types and
field names, not a regular expression over the text.

What is a definition here: `def` inside a class or module (an instance method,
named `A::B#m`), `def self.m` (a singleton method, `A::B.m`), and the `class` and
`module` constants themselves.

What is a call here: a `call` node. The method it names is the `method` field.
A call with a receiver is not resolved even when the receiver is `self` or a
constant this tree defines, because answering it would mean deciding what that
receiver is at run time, and Ruby decides that with method lookup and mixins the
tree does not carry.

What is resolved: a receiver-less call resolves to a definition of the same name
in the same file, in the class the caller sits in, and only between methods of
the same kind. An instance method may resolve to an instance method of its class;
a singleton method may resolve to a singleton method. A class method calling an
instance method of the same class resolves to nothing, because at run time that
call has no receiver.

Everything else is counted with its reason: `attribute_call` (the call has a
receiver), `builtin` (a Kernel or Module method this tree does not define),
`dynamic_callee` (`send`, `public_send`, `__send__`, `method`), `unknown_name`
(nothing in this file defines it), `unparsed` (the file did not parse).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Mapping

import tree_sitter
import tree_sitter_ruby

from blackbox.callgraph import (
    REASON_ATTRIBUTE,
    REASON_BUILTIN,
    REASON_DYNAMIC,
    REASON_UNKNOWN,
    REASON_UNPARSED,
    CallSite,
    Definition,
)

LANGUAGE = "Ruby"

# Kernel and Module methods that exist without this tree defining them. A bare
# call to one of these is not evidence of a missing definition.
BUILTINS = frozenset(
    {
        "puts", "print", "p", "pp", "raise", "fail", "require", "require_relative",
        "load", "attr_accessor", "attr_reader", "attr_writer", "attr",
        "include", "extend", "prepend", "private", "public", "protected",
        "module_function", "define_method", "loop", "sleep", "gets", "rand",
        "format", "sprintf", "lambda", "proc", "freeze", "new", "block_given?",
        "catch", "throw", "at_exit", "exit", "abort", "instance_variable_get",
        "instance_variable_set", "respond_to?", "is_a?", "kind_of?", "nil?",
        "to_s", "to_sym", "to_i", "to_a", "inspect", "each", "map", "select",
        "reject", "reduce", "sum", "min", "max", "sort", "join", "split",
        "strip", "chomp", "gsub", "sub", "match", "scan", "upcase", "downcase",
    }
)

# A call whose target is decided at run time by a name the tree carries as data.
DYNAMIC = frozenset({"send", "public_send", "__send__", "method", "instance_method"})


@lru_cache(maxsize=1)
def _parser() -> tree_sitter.Parser:
    return tree_sitter.Parser(tree_sitter.Language(tree_sitter_ruby.language()))


def _text(node: Any, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", "replace")


class _RubyWalker:
    """Walk one parsed Ruby file: definitions, call sites, and their owner."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.definitions: list[Definition] = []
        self.calls: list[CallSite] = []

    def walk(self, root: Any, source: bytes) -> None:
        self._visit(root, source, (), None, "top")

    def _visit(
        self,
        node: Any,
        source: bytes,
        namespace: tuple[str, ...],
        caller: str | None,
        owner_kind: str,
    ) -> None:
        kind = node.type

        if kind in {"class", "module"}:
            name_node = node.child_by_field_name("name")
            name = _text(name_node, source) if name_node is not None else ""
            qname = "::".join((*namespace, name)) if name else "::".join(namespace)
            if name:
                self.definitions.append(
                    Definition(
                        qname=qname,
                        name=name,
                        file=self.path,
                        line=node.start_point[0] + 1,
                        kind=kind,
                        language=LANGUAGE,
                    )
                )
            body = node.child_by_field_name("body")
            inner = (*namespace, name) if name else namespace
            if body is not None:
                for child in body.children:
                    self._visit(child, source, inner, None, "top")
            return

        if kind in {"method", "singleton_method"}:
            name_node = node.child_by_field_name("name")
            name = _text(name_node, source) if name_node is not None else ""
            prefix = "::".join(namespace)
            if kind == "singleton_method":
                qname = f"{prefix}.{name}" if prefix else name
                method_kind = "singleton_method"
            else:
                qname = f"{prefix}#{name}" if prefix else name
                method_kind = "method"
            if name:
                self.definitions.append(
                    Definition(
                        qname=qname,
                        name=name,
                        file=self.path,
                        line=node.start_point[0] + 1,
                        kind=method_kind,
                        language=LANGUAGE,
                    )
                )
            body = node.child_by_field_name("body")
            if body is not None:
                self._visit(body, source, namespace, qname, method_kind)
            return

        if kind == "call":
            method = node.child_by_field_name("method")
            receiver = node.child_by_field_name("receiver")
            callee = _text(method, source) if method is not None else ""
            self.calls.append(
                CallSite(
                    caller=caller or "::".join(namespace),
                    callee_name=callee,
                    file=self.path,
                    line=node.start_point[0] + 1,
                    attribute=receiver is not None,
                    language=LANGUAGE,
                    owner="::".join(namespace),
                    owner_kind=owner_kind,
                )
            )

        for child in node.children:
            self._visit(child, source, namespace, caller, owner_kind)


def extract(texts: Mapping[str, str]) -> tuple[
    list[Definition], list[CallSite], list[dict[str, Any]]
]:
    """Definitions, call sites and unparsed files for a set of Ruby sources."""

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
                    "error": "SyntaxError: the Ruby grammar could not parse this file",
                    "reason": REASON_UNPARSED,
                }
            )
            continue
        walker = _RubyWalker(path)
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


def build_index(definitions: list[Definition]) -> dict[tuple[str, str, str], dict[str, str]]:
    """Name to qualified name, per file, per owner and per method kind.

    Kept apart by kind so an instance method never answers a class method's
    call: at run time that call has no receiver and would not reach it.
    """

    index: dict[tuple[str, str, str], dict[str, str]] = {}
    for definition in definitions:
        if definition.kind not in {"method", "singleton_method"}:
            continue
        if definition.kind == "singleton_method":
            owner, _, _ = definition.qname.rpartition(".")
            key = (definition.file, owner, "singleton_method")
        else:
            owner, _, _ = definition.qname.rpartition("#")
            key = (definition.file, owner, "method")
        index.setdefault(key, {})[definition.name] = definition.qname
    return index


def resolve(
    call: CallSite,
    index: Mapping[tuple[str, str, str], Mapping[str, str]],
) -> tuple[str | None, str | None]:
    """The definition a Ruby call reaches, or the reason it reaches none."""

    if not call.callee_name:
        return None, REASON_DYNAMIC
    if call.callee_name in DYNAMIC:
        return None, REASON_DYNAMIC
    if call.attribute:
        return None, REASON_ATTRIBUTE

    owner = call.owner
    while True:
        found = index.get((call.file, owner, call.owner_kind), {}).get(call.callee_name)
        if found is not None:
            return found, None
        if not owner:
            break
        owner = owner.rpartition("::")[0]

    if call.callee_name in BUILTINS:
        return None, REASON_BUILTIN

    return None, REASON_UNKNOWN
