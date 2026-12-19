from __future__ import annotations

from pathlib import Path

from blackbox.register import BANDS, priority_band
from blackbox.scanner import analyse_project

MOD = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public Sub OpenDatabase()
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"
End Sub
'''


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


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Inventory.vbp").write_text(
        'Type=Exe\nForm=Forms\\frmMain.frm\nStartup="frmMain"\n', encoding="utf-8"
    )
    return root


def test_every_risk_carries_exactly_one_band(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    assert report["risks"]
    for risk in report["risks"]:
        assert risk["priority"] in BANDS


def test_critical_is_a_condition_not_a_label():
    critical = priority_band(severity="high", likelihood="confirmed", category="secret")
    not_confirmed = priority_band(severity="high", likelihood="likely", category="secret")
    not_severe = priority_band(severity="medium", likelihood="confirmed", category="secret")
    wrong_kind = priority_band(severity="high", likelihood="confirmed", category="compatibility")

    assert critical == "critical"
    assert not_confirmed == "high"
    assert not_severe == "medium"
    assert wrong_kind == "high"


def test_bands_follow_severity_when_not_critical():
    assert priority_band(severity="high", likelihood="possible", category="security") == "high"
    assert priority_band(severity="medium", likelihood="confirmed", category="integrity") == "medium"
    assert priority_band(severity="low", likelihood="confirmed", category="integrity") == "low"


def test_a_confirmed_secret_reaches_critical(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    secret = next(risk for risk in report["risks"] if risk["category"] == "secret")

    assert secret["priority"] == "critical"
