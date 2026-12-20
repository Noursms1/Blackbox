"""The call layer: who calls whom, exactly, in Python, and nothing invented.

The import graph answers which file needs which file and stays the layer it was.
These tests hold the second layer: a call edge carries the caller's qualified
name, the callee's name, the file and the line; a call that cannot be followed
statically is counted with its reason and is never an edge.
"""

from __future__ import annotations

import textwrap

from blackbox.callgraph import build_call_graph, module_name
from blackbox.scanner import analyse_project

SOURCE = textwrap.dedent(
    '''\
    import os
    from helpers import tidy


    def target(value):
        return value + 1


    def helper():
        return target(1)


    def caller():
        helper()
        target(2)
        len([])
        os.getcwd()
        tidy()
        missing_thing()


    class Thing:
        def run(self):
            helper()

        def local(self):
            return 1

        def uses_bare_class_name(self):
            local()
    '''
)


def _line_of(source: str, needle: str) -> int:
    for number, line in enumerate(source.splitlines(), start=1):
        if line.strip() == needle.strip():
            return number
    raise AssertionError(f"{needle!r} is not in the source")


def _graph(source: str = SOURCE, path: str = "pkg/mod.py") -> dict:
    return build_call_graph({path: source})


def test_a_bare_call_resolves_to_the_function_it_names():
    graph = _graph()
    edges = {(edge["caller"], edge["callee_name"]): edge for edge in graph["edges"]}

    edge = edges[("pkg.mod.caller", "helper")]
    assert edge["target"] == "pkg.mod.helper"
    assert edge["file"] == "pkg/mod.py"
    assert edge["line"] == _line_of(SOURCE, "helper()")
    assert edge["kind"] == "call"

    assert edges[("pkg.mod.caller", "target")]["target"] == "pkg.mod.target"


def test_the_caller_is_the_qualified_name_of_the_definition_the_call_sits_in():
    graph = _graph()
    callers = {edge["caller"] for edge in graph["edges"]}
    assert "pkg.mod.caller" in callers
    assert "pkg.mod.helper" in callers
    kinds = {node["id"]: node["kind"] for node in graph["nodes"]}
    assert kinds["pkg.mod.Thing"] == "class"
    assert kinds["pkg.mod.Thing.run"] == "method"
    assert kinds["pkg.mod.caller"] == "function"


def test_an_attribute_call_is_unresolved_not_guessed():
    graph = _graph()
    reasons = {
        (item["caller"], item["callee_name"]): item["reason"]
        for item in graph["unresolved"]["items"]
    }
    assert reasons[("pkg.mod.caller", "getcwd")] == "attribute_call"
    assert ("pkg.mod.caller", "getcwd") not in {
        (edge["caller"], edge["callee_name"]) for edge in graph["edges"]
    }


def test_an_imported_alias_is_unresolved():
    graph = _graph()
    reasons = {
        (item["caller"], item["callee_name"]): item["reason"]
        for item in graph["unresolved"]["items"]
    }
    assert reasons[("pkg.mod.caller", "tidy")] == "imported_alias"


def test_a_builtin_and_an_undefined_name_are_counted_separately():
    graph = _graph()
    reasons = {
        (item["caller"], item["callee_name"]): item["reason"]
        for item in graph["unresolved"]["items"]
    }
    assert reasons[("pkg.mod.caller", "len")] == "builtin"
    assert reasons[("pkg.mod.caller", "missing_thing")] == "unknown_name"


def test_a_class_body_name_is_not_in_reach_of_its_methods():
    """Python does not put the class scope around a method body.

    `local()` inside `uses_bare_class_name` is a NameError at run time, so it
    must not resolve to `Thing.local` and must not become an edge. A resolver
    that pushed the class scope into the method chain would invent that edge.
    """

    graph = _graph()
    pairs = {(edge["caller"], edge["callee_name"]) for edge in graph["edges"]}
    assert ("pkg.mod.Thing.uses_bare_class_name", "local") not in pairs
    reasons = {
        (item["caller"], item["callee_name"]): item["reason"]
        for item in graph["unresolved"]["items"]
    }
    assert reasons[("pkg.mod.Thing.uses_bare_class_name", "local")] == "unknown_name"


def test_every_unresolved_call_is_counted_and_the_counts_add_up():
    graph = _graph()
    stats = graph["stats"]
    assert stats["call_sites"] == stats["resolved_edges"] + stats["unresolved_calls"]
    assert sum(stats["unresolved_by_reason"].values()) == stats["unresolved_calls"]
    assert graph["unresolved"]["count"] == stats["unresolved_calls"]
    assert graph["unresolved"]["by_reason"] == stats["unresolved_by_reason"]


def test_a_file_that_does_not_parse_is_recorded_rather_than_dropped():
    graph = build_call_graph({"broken.py": "def half(:\n    pass\n"})
    assert graph["stats"]["files_unparsed"] == 1
    assert graph["stats"]["files_parsed"] == 0
    assert graph["unparsed_files"][0]["file"] == "broken.py"
    assert graph["unparsed_files"][0]["reason"] == "unparsed"
    assert graph["edges"] == []


def test_module_names_come_from_the_path():
    assert module_name("pkg/mod.py") == "pkg.mod"
    assert module_name("pkg/__init__.py") == "pkg"
    assert module_name("single.py") == "single"


def test_the_two_layers_are_both_in_the_report_and_stay_separate(tmp_path):
    project = tmp_path / "project"
    (project / "pkg").mkdir(parents=True)
    (project / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (project / "pkg" / "mod.py").write_text(SOURCE, encoding="utf-8")
    (project / "pkg" / "other.py").write_text(
        "from pkg.mod import helper\n\n\ndef use():\n    return helper()\n",
        encoding="utf-8",
    )

    report = analyse_project(project)

    assert report["call_graph"]["schema"] == "blackbox.call_graph.v1"
    assert report["call_graph"]["stats"]["resolved_edges"] > 0
    # The import layer is untouched: it still carries one edge per import
    # statement, and no call edge was pushed into it.
    import_edges = report["dependency_graph"]["edges"]
    assert import_edges, "the import graph must still be built"
    assert {edge["dependency_type"] for edge in import_edges} - {"call"}
    assert all(edge["dependency_type"] != "call" for edge in import_edges)
    # And the call layer is not a copy of it.
    assert report["call_graph"]["edges"]
    assert report["summary"]["call_edges"] == len(report["call_graph"]["edges"])


def test_a_cross_module_call_is_unresolved_because_the_name_arrives_by_import(tmp_path):
    project = tmp_path / "project"
    (project / "pkg").mkdir(parents=True)
    (project / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (project / "pkg" / "mod.py").write_text(
        "def helper():\n    return 1\n", encoding="utf-8"
    )
    (project / "pkg" / "other.py").write_text(
        "from pkg.mod import helper\n\n\ndef use():\n    return helper()\n",
        encoding="utf-8",
    )

    graph = analyse_project(project)["call_graph"]
    reasons = {item["reason"] for item in graph["unresolved"]["items"]}
    assert "imported_alias" in reasons
    assert not [
        edge for edge in graph["edges"] if edge["callee_name"] == "helper"
        and edge["caller"] == "pkg.other.use"
    ]
