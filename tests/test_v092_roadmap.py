from __future__ import annotations

from pathlib import Path

from blackbox.reports import write_html
from blackbox.scanner import analyse_project

VBP = """Type=Exe
Form=Forms\\frmMain.frm
Startup="frmMain"
Title="OldStore Inventory"
"""

FRM = """VERSION 5.00
Begin VB.Form frmMain
   Caption         =   "Warehouse Control"
   Begin VB.CommandButton cmdSave
   End
End
Attribute VB_Name = "frmMain"
Option Explicit
Private Sub cmdSave_Click()
    OpenDatabase
End Sub
"""

MOD = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public gConn As ADODB.Connection
Public Sub OpenDatabase()
    Set gConn = New ADODB.Connection
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=Qz7#Lm2vRt"
    ExecuteSQL("INSERT INTO Products(Name) VALUES('" & txtName.Text & "')")
End Sub
'''

SCHEMA = """CREATE TABLE Products (
    ProductID INT PRIMARY KEY,
    Name VARCHAR(50)
);
"""


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Database").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    (root / "Database" / "schema.sql").write_text(SCHEMA, encoding="utf-8")
    return root


def test_roadmap_is_generated_from_the_findings(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    roadmap = report["roadmap"]

    phase_ids = [phase["id"] for phase in roadmap["phases"]]
    assert phase_ids == ["P1", "P2", "P3", "P4", "P5", "P6"]
    assert roadmap["work_items"] == sum(
        len(phase["items"]) for phase in roadmap["phases"]
    )

    titles = [item["title"] for phase in roadmap["phases"] for item in phase["items"]]
    assert "Hardcoded credential in source" in titles
    assert "SQL built from a value and used as a statement" in titles
    assert "Capture the behaviour of frmMain" in titles
    assert "Rebuild the Products data path" in titles


def test_every_item_carries_evidence_and_an_exit(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    known_files = {record["path"] for record in report["files"]}

    for phase in report["roadmap"]["phases"]:
        for item in phase["items"]:
            assert item["evidence_required"], item["id"]
            assert item["exit_criteria"], item["id"]
            assert item["source"], item["id"]
            assert set(item["files"]) <= known_files, item["id"]


def test_roadmap_is_deterministic(tmp_path: Path):
    project = _project(tmp_path / "proj")
    first = analyse_project(project)["roadmap"]
    second = analyse_project(project)["roadmap"]
    assert first == second


def test_roadmap_is_in_the_report(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")

    assert "Roadmap" in html
    assert "Contain security and integrity risk" in html
    assert "evidence to collect" in html
