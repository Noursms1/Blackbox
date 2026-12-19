"""The report states its own status: six criteria, met, partial or not met."""

from __future__ import annotations

from pathlib import Path

from blackbox.reports import write_html
from blackbox.scanner import analyse_project

VBP = 'Type=Exe\nForm=Forms\\frmMain.frm\nStartup="frmMain"\n'
FRM = """VERSION 5.00
Begin VB.Form frmMain
End
Attribute VB_Name = "frmMain"
Option Explicit
Private Sub Form_Load()
    OpenDatabase
End Sub
"""
MOD = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public Sub OpenDatabase()
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"
End Sub
'''
EXTRA = '''Attribute VB_Name = "modMisc"
Option Explicit
Public Sub ReadEnv()
    gUser = Environ$("USERNAME")
End Sub
'''


def _report(tmp_path: Path) -> dict:
    root = tmp_path / "proj"
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    (root / "Modules" / "modMisc.bas").write_text(EXTRA, encoding="utf-8")
    return analyse_project(root)


def test_the_six_criteria_are_stated_with_a_status_and_a_reason(tmp_path: Path):
    report = _report(tmp_path)
    criteria = report["criteria_status"]
    assert len(criteria) == 6
    for item in criteria:
        assert item["status"] in {"met", "partial", "not met"}
        assert item["reason"].strip()
        assert item["answered"]


def test_the_likelihood_criterion_is_partial_and_says_why(tmp_path: Path):
    report = _report(tmp_path)
    likelihood = next(
        item for item in report["criteria_status"] if item["number"] == 3
    )
    assert likelihood["status"] == "partial"
    assert "a path in the structure is not evidence" in likelihood["reason"].lower()
    assert "execution probability" in likelihood["reason"]


def test_the_six_question_check_covers_every_finding(tmp_path: Path):
    report = _report(tmp_path)
    check = report["six_question_check"]
    assert check["total"] == len(report["findings"])
    assert len(check["rows"]) == check["total"]
    assert check["all_six"] <= check["total"]
    for row in check["rows"]:
        assert set(row["answers"]) == {
            "problem",
            "evidence",
            "probability",
            "impact",
            "priority",
            "justification",
        }
        assert row["answered"] == sum(1 for value in row["answers"].values() if value)
        for missing in row["missing"]:
            assert missing["field"]
            assert missing["reason"]


def test_the_check_counts_match_the_rows(tmp_path: Path):
    report = _report(tmp_path)
    check = report["six_question_check"]
    assert check["all_six"] == sum(1 for row in check["rows"] if row["answered"] == 6)
    criteria = {item["number"]: item for item in report["criteria_status"]}
    for number, key in (
        (1, "problem"),
        (2, "evidence"),
        (3, "probability"),
        (4, "impact"),
        (5, "priority"),
        (6, "justification"),
    ):
        answered = sum(1 for row in check["rows"] if row["answers"][key])
        assert criteria[number]["answered"] == f"{answered} of {check['total']}"


def test_the_report_renders_the_block_and_the_banner(tmp_path: Path):
    report = _report(tmp_path)
    target = tmp_path / "report.html"
    write_html(report, target)
    body = target.read_text(encoding="utf-8")
    assert "Criterion status" in body
    assert "This report is not a statement of completeness." in body
    assert "Six-question check, one row per finding" in body
    assert "PARTIAL" in body
