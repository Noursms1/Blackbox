"""The statement, not the line: one construct, one estimate.

His acceptance tests:
1. the same multi-line INSERT gives the same result whichever line was cited;
2. two different statements are not merged because they share words;
3. line numbers and evidence references stay correct;
4. nothing regresses;
5. F-0018 and F-0019 differ only because of the cited line, and that cause is gone.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.probability import estimate
from blackbox.scanner import analyse_project
from blackbox.statements import logical_statement

MULTI = '''Attribute VB_Name = "modProducts"
Option Explicit
Public Sub Save()
    sqlText = "INSERT INTO Products(ProductCode,ProductName) VALUES('" & _
              txtCode.Text & "','" & txtName.Text & "')"
    RunQuery sqlText
    other = "SELECT * FROM Products"
End Sub
'''

VBP = """Type=Exe
Form=Forms\\frmMain.frm
Startup="frmMain"
"""

FRM = """VERSION 5.00
Begin VB.Form frmMain
   Caption         =   "Warehouse Control"
End
Attribute VB_Name = "frmMain"
Option Explicit
Private Sub Form_Load()
    Save
End Sub
"""


def _row(body: str, cited: int) -> dict:
    statement = logical_statement(body, cited)
    lines = body.splitlines()
    return estimate(
        finding={"id": "F-0001"},
        severity_value=5,
        detector_confidence=0.8,
        excerpt=lines[cited - 1],
        file="Modules/modProducts.bas",
        line=cited,
        statement=statement,
        path=["Forms/frmMain.frm", "Modules/modProducts.bas"],
        occurrences=["Modules/modProducts.bas:4", "Modules/modProducts.bas:5"],
        method_note="test",
    )


def test_1_the_same_statement_gives_the_same_result_from_either_line():
    from_first = _row(MULTI, 4)
    from_second = _row(MULTI, 5)

    assert from_first["probability"] == from_second["probability"]
    assert from_first["change"] == from_second["change"]


def test_2_two_statements_are_not_merged_because_they_share_words():
    statement = logical_statement(MULTI, 4)

    assert statement.start == 4
    assert statement.end == 5
    assert "INSERT INTO Products" in statement.text
    # The separate SELECT on line 7 is not part of this statement.
    assert "SELECT * FROM Products" not in statement.text


def test_3_line_numbers_and_evidence_references_stay_correct(tmp_path: Path):
    statement = logical_statement(MULTI, 5)
    assert (statement.start, statement.end) == (4, 5)
    assert statement.lines == [4, 5]
    assert statement.line_texts[0].strip().endswith("_")

    project = tmp_path / "proj"
    (project / "Modules").mkdir(parents=True)
    (project / "Forms").mkdir(parents=True)
    (project / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (project / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (project / "Modules" / "modProducts.bas").write_text(MULTI, encoding="utf-8")

    report = analyse_project(project)
    for row in report["probability"]["items"]:
        assert row["line"]
        cited = f"cited line {row['file']}:{row['line']}"
        assert any(cited in line for line in row["basis"])


def test_5_a_construct_on_the_continuation_line_counts_the_same():
    """F-0018 and F-0019: same construct, cited on different lines."""

    first_line = _row(MULTI, 4)  # the concatenation is on line 5
    second_line = _row(MULTI, 5)

    assert first_line["probability"] == second_line["probability"]
    assert any(
        "not on the cited line" in line for line in first_line["basis"]
    )


def test_5b_a_real_difference_still_produces_a_different_number():
    """Equality is never forced: an unreachable statement stays lower."""

    reachable = _row(MULTI, 4)
    statement = logical_statement(MULTI, 4)
    unreachable = estimate(
        finding={"id": "F-0002"},
        severity_value=5,
        detector_confidence=0.8,
        excerpt=MULTI.splitlines()[3],
        file="Modules/modProducts.bas",
        line=4,
        statement=statement,
        path=None,
        occurrences=["Modules/modProducts.bas:4"],
        method_note="test",
    )

    assert unreachable["probability"] < reachable["probability"]
    assert any("reachability is unproven" in line.lower() for line in unreachable["basis"])
    assert unreachable["confidence"] < reachable["confidence"]


def test_a_statement_inside_parentheses_is_joined_too():
    body = "x = CallThing(a, b,\n  c)\ny = 1\n"
    statement = logical_statement(body, 1)

    assert statement.start == 1
    assert statement.end == 2
    assert "c)" in statement.text
