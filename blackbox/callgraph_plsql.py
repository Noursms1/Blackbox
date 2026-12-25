"""The call layer for Oracle PL/SQL: definitions and call sites from a parse tree.

PL/SQL is read with the `tree-sitter-plsql` grammar, which is reached through
`blackbox/plsql_grammar.py` - the only module that imports it - and pinned by
version and by hash in `requirements-plsql.txt`. The product does not own that
grammar: it is a 0.1.0 release with a chain of title that is not clean, so it is
pinned and isolated rather than maintained here. The rules are the other
layers' rules in PL/SQL's own terms: a call gets an edge only where this tree
proves the callee, and every other call is counted with a reason that names what
was missing.

What is a definition here: a package (`APP_UTIL`, kind `class`), a package
subprogram (`APP_UTIL#HELPER`), an object type and its member subprograms, a
standalone procedure or function (`DO_WORK`), and a trigger (`TRG_AUDIT`, kind
`trigger`). A name is upper-cased, because PL/SQL identifiers are
case-insensitive: `app_util.helper` and `APP_UTIL.HELPER` are one definition and
one call. A package specification and its body declare the same subprogram
twice, which is one node and one entry in `definitions_redefined`.

What is resolved, and only this:

- a bare `p()` that names a subprogram of the package the caller sits in;
- `pkg.p()` where `pkg` is a package this tree declares, written with or
  without a schema in front of it;
- a call written with no parentheses at all, which PL/SQL allows and which the
  grammar records as a statement holding a name rather than a call;
- a call written inside a SQL statement in the same subprogram.

Two shapes are PL/SQL's own and are the reason for two of the refusals:

- **a subscript is written like a call.** `l_tab(i)` and `f(i)` are the same
  syntax. When the name is a variable, a parameter, a constant or a cursor this
  tree declares in scope, the expression is a subscript and it is counted as
  `variable_binding` (or `cursor_reference`), not resolved;
- **a qualified name is a package member and a method call in the same
  characters.** `pkg.p()` and `rec.p()` cannot be told apart by the grammar. A
  parent that is a declared variable is `attribute_call`, because the type of a
  variable is a fact the compiler has and a parse tree does not.

Everything else is counted with its reason: a package this tree does not
contain (`unknown_package`, which includes every `DBMS_*` and `UTL_*` call), a
subprogram declared inside another (`local_subprogram`), Oracle's own functions
(`builtin`), a callee that is a string (`dynamic_callee`), a name nothing here
defines (`unknown_name`), and a file that did not parse (`unparsed`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from blackbox import plsql_grammar as grammar
from blackbox.callgraph import (
    REASON_ATTRIBUTE,
    REASON_BUILTIN,
    REASON_DYNAMIC,
    REASON_UNKNOWN,
    REASON_UNPARSED,
    CallSite,
    Definition,
)

LANGUAGE = "PL/SQL"

# A call this layer refuses, and why. Each is its own name because each breaks a
# different assumption, and a reader is entitled to see which.
REASON_UNKNOWN_PACKAGE = "unknown_package"  # pkg.p() where pkg is not a package here
REASON_LOCAL_SUBPROGRAM = "local_subprogram"  # a subprogram declared inside the caller
REASON_VARIABLE = "variable_binding"  # name(i) where name is a variable: a subscript
REASON_CURSOR = "cursor_reference"  # c(i) where c is a declared cursor
REASON_TYPE_CONSTRUCTOR = "type_constructor"  # t(): a constructor of a type this tree declares
REASON_DEEP = "deep_reference"  # a.b.c.d(): deeper than schema.package.member

# The shapes a call is written in, so the resolver can name each one.
SHAPE_BARE = "bare"  # p()
SHAPE_QUALIFIED = "qualified"  # pkg.p()
SHAPE_SCHEMA = "schema"  # schema.pkg.p()
SHAPE_DEEP = "deep"  # a.b.c.d()
SHAPE_STATEMENT = "statement"  # p; - a call with no parentheses
SHAPE_AGGREGATE = "aggregate"  # COUNT(*), SUM(x): an aggregate inside SQL

#: The caller recorded for statements outside any subprogram. An anonymous block
#: is code that runs, so its calls are counted; it is not a definition, so the
#: name is not a node.
ANONYMOUS = "<anonymous>"

#: Names Oracle supplies, which the grammar shows as calls. A name on this list
#: is counted as `builtin` rather than `unknown_name`; both are refusals, so the
#: list changes the label and never the resolution. A package that defines its
#: own function of the same name is resolved before this list is consulted.
BUILTIN_FUNCTIONS = frozenset(
    {
        # aggregates and analytic functions
        "COUNT", "SUM", "AVG", "MIN", "MAX", "MEDIAN", "STDDEV", "VARIANCE",
        "LISTAGG", "RANK", "DENSE_RANK", "ROW_NUMBER", "LAG", "LEAD",
        "FIRST_VALUE", "LAST_VALUE", "NTILE", "CUME_DIST", "PERCENT_RANK",
        "PERCENTILE_CONT", "PERCENTILE_DISC", "GROUPING", "GROUPING_ID",
        "REGR_SLOPE", "CORR", "COVAR_POP", "COVAR_SAMP",
        # numbers
        "ABS", "CEIL", "FLOOR", "MOD", "POWER", "ROUND", "TRUNC", "SQRT",
        "SIGN", "EXP", "LN", "LOG", "BITAND", "BIN_TO_NUM", "REMAINDER",
        "WIDTH_BUCKET", "NANVL", "NUMTODSINTERVAL", "NUMTOYMINTERVAL",
        "COS", "SIN", "TAN", "ACOS", "ASIN", "ATAN", "ATAN2", "COSH", "SINH", "TANH",
        # strings
        "CHR", "CONCAT", "INITCAP", "INSTR", "LENGTH", "LOWER", "LPAD",
        "LTRIM", "NLS_INITCAP", "NLS_LOWER", "NLS_UPPER", "NLSSORT",
        "REGEXP_COUNT", "REGEXP_INSTR", "REGEXP_LIKE", "REGEXP_REPLACE",
        "REGEXP_SUBSTR", "REPLACE", "RPAD", "RTRIM", "SOUNDEX", "SUBSTR",
        "TRANSLATE", "TRIM", "UPPER", "ASCII", "ASCIISTR", "UNISTR",
        "COMPOSE", "DECOMPOSE", "DUMP", "VSIZE", "STANDARD_HASH", "ORA_HASH",
        "INSTRB", "INSTRC", "INSTR2", "INSTR4", "SUBSTRB", "SUBSTRC",
        "SUBSTR2", "SUBSTR4", "LENGTHB", "LENGTHC", "LENGTH2", "LENGTH4",
        "CONVERT", "NLS_CHARSET_ID", "NLS_CHARSET_NAME", "NLS_CHARSET_DECL_LEN",
        # conversion and null handling
        "CAST", "TO_CHAR", "TO_CLOB", "TO_DATE", "TO_NUMBER", "TO_TIMESTAMP",
        "TO_TIMESTAMP_TZ", "TO_DSINTERVAL", "TO_YMINTERVAL", "TO_BINARY_DOUBLE",
        "TO_BINARY_FLOAT", "TO_MULTI_BYTE", "TO_SINGLE_BYTE", "TREAT",
        "CHARTOROWID", "ROWIDTOCHAR", "HEXTORAW", "RAWTOHEX", "VALIDATE_CONVERSION",
        "TO_BLOB", "TO_NCLOB", "TO_LOB", "TO_RAW", "TO_REF", "BFILENAME",
        "HTTPURITYPE", "EXTRACTVALUE", "EXTRACT", "UPDATEXML",
        "NVL", "NVL2", "COALESCE", "NULLIF", "DECODE", "GREATEST", "LEAST",
        # dates and time
        "ADD_MONTHS", "EXTRACT", "FROM_TZ", "LAST_DAY", "MONTHS_BETWEEN",
        "NEW_TIME", "NEXT_DAY", "SYS_EXTRACT_UTC", "TZ_OFFSET", "DBTIMEZONE",
        "SESSIONTIMEZONE",
        # JSON, XML and collections
        "JSON_VALUE", "JSON_QUERY", "JSON_TABLE", "JSON_OBJECT", "JSON_ARRAY",
        "JSON_EXISTS", "JSON_OBJECTAGG", "JSON_ARRAYAGG", "JSON_EQUAL",
        "XMLTYPE", "XMLELEMENT", "XMLATTRIBUTES", "XMLFOREST", "XMLAGG",
        "XMLSEQUENCE", "XMLTABLE", "XMLQUERY", "XMLEXISTS", "XMLCAST",
        "XMLCOLATTVAL", "XMLPARSE", "XMLPI", "XMLROOT", "XMLSERIALIZE",
        "XMLNAMESPACES", "XMLCDATA", "XMLCOMMENT", "XMLCONCAT",
        "TABLE", "THE", "CARDINALITY", "COLLECT", "SET", "MULTISET", "POWERMULTISET",
        "DEREF", "REF", "VALUE", "EMPTY_BLOB", "EMPTY_CLOB",
        # session and errors
        "SYS_CONTEXT", "SYS_GUID", "UID", "USERENV", "SQLCODE", "SQLERRM",
        "RAISE_APPLICATION_ERROR", "ORA_INVOKING_USER", "ORA_INVOKING_USERID",
    }
)

SUBPROGRAM_DEFINITIONS = {
    grammar.NODE["procedure_definition"],
    grammar.NODE["function_definition"],
}
SUBPROGRAM_DECLARATIONS = {
    grammar.NODE["procedure_declaration"],
    grammar.NODE["function_declaration"],
}
SUBPROGRAM_SPECS = {
    grammar.NODE["member_function_spec"],
    grammar.NODE["member_procedure_spec"],
}


@dataclass
class PlsqlFile:
    """What one file declares that the resolver needs after the walk."""

    path: str
    unit: str = ""  # the package or type this file declares, if any
    variables: dict[str, set[str]] = field(default_factory=dict)  # caller -> names
    cursors: dict[str, set[str]] = field(default_factory=dict)
    types: dict[str, set[str]] = field(default_factory=dict)  # caller -> declared type names
    local_subprograms: dict[str, set[str]] = field(default_factory=dict)


def _text(node: Any, source: bytes) -> str:
    return node.text(source)


def _upper(written: str) -> str:
    return written.strip().strip('"').upper()


def _walk(node: Any):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.named_children))


def _field(node: Any, name: str, source: bytes) -> str:
    child = node.field(name)
    return child.text(source) if child is not None else ""


def _identifiers(node: Any, source: bytes) -> list[tuple[str, Any]]:
    """Every identifier this node writes, in order, with its node."""

    found = []
    for child in node.children:
        if child.type == grammar.NODE["identifier"]:
            found.append((_text(child, source), child))
        elif child.type in {grammar.NODE["reference"], grammar.NODE["qualified_name"]}:
            found.extend(_identifiers(child, source))
    return found


class _Walker:
    def __init__(self, path: str) -> None:
        self.path = path
        self.definitions: list[Definition] = []
        self.calls: list[CallSite] = []
        self.info = PlsqlFile(path=path)

    # -- definitions -------------------------------------------------------

    def walk(self, root: Any, source: bytes) -> None:
        for child in root.named_children:
            self._top(child, source)

    def _define(self, qname: str, written: str, node: Any, kind: str) -> None:
        if not qname:
            return
        self.definitions.append(
            Definition(
                qname=qname,
                name=_upper(written) or qname,
                file=self.path,
                line=node.line,
                kind=kind,
                language=LANGUAGE,
            )
        )

    def _top(self, node: Any, source: bytes) -> None:
        kind = node.type
        if kind in {grammar.NODE["package"], grammar.NODE["package_body"]}:
            written = _field(node, grammar.FIELD["package_name"], source)
            self._unit(node, source, _upper(written), written)
            return
        if kind in {grammar.NODE["type"], grammar.NODE["type_body"]}:
            written = _field(node, grammar.FIELD["type_name"], source)
            if not written:  # the name sits on the `plsql_type_source` child
                for child in node.named_children:
                    if child.type == grammar.NODE["type_source"]:
                        written = _field(child, grammar.FIELD["type_name"], source)
                        break
            self._unit(node, source, _upper(written), written)
            return
        if kind in {grammar.NODE["procedure"], grammar.NODE["function"]}:
            field_name = (
                grammar.FIELD["procedure_name"]
                if kind == grammar.NODE["procedure"]
                else grammar.FIELD["function_name"]
            )
            written = _field(node, field_name, source)
            qname = _upper(written)
            self._define(qname, written, node, "function")
            self._body_of(node, source, qname, owner="", unit="")
            return
        if kind == grammar.NODE["trigger"]:
            written = _field(node, grammar.FIELD["trigger_name"], source)
            qname = _upper(written)
            self._define(qname, written, node, "trigger")
            for child in node.named_children:
                self._visit(child, source, unit="", caller=qname, owner="")
            return
        if kind == grammar.NODE["block"]:
            for child in node.named_children:
                self._visit(child, source, unit="", caller=ANONYMOUS, owner="")
            return
        self._visit(node, source, unit="", caller=ANONYMOUS, owner="")

    def _unit(self, node: Any, source: bytes, qname: str, written: str) -> None:
        """A package or a type: its members are definitions, its state is state."""

        if qname:
            self._define(qname, written, node, "class")
            if not self.info.unit:
                self.info.unit = qname
        for child in node.named_children:
            if child.type in SUBPROGRAM_DEFINITIONS or child.type in SUBPROGRAM_DECLARATIONS:
                self._member(child, source, qname)
            elif child.type == grammar.NODE["member_spec"]:
                self._member_spec(child, source, qname)
            else:
                self._visit(child, source, unit=qname, caller=qname, owner=qname)

    def _member(self, node: Any, source: bytes, owner: str) -> None:
        kind = node.type
        field_name = "prc_name" if kind.startswith("procedure") else "fnc_name"
        written = _field(node, field_name, source)
        if not written:
            return
        qname = f"{owner}#{_upper(written)}" if owner else _upper(written)
        self._define(qname, written, node, "function")
        self._body_of(node, source, qname, owner=owner, unit=owner)

    def _member_spec(self, node: Any, source: bytes, owner: str) -> None:
        for child in node.named_children:
            if child.type in SUBPROGRAM_SPECS:
                self._member(child, source, owner)

    def _body_of(self, node: Any, source: bytes, qname: str, owner: str, unit: str) -> None:
        """Walk a subprogram's declarations and body with the caller it names."""

        for child in node.named_children:
            self._visit(child, source, unit=unit or owner, caller=qname, owner=owner)

    # -- declarations and calls -------------------------------------------

    def _record(self, node: Any, source: bytes, caller: str, owner: str, **kwargs: Any) -> None:
        self.calls.append(
            CallSite(
                caller=caller or ANONYMOUS,
                file=self.path,
                line=kwargs.pop("line", node.line),
                language=LANGUAGE,
                owner=owner,
                owner_kind="type" if owner and owner == caller else ("method" if owner else "top"),
                **kwargs,
            )
        )

    def _visit(self, node: Any, source: bytes, unit: str, caller: str, owner: str) -> None:
        kind = node.type

        if kind in SUBPROGRAM_DEFINITIONS or kind in SUBPROGRAM_DECLARATIONS:
            # A subprogram declared inside another. Its calls are recorded against
            # the subprogram that declares it, which is the C# layer's rule for a
            # local function: the alternative is an edge from a node that is not
            # in the graph.
            field_name = "prc_name" if kind.startswith("procedure") else "fnc_name"
            written = _field(node, field_name, source)
            if written:
                self.info.local_subprograms.setdefault(caller, set()).add(_upper(written))
            for child in node.named_children:
                self._visit(child, source, unit=unit, caller=caller, owner=owner)
            return

        if kind == grammar.NODE["item"]:
            names = self.info.variables.setdefault(caller, set())
            for child in node.named_children:
                if child.type == grammar.NODE["identifier"]:
                    names.add(_upper(_text(child, source)))
                    break

        elif kind == grammar.NODE["parameter"]:
            for child in node.named_children:
                if child.type == "identifier":
                    self.info.variables.setdefault(caller, set()).add(
                        _upper(_text(child, source))
                    )
                    break

        elif kind == grammar.NODE["cursor"]:
            for child in node.named_children:
                if child.type == "identifier":
                    self.info.cursors.setdefault(caller, set()).add(
                        _upper(_text(child, source))
                    )
                    break

        elif kind == grammar.NODE["iterator"]:
            for child in node.named_children:
                if child.type == "identifier":
                    self.info.variables.setdefault(caller, set()).add(
                        _upper(_text(child, source))
                    )
                    break

        elif kind.startswith(grammar.TYPE_DECLARATION_PREFIX):
            # `t_str_array()` is a constructor of a type this tree declares, not
            # a call to code the tree is missing. The grammar names each kind of
            # type declaration with its own node and its own name field.
            written = ""
            for field_name in (
                grammar.FIELD[name] for name in grammar.TYPE_NAME_FIELDS
            ):
                written = _field(node, field_name, source)
                if written:
                    break
            if not written:
                for child in node.named_children:
                    if child.type == grammar.NODE["identifier"]:
                        written = _text(child, source)
                        break
            if written:
                self.info.types.setdefault(caller, set()).add(_upper(written))

        elif kind == grammar.NODE["call"]:
            self._ref_call(node, source, caller, owner)

        elif kind == grammar.NODE["statement"]:
            children = [child for child in node.named_children]
            if len(children) == 1 and children[0].type == grammar.NODE["reference"]:
                self._reference_call(children[0], source, caller, owner)

        elif kind == grammar.NODE["aggregate"]:
            written = ""
            for child in node.children:
                if child.type.startswith("kw_"):
                    written = _text(child, source)
                    break
            self._record(
                node, source, caller, owner,
                callee_name=_upper(written),
                attribute=True,
                shape=SHAPE_AGGREGATE,
                target_path="",
            )

        elif kind == grammar.NODE["execute_immediate"]:
            self._record(node, source, caller, owner, callee_name="", dynamic=True)

        for child in node.named_children:
            self._visit(child, source, unit=unit, caller=caller, owner=owner)

    def _ref_call(self, node: Any, source: bytes, caller: str, owner: str) -> None:
        reference = None
        for child in node.named_children:
            if child.type == grammar.NODE["reference"]:
                reference = child
                break
        if reference is None:
            self._record(node, source, caller, owner, callee_name="", dynamic=True)
            return
        identifiers = _identifiers(reference, source)
        if not identifiers:
            self._record(node, source, caller, owner, callee_name="", dynamic=True)
            return

        written, name_node = identifiers[-1]
        line = name_node.line
        parent = ".".join(_upper(name) for name, _ in identifiers[:-1])
        if len(identifiers) == 1:
            shape = SHAPE_BARE
        elif len(identifiers) == 2:
            shape = SHAPE_QUALIFIED
        elif len(identifiers) == 3:
            shape = SHAPE_SCHEMA
        else:
            shape = SHAPE_DEEP
        self._record(
            node, source, caller, owner,
            callee_name=_upper(written),
            attribute=bool(parent),
            shape=shape,
            target_path=parent,
            line=line,
        )

    def _reference_call(self, reference: Any, source: bytes, caller: str, owner: str) -> None:
        """`p;` - PL/SQL's call without parentheses."""

        identifiers = _identifiers(reference, source)
        if not identifiers:
            return
        written, name_node = identifiers[-1]
        parent = ".".join(_upper(name) for name, _ in identifiers[:-1])
        self._record(
            reference, source, caller, owner,
            callee_name=_upper(written),
            attribute=bool(parent),
            shape=SHAPE_STATEMENT,
            target_path=parent,
            line=name_node.line,
        )


