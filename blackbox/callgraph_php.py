"""The call layer for PHP: definitions and call sites from a parse tree.

PHP is read with the `tree-sitter-php` grammar. The rules are the same shape as
the Java layer's: a call gets an edge only where this tree proves the callee,
and every other call is counted with a reason that names what was missing. A
call that could be resolved by assuming a receiver's type is not resolved; it is
counted as `attribute_call`, because the type is a fact the compiler has and a
parse tree does not.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Mapping

import tree_sitter
import tree_sitter_php

from blackbox.callgraph import (
    REASON_ATTRIBUTE,
    REASON_BUILTIN,
    REASON_UNKNOWN,
    REASON_UNPARSED,
    CallSite,
    Definition,
)

LANGUAGE = "PHP"

# A call this layer refuses, and why.
REASON_PARENT = "parent_call"  # parent::m(): the parent class is not in this tree
REASON_UNKNOWN_CLASS = "unknown_class"  # Type::m() where Type is not a type here
REASON_CONSTRUCTOR = "constructor_unknown"  # new Type() with no constructor here
REASON_DYNAMIC_OR_UNKNOWN = "dynamic_callee"  # new $class(), $fn(), call_user_func

TYPE_DECLARATIONS = {
    "class_declaration",
    "interface_declaration",
    "trait_declaration",
    "enum_declaration",
}

# Functions PHP provides without this tree declaring them. A name here is a
# builtin, not a missing definition, and the two are counted apart.
BUILTIN_FUNCTIONS = frozenset(
    {
        "abs", "array_filter", "array_keys", "array_map", "array_merge", "array_pop",
        "array_push", "array_reduce", "array_search", "array_shift", "array_slice",
        "array_unique", "array_values", "array_walk", "call_user_func",
        "call_user_func_array", "class_exists", "compact", "count", "date", "define",
        "defined", "empty", "error_log", "explode", "extension_loaded", "file_exists",
        "file_get_contents", "file_put_contents", "filter_var", "func_get_args",
        "function_exists", "get_class", "gettype", "htmlspecialchars", "implode",
        "in_array", "interface_exists", "is_array", "is_bool", "is_callable",
        "is_int", "is_null", "is_numeric", "is_object", "is_string", "isset", "json_decode",
        "json_encode", "key", "ksort", "max", "mb_strlen", "mb_substr", "method_exists",
        "min", "preg_match", "preg_match_all", "preg_replace", "preg_split", "printf",
        "property_exists", "range", "reset", "sprintf", "str_contains", "str_ends_with",
        "str_repeat", "str_replace", "str_starts_with", "strlen", "strpos", "strtolower",
        "strtoupper", "substr", "sprintf", "trait_exists", "trim", "trigger_error",
        "ucfirst", "unset", "usort", "var_export", "var_dump",
    }
)


@dataclass
class PhpFile:
    path: str
    namespace: str = ""
    imports: dict[str, str] = field(default_factory=dict)  # alias -> namespace\Name
    function_imports: dict[str, str] = field(default_factory=dict)
    types: list[str] = field(default_factory=list)


def _text(node: Any, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", "replace")


@lru_cache(maxsize=1)
def _parser() -> tree_sitter.Parser:
    return tree_sitter.Parser(tree_sitter.Language(tree_sitter_php.language_php()))


def _walk(node: Any):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        for index in range(current.named_child_count - 1, -1, -1):
            child = current.named_child(index)
            if child is not None:
                stack.append(child)


def _namespace_of(root: Any, source: bytes) -> str:
    for node in _walk(root):
        if node.type == "namespace_definition":
            for child in node.named_children:
                if child.type in {"namespace_name", "name"}:
                    return _text(child, source)
    return ""


def _name_of(node: Any, source: bytes) -> str:
    name = node.child_by_field_name("name")
    return _text(name, source) if name is not None else ""


class _Walker:
    def __init__(self, path: str, namespace: str) -> None:
        self.path = path
        self.namespace = namespace
        self.definitions: list[Definition] = []
        self.calls: list[CallSite] = []
        self.info = PhpFile(path=path, namespace=namespace)

    def _qname(self, simple: str) -> str:
        return f"{self.namespace}\\{simple}" if self.namespace else simple

    def walk(self, root: Any, source: bytes) -> None:
        self._collect_imports(root, source)
        self._visit(root, source, owner="", caller="", in_type="")

    def _collect_imports(self, root: Any, source: bytes) -> None:
        for node in _walk(root):
            if node.type != "namespace_use_declaration":
                continue
            prefix = ""
            kind = "class"
            for child in node.named_children:
                if child.type == "namespace_name":
                    prefix = _text(child, source)
                elif child.type == "namespace_use_group":
                    for clause in child.named_children:
                        self._clause(clause, source, prefix, kind)
                elif child.type == "namespace_use_clause":
                    self._clause(child, source, prefix, kind)
            text = _text(node, source)
            if " use function " in f" {text} " or text.strip().startswith("use function"):
                kind = "function"

    def _clause(self, clause: Any, source: bytes, prefix: str, kind: str) -> None:
        if clause.type != "namespace_use_clause":
            return
        target = ""
        alias = ""
        for child in clause.named_children:
            if child.type in {"qualified_name", "name", "namespace_name"} and not target:
                target = _text(child, source)
            elif child.type == "name" and target:
                alias = _text(child, source)
        if not target:
            return
        if prefix and not target.startswith(prefix):
            target = f"{prefix}\\{target}"
        simple = alias or target.rsplit("\\", 1)[-1]
        if _text(clause, source).startswith("function "):
            self.info.function_imports[simple] = target
        else:
            self.info.imports[simple] = target

    def _visit(self, node: Any, source: bytes, owner: str, caller: str, in_type: str) -> None:
        kind = node.type

        if kind in TYPE_DECLARATIONS:
            simple = _name_of(node, source)
            qname = self._qname(simple) if simple else owner
            if simple:
                self.info.types.append(simple)
                self.definitions.append(
                    Definition(
                        qname=qname,
                        name=simple,
                        file=self.path,
                        line=node.start_point[0] + 1,
                        kind="class",
                        language=LANGUAGE,
                    )
                )
            for child in node.named_children:
                self._visit(child, source, owner=qname, caller="", in_type=qname)
            return

        if kind in {"method_declaration", "function_definition"}:
            name = _name_of(node, source)
            qname = f"{owner}#{name}" if owner and kind == "method_declaration" else self._qname(name)
            if name:
                self.definitions.append(
                    Definition(
                        qname=qname,
                        name=name,
                        file=self.path,
                        line=node.start_point[0] + 1,
                        kind="method" if owner else "function",
                        language=LANGUAGE,
                    )
                )
            body = node.child_by_field_name("body")
            if body is not None:
                self._visit(body, source, owner=owner, caller=qname, in_type=in_type)
            return

        if kind == "function_call_expression":
            name_node = node.child_by_field_name("function")
            callee = _text(name_node, source) if name_node is not None else ""
            dynamic = name_node is not None and name_node.type in {
                "variable_name",
                "member_access_expression",
                "subscript_expression",
                "parenthesized_expression",
            }
            self.calls.append(
                CallSite(
                    caller=caller or (owner or "<file>"),
                    callee_name=callee,
                    file=self.path,
                    line=node.start_point[0] + 1,
                    attribute=False,
                    language=LANGUAGE,
                    owner=owner,
                    owner_kind="method" if caller else ("type" if owner else "top"),
                    dynamic=dynamic,
                )
            )

        if kind == "member_call_expression":
            name_node = node.child_by_field_name("name")
            object_node = node.child_by_field_name("object")
            callee = _text(name_node, source) if name_node is not None else ""
            receiver = _text(object_node, source) if object_node is not None else ""
            self.calls.append(
                CallSite(
                    caller=caller or (owner or "<file>"),
                    callee_name=callee,
                    file=self.path,
                    line=node.start_point[0] + 1,
                    attribute=True,
                    language=LANGUAGE,
                    owner=owner,
                    owner_kind="method" if caller else ("type" if owner else "top"),
                    target_path=receiver,
                )
            )

        if kind == "scoped_call_expression":
            name_node = node.child_by_field_name("name")
            scope_node = node.child_by_field_name("scope")
            callee = _text(name_node, source) if name_node is not None else ""
            scope = _text(scope_node, source) if scope_node is not None else ""
            self.calls.append(
                CallSite(
                    caller=caller or (owner or "<file>"),
                    callee_name=callee,
                    file=self.path,
                    line=node.start_point[0] + 1,
                    attribute=True,
                    language=LANGUAGE,
                    owner=owner,
                    owner_kind="method" if caller else ("type" if owner else "top"),
                    target_path=scope,
                )
            )

        if kind == "object_creation_expression":
            class_node = None
            for child in node.named_children:
                if child.type in {"name", "qualified_name"}:
                    class_node = child
                    break
            if class_node is not None:
                self.calls.append(
                    CallSite(
                        caller=caller or (owner or "<file>"),
                        callee_name="__construct",
                        file=self.path,
                        line=node.start_point[0] + 1,
                        attribute=False,
                        language=LANGUAGE,
                        owner=owner,
                        owner_kind="method" if caller else ("type" if owner else "top"),
                        target_path=_text(class_node, source),
                    )
                )
            else:
                self.calls.append(
                    CallSite(
                        caller=caller or (owner or "<file>"),
                        callee_name="__construct",
                        file=self.path,
                        line=node.start_point[0] + 1,
                        attribute=False,
                        language=LANGUAGE,
                        owner=owner,
                        owner_kind="method" if caller else ("type" if owner else "top"),
                        dynamic=True,
                    )
                )

        for child in node.named_children:
            self._visit(child, source, owner=owner, caller=caller, in_type=in_type)


def _first_error(node: Any) -> Any:
    if node.type == "ERROR" or node.is_missing:
        return node
    for child in node.children:
        found = _first_error(child)
        if found is not None:
            return found
    return None


def extract(
    texts: Mapping[str, str],
) -> tuple[list[Definition], list[CallSite], list[dict[str, Any]], dict[str, PhpFile]]:
    """Definitions, call sites, unparsed files and the per-file namespace map."""

    definitions: list[Definition] = []
    calls: list[CallSite] = []
    unparsed: list[dict[str, Any]] = []
    files: dict[str, PhpFile] = {}

    for path in sorted(texts):
        source = texts[path].encode("utf-8")
        tree = _parser().parse(source)
        if tree.root_node.has_error:
            first = _first_error(tree.root_node)
            unparsed.append(
                {
                    "file": path,
                    "line": first.start_point[0] + 1 if first is not None else 0,
                    "error": "SyntaxError: the PHP grammar could not parse this file",
                    "reason": REASON_UNPARSED,
                }
            )
            continue
        namespace = _namespace_of(tree.root_node, source)
        walker = _Walker(path, namespace)
        walker.walk(tree.root_node, source)
        definitions.extend(walker.definitions)
        calls.extend(walker.calls)
        files[path] = walker.info

    return definitions, calls, unparsed, files


def build_index(
    definitions: list[Definition], files: Mapping[str, PhpFile] | None = None
) -> dict[str, Any]:
    """Qualified name to definition, per namespace and per type."""

    methods: dict[tuple[str, str], dict[str, str]] = {}
    types: dict[str, list[str]] = {}
    functions: dict[str, dict[str, str]] = {}
    for definition in definitions:
        if definition.kind == "class":
            types.setdefault(definition.name, []).append(definition.qname)
            continue
        if definition.kind == "function":
            namespace, _, name = definition.qname.rpartition("\\")
            functions.setdefault(namespace, {})[name] = definition.qname
            continue
        owner, _, _ = definition.qname.rpartition("#")
        methods.setdefault((owner, definition.file), {})[definition.name] = definition.qname
    return {
        "methods": methods,
        "types": types,
        "functions": functions,
        "files": files or {},
    }


def _type_qname(
    written: str,
    info: PhpFile | None,
    types: Mapping[str, list[str]],
) -> str | tuple[str, ...] | None:
    """The qualified name a written type names, or every candidate when two match."""

    name = written.lstrip("\\")
    if "\\" in name:
        if name in types.get(name.rsplit("\\", 1)[-1], []):
            return name
        return None
    if info is not None:
        imported = info.imports.get(name)
        if imported is not None:
            return imported
        same_namespace = f"{info.namespace}\\{name}" if info.namespace else name
        candidates = types.get(name, [])
        if same_namespace in candidates:
            return same_namespace
        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) > 1:
            return tuple(candidates)
        return None
    candidates = types.get(name, [])
    if not candidates:
        return None
    return candidates[0] if len(candidates) == 1 else tuple(candidates)


def _methods_of(qname: str, methods: Mapping[tuple[str, str], Mapping[str, str]]) -> Mapping[str, str]:
    found: dict[str, str] = {}
    for (owner, _path), table in methods.items():
        if owner == qname:
            found.update(table)
    return found


def resolve(call: CallSite, index: Mapping[str, Any]) -> tuple[str | None, str | None]:
    """The definition a PHP call reaches, or the reason it reaches none."""

    methods = index["methods"]
    types = index["types"]
    functions = index["functions"]
    files = index["files"]
    info: PhpFile | None = files.get(call.file)

    if call.dynamic:
        return None, REASON_DYNAMIC_OR_UNKNOWN

    if call.callee_name == "__construct":
        target = call.target_path
        if not target:
            return None, REASON_DYNAMIC_OR_UNKNOWN
        qualified = _type_qname(target, info, types)
        if qualified is None:
            return None, REASON_UNKNOWN_CLASS
        if isinstance(qualified, tuple):
            return None, REASON_UNKNOWN
        found = _methods_of(qualified, methods)
        if "__construct" in found:
            return found["__construct"], None
        return None, REASON_CONSTRUCTOR

    if not call.attribute:
        name = call.callee_name
        if "\\" in name:
            namespace, _, simple = name.lstrip("\\").rpartition("\\")
            found = functions.get(namespace, {})
            if simple in found:
                return found[simple], None
            if simple in BUILTIN_FUNCTIONS:
                return None, REASON_BUILTIN
            return None, REASON_UNKNOWN
        if info is not None:
            imported = info.function_imports.get(name)
            if imported is not None:
                namespace, _, simple = imported.rpartition("\\")
                found = functions.get(namespace, {})
                if simple in found:
                    return found[simple], None
                return None, REASON_UNKNOWN
            found = functions.get(info.namespace, {})
            if name in found:
                return found[name], None
        if name in BUILTIN_FUNCTIONS:
            return None, REASON_BUILTIN
        return None, REASON_UNKNOWN

    receiver = call.target_path
    if receiver == "$this":
        found = _methods_of(call.owner, methods)
        if call.callee_name in found:
            return found[call.callee_name], None
        return None, REASON_UNKNOWN

    if receiver in {"self", "static"}:
        found = _methods_of(call.owner, methods)
        if call.callee_name in found:
            return found[call.callee_name], None
        return None, REASON_UNKNOWN

    if receiver == "parent":
        return None, REASON_PARENT

    if not _looks_like_type(receiver):
        return None, REASON_ATTRIBUTE

    qualified = _type_qname(receiver, info, types)
    if qualified is None:
        return None, REASON_UNKNOWN_CLASS
    if isinstance(qualified, tuple):
        return None, REASON_UNKNOWN
    found = _methods_of(qualified, methods)
    if call.callee_name in found:
        return found[call.callee_name], None
    return None, REASON_UNKNOWN


def _looks_like_type(receiver: str) -> bool:
    """A receiver written as a class name, not as a variable or an expression."""

    if not receiver or receiver.startswith("$"):
        return False
    body = receiver.lstrip("\\")
    if not body:
        return False
    return all(part[:1].isupper() or part[:1] == "_" for part in body.split("\\") if part)
