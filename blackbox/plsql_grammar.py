"""The one place this product touches the PL/SQL grammar.

`tree-sitter-plsql` is a dependency the product does not own: version 0.1.0, one
release, first published 2026-12-16, and the licence its wheel carries names a
2022 copyright held by the author of the grammar it was forked from. Owning it
would mean maintenance, releases and licence responsibility, so it is pinned by
version and by hash (`requirements-plsql.txt`) and reached through this adapter,
which is what keeps a change in the package or in the grammar's node names a
change in one file.

What this module owns:

- the import of `tree_sitter` and `tree_sitter_plsql`, and the parser;
- `NODE` and `FIELD`, the grammar's vocabulary as this product uses it, so a
  renamed node is a one-line change here rather than a hunt through the walker;
- `parse()`, and a `Node`/`Tree` wrapper so no raw parser object leaves this
  module: the layer above asks a node for its type, its children, a field, its
  text and its line, and does not know what produced them.

What it does not do: it does not repair the grammar, work around a construct it
cannot parse, or fall back to a pattern. A file the grammar cannot parse is
reported as unparsed by the caller, with the line the parser stopped on.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import tree_sitter
import tree_sitter_plsql

#: The distribution and the version this product pins. `requirements-plsql.txt`
#: carries the same version with a hash per artifact, and
#: `tests/test_v162_grammar_pin.py` fails when the two disagree.
GRAMMAR = "tree-sitter-plsql"
VERSION = "0.1.0"

#: Every node type the layer names, in one place.
NODE = {
    "package": "create_package",
    "package_body": "create_package_body",
    "type": "create_type",
    "type_body": "create_type_body",
    "procedure": "create_procedure",
    "function": "create_function",
    "trigger": "create_trigger",
    "block": "plsql_block",
    "procedure_definition": "procedure_definition",
    "function_definition": "function_definition",
    "procedure_declaration": "procedure_declaration",
    "function_declaration": "function_declaration",
    "member_spec": "element_spec_subprogram_spec",
    "member_function_spec": "element_spec_function_spec",
    "member_procedure_spec": "element_spec_procedure_spec",
    "item": "item_declaration",
    "parameter": "parameter_declaration_element",
    "cursor": "cursor_definition",
    "iterator": "iterator",
    "call": "ref_call",
    "statement": "statement",
    "reference": "referenced_element",
    "aggregate": "aggregate_function_call",
    "execute_immediate": "execute_immediate",
    "identifier": "identifier",
    "qualified_name": "qualified_name",
    "type_source": "plsql_type_source",
    "error": "ERROR",
}

#: Every field name the layer reads, in one place.
FIELD = {
    "package_name": "package_name",
    "type_name": "type_name",
    "procedure_name": "prc_name",
    "function_name": "fnc_name",
    "trigger_name": "trigger_name",
    "collection_type_name": "type_collection_name",
    "record_type_name": "type_rec_name",
    "subtype_name": "subtype_name",
    "ref_cursor_name": "ref_cursor_name",
}

#: The grammar's type declarations share a prefix and differ in the field that
#: names them; the walker tries the fields in order.
TYPE_DECLARATION_PREFIX = "type_definition_"
TYPE_NAME_FIELDS = (
    "collection_type_name",
    "record_type_name",
    "subtype_name",
    "ref_cursor_name",
    "type_name",
)


class Node:
    """A parse-tree node, with the operations this product uses and no others."""

    __slots__ = ("_node",)

    def __init__(self, node: Any) -> None:
        self._node = node

    @property
    def type(self) -> str:
        return self._node.type

    @property
    def children(self) -> list["Node"]:
        return [Node(child) for child in self._node.children]

    @property
    def named_children(self) -> list["Node"]:
        return [Node(child) for child in self._node.named_children]

    @property
    def line(self) -> int:
        """The 1-based line this node starts on."""

        return self._node.start_point[0] + 1

    @property
    def start_byte(self) -> int:
        return self._node.start_byte

    @property
    def end_byte(self) -> int:
        return self._node.end_byte

    @property
    def is_missing(self) -> bool:
        return bool(self._node.is_missing)

    @property
    def has_error(self) -> bool:
        return bool(self._node.has_error)

    def field(self, name: str) -> "Node | None":
        child = self._node.child_by_field_name(name)
        return Node(child) if child is not None else None

    def text(self, source: bytes) -> str:
        return source[self._node.start_byte : self._node.end_byte].decode("utf-8", "replace")


class Tree:
    """A parsed file."""

    __slots__ = ("root",)

    def __init__(self, root: Node) -> None:
        self.root = root


@lru_cache(maxsize=1)
def _parser() -> Any:
    return tree_sitter.Parser(tree_sitter.Language(tree_sitter_plsql.language()))


def parse(data: bytes) -> Tree:
    return Tree(Node(_parser().parse(data).root_node))
