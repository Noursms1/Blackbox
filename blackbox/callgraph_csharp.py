"""The call layer for C#: definitions and call sites from a parse tree.

C# is read with the `tree-sitter-c-sharp` grammar. The rules are the Java and
PHP layers' rules, in C#'s own terms: a call gets an edge only where this tree
proves the callee, and every other call is counted with a reason that names what
was missing. A receiver whose type is a field, a parameter or a local is not
resolved; it is counted as `attribute_call`, because the type is a fact the
compiler has and a parse tree does not.

What is a definition here: a type declared in a namespace (`App.Svc.Service`,
kind `class`, which is what every type declaration is called in this graph), a
method (`App.Svc.Service#Run`), and a constructor (`App.Svc.Service#<init>`).
The namespace comes from the file's `namespace` declaration, file-scoped or
block, and a file with none is named by its directory the way Java's is.

What is resolved, and only this:

- a bare `M()` and `this.M()` resolve to a method of the type the caller sits
  in, because C# looks a bare name up in its own type and this layer does not
  follow a base class;
- `Type.M()` resolves to a method of a type this tree defines, named by the same
  namespace, a `using` namespace, or a `using` alias;
- `new Type()` resolves to that type's constructor when the tree declares one;
- `new Type().M()` resolves to that type's method, because the receiver's type
  is written at the call site.

Everything else is counted with its reason rather than turned into an edge: a
receiver that is a variable, a `base` call, a generic method call whose type
arguments are written, a local function, a delegate held in a local, a member
reached through `using static`, a name nothing here defines.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Mapping

import tree_sitter
import tree_sitter_c_sharp

from blackbox.callgraph import (
    REASON_ATTRIBUTE,
    REASON_BUILTIN,
    REASON_DYNAMIC,
    REASON_LOCAL,
    REASON_UNKNOWN,
    REASON_UNPARSED,
    CallSite,
    Definition,
)

LANGUAGE = "C#"

# A call this layer refuses, and why. Each one is its own name because each one
# breaks a different assumption, and a reader is entitled to see which.
REASON_BASE = "base_call"  # base.M(): the base class is not in this tree
REASON_UNKNOWN_CLASS = "unknown_class"  # Type.M() where Type is not a type here
REASON_CONSTRUCTOR = "constructor_unknown"  # new Type() with no constructor here
REASON_GENERIC = "generic_call"  # M<T>(): type arguments are not matched by arity
REASON_LOCAL_FUNCTION = "local_function"  # a local function declared in the caller
REASON_USING_STATIC = "using_static"  # a member reached through `using static`

# The call shapes this layer records, so the resolver can name each one.
SHAPE_THIS = "this"  # this.M()
SHAPE_TYPE = "type"  # Type.M()
SHAPE_NEW = "new"  # new Type().M()
SHAPE_BASE = "base"  # base.M()
SHAPE_EXPRESSION = "expression"  # a receiver that is not a name or a creation
SHAPE_GENERIC = "generic"  # M<T>() or Type.M<T>()

TYPE_DECLARATIONS = {
    "class_declaration",
    "interface_declaration",
    "struct_declaration",
    "record_declaration",
    "record_struct_declaration",
    "enum_declaration",
}

# Names C# provides as operators or keywords, which a parse tree shows as a call
# and which are not a missing definition.
BUILTIN_FUNCTIONS = frozenset(
    {"nameof", "sizeof", "default", "checked", "unchecked", "typeof"}
)


@dataclass
class CSharpFile:
    path: str
    namespace: str = ""
    aliases: dict[str, str] = field(default_factory=dict)  # alias -> qualified name
    usings: list[str] = field(default_factory=list)  # imported namespaces
    static_usings: list[str] = field(default_factory=list)  # `using static` types
    types: list[str] = field(default_factory=list)  # qnames this file declares
    locals: dict[str, set[str]] = field(default_factory=dict)  # caller -> names
    local_functions: dict[str, set[str]] = field(default_factory=dict)
    members: dict[str, set[str]] = field(default_factory=dict)  # type -> field and property names


def _text(node: Any, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", "replace")


@lru_cache(maxsize=1)
def _parser() -> tree_sitter.Parser:
    return tree_sitter.Parser(tree_sitter.Language(tree_sitter_c_sharp.language()))


def _walk(node: Any):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        for index in range(current.named_child_count - 1, -1, -1):
            child = current.named_child(index)
            if child is not None:
                stack.append(child)


def _name_of(node: Any, source: bytes) -> str:
    name = node.child_by_field_name("name")
    return _text(name, source) if name is not None else ""


def _simple_name(written: str) -> str:
    """`Run2<int>` names `Run2`; `App.Repo.UserRepo` names `UserRepo`."""

    name = written.split("<", 1)[0]
    return name.rsplit(".", 1)[-1].strip()


class _Walker:
    def __init__(self, path: str) -> None:
        self.path = path
        self.definitions: list[Definition] = []
        self.calls: list[CallSite] = []
        self.info = CSharpFile(path=path)

    def walk(self, root: Any, source: bytes) -> None:
        self.info.namespace = self._namespace_of(root, source)
        self._collect_usings(root, source)
        self._visit(root, source, owner="", caller="")

    def _namespace_of(self, root: Any, source: bytes) -> str:
        for node in _walk(root):
            if node.type in {"file_scoped_namespace_declaration", "namespace_declaration"}:
                name = node.child_by_field_name("name")
                if name is not None:
                    return _text(name, source)
                break
        directory = self.path.rsplit("/", 1)[0] if "/" in self.path else ""
        return directory.replace("/", ".") if directory else ""

    def _collect_usings(self, root: Any, source: bytes) -> None:
        for node in _walk(root):
            if node.type != "using_directive":
                continue
            text = _text(node, source)
            name = node.child_by_field_name("name")
            target = ""
            for child in node.named_children:
                if child.type in {"qualified_name", "identifier", "generic_name"}:
                    target = _text(child, source)
                    break
            if not target:
                continue
            if name is not None:  # `using Alias = Target;`
                self.info.aliases[_text(name, source)] = target
            elif text.strip().startswith("using static "):
                self.info.static_usings.append(target)
            else:
                self.info.usings.append(target)

    def _qname(self, simple: str, owner: str) -> str:
        if owner:
            return f"{owner}.{simple}"
        return f"{self.info.namespace}.{simple}" if self.info.namespace else simple

    def _record_call(self, node: Any, source: bytes, caller: str, owner: str, **kwargs: Any) -> None:
        # The line is the one the callee's name is written on, not the line the
        # whole expression starts on: a fluent chain that begins with `new T()`
        # and calls `.M()` three lines later records the call where `.M` is.
        line_node = kwargs.pop("line_node", node)
        self.calls.append(
            CallSite(
                caller=caller or (owner or "<file>"),
                file=self.path,
                line=line_node.start_point[0] + 1,
                language=LANGUAGE,
                owner=owner,
                owner_kind="method" if caller else ("type" if owner else "top"),
                **kwargs,
            )
        )

    def _visit(self, node: Any, source: bytes, owner: str, caller: str) -> None:
        kind = node.type

        if kind in TYPE_DECLARATIONS:
            simple = _name_of(node, source)
            qname = self._qname(simple, owner) if simple else owner
            if simple:
                self.info.types.append(qname)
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
                self._visit(child, source, owner=qname, caller="")
            return

        if kind in {"method_declaration", "constructor_declaration"}:
            name = "<init>" if kind == "constructor_declaration" else _name_of(node, source)
            qname = f"{owner}#{name}" if owner else name
            if name and name != "<init>":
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
            elif name == "<init>" and owner:
                self.definitions.append(
                    Definition(
                        qname=qname,
                        name="<init>",
                        file=self.path,
                        line=node.start_point[0] + 1,
                        kind="method",
                        language=LANGUAGE,
                    )
                )
            body = node.child_by_field_name("body")
            self._collect_bindings(node, source, qname)
            if body is not None:
                self._visit(body, source, owner=owner, caller=qname)
            return

        if kind in {"field_declaration", "property_declaration", "event_field_declaration"} and owner:
            names = self.info.members.setdefault(owner, set())
            for item in _walk(node):
                if item.type in {"variable_declarator", "property_declaration"}:
                    name = item.child_by_field_name("name")
                    if name is not None:
                        names.add(_text(name, source))

        if kind == "local_function_statement":
            name = _name_of(node, source)
            if name:
                self.info.local_functions.setdefault(caller, set()).add(name)
            body = node.child_by_field_name("body")
            if body is not None:
                self._visit(body, source, owner=owner, caller=caller)
            return

        if kind == "invocation_expression":
            self._invocation(node, source, caller, owner)

        if kind in {"object_creation_expression", "implicit_object_creation_expression"}:
            type_node = node.child_by_field_name("type")
            if type_node is None:
                self._record_call(
                    node, source, caller, owner,
                    callee_name="<init>", dynamic=True,
                )
            else:
                self._record_call(
                    node, source, caller, owner,
                    callee_name="<init>", target_path=_text(type_node, source),
                )

        for child in node.named_children:
            self._visit(child, source, owner=owner, caller=caller)

    def _collect_bindings(self, node: Any, source: bytes, caller: str) -> None:
        """The names this method binds: its parameters and its local variables.

        A bare call to one of them is a delegate invocation, not a call to a
        method of this type, and the two are counted apart.
        """

        names = self.info.locals.setdefault(caller, set())
        parameters = node.child_by_field_name("parameters")
        for scope in [parameters] + [child for child in node.named_children if child.type == "block"]:
            if scope is None:
                continue
            for item in _walk(scope):
                if item.type == "parameter":
                    name = item.child_by_field_name("name")
                    if name is not None:
                        names.add(_text(name, source))
                elif item.type == "variable_declarator":
                    name = item.child_by_field_name("name")
                    if name is not None:
                        names.add(_text(name, source))
                elif item.type == "foreach_statement":
                    left = item.child_by_field_name("left")
                    if left is not None and left.type == "identifier":
                        names.add(_text(left, source))

    def _invocation(self, node: Any, source: bytes, caller: str, owner: str) -> None:
        function = node.child_by_field_name("function")
        if function is None:
            self._record_call(node, source, caller, owner, callee_name="", dynamic=True)
            return

        if function.type in {"identifier", "generic_name"}:
            name = _simple_name(_text(function, source))
            self._record_call(
                node, source, caller, owner,
                callee_name=name,
                shape=SHAPE_GENERIC if function.type == "generic_name" else "",
                line_node=function,
            )
            return

        if function.type in {"member_access_expression", "member_binding_expression"}:
            name_node = function.child_by_field_name("name")
            written = _text(name_node, source) if name_node is not None else ""
            name = _simple_name(written)
            receiver_node = function.child_by_field_name("expression")
            receiver = _text(receiver_node, source) if receiver_node is not None else ""
            receiver_type = receiver_node.type if receiver_node is not None else ""
            shape = SHAPE_EXPRESSION
            if receiver_type == "this":
                shape = SHAPE_THIS
            elif receiver_type == "base":
                shape = SHAPE_BASE
            elif receiver_type in {"object_creation_expression", "implicit_object_creation_expression"}:
                inner = receiver_node.child_by_field_name("type")
                receiver = _text(inner, source) if inner is not None else ""
                shape = SHAPE_NEW
            elif receiver_type in {"identifier", "qualified_name", "generic_name"}:
                shape = SHAPE_TYPE
            if name_node is not None and name_node.type == "generic_name":
                shape = SHAPE_GENERIC
            self._record_call(
                node, source, caller, owner,
                callee_name=name,
                attribute=True,
                shape=shape,
                target_path=receiver,
                line_node=name_node if name_node is not None else function,
            )
            return

        # A lambda, a parenthesised expression, a conditional: the callee is
        # itself an expression, so there is no name to resolve.
        self._record_call(node, source, caller, owner, callee_name="", dynamic=True)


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
) -> tuple[list[Definition], list[CallSite], list[dict[str, Any]], dict[str, CSharpFile]]:
    """Definitions, call sites, unparsed files and the per-file namespace map."""

    definitions: list[Definition] = []
    calls: list[CallSite] = []
    unparsed: list[dict[str, Any]] = []
    files: dict[str, CSharpFile] = {}

    for path in sorted(texts):
        source = texts[path].encode("utf-8")
        tree = _parser().parse(source)
        if tree.root_node.has_error:
            first = _first_error(tree.root_node)
            unparsed.append(
                {
                    "file": path,
                    "line": first.start_point[0] + 1 if first is not None else 0,
                    "error": "SyntaxError: the C# grammar could not parse this file",
                    "reason": REASON_UNPARSED,
                }
            )
            continue
        walker = _Walker(path)
        walker.walk(tree.root_node, source)
        definitions.extend(walker.definitions)
        calls.extend(walker.calls)
        files[path] = walker.info

    return definitions, calls, unparsed, files


def build_index(
    definitions: list[Definition], files: Mapping[str, CSharpFile] | None = None
) -> dict[str, Any]:
    """Qualified type name to its methods, and every type by its simple name."""

    methods: dict[tuple[str, str], str] = {}
    types: dict[str, str] = {}
    by_simple: dict[str, list[str]] = {}
    for definition in definitions:
        if definition.kind == "class":
            types[definition.qname] = definition.kind
            by_simple.setdefault(definition.name, []).append(definition.qname)
            continue
        owner, _, name = definition.qname.rpartition("#")
        methods[(owner, name)] = definition.qname
    return {
        "methods": methods,
        "types": types,
        "by_simple": by_simple,
        "files": files or {},
    }


def _type_qname(
    written: str,
    info: CSharpFile | None,
    index: Mapping[str, Any],
) -> str | tuple[str, ...] | None:
    """The qualified name a written type names, or every candidate when two match."""

    types: Mapping[str, str] = index["types"]
    by_simple: Mapping[str, list[str]] = index["by_simple"]
    name = written.strip().replace("global::", "")
    if "<" in name:
        name = name.split("<", 1)[0]
    segments = [segment for segment in name.split(".") if segment]
    if not segments:
        return None
    if info is not None and segments[0] in info.aliases:
        segments = info.aliases[segments[0]].split(".") + segments[1:]
    full = ".".join(segments)
    if full in types:
        return full
    if info is not None:
        parts = info.namespace.split(".") if info.namespace else []
        for count in range(len(parts), -1, -1):
            prefix = ".".join(parts[:count])
            candidate = f"{prefix}.{full}" if prefix else full
            if candidate in types:
                return candidate
        for imported in info.usings:
            candidate = f"{imported}.{full}"
            if candidate in types:
                return candidate
    if len(segments) == 1:
        candidates = by_simple.get(full, [])
        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) > 1:
            return tuple(candidates)
    return None


def _looks_like_type(receiver: str) -> bool:
    """A receiver written as a type name, not as a variable or a call chain."""

    if not receiver:
        return False
    first = receiver.split(".")[0].split("<")[0]
    return bool(first) and (first[:1].isupper() or first[:1] == "@")


def _methods_of(owner: str, name: str, methods: Mapping[tuple[str, str], str]) -> str | None:
    return methods.get((owner, name))


def resolve(call: CallSite, index: Mapping[str, Any]) -> tuple[str | None, str | None]:
    """The definition a C# call reaches, or the reason it reaches none."""

    methods: Mapping[tuple[str, str], str] = index["methods"]
    files: Mapping[str, CSharpFile] = index["files"]
    info = files.get(call.file)

    if call.dynamic:
        return None, REASON_DYNAMIC

    shape = call.shape
    if shape == SHAPE_BASE:
        return None, REASON_BASE
    if shape == SHAPE_GENERIC:
        return None, REASON_GENERIC

    if call.callee_name == "<init>":
        if not call.target_path:
            return None, REASON_DYNAMIC
        qualified = _type_qname(call.target_path, info, index)
        if qualified is None:
            return None, REASON_UNKNOWN_CLASS
        if isinstance(qualified, tuple):
            return None, REASON_UNKNOWN
        found = _methods_of(qualified, "<init>", methods)
        return (found, None) if found else (None, REASON_CONSTRUCTOR)

    if not call.attribute:
        if call.owner:
            found = _methods_of(call.owner, call.callee_name, methods)
            if found:
                return found, None
        if info is not None:
            if call.callee_name in info.local_functions.get(call.caller, ()):
                return None, REASON_LOCAL_FUNCTION
            if call.callee_name in info.locals.get(call.caller, ()):
                return None, REASON_LOCAL
            for imported in info.static_usings:
                if _methods_of(imported, call.callee_name, methods):
                    return None, REASON_USING_STATIC
        if call.callee_name in BUILTIN_FUNCTIONS:
            return None, REASON_BUILTIN
        return None, REASON_UNKNOWN

    if shape == SHAPE_THIS:
        found = _methods_of(call.owner, call.callee_name, methods) if call.owner else None
        return (found, None) if found else (None, REASON_UNKNOWN)

    receiver = call.target_path
    if not receiver:
        return None, REASON_ATTRIBUTE

    if shape == SHAPE_NEW or _looks_like_type(receiver):
        # A PascalCase receiver can be a type or a property, and C# writes both
        # the same way. When the name is a field, a property or a local of this
        # caller, it is not the type of the same name, so the call is refused
        # rather than resolved into that type's method.
        head = receiver.split(".")[0].split("<")[0]
        if info is not None and (
            head in info.locals.get(call.caller, ())
            or head in info.members.get(call.owner, ())
        ):
            return None, REASON_ATTRIBUTE
        qualified = _type_qname(receiver, info, index)
        if qualified is None:
            return None, REASON_UNKNOWN_CLASS
        if isinstance(qualified, tuple):
            return None, REASON_UNKNOWN
        found = _methods_of(qualified, call.callee_name, methods)
        return (found, None) if found else (None, REASON_UNKNOWN)

    return None, REASON_ATTRIBUTE
