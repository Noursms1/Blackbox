"""Go call edges: the package as the unit, and the boundary stated.

Go buys one thing Ruby cannot: a package is a single compilation unit, so a bare
name resolves to a package-level function of the same package across files,
soundly. It buys nothing for selectors, and this file holds both halves, with a
test for every way the boundary can be widened by accident.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.callgraph import LANGUAGES, build_call_graph
from blackbox.scanner import analyse_project

A_GO = '''package command

import "fmt"
import "reflect"

func Run(x int) error {
\tfmt.Println(x)
\thelper(x)
\tlen(nil)
\treflect.TypeOf(x)
\treturn nil
}
'''

B_GO = '''package command

func helper(x int) error { return nil }

func Other() { Run(1) }
'''

VALUES_GO = '''package command

func helper(x int) error { return nil }

func Use() {
\thelper := func(int) error { return nil }
\thelper(1)
\tf := helper
\tf(2)
\tfunc() {}()
}

type Server struct{ name string }

func (s *Server) Start(port int) error { return nil }

func Boot() {
\ts := &Server{}
\ts.Start(8080)
}
'''

OTHER_DIR_GO = '''package command

func Only() { helper(1) }
'''

BROKEN_GO = "package command\n\nfunc oops( {\n"


def _graph(texts: dict[str, str]) -> dict:
    return build_call_graph({}, {}, texts)


def _edges(graph: dict) -> set[tuple[str, str]]:
    return {(edge["source"], edge["target"]) for edge in graph["edges"]}


def _reasons(graph: dict) -> dict[tuple[str, int], str]:
    return {
        (item["callee_name"], item["line"]): item["reason"]
        for item in graph["unresolved"]["items"]
    }


def _nodes(graph: dict) -> dict[str, str]:
    return {node["id"]: node["kind"] for node in graph["nodes"]}


def test_every_language_the_layer_reads_is_declared_with_its_parser():
    # A language is added here in the same commit that adds its resolver, and
    # `tests/test_v129_capability_baseline.py` fails until the baseline row names
    # it too.
    assert LANGUAGES == (
        ("Python", "ast"),
        ("Ruby", "tree-sitter-ruby"),
        ("Go", "tree-sitter-go"),
        ("Java", "tree-sitter-java"),
        ("PHP", "tree-sitter-php"),
        ("C#", "tree-sitter-c-sharp"),
        ("PL/SQL", "tree-sitter-plsql"),
    )


def test_definitions_carry_the_package_and_the_receiver():
    nodes = _nodes(_graph({"internal/command/a.go": A_GO, "internal/command/v.go": VALUES_GO}))

    assert nodes["internal.command.Run"] == "function"
    assert nodes["internal.command.helper"] == "function"
    assert nodes["internal.command.Server.Start"] == "method"
    assert nodes["internal.command.Boot"] == "function"


def test_a_bare_call_resolves_across_the_files_of_its_package():
    graph = _graph({"internal/command/a.go": A_GO, "internal/command/b.go": B_GO})
    assert ("internal.command.Run", "internal.command.helper") in _edges(graph)
    assert ("internal.command.Other", "internal.command.Run") in _edges(graph)


def test_two_directories_with_the_same_package_name_get_distinct_node_ids():
    # Several Go commands are all `package main`. A node id built from the
    # package name alone would merge them, and a merged node is a false edge
    # waiting to happen.
    graph = _graph(
        {
            "cmd/first/main.go": "package main\n\nfunc main() { run() }\n\nfunc run() {}\n",
            "cmd/second/main.go": "package main\n\nfunc main() { run() }\n\nfunc run() {}\n",
        }
    )
    ids = [node["id"] for node in graph["nodes"]]
    assert len(ids) == len(set(ids)), ids
    assert "cmd.first.run" in ids and "cmd.second.run" in ids
    assert ("cmd.first.main", "cmd.first.run") in _edges(graph)
    assert ("cmd.second.main", "cmd.second.run") in _edges(graph)


def test_the_same_package_name_in_another_directory_is_another_package():
    graph = _graph({"internal/command/a.go": A_GO, "other/command/c.go": OTHER_DIR_GO})
    assert ("other.command.Only", "internal.command.helper") not in _edges(graph)
    assert _reasons(graph)[("helper", 3)] == "unknown_name"


def test_a_selector_call_on_a_value_is_dynamic_and_never_an_edge():
    graph = _graph({"internal/command/v.go": VALUES_GO})
    assert _reasons(graph)[("Start", 19)] == "attribute_call"
    assert not any(target.endswith(".Server.Start") for _, target in _edges(graph))


def test_a_call_into_the_standard_library_is_outside_the_module():
    graph = _graph({"internal/command/a.go": A_GO})
    assert _reasons(graph)[("Println", 7)] == "outside_module"
    assert _reasons(graph)[("TypeOf", 10)] == "dynamic_callee"  # reflection


def test_a_shadowing_local_is_never_resolved_to_the_package_function():
    graph = _graph({"internal/command/v.go": VALUES_GO})
    reasons = _reasons(graph)
    assert reasons[("helper", 7)] == "local_binding"
    assert reasons[("f", 9)] == "local_binding"
    assert ("internal.command.Use", "internal.command.helper") not in _edges(graph)


def test_a_function_literal_call_and_a_builtin_are_counted():
    graph = _graph({"internal/command/v.go": VALUES_GO, "internal/command/a.go": A_GO})
    assert _reasons(graph)[("", 10)] == "dynamic_callee"
    assert _reasons(graph)[("len", 9)] == "builtin"


def test_a_file_that_does_not_parse_is_named_and_claims_nothing():
    graph = _graph({"internal/command/broken.go": BROKEN_GO})
    assert graph["nodes"] == []
    assert [item["file"] for item in graph["unparsed_files"]] == ["internal/command/broken.go"]
    assert graph["unparsed_files"][0]["reason"] == "unparsed"


def test_the_layer_is_deterministic():
    texts = {"internal/command/a.go": A_GO, "internal/command/b.go": B_GO}
    assert _graph(texts) == _graph(texts)


def test_the_report_reads_go_files_and_counts_them_by_language(tmp_path: Path):
    project = tmp_path / "proj"
    (project / "cmd").mkdir(parents=True)
    (project / "cmd" / "main.go").write_text(
        'package main\n\nfunc main() { run() }\n\nfunc run() {}\n', encoding="utf-8"
    )
    (project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")

    report = analyse_project(project)
    stats = report["call_graph"]["stats"]

    assert stats["files_by_language"] == {"Python": 1, "Go": 1}
    assert stats["definitions_by_language"] == {"Python": 1, "Go": 2}
    assert ("cmd.main", "cmd.run") in {
        (edge["source"], edge["target"]) for edge in report["call_graph"]["edges"]
    }
    assert [item["language"] for item in report["files"] if item["path"] == "cmd/main.go"] == ["Go"]


def test_a_build_tag_variant_is_one_node_and_counted():
    # The same function in two build-tag variants is one name in the package;
    # an edge names the name, so the graph keeps one node and says how many
    # definitions it merged.
    graph = _graph(
        {
            "internal/command/run_linux.go": "package command\n\nfunc run() {}\n",
            "internal/command/run_windows.go": "package command\n\nfunc run() {}\n",
        }
    )
    ids = [node["id"] for node in graph["nodes"]]
    assert ids == ["internal.command.run"]
    assert graph["stats"]["definitions"] == 1
    assert graph["stats"]["definitions_redefined"] == 1


# --- cross-package resolution through the module -----------------------------

GO_MOD = "module example.com/app\n"

MAIN_GO = '''package main

import (
\t"example.com/app/internal/command"
\t"example.com/app/internal/vendored"
\t"example.com/app/internal/replaced"
\t"example.com/app/internal/generated"
\t"example.com/app/internal/tagged"
)

func main() {
\tcommand.Run(1)
\tvendored.Run(2)
\treplaced.Run(3)
\tgenerated.Run(4)
\ttagged.Run(5)
}
'''

RUN_GO = "package command\n\nfunc Run(x int) error { return nil }\n"


def _module_graph(texts: dict[str, str]) -> dict:
    from blackbox.callgraph_go import parse_go_mod

    module = parse_go_mod(GO_MOD, ".")
    return build_call_graph({}, {}, texts, [module])


def test_a_call_through_an_import_path_resolves_to_its_package_directory():
    graph = _module_graph({"cmd/main.go": MAIN_GO, "internal/command/run.go": RUN_GO})
    assert ("cmd.main", "internal.command.Run") in _edges(graph)


def test_a_vendored_package_is_refused_with_its_own_reason():
    graph = _module_graph(
        {
            "cmd/main.go": MAIN_GO,
            "vendor/example.com/app/internal/vendored/run.go": (
                "package vendored\n\nfunc Run(x int) error { return nil }\n"
            ),
        }
    )
    assert _reasons(graph)[("Run", 13)] == "vendor_package"


def test_a_replaced_path_is_refused_with_its_own_reason():
    from blackbox.callgraph_go import parse_go_mod

    module = parse_go_mod(
        GO_MOD + "replace example.com/app/internal/replaced => ../elsewhere\n", "."
    )
    graph = build_call_graph(
        {},
        {},
        {
            "cmd/main.go": MAIN_GO,
            "internal/replaced/run.go": "package replaced\n\nfunc Run(x int) error { return nil }\n",
        },
        [module],
    )
    assert _reasons(graph)[("Run", 14)] == "replaced_package"


def test_a_generated_definition_is_refused_with_its_own_reason():
    graph = _module_graph(
        {
            "cmd/main.go": MAIN_GO,
            "internal/generated/run.go": (
                "// Code generated by protoc-gen-go. DO NOT EDIT.\n\n"
                "package generated\n\nfunc Run(x int) error { return nil }\n"
            ),
        }
    )
    assert _reasons(graph)[("Run", 15)] == "generated_target"


def test_a_name_with_two_build_tag_variants_is_refused_as_ambiguous():
    graph = _module_graph(
        {
            "cmd/main.go": MAIN_GO,
            "internal/tagged/run_linux.go": "package tagged\n\nfunc Run(x int) error { return nil }\n",
            "internal/tagged/run_windows.go": "package tagged\n\nfunc Run(x int) error { return nil }\n",
        }
    )
    assert _reasons(graph)[("Run", 16)] == "ambiguous_definition"


def test_reachability_is_measured_from_entry_points_and_says_what_cut_it_short():
    graph = _module_graph({"cmd/main.go": MAIN_GO, "internal/command/run.go": RUN_GO})
    reach = graph["reachability"]

    assert reach["entry_points"] == ["cmd.main"]
    assert reach["definitions"] == 2
    assert reach["reachable"] == 2
    assert reach["unreachable"] == 0
    # Only internal/command exists in this tree, so the other four imports name
    # no package here and the walk stops at them: that is the frontier.
    assert reach["frontier"]["by_reason"] == {"outside_module": 4}
    assert reach["by_directory"]["internal/command"] == {
        "definitions": 1,
        "reachable": 1,
        "reachable_percent": 100.0,
    }


def test_an_unreachable_definition_is_counted_rather_than_implied():
    graph = _module_graph(
        {
            "cmd/main.go": "package main\n\nfunc main() {}\n",
            "internal/command/run.go": RUN_GO,
        }
    )
    reach = graph["reachability"]
    assert reach["reachable"] == 1
    assert reach["unreachable"] == 1
    assert reach["reachable_percent"] == 50.0
