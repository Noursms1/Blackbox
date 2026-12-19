"""Business impact in three classes, never mixed.

His rules: an inference is never presented as a fact, no money figure without
data, no downtime estimate without a basis, proven is separated from probable
from unknown, and every impact line is tied to a piece of evidence.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from blackbox.scanner import analyse_project

VBP = 'Type=Exe\nForm=Forms\\frmMain.frm\nStartup="frmMain"\n'
FRM = """VERSION 5.00
Begin VB.Form frmMain
   Caption         =   "Main"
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


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    return root


def _impacts(report: dict) -> list[dict]:
    return [risk["business_impact"] for risk in report["risks"]]


def test_proven_lines_carry_their_evidence(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    for impact in _impacts(report):
        assert impact["proven"], "an impact with nothing proven says so instead"
        for entry in impact["proven"]:
            assert entry["statement"].strip()
            assert entry["evidence"].strip()


def test_inferred_lines_carry_their_basis_and_are_not_proven_facts(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    for impact in _impacts(report):
        assert impact["level_class"] == "inferred"
        assert impact["level_basis"].strip()
        proven = {entry["statement"] for entry in impact["proven"]}
        for entry in impact["inferred_from"]:
            assert entry["basis"].strip()
            assert entry["statement"] not in proven


def test_owner_values_stay_empty_with_the_question_stated(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    for impact in _impacts(report):
        fields = {entry["field"]: entry for entry in impact["owner"]}
        assert "cost of unavailability" in fields
        assert "tolerable downtime" in fields
        for entry in impact["owner"]:
            assert entry["value"] is None
            assert entry["question"].strip()
        assert "Not derivable" in impact["cost"]
        assert "Not derivable" in impact["time"]


def test_no_money_and_no_downtime_figure_is_ever_produced(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    text = json.dumps(_impacts(report))
    assert not re.search(r"[$€£]|\bUSD\b|\bEGP\b|\bEUR\b", text)
    assert not re.search(r"\b\d+\s*(hours?|days?|minutes?)\s+of\s+downtime", text)
    assert not re.search(r"\bcost[s]?\s+(is|of)\s+\d", text)


def test_a_project_with_nothing_to_measure_says_unknown(tmp_path: Path):
    root = tmp_path / "bare"
    (root / "Modules").mkdir(parents=True)
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    (root / "Inventory.vbp").write_text("Type=Exe\n", encoding="utf-8")

    report = analyse_project(root)
    for impact in _impacts(report):
        assert impact["level"] == "unknown"
        assert not any("reach these files" in entry["statement"] for entry in impact["proven"])
        assert "cannot be inferred" in impact["continuity"]
        # The owner is still asked for the two facts the code cannot supply.
        fields = {entry["field"] for entry in impact["owner"]}
        assert {"cost of unavailability", "tolerable downtime"} <= fields


def test_the_report_shows_the_three_classes(tmp_path: Path):
    from blackbox.reports import write_html

    report = analyse_project(_project(tmp_path / "proj"))
    html = tmp_path / "report.html"
    write_html(report, html)
    body = html.read_text(encoding="utf-8")
    for heading in (
        "Proven by the analysis",
        "Inferred, with its basis",
        "Unknown until the owner answers",
    ):
        assert heading in body
    assert "No cost and no downtime figure is estimated" in body
