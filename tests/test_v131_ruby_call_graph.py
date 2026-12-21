"""Ruby call edges: what the parse tree proves, and what it refuses.

The Python layer is exact because `ast` is exact. This one is exact in a smaller
way: it reads `tree-sitter-ruby`'s tree, resolves only receiver-less calls to a
definition of the same kind in the class the caller sits in, in the same file,
and counts everything else with its reason. A call it cannot answer is never
turned into an edge.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from blackbox.callgraph import build_call_graph
from blackbox.scanner import analyse_project

SOURCE = '''module Shop
  class Cart
    def initialize(items)
      @items = items
      total(items)
      puts items.size
      obj.render(items)
      send(:recalculate)
      missing_call(items)
    end

    def total(items)
      build(items)
      items.size
    end

    def self.build(items)
      new(items)
    end

    def self.from_row(row)
      build(row)
    end
  end
end
'''

BROKEN = "class A\n  def b(\nend\n"


def _graph(text: str = SOURCE) -> dict:
    return build_call_graph({}, {"shop/cart.rb": text})


def _nodes(graph: dict) -> dict[str, str]:
    return {node["id"]: node["kind"] for node in graph["nodes"]}


def _edges(graph: dict) -> set[tuple[str, str]]:
    return {(edge["source"], edge["target"]) for edge in graph["edges"]}


def _unresolved(graph: dict) -> dict[tuple[str, int], str]:
    return {(item["callee_name"], item["line"]): item["reason"] for item in graph["unresolved"]["items"]}


def test_the_definitions_carry_the_ruby_naming_it_uses():
    graph = _graph()
    nodes = _nodes(graph)

    assert nodes["Shop"] == "module"
    assert nodes["Shop::Cart"] == "class"
    assert nodes["Shop::Cart#initialize"] == "method"
    assert nodes["Shop::Cart#total"] == "method"
    assert nodes["Shop::Cart.build"] == "singleton_method"
    assert nodes["Shop::Cart.from_row"] == "singleton_method"
    assert {node["language"] for node in graph["nodes"]} == {"Ruby"}


def test_a_receiver_less_call_resolves_to_its_own_class():
    graph = _graph()
    assert ("Shop::Cart#initialize", "Shop::Cart#total") in _edges(graph)


def test_a_singleton_method_call_resolves_between_singleton_methods():
    graph = _graph()
    assert ("Shop::Cart.from_row", "Shop::Cart.build") in _edges(graph)


def test_an_instance_method_never_resolves_to_a_singleton_method():
    # `build(items)` inside #total: the only `build` in this tree is a class
    # method, and at run time that call has no receiver to reach it.
    graph = _graph()
    assert ("Shop::Cart#total", "Shop::Cart.build") not in _edges(graph)
    assert _unresolved(graph)[("build", 13)] == "unknown_name"


def test_every_call_it_cannot_answer_is_counted_with_its_reason():
    graph = _graph()
    reasons = _unresolved(graph)

    assert reasons[("render", 7)] == "attribute_call"  # obj.render
    assert reasons[("send", 8)] == "dynamic_callee"  # the target is a symbol
    assert reasons[("missing_call", 9)] == "unknown_name"
    assert reasons[("puts", 6)] == "builtin"
    assert reasons[("new", 18)] == "builtin"

    stats = graph["stats"]
    assert stats["unresolved_calls"] == len(graph["unresolved"]["items"])
    assert sum(stats["unresolved_by_reason"].values()) == stats["unresolved_calls"]


def test_a_file_that_does_not_parse_is_named_and_claims_nothing():
    graph = _graph(BROKEN)
    assert graph["nodes"] == []
    assert graph["edges"] == []
    assert [item["file"] for item in graph["unparsed_files"]] == ["shop/cart.rb"]
    assert graph["unparsed_files"][0]["reason"] == "unparsed"


def test_the_layer_is_deterministic():
    assert _graph() == _graph()


def test_the_report_reads_ruby_files_and_says_so_in_the_stats(tmp_path: Path):
    project = tmp_path / "proj"
    (project / "lib").mkdir(parents=True)
    (project / "lib" / "cart.rb").write_text(SOURCE, encoding="utf-8")
    (project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")

    report = analyse_project(project)
    call_graph = report["call_graph"]

    assert call_graph["stats"]["files_by_language"] == {"Python": 1, "Ruby": 1}
    assert call_graph["stats"]["definitions_by_language"] == {"Python": 1, "Ruby": 6}
    assert ("Shop::Cart#initialize", "Shop::Cart#total") in {
        (edge["source"], edge["target"]) for edge in call_graph["edges"]
    }
    # The file is analysed as Ruby, not left unknown.
    assert [item["language"] for item in report["files"] if item["path"] == "lib/cart.rb"] == ["Ruby"]


def _measure_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "measure_call_graph.py"
    spec = importlib.util.spec_from_file_location("measure_call_graph", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_the_measurement_counts_what_it_read_and_never_a_dead_field(tmp_path: Path):
    root = tmp_path / "tree"
    (root / "lib").mkdir(parents=True)
    (root / "spec").mkdir()
    (root / "lib" / "cart.rb").write_text(SOURCE, encoding="utf-8")
    (root / "spec" / "cart_spec.rb").write_text("describe Cart do\n  it { total(1) }\nend\n", encoding="utf-8")

    document = _measure_module().measure(root)

    # The corpus description is the directories that were read, with counts.
    assert document["corpus"]["files_total"] == 2
    assert {name: row["files"] for name, row in document["corpus"]["directories"].items()} == {
        "lib": 1,
        "spec": 1,
    }
    assert "lib 1" in document["note"] and "spec 1" in document["note"]

    # call_sites is the per-file count, never a field left at zero.
    per_file = document["per_file"]
    for path, row in per_file.items():
        assert row["call_sites"] == row["resolved"] + sum(row["unresolved"].values()), path

    # Summing the per-file rows reproduces the summary exactly.
    stats = document["stats"]
    assert sum(row["definitions"] for row in per_file.values()) == stats["definitions"]
    assert sum(row["resolved"] for row in per_file.values()) == stats["resolved_edges"]
    assert sum(row["call_sites"] for row in per_file.values()) == stats["call_sites"]
    assert sum(sum(row["unresolved"].values()) for row in per_file.values()) == stats["unresolved_calls"]
    assert stats["call_sites"] == stats["resolved_edges"] + stats["unresolved_calls"]
