from __future__ import annotations

from pathlib import Path

from blackbox.reports import write_html
from blackbox.scanner import analyse_project

SCHEMA = """CREATE TABLE Products (
    ProductID INT IDENTITY(1,1) PRIMARY KEY,
    ProductCode VARCHAR(30) NOT NULL,
    Category VARCHAR(60) NULL
);
CREATE TABLE StockMoves (
    MoveID INT IDENTITY(1,1) PRIMARY KEY,
    ProductID INT NOT NULL,
    QtyIn DECIMAL(18,3) NOT NULL,
    CONSTRAINT FK_StockMoves_Products FOREIGN KEY(ProductID) REFERENCES Products(ProductID)
);
"""

VBP = """Type=Exe
Form=Forms\\frmMain.frm
Startup="frmMain"
Title="OldStore Inventory"
ExeName32="OldStore.exe"
Name="OldStore"
MajorVer=1
MinorVer=4
RevisionVer=2
"""

FRM = """VERSION 5.00
Begin VB.Form frmMain
   Caption         =   "Warehouse Control"
   Begin VB.CommandButton cmdSave
      Caption         =   "Save"
   End
End
Attribute VB_Name = "frmMain"
Option Explicit
Private Sub cmdSave_Click()
End Sub
"""

DOC = """# قواعد العمل

1. لكل صنف كود فريد.
2. لا يجوز صرف كمية أكبر من الرصيد.
"""


def _project(root: Path) -> Path:
    (root / "Database").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Docs").mkdir(parents=True)
    (root / "Database" / "schema.sql").write_text(SCHEMA, encoding="utf-8")
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Docs" / "rules.md").write_text(DOC, encoding="utf-8")
    return root


def test_system_section_reads_the_project(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    system = report["system"]

    assert system["entry_point"]["startup"] == "frmMain"
    assert system["entry_point"]["title"] == "OldStore Inventory"
    assert system["entry_point"]["version"] == "1.4.2"

    screen = system["screens"][0]
    assert screen["name"] == "frmMain"
    assert screen["caption"] == "Warehouse Control"
    assert [control["name"] for control in screen["controls"]] == ["cmdSave"]
    assert screen["handlers"][0]["control"] == "cmdSave"

    tables = {table["name"]: table for table in system["data_model"]}
    assert set(tables) == {"Products", "StockMoves"}
    assert [column["name"] for column in tables["Products"]["columns"]] == [
        "ProductID",
        "ProductCode",
        "Category",
    ]
    moves = {column["name"]: column for column in tables["StockMoves"]["columns"]}
    assert moves["ProductID"]["references"] == "Products"

    document = system["documents"][0]
    assert document["title"] == "قواعد العمل"
    assert len(document["requirements"]) == 2


def test_documents_are_read_not_classified_unknown(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    assert report["summary"]["unknown_files"] == 0
    assert report["coverage"]["files_analysed"] == report["coverage"]["files_total"]
    assert "Markdown" in report["summary"]["languages"]


def test_system_overview_is_in_the_report(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")

    assert "System overview" in html
    assert "Warehouse Control" in html
    assert "StockMoves" in html
    assert "قواعد العمل" in html