def _first_error(node: Any) -> Any:
    if node.type == grammar.NODE["error"] or node.is_missing:
        return node
    for child in node.children:
        found = _first_error(child)
        if found is not None:
            return found
    return None


def extract(
    texts: Mapping[str, str],
) -> tuple[list[Definition], list[CallSite], list[dict[str, Any]], dict[str, PlsqlFile]]:
    """Definitions, call sites, unparsed files and the per-file declaration map."""

    definitions: list[Definition] = []
    calls: list[CallSite] = []
    unparsed: list[dict[str, Any]] = []
    files: dict[str, PlsqlFile] = {}

    for path in sorted(texts):
        source = texts[path].encode("utf-8")
        tree = grammar.parse(source)
        if tree.root.has_error:
            first = _first_error(tree.root)
            unparsed.append(
                {
                    "file": path,
                    "line": first.line if first is not None else 0,
                    "error": "SyntaxError: the PL/SQL grammar could not parse this file",
                    "reason": REASON_UNPARSED,
                }
            )
            continue
        walker = _Walker(path)
        walker.walk(tree.root, source)
        definitions.extend(walker.definitions)
        calls.extend(walker.calls)
        files[path] = walker.info

    return definitions, calls, unparsed, files


def build_index(
    definitions: list[Definition], files: Mapping[str, PlsqlFile] | None = None
) -> dict[str, Any]:
    """Package and type names, their members, and the per-file declarations."""

    methods: dict[tuple[str, str], str] = {}
    units: dict[str, str] = {}
    by_simple: dict[str, list[str]] = {}
    # A package's state and its types are declared in its specification and used
    # in its body, which are two files: the scope a resolver needs is the unit's,
    # not the file's, so the two are merged here by unit name.
    unit_variables: dict[str, set[str]] = {}
    unit_types: dict[str, set[str]] = {}
    for definition in definitions:
        if definition.kind in {"class", "trigger"}:
            units[definition.qname] = definition.kind
            by_simple.setdefault(definition.name, []).append(definition.qname)
            continue
        owner, _, name = definition.qname.rpartition("#")
        methods[(owner, name)] = definition.qname
    for info in (files or {}).values():
        if not info.unit:
            continue
        if info.variables.get(info.unit):
            unit_variables.setdefault(info.unit, set()).update(info.variables[info.unit])
        if info.types.get(info.unit):
            unit_types.setdefault(info.unit, set()).update(info.types[info.unit])
    return {
        "methods": methods,
        "units": units,
        "by_simple": by_simple,
        "unit_variables": unit_variables,
        "unit_types": unit_types,
        "files": files or {},
    }


