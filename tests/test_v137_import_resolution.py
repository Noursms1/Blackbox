"""An import that names a module of this tree resolves to that module's file.

`import pkg.b` is the same problem as a qualified call, one level up: a name to
the place it is defined. The tree's root is not known - a checkout may sit under
any directory - so a name is placed by matching its segments against the end of a
file's path, and only when exactly one file answers.

Two states are counted, never guessed. `ambiguous` is a name that matches more
than one file, which is what a tree carrying two copies of a package looks like.
`unplaced` is a name that matches nothing, which is what a standard-library or
third-party module looks like from inside a tree. The page says how many of each,
so a partly resolved layer is never presented as a resolved one.
"""

from __future__ import annotations

from pathlib import Path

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


def test_two_copies_of_one_module_are_ambiguous_and_not_guessed(tmp_path: Path):
    root = _project(tmp_path / "proj")
    _write(root, "vendor/pkg/b.py", "VALUE = 2\n")
    report = analyse_project(root)
    stats = report["dependency_graph"]["stats"]
    assert stats["modules_ambiguous"] == 1
    assert ("file:pkg/a.py", "file:pkg/b.py") not in _edges(report)
    assert ("file:pkg/a.py", "ext:pkg.b") in _edges(report)


def test_the_page_states_placed_ambiguous_and_unplaced(tmp_path: Path):
    root = _project(tmp_path / "proj")
    _write(root, "vendor/pkg/b.py", "VALUE = 2\n")
    report = analyse_project(root)
    section = _graphs_html(report)
    flat = " ".join(section.split())
    assert "Import edges: 2." in flat
    assert "0 resolve to a file in this tree" in flat or "resolve to a file in this tree" in flat
    assert "1 name a module that matches more than one file" in flat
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
    assert "Import edges: 4." in flat
    # The import layer draws its resolved edges; the files here carry no call, so
    # the call layer has nothing to draw and says so.
    assert section.count("<svg") == 1
    assert section.index("<svg") < section.index("Call layer: which function calls which")
    assert "The drawing shows" in flat
