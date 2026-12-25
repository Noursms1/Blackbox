"""Who calls whom, extracted from Python with the standard library's own parser.

The import graph in `blackbox.graph` answers one question: which file needs
which file, one edge per import statement. It is a layer of its own and it stays
one. This module answers a different question, and keeps the answer separate:
which function calls which, with the caller's qualified name, the callee's name,
the file and the line of the call.

Python is exact because `ast` is exact: the parse tree says what a call is,
where it sits and what name it names, so nothing here is a regex guess. That is
the whole reason the extraction is limited to one language rather than
approximating five.

A call that cannot be resolved statically is never turned into an edge. An
attribute call whose receiver type is unknown, a name bound by an import, a
builtin, a name this tree does not define, a file that did not parse: each is
recorded with its reason and counted, so the gap is visible in the report
instead of being papered over with a plausible-looking edge.
"""

from __future__ import annotations

import ast
import builtins
from dataclasses import dataclass, field
from typing import Any, Mapping

SCHEMA_ID = "blackbox.call_graph.v1"

# The languages this layer reads, and the parser it reads each with. The
# capability baseline names them, and its test compares the two lists.
LANGUAGES: tuple[tuple[str, str], ...] = (
    ("Python", "ast"),
    ("Ruby", "tree-sitter-ruby"),
    ("Go", "tree-sitter-go"),
    ("Java", "tree-sitter-java"),
    ("PHP", "tree-sitter-php"),
    ("C#", "tree-sitter-c-sharp"),
    ("PL/SQL", "tree-sitter-plsql"),
)

METHOD = (
    "Call edges from a parse tree, never from a pattern. Python is read with "
    "`ast`, Ruby with the `tree-sitter-ruby` grammar, Go with `tree-sitter-go`, Java with "
    "`tree-sitter-java`, PHP with `tree-sitter-php`, C# with `tree-sitter-c-sharp`, PL/SQL with `tree-sitter-plsql`. The caller is the "
    "qualified name of the function or method the call sits in; the callee is "
    "the name written at the call site, with the file and line. A Python call "
    "resolves only to a definition this tree contains that Python's own scoping "
    "puts in reach of the caller: the same file, an enclosing function, the "
    "module body. A Ruby call resolves only when it has no receiver and names a "
    "definition of the same kind in the class the caller sits in, in the same "
    "file. A Go call resolves only when it names a package-level function of the "
    "same package, across the files of that package; a selector call, a call "
    "into another package, a function value and reflection are never resolved. "
    "Everything else is counted as unresolved with its reason and is not "
    "an edge. The import graph is a separate layer and is unchanged by this one."
)

# Why a call has no edge. The report carries the count per reason, so a reader
# can see what the extractor could not follow rather than guessing.
REASON_ATTRIBUTE = "attribute_call"  # obj.method(): the receiver's type is not known here
REASON_IMPORTED = "imported_alias"  # the name was bound by an import
REASON_LOCAL = "local_binding"  # a parameter or an assignment, not a definition
REASON_BUILTIN = "builtin"  # len, print, isinstance
REASON_UNKNOWN = "unknown_name"  # nothing in this tree defines it
REASON_DYNAMIC = "dynamic_callee"  # the callee is itself an expression
# A cross-package Go call that the module layout does not let this layer answer
# soundly. Each is its own reason, because each breaks the assumption in a
# different way and the reader is entitled to see which one.
REASON_OUTSIDE = "outside_module"  # the import path is not a package of a module in this tree
REASON_VENDOR = "vendor_package"  # the package is vendored, so the copy here may not be the one built
REASON_REPLACED = "replaced_package"  # go.mod replaces this path, so the path does not name this code
REASON_GENERATED = "generated_target"  # the definition is generated code
REASON_AMBIGUOUS = "ambiguous_definition"  # the name has more than one definition (build-tag variants)
REASON_UNPARSED = "unparsed"  # the file did not parse, so it has no calls at all


@dataclass(frozen=True)
class Definition:
    """One function, method or class this tree defines."""

    qname: str
    name: str
    file: str
    line: int
    kind: str  # function, method or class
    language: str = "Python"
    generated: bool = False  # generated code: a target this layer will not follow into


@dataclass(frozen=True)
class CallSite:
    """One call, with the caller it sits in and what it named."""

    caller: str
    callee_name: str
    file: str
    line: int
    attribute: bool = False
    language: str = "Python"
    owner: str = ""
    owner_kind: str = "top"
    dynamic: bool = False
    local: bool = False
    target_path: str = ""  # the import path a selector call names, when the file imports it
    # The call shape the language recorded, when its resolver needs it: C# names
    # `this`, `type`, `new`, `base`, `generic` and `expression` so each refusal
    # can say which shape it could not answer. The other languages leave it empty.
    shape: str = ""