def _unit_qname(written: str, index: Mapping[str, Any]) -> str | tuple[str, ...] | None:
    """The qualified name a written package names, or every candidate when two do."""

    units: Mapping[str, str] = index["units"]
    by_simple: Mapping[str, list[str]] = index["by_simple"]
    name = written.strip().replace('"', "")
    if not name:
        return None
    if name in units:
        return name
    candidates = by_simple.get(name, [])
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        return tuple(candidates)
    return None


def _declared(name: str, call: CallSite, info: PlsqlFile | None, index: Mapping[str, Any]) -> bool:
    """Is this name a variable, a parameter or a constant this tree declares?

    A name is in scope when the caller declares it, when the file declares it at
    package level, or when the package's specification declares it - which is a
    different file, so the unit's names are merged in the index.
    """

    if not name:
        return False
    if info is not None:
        if name in info.variables.get(call.caller, ()):
            return True
        if call.owner and name in info.variables.get(call.owner, ()):
            return True
    if call.owner:
        return name in (index.get("unit_variables") or {}).get(call.owner, set())
    return False


def _is_cursor(name: str, call: CallSite, info: PlsqlFile | None) -> bool:
    if info is None or not name:
        return False
    if name in info.cursors.get(call.caller, ()):
        return True
    return bool(call.owner) and name in info.cursors.get(call.owner, ())


