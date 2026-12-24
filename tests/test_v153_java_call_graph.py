"""Java call edges: what resolves, and every refusal named.

The layer answers three shapes and refuses the rest with a reason. These tests
hold both halves: an edge where the tree establishes the target, and a named
refusal where it does not, so a call this layer cannot see is never silently
counted as one it can.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.callgraph import build_call_graph
from blackbox.scanner import analyse_project

SERVICE = """package a;
import b.Helper;
public class Service {
  private final Object dep = null;
  public Service() {}
  public void run() {
    this.step();
    step();
    Helper.util();
    dep.toString();
    super.hashCode();
    missing();
    new Service();
  }
  public void step() {}
}
"""

HELPER = """package b;
public class Helper {
  public static void util() {}
}
"""


def _graph():
    return build_call_graph(
        {},
        java_texts={
            "src/a/Service.java": SERVICE,
            "src/b/Helper.java": HELPER,
        },
    )


def test_the_three_shapes_java_lets_this_layer_answer_resolve() -> None:
    graph = _graph()
    edges = {(edge["source"], edge["target"]) for edge in graph["edges"]}
    assert ("a.Service#run", "a.Service#step") in edges  # this.step() and step()
    assert ("a.Service#run", "b.Helper#util") in edges  # a static call through an import
    assert ("a.Service#run", "a.Service#<init>") in edges  # new Service() with a declared constructor


def test_every_call_it_cannot_answer_is_counted_with_its_reason() -> None:
    graph = _graph()
    reasons = {
        (item["callee_name"], item["reason"])
        for item in graph["unresolved"]["items"]
    }
    assert ("toString", "attribute_call") in reasons  # the receiver's type is not in the tree
    assert ("hashCode", "super_call") in reason_or_edges(reasons, "super_call")
    assert ("missing", "unknown_name") in reasons  # nothing in the class defines it


def reason_or_edges(reasons, reason):
    """The reason is present in the graph, whichever call carries it."""

    assert any(item[1] == reason for item in reasons), reasons
    return reasons


def test_the_stats_name_java_as_a_language_this_layer_read() -> None:
    stats = _graph()["stats"]
    assert stats["files_by_language"]["Java"] == 2
    assert stats["definitions_by_language"]["Java"] >= 4


def test_a_java_tree_reports_its_call_edges_in_the_analysis(tmp_path: Path) -> None:
    project = tmp_path / "java"
    (project / "src" / "a").mkdir(parents=True)
    (project / "src" / "a" / "Service.java").write_text(SERVICE, encoding="utf-8")
    (project / "src" / "b").mkdir(parents=True)
    (project / "src" / "b" / "Helper.java").write_text(HELPER, encoding="utf-8")

    report = analyse_project(project)
    graph = report["call_graph"]
    assert graph["stats"]["files_by_language"]["Java"] == 2
    assert any(edge["source"] == "a.Service#run" for edge in graph["edges"])
    assert graph["unresolved"]["by_reason"]
