"""PL/SQL call edges: what resolves, and every refusal named.

The layer answers four shapes in PL/SQL's own terms: a bare `p()` that names a
subprogram of the package the caller sits in, `pkg.p()` on a package this tree
declares (with or without a schema in front of it), a call with no parentheses at
all, and a call written inside a SQL statement in the same subprogram.

Everything else is counted with its reason. Two of those reasons are PL/SQL's
own, and they are the reason this file exists: a subscript and a call are the
same syntax (`l_tab(i)` and `f(i)` are indistinguishable to the grammar), and a
qualified name is a package member and a method call on a record in the same
characters (`pkg.p()` and `rec.p()`). The layer resolves each of those only when
the tree proves which one it is, and counts the other by name.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.callgraph import build_call_graph
from blackbox.scanner import analyse_project

SPEC = """CREATE OR REPLACE PACKAGE app_util IS
  PROCEDURE helper(p_id IN NUMBER);
  FUNCTION calc(p_id NUMBER) RETURN NUMBER;
END app_util;
"""

BODY = """CREATE OR REPLACE PACKAGE BODY app_util IS
  g_limit NUMBER := 10;

  PROCEDURE helper(p_id IN NUMBER) IS
  BEGIN
    NULL;
  END helper;

  FUNCTION calc(p_id NUMBER) RETURN NUMBER IS
    l_tab DBMS_SQL.NUMBER_TABLE;
    v NUMBER;
    CURSOR c IS SELECT 1 FROM dual;
  BEGIN
    helper(p_id);
    app_util.helper(p_id);
    hr.app_util.helper(p_id);
    APP_UTIL.HELPER(p_id);
    v := other_pkg.thing(p_id);
    DBMS_OUTPUT.PUT_LINE('x');
    v := l_tab(p_id);
    v := NVL(p_id, 0);
    EXECUTE IMMEDIATE 'select 1 from dual';
    SELECT COUNT(*) INTO v FROM dual;
    v := custom_fn(p_id);
    RETURN v;
  END calc;

  FUNCTION custom_fn(p_id NUMBER) RETURN NUMBER IS
  BEGIN
    RETURN p_id;
  END custom_fn;
END app_util;
"""

STANDALONE = """CREATE OR REPLACE PROCEDURE p_use IS
  r rec_type;
  PROCEDURE inner_p IS
  BEGIN
    NULL;
  END inner_p;
BEGIN
  r.method_one(1);
  inner_p;
  missing_proc(2);
  no_arg_call;
END p_use;
"""


def _graph():
    return build_call_graph(
        {},
        plsql_texts={
            "src/app_util.pks": SPEC,
            "src/app_util.pkb": BODY,
            "src/p_use.pls": STANDALONE,
        },
    )


def test_the_shapes_plsql_lets_this_layer_answer_resolve() -> None:
    graph = _graph()
    edges = {(edge["source"], edge["target"]) for edge in graph["edges"]}
    # A bare call names a subprogram of the package the caller sits in.
    assert ("APP_UTIL#CALC", "APP_UTIL#HELPER") in edges
    # The same call written on its package, and on its schema and package.
    assert ("APP_UTIL#CALC", "APP_UTIL#HELPER") in edges
    # A function defined later in the same package body still resolves: a call
    # is a name, and the order of the file is not what decides it.
    assert ("APP_UTIL#CALC", "APP_UTIL#CUSTOM_FN") in edges
    # The spec declares the subprograms the body defines. They are one node, and
    # the second declaration is counted rather than silently merged.
    nodes = {node["id"] for node in graph["nodes"]}
    assert {"APP_UTIL", "APP_UTIL#HELPER", "APP_UTIL#CALC"} <= nodes
    assert graph["stats"]["definitions_redefined"] >= 2


def test_a_name_resolves_the_same_in_any_case() -> None:
    """PL/SQL identifiers are case-insensitive, so a node id is upper-cased."""

    graph = _graph()
    edges = {(edge["source"], edge["target"]) for edge in graph["edges"]}
    assert ("APP_UTIL#CALC", "APP_UTIL#HELPER") in edges  # written APP_UTIL.HELPER
    nodes = {node["id"] for node in graph["nodes"]}
    assert "APP_UTIL" in nodes
    assert not any(identifier != identifier.upper() for identifier in nodes)


def test_every_call_it_cannot_answer_is_counted_with_its_reason() -> None:
    graph = _graph()
    reasons = {
        (item["callee_name"], item["reason"]) for item in graph["unresolved"]["items"]
    }
    # A package this tree does not contain, including the Oracle ones.
    assert ("THING", "unknown_package") in reasons  # other_pkg.thing()
    assert ("PUT_LINE", "unknown_package") in reasons  # DBMS_OUTPUT.PUT_LINE()
    # A subscript: `l_tab(p_id)` is a call to the grammar and a variable here.
    assert ("L_TAB", "variable_binding") in reasons
    # A method call on a variable: the receiver's type is not in a parse tree.
    assert ("METHOD_ONE", "attribute_call") in reasons  # r.method_one(1)
    # Oracle's own functions, named so they are not read as missing code.
    assert ("NVL", "builtin") in reasons
    assert ("COUNT", "builtin") in reasons  # an aggregate inside a SQL statement
    # The callee is a string, so there is no name to resolve.
    assert ("", "dynamic_callee") in reasons  # EXECUTE IMMEDIATE
    # A name nothing in this tree defines.
    assert ("MISSING_PROC", "unknown_name") in reasons
    assert ("NO_ARG_CALL", "unknown_name") in reasons  # a call with no parentheses


def test_a_local_subprogram_is_counted_and_not_resolved() -> None:
    """A subprogram declared inside another is not a node of this graph."""

    graph = _graph()
    reasons = {
        (item["callee_name"], item["reason"]) for item in graph["unresolved"]["items"]
    }
    assert ("INNER_P", "local_subprogram") in reasons
    nodes = {node["id"] for node in graph["nodes"]}
    assert not any("INNER_P" in identifier for identifier in nodes)


def test_a_subscript_and_a_call_to_the_same_name_are_told_apart() -> None:
    """The rule is scope, not spelling: the same call resolves where it is defined."""

    graph = build_call_graph(
        {},
        plsql_texts={
            "a.pkb": """CREATE OR REPLACE PACKAGE BODY a_pkg IS
  FUNCTION item(p NUMBER) RETURN NUMBER IS
  BEGIN
    RETURN p;
  END item;

  FUNCTION use_it RETURN NUMBER IS
    item_tab DBMS_SQL.NUMBER_TABLE;
    v NUMBER;
  BEGIN
    v := item(1);
    v := item_tab(1);
    RETURN v;
  END use_it;