def _is_declared_type(
    name: str, call: CallSite, info: PlsqlFile | None, index: Mapping[str, Any], unit: str = ""
) -> bool:
    """Is this name a type the tree declares, whose call is a constructor?"""

    if not name:
        return False
    if info is not None:
        if name in info.types.get(call.caller, ()):
            return True
        if call.owner and name in info.types.get(call.owner, ()):
            return True
    scope = unit or call.owner
    if scope:
        return name in (index.get("unit_types") or {}).get(scope, set())
    return False


def resolve(call: CallSite, index: Mapping[str, Any]) -> tuple[str | None, str | None]:
    """The definition a PL/SQL call reaches, or the reason it reaches none."""

    methods: Mapping[tuple[str, str], str] = index["methods"]
    files: Mapping[str, PlsqlFile] = index["files"]
    info = files.get(call.file)

    if call.dynamic:
        return None, REASON_DYNAMIC
    if call.shape == SHAPE_AGGREGATE:
        return None, REASON_BUILTIN
    if call.shape == SHAPE_DEEP:
        return None, REASON_DEEP

    name = call.callee_name
    if not call.attribute:
        # A subscript is written like a call. A name this tree declares as a
        # variable or a cursor is not a subprogram, so the expression indexes it.
        if _declared(name, call, info, index):
            return None, REASON_VARIABLE
        if _is_cursor(name, call, info):
            return None, REASON_CURSOR
        if call.owner:
            found = methods.get((call.owner, name))
            if found:
                return found, None
        if info is not None and name in info.local_subprograms.get(call.caller, ()):
            return None, REASON_LOCAL_SUBPROGRAM
        if name in BUILTIN_FUNCTIONS:
            return None, REASON_BUILTIN
        if _is_declared_type(name, call, info, index):
            return None, REASON_TYPE_CONSTRUCTOR
        return None, REASON_UNKNOWN

    parent = call.target_path
    if not parent:
        return None, REASON_ATTRIBUTE
    # A qualified name is a package member or a method call on a record, and the
    # grammar cannot tell them apart. A parent this tree declares as a variable
    # is the receiver of a method call: its type is not in a parse tree.
    if _declared(parent, call, info, index):
        return None, REASON_ATTRIBUTE
    qualified = _unit_qname(parent, index)
    if qualified is None:
        return None, REASON_UNKNOWN_PACKAGE
    if isinstance(qualified, tuple):
        return None, REASON_UNKNOWN
    found = methods.get((qualified, name))
    if found:
        return found, None
    if _is_declared_type(name, call, info, index, unit=qualified):
        return None, REASON_TYPE_CONSTRUCTOR
    return None, REASON_UNKNOWN
