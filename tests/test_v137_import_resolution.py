"""An import that names a module of this tree resolves to that module's file.

`import pkg.b` is the same problem as a qualified call, one level up: a name to
the place it is defined. The tree's root is not known - a checkout may sit under
any directory - so a name is placed by matching its segments against the end of a
file's path.

Two states are counted, never guessed. `ambiguous` is a name that matches more
than one file, which is what a tree carrying two copies of a package looks like:
every candidate is reported as its own edge, each edge says it is ambiguous and
names every path the name could mean. `unplaced` is a name that matches nothing,
which is what a standard-library or third-party module looks like from inside a
tree. The page says how many of each, so a partly resolved layer is never
presented as a resolved one, and it states the edge count beside the statement
count, because an ambiguous import is one statement and one edge per candidate.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.export import build_export, validate_export
from blackbox.reports import _graphs_html, write_html
from blackbox.scanner import analyse_project


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _project(root: Path) -> Path:
    _write(root, "pkg/__init__.py", "")
    _write(root, "pkg/b.py", "VALUE = 1\n")
    _write(root, "pkg/a.py", "import hashlib\n\nimport pkg.b\n\n\ndef run():\n    return pkg.b.VALUE\n")
    return root


def _edges(report: dict) -> list[tuple[str, str]]:
    return [(edge["source"], edge["target"]) for edge in report["dependency_graph"]["edges"]]


def test_a_module_of_this_tree_resolves_to_its_file(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    assert ("file:pkg/a.py", "file:pkg/b.py") in _edges(report)


def test_a_module_outside_the_tree_stays_external_and_is_counted(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    stats = report["dependency_graph"]["stats"]
    assert ("file:pkg/a.py", "ext:hashlib") in _edges(report)
    assert stats["modules_unplaced"] == 1
    assert stats["modules_ambiguous"] == 0


def test_a_package_import_resolves_to_its_initialiser(tmp_path: Path):
    root = tmp_path / "proj"
    _write(root, "pkg/__init__.py", "")
    _write(root, "pkg/a.py", "import pkg\n\n\ndef run():\n    return pkg\n")
    report = analyse_project(root)
    assert ("file:pkg/a.py", "file:pkg/__init__.py") in _edges(report)


def test_a_tree_with_one_copy_of_a_package_marks_no_edge_ambiguous(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    edges = report["dependency_graph"]["edges"]
    assert edges
    assert [edge for edge in edges if edge["ambiguous"]] == []
    for edge in edges:
        assert len(edge["candidates"]) <= 1, edge
    stats = report["dependency_graph"]["stats"]
    assert stats["ambiguous_edges"] == 0
    assert stats["import_count"] == stats["edge_count"]


def test_two_copies_of_one_package_are_ambiguous_and_name_both_paths(tmp_path: Path):
    root = _project(tmp_path / "proj")
    _write(root, "vendor/pkg/b.py", "VALUE = 2\n")
    report = analyse_project(root)
    stats = report["dependency_graph"]["stats"]
    edges = report["dependency_graph"]["edges"]

    assert stats["modules_ambiguous"] == 1
    # One import statement, two candidate files, two edges: the graph reports
    # every file the name could mean instead of choosing one.
    ambiguous = [edge for edge in edges if edge["ambiguous"]]
    assert len(ambiguous) == 2
    assert {edge["target"] for edge in ambiguous} == {
        "file:pkg/b.py",
        "file:vendor/pkg/b.py",
    }
    for edge in ambiguous:
        assert edge["candidates"] == ["pkg/b.py", "vendor/pkg/b.py"], edge
        assert edge["target_name"] == "pkg.b"
        assert edge["source"] == "file:pkg/a.py"
        # Both edges rest on the one import statement they came from.
        assert edge["evidence_id"] == ambiguous[0]["evidence_id"]
    # And no edge pretends the name was placed on a file it might not be, nor
    # leaves it as an external module the tree does not contain.
    assert ("file:pkg/a.py", "ext:pkg.b") not in _edges(report)


def test_the_counts_state_edges_and_import_statements_separately(tmp_path: Path):
    root = _project(tmp_path / "proj")
    _write(root, "vendor/pkg/b.py", "VALUE = 2\n")
    report = analyse_project(root)
    stats = report["dependency_graph"]["stats"]

    # hashlib (unplaced) plus pkg.b (ambiguous, two candidates).
    assert stats["import_count"] == 2
    assert stats["edge_count"] == 3
    assert stats["ambiguous_edges"] == 2
    summary = report["summary"]
    assert summary["graph_imports"] == 2
    assert summary["graph_edges"] == 3
    assert summary["graph_edges_ambiguous"] == 2
    assert report["summary_check"]["graph_imports"][0] == 2


def test_the_export_keeps_the_ambiguity_instead_of_dropping_it(tmp_path: Path):
    root = _project(tmp_path / "proj")
    _write(root, "vendor/pkg/b.py", "VALUE = 2\n")
    document = build_export(analyse_project(root))
    assert validate_export(document) == []
    exported = [
        edge
        for edge in document["call_graph"]["edges"]
        if edge["type"] == "import" and edge["ambiguous"]
    ]
    assert exported, document["call_graph"]["edges"]
    for edge in exported:
        assert edge["candidates"] == ["pkg/b.py", "vendor/pkg/b.py"], edge


def test_the_page_states_placed_ambiguous_and_unplaced(tmp_path: Path):
    root = _project(tmp_path / "proj")
    _write(root, "vendor/pkg/b.py", "VALUE = 2\n")
    report = analyse_project(root)
    section = _graphs_html(report)
    flat = " ".join(section.split())
    # Two import statements, three edges, because pkg.b matches two files.
    assert "Import edges: 3, from 2 import statements" in flat
    assert "2 edges resolve to a file in this tree" in flat
    assert "1 statements name a module that matches more than one file" in flat
    assert "(2 edges)" in flat
    assert "1 name a module that is not in this tree" in flat


def test_the_page_draws_the_resolved_edges_when_there_are_enough(tmp_path: Path):
    root = tmp_path / "proj"
    _write(root, "pkg/__init__.py", "")
    for index in range(4):
        _write(root, f"pkg/m{index}.py", f"import pkg.m{(index + 1) % 4}\n")
    report = analyse_project(root)
    out = tmp_path / "report.html"
    write_html(report, out)
    body = out.read_text(encoding="utf-8")
    section = body[body.index('<section id="two-graphs">') :]
    section = section[: section.index("</section>")]
    flat = " ".join(section.split())
    assert "Import edges: 4, from 4 import statements" in flat
    # The import layer draws its resolved edges; the files here carry no call, so
    # the call layer has nothing to draw and says so.
    assert section.count("<svg") == 1
    assert section.index("<svg") < section.index("Call layer: which function calls which")
    assert "The drawing shows" in flat