@dataclass
class _Scope:
    """What a lexical scope binds, so a bare name can be followed or refused."""

    defs: dict[str, str] = field(default_factory=dict)
    bound: set[str] = field(default_factory=set)
    imported: set[str] = field(default_factory=set)


def module_name(path: str) -> str:
    """The dotted module name a repository path corresponds to."""

    parts = path[:-3].split("/") if path.endswith(".py") else path.split("/")
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(part for part in parts if part) or path


def _qualified(parent: str, name: str) -> str:
    return f"{parent}.{name}" if parent else name


def _collect_scope(body: list[ast.stmt], parent_qname: str) -> _Scope:
    """Everything this scope binds, without entering the scopes it contains."""

    scope = _Scope()

    def visit(node: ast.AST) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope.defs[node.name] = _qualified(parent_qname, node.name)
            return
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = (alias.asname or alias.name).split(".")[0]
                scope.imported.add(name)
                scope.bound.add(name)
            return
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                name = alias.asname or alias.name
                if name == "*":
                    continue
                scope.imported.add(name)
                scope.bound.add(name)
            return
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                scope.bound.add(node.id)
            return
        if isinstance(
            node,
            (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp),
        ):
            return  # its own scope, not this one
        if isinstance(node, ast.ExceptHandler) and node.name:
            scope.bound.add(node.name)
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            scope.bound.update(node.names)
        for child in ast.iter_child_nodes(node):
            visit(child)

    for statement in body:
        visit(statement)
    return scope


def _resolve(name: str, chain: list[_Scope]) -> tuple[str | None, str | None]:
    """Follow a bare name the way Python's scoping does, or say why not.

    `chain` runs outermost first. Exactly one of the two results is set.
    """

    for scope in reversed(chain):
        if name in scope.defs:
            return scope.defs[name], None
        if name in scope.imported:
            return None, REASON_IMPORTED
        if name in scope.bound:
            return None, REASON_LOCAL
    if hasattr(builtins, name):
        return None, REASON_BUILTIN
    return None, REASON_UNKNOWN