END a_pkg;
""",
        },
    )
    edges = {(edge["source"], edge["target"]) for edge in graph["edges"]}
    reasons = {
        (item["callee_name"], item["reason"]) for item in graph["unresolved"]["items"]
    }
    assert ("A_PKG#USE_IT", "A_PKG#ITEM") in edges  # item(1) names the function
    assert ("ITEM_TAB", "variable_binding") in reasons  # item_tab(1) is a subscript


def test_state_declared_in_the_specification_is_in_scope_in_the_body() -> None:
    """A package is two files, and the scope a call is resolved in is the unit's.

    A variable and a type declared in `pkg.pks` are declared for `pkg.pkb` too.
    A resolver that only read the file it was called in would call both of these
    missing code, and the measurement found it doing exactly that.
    """

    graph = build_call_graph(
        {},
        plsql_texts={
            "pkg.pks": """CREATE OR REPLACE PACKAGE pkg IS
  TYPE t_rows IS TABLE OF VARCHAR2(10);
  g_rows t_rows;
  PROCEDURE p;
END pkg;
""",
            "pkg.pkb": """CREATE OR REPLACE PACKAGE BODY pkg IS
  PROCEDURE p IS
    v VARCHAR2(10);
  BEGIN
    v := g_rows(1);
    g_rows := t_rows();
  END p;
END pkg;
""",
        },
    )
    reasons = {
        (item["callee_name"], item["reason"]) for item in graph["unresolved"]["items"]
    }
    assert ("G_ROWS", "variable_binding") in reasons  # declared in the spec
    assert ("T_ROWS", "type_constructor") in reasons  # a type declared in the spec


def test_a_file_that_does_not_parse_is_counted_and_not_analysed() -> None:
    graph = build_call_graph(
        {},
        plsql_texts={"broken.pkb": "CREATE OR REPLACE PACKAGE BODY p IS\n  PROCEDURE q IS BEGIN\n"},
    )
    assert graph["stats"]["files_unparsed"] == 1
    assert graph["unparsed_files"][0]["reason"] == "unparsed"
    assert graph["edges"] == []


def test_the_grammar_is_declared_and_imported_by_the_module_that_uses_it() -> None:
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    assert '"tree-sitter-plsql==' in pyproject.read_text()
    from blackbox import callgraph_plsql

    assert callgraph_plsql.LANGUAGE == "PL/SQL"


def test_a_plsql_project_reaches_the_call_layer_through_the_scanner(tmp_path: Path) -> None:
    project = tmp_path / "plsql"
    (project / "src").mkdir(parents=True)
    (project / "src" / "app_util.pks").write_text(SPEC, encoding="utf-8")
    (project / "src" / "app_util.pkb").write_text(BODY, encoding="utf-8")
    (project / "src" / "p_use.pls").write_text(STANDALONE, encoding="utf-8")

    report = analyse_project(project)
    call_graph = report["call_graph"]
    # A package specification, a package body and a standalone procedure are
    # three files of one language: the detector labels them apart and the call
    # layer reads them together.
    assert call_graph["stats"]["files_by_language"]["PL/SQL"] == 3
    assert call_graph["stats"]["definitions_by_language"]["PL/SQL"] >= 3
    edges = {(edge["source"], edge["target"]) for edge in call_graph["edges"]}
    assert ("APP_UTIL#CALC", "APP_UTIL#HELPER") in edges
