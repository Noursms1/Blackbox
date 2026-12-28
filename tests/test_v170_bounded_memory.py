"""The two passes that built the whole tree, and the budget that now bounds them.

The defect this holds is not a wrong answer: it is an answer that costs memory
in proportion to the tree, measured after the fact by a process being killed.
`blackbox.datafiles` kept every parsed module alive - its `ast` tree and a
second copy of its text - from the read to the end of its fixpoint, and
`blackbox.guardcoverage` kept every file's `ast` tree plus a dictionary entry
for every source line of every function.

These tests assert the property that replaces it: neither pass holds an `ast`
tree after it has read a file, both answer the same thing they answered before,
and a run over its budget stops with the stage named.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox import datafiles, guardcoverage, memory  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"

SOURCE = '''
import json

DECLARATIONS = "data/declarations.json"


def load(path=DECLARATIONS):
    with open(path) as handle:
        document = json.load(handle)
    return document


def first(document):
    return document.get("first", None)
'''


def _tree_size(tree: ast.AST) -> int:
    return sum(1 for _ in ast.walk(tree))


def test_datafiles_keeps_no_module_tree_after_the_read():
    """A `_Module` holds its rows, not its parse.

    The rows are what the fixpoint reads; the tree was held only to reach them,
    and it is the tree that made the cost of this pass the cost of the source.
    """

    module = datafiles._Module("pkg/mod.py", SOURCE)

    assert module.tree is None
    assert module.text == ""
    for function in module.functions:
        assert function.node is None
        for statement in function.statements:
            assert isinstance(statement, (ast.Assign, ast.Return))


def test_datafiles_still_answers_what_it_answered_before():
    """The compact model answers the same reads, keys and call sites.

    The numbers are the ones the pass produced while it still held the trees:
    one read site, one key read, two call sites and two functions.
    """

    module = datafiles._Module("pkg/mod.py", SOURCE)

    assert [function.qname for function in module.functions] == ["load", "first"]
    assert [site["key"] for site in module.key_sites] == ["first"]
    assert [site["kind"] for site in module.key_sites] == ["get"]
    assert [site["callee"] for site in module.call_sites] == [
        "json.load",
        "open",
        "document.get",
    ]
    # The assignments and returns the later passes read, and nothing else.
    assert [[type(item).__name__ for item in function.statements] for function in module.functions] == [
        ["Return", "Assign"],
        ["Return"],
    ]


def test_guard_coverage_keeps_no_parse_and_names_the_same_owners():
    """One file's facts, and the owner of a line is the innermost function."""

    facts = guardcoverage._file_facts(
        "pkg/runner.py",
        "import subprocess\n\n\ndef run():\n    subprocess.run(['x'])\n",
        {},
    )

    assert facts["spawns"] == [
        {
            "file": "pkg/runner.py",
            "line": 5,
            "function": "pkg.runner.run",
            "call": "subprocess.run",
        }
    ]
    # Nothing of the parse survives the call.
    assert not any(isinstance(value, ast.AST) for value in facts.values())


def test_guard_coverage_answers_the_fixture_tree_the_same_way():
    """The fixture tree that carries a guard, a bootstrap and two spawns.

    These are the rows the pass produced before it streamed: two covered paths,
    two unknown ones, and the writers named with their module.
    """

    guard_dir = FIXTURES / "guard"
    texts = {
        path.relative_to(guard_dir).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(guard_dir.rglob("*.py"))
    }
    languages = {path: "Python" for path in texts}

    # The rows this tree produced before the pass streamed, in the same order:
    # a bootstrap that is written into the child's startup path, a child that
    # runs under it, and a child that does not.
    from blackbox import callgraph

    graph = callgraph.build_call_graph(texts, {}, {}, [], {}, {}, {}, {})
    result = guardcoverage.analyse_guard_coverage(texts, languages, graph)

    assert [(row["path"], row["verdict"]) for row in result["rows"]] == [
        ("bootstrap", "covered"),
        ("child-process", "covered"),
        ("child-process", "not covered"),
    ]
    assert result["stats"]["python_files_parsed"] == len(texts)
    writers = [
        write["function"]
        for install in result["installs"]
        for bootstrap in install["bootstraps"]
        for write in bootstrap["written_by"]
    ]
    # Keyed relative to the guard directory here, so the prefix is `engine`.
    assert "engine.bootstrap.prepare" in writers


def test_a_run_over_its_budget_stops_with_the_stage_named(monkeypatch):
    """The budget is a number the run is held to, not a hope about the allocator."""

    monkeypatch.setenv("BLACKBOX_MEMORY_BUDGET_MB", "1")
    with pytest.raises(memory.MemoryBudgetExceeded) as raised:
        memory.check("the read pass, 64 of 5000 files")
    message = str(raised.value)
    assert "the read pass, 64 of 5000 files" in message
    assert "1 MB budget" in message


def test_the_budget_and_the_batch_size_are_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("BLACKBOX_MEMORY_BUDGET_MB", "512")
    monkeypatch.setenv("BLACKBOX_BATCH_FILES", "32")
    assert memory.budget_mb() == 512
    assert memory.batch_files() == 32
    assert memory.should_check(32) is True
    assert memory.should_check(33) is False

    monkeypatch.delenv("BLACKBOX_MEMORY_BUDGET_MB")
    monkeypatch.delenv("BLACKBOX_BATCH_FILES")
    assert memory.budget_mb() == memory.DEFAULT_BUDGET_MB
    assert memory.batch_files() == memory.DEFAULT_BATCH_FILES
