"""A statement is joined in the language it was written in, or it is called a line.

The probability model reads a construct from the statement around the cited line.
That reading is only as good as the join: for a long time the joiner ran on VB6
text only, so every other language was read one line at a time while the basis
called the result a "statement". These tests hold both halves of the fix - the
join happens for the languages that have a rule here, and where it does not
happen the report says "line" and never claims more.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.scanner import analyse_project
from blackbox.statements import joins_lines, logical_statement

SECRET = "sk_live_9f3a1b7c2d8e4f6a5b4c3d2e"


def _basis(report: dict) -> list[str]:
    return [line for item in report["probability"]["items"] for line in item["basis"]]


# --- the joiner itself -------------------------------------------------------


def test_python_parentheses_join_the_statement():
    body = "API_KEY = (\n    'value'\n)\n"
    statement = logical_statement(body, 2, "Python")
    assert statement is not None
    assert (statement.start, statement.end) == (1, 3)


def test_python_backslash_joins_the_statement():
    body = "total = first + \\\n    second\n"
    statement = logical_statement(body, 2, "Python")
    assert statement is not None
    assert (statement.start, statement.end) == (1, 2)


def test_a_bracket_inside_a_python_string_does_not_join_the_next_line():
    body = 'banner = "call (me"\nprint(banner)\n'
    statement = logical_statement(body, 1, "Python")
    assert statement is not None
    assert (statement.start, statement.end) == (1, 1)


def test_a_python_comment_does_not_continue_a_statement():
    body = "value = 1  # not (\nother = 2\n"
    statement = logical_statement(body, 1, "Python")
    assert statement is not None
    assert (statement.start, statement.end) == (1, 1)


def test_vb6_underscore_still_joins():
    body = 'filter = "a" _\n    & "b"\n'
    statement = logical_statement(body, 2, "Visual Basic 6 Module")
    assert statement is not None
    assert (statement.start, statement.end) == (1, 2)


def test_a_language_with_no_rule_here_is_not_joined():
    assert joins_lines("COBOL") is False
    body = "        MOVE A TO B\n        MOVE C TO D\n"
    statement = logical_statement(body, 1, "COBOL")
    assert statement is not None
    assert (statement.start, statement.end) == (1, 1)


# --- what the report says about it ------------------------------------------


def _project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    # The credential sits on the middle line of a three-line statement, which is
    # where the joiner has to work: the cited line alone shows a value and no
    # construct.
    (root / "app.py").write_text(
        'import os\n\nCONN = (\n    "Provider=SQLOLEDB;Password=store123"\n)\n',
        encoding="utf-8",
    )
    return root


def test_the_basis_reports_a_joined_python_statement_with_its_range(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    basis = _basis(report)
    joined = [line for line in basis if "statement at app.py lines 3-5" in line]
    assert joined, basis
    assert any("statement boundaries: starts at line 3" in line for line in basis)


def test_a_construct_on_the_continuation_line_reads_the_whole_statement(tmp_path: Path):
    """The cited line alone carries no assignment; the joined statement does."""

    report = analyse_project(_project(tmp_path / "proj"))
    item = report["probability"]["items"][0]
    joined = " ".join(item["basis"])
    # The assignment is on line 3 and the finding on line 4: the reading only
    # sees "CONN = (" because the statement was joined.
    assert "CONN = (" in joined, item["basis"]
    assert item["probability"] > 0.45, item["basis"]


def test_the_basis_never_calls_an_unjoined_line_a_statement(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    for line in _basis(report):
        if line.startswith("statement at ") and " lines " not in line:
            raise AssertionError(f"a single line was called a statement: {line}")


def test_a_language_without_a_rule_says_so(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir(parents=True)
    (project / "invoice.pas").write_text(
        "unit Invoice;\n"
        "interface\n"
        "const DB_PASSWORD = 'store123';\n"
        "implementation\n"
        "end.\n",
        encoding="utf-8",
    )
    report = analyse_project(project)
    basis = _basis(report)
    assert any("has no continuation rule in the extractor" in line for line in basis), basis
