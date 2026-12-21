"""The page draws both layers, and says what it left out.

A reader who has to open a JSON file to see who calls whom has not been shown
anything, so the page carries the graphs itself: static SVG, no script, no
network, nothing from a third party running beside a client's source code.

Four promises are held here. Both layers are drawn and labelled with the
question each answers. The drawing takes one edge per caller before a second
from any caller, because the engine emits edges file by file and "the first
sixty" would be one file's neighbourhood rather than the shape of the tree. A
name too long for its box loses whole leading segments, never half a token, and
the cut is marked, because text cut mid-word reads as a typo. And the import
layer draws only the edges that reach a file in the tree: a column of module
names carries no structure, so those are counted and ranked in the text instead.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.graphsvg import _common_prefix, _label, _short, _spread, render
from blackbox.reports import _graphs_html, write_html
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


def _report(import_targets: list[str], call_pairs: list[tuple[str, str]]) -> dict:
    return {
        "dependency_graph": {
            "edges": [
                {"source": f"file:src/f{index}.py", "target": target}
                for index, target in enumerate(import_targets)
            ]
        },
        "call_graph": {
            "edges": [{"caller": caller, "target": target} for caller, target in call_pairs],
            "unresolved": {"count": 0, "by_reason": {}},
        },
    }


def _graph_section(body: str) -> str:
    start = body.index('<section id="two-graphs">')
    return body[start : body.index("Compatibility findings", start)]


def test_a_shortened_name_loses_whole_segments_and_marks_the_cut():
    shown = _short(LONG_NAME, limit=30)
    assert shown.startswith("…")
    remainder = shown[1:]
    assert LONG_NAME.endswith(remainder)
    assert LONG_NAME[: -len(remainder)].endswith(".")
    assert len(shown) <= 30


def test_a_short_name_is_left_whole():
    assert _short("app.main", limit=30) == "app.main"


def test_the_shared_prefix_is_dropped_so_each_row_shows_what_differs():
    names = [
        "archive.export-2026-11-15.tree.TERMUX_VALIDATE.is_termux_verified",
        "archive.export-2026-11-15.tree.TERMUX_VALIDATE.environment_evidence",
    ]
    prefix = _common_prefix(names)
    assert prefix == "archive.export-2026-11-15.tree"
    labels = [_label(name, prefix) for name in names]
    assert labels == ["…TERMUX_VALIDATE.is_termux_verified", "…TERMUX_VALIDATE.environment_evidence"]


def test_the_last_two_segments_of_a_name_always_survive_the_cut():
    names = ["a.b.C.m", "a.b.C.n"]
    assert _common_prefix(names) == "a.b"
    assert [_label(name, _common_prefix(names)) for name in names] == ["…C.m", "…C.n"]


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


def test_the_import_layer_draws_only_edges_that_reach_a_file():
    section = _graphs_html(
        _report(
            ["ext:hashlib", "ext:json", "file:src/a.py", "file:src/b.py", "file:src/c.py"],
            [],
        )
    )
    assert section.count("<svg") == 1  # the three file edges, drawn
    assert "ext:hashlib" not in section
    assert "hashlib (1), json (1)" in section


def test_the_import_layer_says_so_when_too_little_reaches_a_file():
    section = _graphs_html(_report(["ext:hashlib", "ext:json"], []))
    assert "<svg" not in section
    assert "Too few of them reach a file in this tree to draw" in " ".join(section.split())
    assert "hashlib (1), json (1)" in section


def test_the_page_draws_both_layers_and_names_them(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    section = _graph_section(out.read_text(encoding="utf-8"))
    assert "Import layer: which file needs which file" in section
    assert "Call layer: which function calls which" in section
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
    assert f"Import edges: {len(report['dependency_graph']['edges'])}" in flat
