"""Call edges from Java, read from the parse tree rather than from a pattern.

Java already had a tree-sitter parser for imports and symbols; what it did not
have was the other half, the call relations. This module is that half, built the
way the Ruby and Go resolvers were built: a definition and a call are what the
tree says they are, a call this layer cannot resolve is recorded with its
reason, and nothing is guessed into an edge.

What is a definition here: a method declared in a class, interface, enum or
record (`pkg.Class#method`), a constructor (`pkg.Class#<init>`), and the type
itself (`pkg.Class`, kind `class`). The package comes from the file's
`package` declaration; a file with none is named by its directory.

What is resolved, and only this:

- `this.m()` and a bare `m()` resolve to a method of the class the caller sits
  in, in the same file, because Java looks a bare name up in its own class
  first and this layer does not follow a superclass;
- `Type.m()` resolves to a static method of a type this tree defines, in the
  same package or named by an import this file carries;
- `new Type()` resolves to that type's constructor when the tree declares one.

Everything else is counted with its reason rather than turned into an edge. The
refusals are the point: a resolver that answers a call it cannot see is worse
than one that says it cannot.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Mapping

import tree_sitter
import tree_sitter_java

from blackbox.callgraph import (
    REASON_AMBIGUOUS,
    REASON_ATTRIBUTE,
    REASON_BUILTIN,
    REASON_IMPORTED,
    REASON_UNKNOWN,
    REASON_UNPARSED,
    CallSite,
    Definition,
)

LANGUAGE = "Java"

# A call this layer refuses, and why. Each one is its own name because each one
# breaks a different assumption, and a reader is entitled to see which.
REASON_SUPER = "super_call"  # super.m(): the superclass is not in this tree
REASON_UNKNOWN_CLASS = "unknown_class"  # Type.m() where Type is not a type here
REASON_CONSTRUCTOR = "constructor_unknown"  # new Type() with no constructor here

TYPE_DECLARATIONS = {
    "class_declaration",
    "interface_declaration",
    "enum_declaration",
    "record_declaration",
    "annotation_type_declaration",
}

# Methods every Java object has without this tree declaring them.
OBJECT_METHODS = frozenset(
    {
        "toString",
        "equals",
        "hashCode",
        "getClass",
        "clone",
        "finalize",
        "notify",
        "notifyAll",
        "wait",
    }
)


@dataclass
class JavaFile:
    path: str
    package: str = ""
    imports: dict[str, str] = field(default_factory=dict)  # simple name -> qname
    static_imports: set[str] = field(default_factory=set)
    types: list[str] = field(default_factory=list)


def _text(node: Any, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", "replace")


@lru_cache(maxsize=1)
def _parser() -> tree_sitter.Parser:
    return tree_sitter.Parser(tree_sitter.Language(tree_sitter_java.language()))


def _walk(node: Any):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        for index in range(current.named_child_count - 1, -1, -1):
            child = current.named_child(index)
            if child is not None:
                stack.append(child)


def _package_of(root: Any, source: bytes, path: str) -> str:
    for node in _walk(root):
        if node.type == "package_declaration":
            for child in node.named_children:
                if child.type in {"scoped_identifier", "identifier"}:
                    return _text(child, source)
    directory = path.rsplit("/", 1)[0] if "/" in path else ""
    return directory.replace("/", ".") if directory else ""


def _type_name(node: Any, source: bytes) -> str:
    name = node.child_by_field_name("name")
    return _text(name, source) if name is not None else ""


class _Walker:
    def __init__(self, path: str, package: str) -> None:
        self.path = path
        self.package = package
        self.definitions: list[Definition] = []
        self.calls: list[CallSite] = []
        self.info = JavaFile(path=path, package=package)

    def _qname(self, simple: str) -> str:
        return f"{self.package}.{simple}" if self.package else simple

    def walk(self, root: Any, source: bytes) -> None:
        self._visit(root, source, owner="", caller="", in_type="")

    def _visit(self, node: Any, source: bytes, owner: str, caller: str, in_type: str) -> None:
        kind = node.type
        if kind in TYPE_DECLARATIONS:
            simple = _type_name(node, source)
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

        if kind in {"method_declaration", "constructor_declaration"}:
            name_node = node.child_by_field_name("name")
            name = _text(name_node, source) if name_node is not None else ""
            if kind == "constructor_declaration":
                name = "<init>"
            qname = f"{owner}#{name}" if owner else name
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
            if body is not None:
                self._visit(body, source, owner=owner, caller=qname, in_type=in_type)
            return

        if kind == "method_invocation":
            name_node = node.child_by_field_name("name")
            object_node = node.child_by_field_name("object")
            callee = _text(name_node, source) if name_node is not None else ""
            receiver = _text(object_node, source) if object_node is not None else ""
            self.calls.append(
                CallSite(
                    caller=caller or (owner or "<init>"),
                    callee_name=callee,
                    file=self.path,
                    line=node.start_point[0] + 1,
                    attribute=bool(receiver),
                    language=LANGUAGE,
                    owner=owner,
                    owner_kind="method" if caller else "type",
                    target_path=receiver,
                )
            )

        if kind == "object_creation_expression":
            type_node = node.child_by_field_name("type")
            if type_node is not None:
                simple = _text(type_node, source)
                self.calls.append(
                    CallSite(
                        caller=caller or (owner or "<init>"),
                        callee_name="<init>",
                        file=self.path,
                        line=node.start_point[0] + 1,
                        attribute=False,
                        language=LANGUAGE,
                        owner=owner,
                        owner_kind="method" if caller else "type",
                        target_path=simple,
                    )
                )

        for child in node.named_children:
            self._visit(child, source, owner=owner, caller=caller, in_type=in_type)


def extract(
    texts: Mapping[str, str],
) -> tuple[list[Definition], list[CallSite], list[dict[str, Any]], dict[str, JavaFile]]:
    """Definitions, call sites, unparsed files and the per-file type map."""

    definitions: list[Definition] = []
    calls: list[CallSite] = []
    unparsed: list[dict[str, Any]] = []
    files: dict[str, JavaFile] = {}

    for path in sorted(texts):
        source = texts[path].encode("utf-8")
        tree = _parser().parse(source)
        if tree.root_node.has_error:
            first = _first_error(tree.root_node)
            unparsed.append(
                {
                    "file": path,
                    "line": first.start_point[0] + 1 if first is not None else 0,
                    "error": "SyntaxError: the Java grammar could not parse this file",
                    "reason": REASON_UNPARSED,
                }
            )
            continue
        package = _package_of(tree.root_node, source, path)
        walker = _Walker(path, package)
        walker.walk(tree.root_node, source)
        for node in _walk(tree.root_node):
            if node.type == "import_declaration":
                text = _text(node, source).strip().rstrip(";")
                if not text.startswith("import "):
                    continue
                target = text[len("import ") :].strip()
                if target.startswith("static "):
                    target = target[len("static ") :].strip()
                    walker.info.static_imports.add(target.rsplit(".", 1)[-1])
                    continue
                simple = target.rsplit(".", 1)[-1]
                walker.info.imports[simple] = target
        definitions.extend(walker.definitions)
        calls.extend(walker.calls)
        files[path] = walker.info

    return definitions, calls, unparsed, files


def _first_error(node: Any) -> Any:
    if node.type == "ERROR" or node.is_missing:
        return node
    for child in node.children:
        found = _first_error(child)
        if found is not None:
            return found
    return None


def build_index(
    definitions: list[Definition], files: Mapping[str, JavaFile] | None = None
) -> dict[str, Any]:
    """Name to qualified name, per type, per file, with the types a tree defines."""

    methods: dict[tuple[str, str], dict[str, str]] = {}
    types: dict[str, list[str]] = {}
    for definition in definitions:
        if definition.kind == "class":
            types.setdefault(definition.name, []).append(definition.qname)
            continue
        owner, _, _ = definition.qname.rpartition("#")
        methods.setdefault((owner, definition.file), {})[definition.name] = definition.qname
    return {"methods": methods, "types": types, "files": files or {}}


def _class_for(owner: str, index: Mapping[str, Any]) -> str | None:
    if not owner:
        return None
    return owner


def resolve(
    call: CallSite,
    index: Mapping[str, Any],
) -> tuple[str | None, str | None]:
    """The definition a Java call reaches, or the reason it reaches none."""

    methods = index["methods"]
    types = index["types"]
    files = index["files"]
    info: JavaFile | None = files.get(call.file)

    if call.callee_name == "<init>":
        target = call.target_path
        if not target:
            return None, REASON_DYNAMIC_OR_UNKNOWN
        qualified = _type_qname(target, info, types, index)
        if qualified is None:
            return None, REASON_UNKNOWN_CLASS
        if isinstance(qualified, tuple):
            return None, REASON_AMBIGUOUS
        found = methods.get((qualified, _file_of(qualified, methods)), {})
        if "<init>" in found:
            return found["<init>"], None
        return None, REASON_CONSTRUCTOR

    if not call.attribute:
        # A bare name is looked up in the caller's own class, in its own file.
        owner = call.owner
        if not owner:
            return None, REASON_UNKNOWN
        found = methods.get((owner, call.file), {})
        if call.callee_name in found:
            return found[call.callee_name], None
        if call.callee_name in OBJECT_METHODS:
            return None, REASON_BUILTIN
        return None, REASON_UNKNOWN

    receiver = call.target_path
    if receiver == "this":
        found = methods.get((call.owner, call.file), {})
        if call.callee_name in found:
            return found[call.callee_name], None
        if call.callee_name in OBJECT_METHODS:
            return None, REASON_BUILTIN
        return None, REASON_UNKNOWN

    if receiver == "super":
        return None, REASON_SUPER

    if not _looks_like_type(receiver):
        return None, REASON_ATTRIBUTE

    qualified = _type_qname(receiver, info, types, index)
    if qualified is None:
        return None, REASON_UNKNOWN_CLASS
    if isinstance(qualified, tuple):
        return None, REASON_AMBIGUOUS
    found = methods.get((qualified, _file_of(qualified, methods)), {})
    if call.callee_name in found:
        return found[call.callee_name], None
    return None, REASON_UNKNOWN


REASON_DYNAMIC_OR_UNKNOWN = "dynamic_callee"


def _looks_like_type(receiver: str) -> bool:
    """A receiver written as a type name, not as a variable or an expression."""

    if not receiver or not receiver[0].isupper():
        return False
    return all(part[:1].isupper() and part.replace("_", "").isalnum() for part in receiver.split("."))


def _type_qname(
    simple: str,
    info: JavaFile | None,
    types: Mapping[str, list[str]],
    index: Mapping[str, Any],
) -> str | tuple[str, ...] | None:
    name = simple.rsplit(".", 1)[-1]
    if info is not None:
        imported = info.imports.get(name)
        if imported is not None:
            return imported
        same_package = f"{info.package}.{name}" if info.package else name
        if name in types:
            candidates = types[name]
            if same_package in candidates:
                return same_package
            if len(candidates) == 1:
                return candidates[0]
            return tuple(candidates)
        return None
    candidates = types.get(name)
    if not candidates:
        return None
    return candidates[0] if len(candidates) == 1 else tuple(candidates)


def _file_of(qname: str, methods: Mapping[tuple[str, str], Mapping[str, str]]) -> str:
    for (owner, path), table in methods.items():
        if owner == qname and table:
            return path
    return ""