class _Walker:
    """Walk one parsed module once: definitions, call sites, and scope chains.

    The scope chain a call is answered in is recorded as the walk reaches the
    call, because Python's scoping is lexical and a name means what the scopes
    around it say, not what the rest of the file says. A class body is a scope
    of its own for the statements directly in it and is not in the chain of the
    methods defined inside it, which is how Python behaves.
    """

    def __init__(self, module: str, file: str) -> None:
        self.module = module
        self.file = file
        self.definitions: list[Definition] = []
        self.calls: list[CallSite] = []
        self.chains: dict[str, list[_Scope]] = {}
        self.imports: dict[str, str] = {}

    def _collect_imports(self, tree: ast.Module) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    self.imports.setdefault(alias.asname or alias.name, f"{node.module}.{alias.name}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    self.imports.setdefault(alias.asname or alias.name.split(".")[0], alias.name)

    def walk(self, tree: ast.Module) -> None:
        self._collect_imports(tree)
        module_scope = _collect_scope(tree.body, self.module)
        self.chains[self.module] = [module_scope]
        self._walk_body(tree.body, self.module, [module_scope], None, False)

    def _record(self, node: ast.Call, caller: str) -> None:
        callee = node.func
        attribute = isinstance(callee, ast.Attribute)
        owner = ""
        if isinstance(callee, ast.Name):
            name = callee.id
        elif attribute:
            name = callee.attr
            # The name the attribute is read from, when it is a plain name:
            # `net_guard.install` names `install` on `net_guard`, and an import
            # of that name is what makes the call resolvable.
            if isinstance(callee.value, ast.Name):
                owner = callee.value.id
        else:
            name = ""
        self.calls.append(
            CallSite(
                caller=caller,
                callee_name=name,
                file=self.file,
                line=getattr(node, "lineno", 0) or 0,
                attribute=attribute,
                owner=owner,
            )
        )

    def _walk_body(
        self,
        body: list[ast.stmt],
        qname: str,
        scopes: list[_Scope],
        class_scope: _Scope | None,
        in_class: bool,
    ) -> None:
        for statement in body:
            self._walk(statement, qname, scopes, class_scope, in_class)

    def _walk(
        self,
        node: ast.AST,
        qname: str,
        scopes: list[_Scope],
        class_scope: _Scope | None,
        in_class: bool,
    ) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = node.name
            inner_qname = _qualified(qname, name)
            if isinstance(node, ast.ClassDef):
                kind = "class"
            else:
                kind = "method" if in_class else "function"
            self.definitions.append(
                Definition(
                    qname=inner_qname,
                    name=name,
                    file=self.file,
                    line=node.lineno,
                    kind=kind,
                )
            )
            # Decorators and default values are evaluated in the scope that
            # contains the definition, so their calls belong to the caller.
            for decorator in getattr(node, "decorator_list", []):
                self._walk(decorator, qname, scopes, class_scope, in_class)
            arguments = getattr(node, "args", None)
            if arguments is not None:
                for default in list(arguments.defaults) + [
                    item for item in arguments.kw_defaults if item is not None
                ]:
                    self._walk(default, qname, scopes, class_scope, in_class)
            inner_scope = _collect_scope(node.body, inner_qname)
            if isinstance(node, ast.ClassDef):
                # The class body sees the class scope; its methods do not.
                self.chains[inner_qname] = scopes + [inner_scope]
                self._walk_body(node.body, inner_qname, scopes, inner_scope, True)
            else:
                self.chains[inner_qname] = scopes + [inner_scope]
                self._walk_body(node.body, inner_qname, scopes + [inner_scope], None, False)
            return
        if isinstance(node, ast.Call):
            chain = scopes + ([class_scope] if class_scope is not None else [])
            self.chains.setdefault(qname, chain)
            self._record(node, qname)
        for child in ast.iter_child_nodes(node):
            self._walk(child, qname, scopes, class_scope, in_class)


def _resolve_module_attribute(
    call: CallSite,
    imports: Mapping[str, str],
    module_files: Mapping[str, list[str]],
    definitions: Mapping[str, Definition],
) -> tuple[str | None, str | None]:
    """Follow `X.f()` when `X` is an import of a module this tree contains."""

    if not call.owner:
        return None, REASON_ATTRIBUTE
    imported = imports.get(call.owner)
    if not imported:
        return None, REASON_ATTRIBUTE
    paths = module_files.get(imported) or []
    if not paths:
        # The name is imported from a module this tree does not contain: the
        # receiver is still not a type this layer knows, so the call keeps the
        # reason it always had.
        return None, REASON_ATTRIBUTE
    if len(paths) > 1:
        return None, REASON_AMBIGUOUS
    candidate = f"{imported}.{call.callee_name}"
    if candidate in definitions:
        return candidate, None
    return None, REASON_ATTRIBUTE


def build_call_graph(
    python_texts: Mapping[str, str],
    ruby_texts: Mapping[str, str] | None = None,
    go_texts: Mapping[str, str] | None = None,
    go_modules: Any = None,
    java_texts: Mapping[str, str] | None = None,
    php_texts: Mapping[str, str] | None = None,
    csharp_texts: Mapping[str, str] | None = None,
    plsql_texts: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build the call layer from the Python sources of one project.

    `python_texts` maps a repository-relative path to the text that was
    analysed, so the graph describes the same text the rest of the report
    describes. The result is deterministic: nodes and edges are sorted, so two
    runs over the same tree produce the same document.
    """

    definitions: list[Definition] = []
    calls: list[CallSite] = []
    chains: dict[tuple[str, str], list[_Scope]] = {}
    unparsed: list[dict[str, Any]] = []
    imports_by_file: dict[str, dict[str, str]] = {}

    for path in sorted(python_texts):
        try:
            tree = ast.parse(python_texts[path], filename=path)
        except SyntaxError as exc:
            unparsed.append(
                {
                    "file": path,
                    "line": exc.lineno or 0,
                    "error": f"{type(exc).__name__}: {exc.msg}",
                    "reason": REASON_UNPARSED,
                }
            )
            continue
        except (ValueError, RecursionError) as exc:  # null bytes, absurd nesting
            unparsed.append(
                {
                    "file": path,
                    "line": 0,
                    "error": type(exc).__name__,
                    "reason": REASON_UNPARSED,
                }
            )
            continue
        walker = _Walker(module_name(path), path)
        walker.walk(tree)
        imports_by_file[path] = walker.imports
        definitions.extend(walker.definitions)
        calls.extend(walker.calls)
        for caller, chain in walker.chains.items():
            chains[(path, caller)] = chain

    go_index: dict[str, Any] = {}
    if go_texts:
        from blackbox import callgraph_go

        go_definitions, go_calls, go_unparsed = callgraph_go.extract(go_texts)
        definitions.extend(go_definitions)
        calls.extend(go_calls)
        unparsed.extend(go_unparsed)
        go_index = callgraph_go.build_index(go_definitions)

    ruby_index: dict[tuple[str, str, str], dict[str, str]] = {}
    if ruby_texts:
        from blackbox import callgraph_ruby

        ruby_definitions, ruby_calls, ruby_unparsed = callgraph_ruby.extract(ruby_texts)
        definitions.extend(ruby_definitions)
        calls.extend(ruby_calls)
        unparsed.extend(ruby_unparsed)
        ruby_index = callgraph_ruby.build_index(ruby_definitions)

    java_index: dict[str, Any] = {}
    if java_texts:
        from blackbox import callgraph_java

        java_definitions, java_calls, java_unparsed, java_files = callgraph_java.extract(
            java_texts
        )
        definitions.extend(java_definitions)
        calls.extend(java_calls)
        unparsed.extend(java_unparsed)
        java_index = callgraph_java.build_index(java_definitions, java_files)

    php_index: dict[str, Any] = {}
    if php_texts:
        from blackbox import callgraph_php

        php_definitions, php_calls, php_unparsed, php_files = callgraph_php.extract(
            php_texts
        )
        definitions.extend(php_definitions)
        calls.extend(php_calls)
        unparsed.extend(php_unparsed)
        php_index = callgraph_php.build_index(php_definitions, php_files)

    csharp_index: dict[str, Any] = {}
    if csharp_texts:
        from blackbox import callgraph_csharp

        (
            csharp_definitions,
            csharp_calls,
            csharp_unparsed,
            csharp_files,
        ) = callgraph_csharp.extract(csharp_texts)
        definitions.extend(csharp_definitions)
        calls.extend(csharp_calls)
        unparsed.extend(csharp_unparsed)
        csharp_index = callgraph_csharp.build_index(csharp_definitions, csharp_files)

    plsql_index: dict[str, Any] = {}
    if plsql_texts:
        from blackbox import callgraph_plsql

        (
            plsql_definitions,
            plsql_calls,
            plsql_unparsed,
            plsql_files,
        ) = callgraph_plsql.extract(plsql_texts)
        definitions.extend(plsql_definitions)
        calls.extend(plsql_calls)
        unparsed.extend(plsql_unparsed)
        plsql_index = callgraph_plsql.build_index(plsql_definitions, plsql_files)

    # A qualified name can be defined more than once: a Go package keeps one
    # variant per build tag, and Ruby reopens a class in another file. One node
    # per name, because an edge names a name; the extra definitions are counted
    # rather than silently merged.
    # A dotted module name is a path with dots for separators, and the tree's
    # root is not known, so every suffix of a file's path registers a name. A
    # name two files answer to resolves to neither, which is the rule the import
    # layer uses one level up.
    module_files: dict[str, list[str]] = {}
    for path in python_texts:
        parts = path[:-3].split("/") if path.endswith(".py") else path.split("/")
        if parts and parts[-1] == "__init__":
            parts = parts[:-1]
        for start in range(len(parts)):
            module_files.setdefault(".".join(parts[start:]), []).append(path)

    unique: dict[str, Definition] = {}
    redefined = 0
    for definition in sorted(definitions, key=lambda item: (item.qname, item.file)):
        if definition.qname in unique:
            redefined += 1
            continue
        unique[definition.qname] = definition

    nodes = [
        {
            "id": definition.qname,
            "kind": definition.kind,
            "label": definition.name,
            "path": definition.file,
            "line": definition.line,
            "language": definition.language,
        }
        for definition in unique.values()
    ]

    edges: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for call in sorted(
        calls,
        key=lambda item: (item.file, item.line, item.caller, item.callee_name),
    ):
        chain = chains.get((call.file, call.caller))
        if call.language == "Ruby":
            from blackbox import callgraph_ruby

            target, reason = callgraph_ruby.resolve(call, ruby_index)
        elif call.language == "Go":
            from blackbox import callgraph_go

            target, reason = callgraph_go.resolve(call, go_index, go_modules or [])
        elif call.language == "Java":
            from blackbox import callgraph_java

            target, reason = callgraph_java.resolve(call, java_index)
        elif call.language == "PHP":
            from blackbox import callgraph_php

            target, reason = callgraph_php.resolve(call, php_index)
        elif call.language == "C#":
            from blackbox import callgraph_csharp

            target, reason = callgraph_csharp.resolve(call, csharp_index)
        elif call.language == "PL/SQL":
            from blackbox import callgraph_plsql

            target, reason = callgraph_plsql.resolve(call, plsql_index)
        elif call.attribute:
            # `obj.method()`: what `obj` is is not known here, and a subclass may
            # answer the same call differently, so this is not an edge - unless
            # `obj` is a name bound by an import to a module of this tree, in
            # which case the call names a definition as surely as a bare name
            # does. `net_guard.install()` after `from engine import net_guard` is
            # that case, and refusing it hid every install in the tree.
            target, reason = _resolve_module_attribute(
                call, imports_by_file.get(call.file) or {}, module_files, unique
            )
        elif chain is None or not call.callee_name:
            target, reason = None, REASON_DYNAMIC
        else:
            target, reason = _resolve(call.callee_name, chain)
        if target is not None:
            edges.append(
                {
                    "id": "",
                    "source": call.caller,
                    "target": target,
                    "caller": call.caller,
                    "callee_name": call.callee_name,
                    "file": call.file,
                    "line": call.line,
                    "kind": "call",
                    "confidence": 1.0,
                }
            )
        else:
            unresolved.append(
                {
                    "caller": call.caller,
                    "callee_name": call.callee_name,
                    "file": call.file,
                    "line": call.line,
                    "reason": reason or REASON_UNKNOWN,
                }
            )

    for index, edge in enumerate(edges, start=1):
        edge["id"] = f"c{index:05d}"

    by_reason: dict[str, int] = {}
    for item in unresolved:
        by_reason[item["reason"]] = by_reason.get(item["reason"], 0) + 1

    return {
        "schema": SCHEMA_ID,
        "method": METHOD,
        "stats": {
            "files_parsed": len(python_texts)
            + len(ruby_texts or {})
            + len(go_texts or {})
            + len(java_texts or {})
            + len(php_texts or {})
            + len(csharp_texts or {})
            + len(plsql_texts or {})
            - len(unparsed),
            "files_by_language": {
                "Python": len(python_texts),
                **({"Ruby": len(ruby_texts)} if ruby_texts else {}),
                **({"Go": len(go_texts)} if go_texts else {}),
                **({"Java": len(java_texts)} if java_texts else {}),
                **({"PHP": len(php_texts)} if php_texts else {}),
                **({"C#": len(csharp_texts)} if csharp_texts else {}),
                **({"PL/SQL": len(plsql_texts)} if plsql_texts else {}),
            },
            "definitions_by_language": {
                language: sum(1 for node in nodes if node["language"] == language)
                for language in sorted({str(node["language"]) for node in nodes})
            },
            "files_unparsed": len(unparsed),
            "definitions": len(nodes),
            # Names defined more than once in the tree (build-tag variants,
            # reopened classes). They are one node each, and this says how many
            # definitions that left out.
            "definitions_redefined": redefined,
            "call_sites": len(calls),
            "resolved_edges": len(edges),
            "unresolved_calls": len(unresolved),
            "unresolved_by_reason": dict(sorted(by_reason.items())),
            "edges_by_kind": {"call": len(edges)} if edges else {},
        },
        "nodes": nodes,
        "edges": edges,
        "unresolved": {
            "count": len(unresolved),
            "by_reason": dict(sorted(by_reason.items())),
            "items": unresolved,
        },
        "unparsed_files": unparsed,
        "reachability": reachability_of(nodes, edges, unresolved),
    }


def reachability_of(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    unresolved: list[dict[str, Any]],
) -> dict[str, Any]:
    from blackbox.reach import reachability

    return reachability({"nodes": nodes, "edges": edges, "unresolved": {"items": unresolved}})


def graph_to_json(call_graph: Mapping[str, Any]) -> dict[str, Any]:
    """The call layer as a standalone payload, without the per-call detail.

    The unresolved calls are a count and a breakdown here, not a list: the
    artefact is meant to be read beside the import graph, and the full list of
    what could not be followed stays in the report.
    """

    return {
        "schema": call_graph.get("schema", SCHEMA_ID),
        "method": call_graph.get("method", METHOD),
        "stats": call_graph.get("stats", {}),
        "nodes": call_graph.get("nodes", []),
        "edges": call_graph.get("edges", []),
        "unresolved": {
            "count": (call_graph.get("unresolved") or {}).get("count", 0),
            "by_reason": (call_graph.get("unresolved") or {}).get("by_reason", {}),
        },
        "unparsed_files": call_graph.get("unparsed_files", []),
    }
