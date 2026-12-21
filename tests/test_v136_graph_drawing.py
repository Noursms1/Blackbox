"""The page draws both layers, and says what it left out.

A reader who has to open a JSON file to see who calls whom has not been shown
anything, so the page carries the two graphs itself: static SVG, no script, no
network, nothing from a third party running beside a client's source code.

Three promises are held here. Both layers are drawn and labelled with the
question each answers. The drawing takes one edge per caller before a second
from any caller, because the engine emits edges file by file and "the first
sixty" would be one file's neighbourhood rather than the shape of the tree. And
a name too long for its box keeps its end, which is the part that tells it apart
from the name beneath it.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.graphsvg import _short, _spread, render
from blackbox.reports import write_html
from blackbox.scanner import analyse_project

LONG_NAME = "archive.export-2026-11-15.tree.research.audits.paper_01.audit_report.run"


def _project(root: Path) -> Path:
    package = root / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "helper.py").write_text("def helper(value):\n    return value\n", encoding="utf-8")
    (package / "main.py").write_text(
        "from pkg.helper import helper\n\n\n"
        "def run():\n    return _local(1)\n\n\n"
        "def _local(value):\n    return helper(value)\n",
        encoding="utf-8",
    )
    return root


def _graph_section(body: str) -> str:
    start = body.index("<h2>Two graphs, two questions</h2>")
    return body[start : body.index("Compatibility findings", start)]


def test_a_name_too_long_for_its_box_keeps_its_end():
    shown = _short(LONG_NAME, limit=24)
    assert shown.startswith("…")
    assert LONG_NAME.endswith(shown[1:])
    assert len(shown) == 24


def test_a_short_name_is_left_whole():
    assert _short("app.main", limit=24) == "app.main"


def test_the_drawing_takes_one_edge_per_caller_before_a_second_from_any():
    edges = [("one", f"t{index}") for index in range(5)]
    edges += [("two", "t0"), ("three", "t0")]
    shown = _spread(edges, 4)
    assert [source for source, _ in shown] == ["one", "two", "three", "one"]


def test_the_drawing_never_claims_more_than_it_draws():
    edges = [(f"s{index}", f"t{index}") for index in range(50)]
    svg, drawn_edges, drawn_nodes = render(edges, max_edges=10, max_nodes=40)
    assert drawn_edges == 10
    assert drawn_nodes <= 20
    assert svg.count("<rect") == drawn_nodes


def test_the_drawing_carries_no_script_and_no_network():
    svg, _, _ = render([("a", "b"), ("b", "c")])
    assert "<script" not in svg
    assert "http" not in svg
    assert "xlink" not in svg


def test_the_page_draws_both_layers_and_names_them(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    section = _graph_section(out.read_text(encoding="utf-8"))
    assert "Import layer: which file needs which file" in section
    assert "Call layer: which function calls which" in section
    assert section.count("<svg") == 2
    assert "<script" not in section
    assert "http" not in section


def test_the_page_says_how_many_edges_it_drew_from(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    section = _graph_section(out.read_text(encoding="utf-8"))
    call_total = len(report["call_graph"]["edges"])
    flat = " ".join(section.split())
    assert f"Resolved call edges: {call_total}." in flat
    assert "The drawing shows" in flat
