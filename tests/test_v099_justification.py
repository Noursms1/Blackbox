from __future__ import annotations

from pathlib import Path

from blackbox.register import justification
from blackbox.scanner import analyse_project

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
    OpenDatabase
End Sub
"""

MOD = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public Sub OpenDatabase()
    Set gConn = New ADODB.Connection
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"
End Sub
'''

ORPHAN = '''Attribute VB_Name = "modOrphan"
Option Explicit
Public Sub Unused()
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=orphan123"
End Sub
'''


def _project(root: Path, orphan: bool = False) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    if orphan:
        (root / "Modules" / "modOrphan.bas").write_text(ORPHAN, encoding="utf-8")
    return root


def test_every_risk_names_the_factors_behind_its_band(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    assert report["risks"]
    for risk in report["risks"]:
        line = risk["justification"]
        assert line.startswith(risk["priority"].capitalize() + ":")
        assert f"severity {risk['severity']}" in line
        assert f"likelihood {risk['likelihood']}" in line
        assert f"business impact {risk['impact']}" in line
        assert f"category {risk['category']}" in line
        count = len(risk["finding_ids"])
        assert f"{count} finding" in line


def test_a_critical_risk_says_all_four_conditions_hold(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    critical = [risk for risk in report["risks"] if risk["priority"] == "critical"]

    assert critical
    for risk in critical:
        assert "critical needs all four conditions" in risk["justification"]


def test_a_risk_that_misses_critical_says_which_condition_failed(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    compatibility = next(
        risk for risk in report["risks"] if risk["category"] == "compatibility"
    )

    line = compatibility["justification"]
    assert "not critical because" in line
    assert f"likelihood is {compatibility['likelihood']}, not confirmed" in line
    assert "category compatibility is not one of" in line


def test_impact_alone_can_hold_a_risk_below_critical(tmp_path: Path):
    root = tmp_path / "proj"
    _project(root)
    # The only credential lives in a module no screen reaches.
    (root / "Modules" / "modDatabase.bas").write_text(
        MOD.replace(";User ID=sa;Password=store123", ""), encoding="utf-8"
    )
    (root / "Modules" / "modOrphan.bas").write_text(ORPHAN, encoding="utf-8")

    report = analyse_project(root)
    orphan = next(
        risk
        for risk in report["risks"]
        if "Modules/modOrphan.bas" in (risk.get("affected_components") or [])
    )

    assert orphan["priority"] == "high"
    # The justification names every condition that failed, so the impact clause
    # is present whether or not it comes first.
    assert "business impact is low, not high" in orphan["justification"]
    assert "likelihood is possible, not confirmed" in orphan["justification"]


def test_the_justification_helper_states_the_numbers_it_used():
    line = justification(
        priority="high",
        severity="medium",
        likelihood="possible",
        category="quality",
        impact_level="medium",
        finding_count=3,
    )

    assert line.startswith("High:")
    assert "severity medium" in line
    assert "likelihood possible" in line
    assert "business impact medium" in line
    assert "3 findings" in line
    assert "severity is medium, not high" in line


def test_the_html_report_shows_the_justification(tmp_path: Path):
    from blackbox.reports import write_html

    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")

    for risk in report["risks"]:
        assert risk["justification"][:40] in html
