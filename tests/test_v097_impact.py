from __future__ import annotations

from pathlib import Path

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


def test_every_risk_answers_operation_continuity_cost_and_time(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    assert report["risks"]
    for risk in report["risks"]:
        impact = risk["business_impact"]
        assert impact["inferred"] is True
        assert impact["level"] in {"high", "medium", "low"}
        assert impact["operation"]
        assert impact["continuity"]
        assert "Not derivable" in impact["cost"]
        assert "Not derivable" in impact["time"]
        assert impact["basis"]
        assert risk["needs"]
    assert report["owner_facts_needed"]


def test_impact_states_when_its_basis_is_missing(tmp_path: Path):
    root = tmp_path / "proj"
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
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

    impact = orphan["business_impact"]
    assert impact["level"] == "low"
    assert "cannot be established" in impact["continuity"]
    # A confirmed secret with no business reach is not critical.
    assert orphan["priority"] == "high"


def test_impact_is_unknown_when_the_project_has_nothing_to_measure(tmp_path: Path):
    root = tmp_path / "proj"
    (root / "Modules").mkdir(parents=True)
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    (root / "Inventory.vbp").write_text("Type=Exe\n", encoding="utf-8")

    report = analyse_project(root)
    secret = next(risk for risk in report["risks"] if risk["category"] == "secret")

    assert secret["business_impact"]["level"] == "unknown"
    assert "cannot be inferred" in secret["business_impact"]["continuity"]
    assert "Not derivable" in secret["business_impact"]["cost"]
    assert secret["priority"] == "high"


def test_impact_is_derived_from_screens_tables_and_startup(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    startup_risk = next(
        risk
        for risk in report["risks"]
        if risk["business_impact"]["startup_path"]
    )

    impact = startup_risk["business_impact"]
    assert "startup path" in impact["operation"]
    assert "Forms/frmMain.frm" in " ".join(impact["basis"])
    assert impact["screens"] == ["Forms/frmMain.frm"]
