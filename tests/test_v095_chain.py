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
    Set gConn = New ADODB.Connection
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"
    ExecuteSQL("INSERT INTO Products(Name) VALUES('" & txtName.Text & "')")
End Sub
'''


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    return root


def test_every_finding_and_risk_has_an_id(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    finding_ids = [finding["id"] for finding in report["compatibility"]]
    risk_ids = [risk["id"] for risk in report["risks"]]

    assert finding_ids and all(finding_ids)
    assert risk_ids and all(risk_ids)
    assert len(set(finding_ids)) == len(finding_ids)
    assert len(set(risk_ids)) == len(risk_ids)


def test_every_finding_reaches_its_work_item_in_two_steps(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    risks = {risk["id"]: risk for risk in report["risks"]}
    items = [
        item
        for phase in report["roadmap"]["phases"]
        for item in phase["items"]
    ]

    def work_items_for(finding_id: str) -> list[str]:
        found = []
        for risk in risks.values():
            if finding_id in risk["finding_ids"]:
                for item in items:
                    if risk["id"] in item["source"]:
                        found.append(item["id"])
        for item in items:
            if finding_id in item["source"]:
                found.append(item["id"])
        return sorted(set(found))

    for finding in report["compatibility"]:
        assert work_items_for(finding["id"]), finding["id"]

    for item in items:
        if item["source"].startswith("risk:"):
            assert any(risk_id in item["source"] for risk_id in risks), item["source"]


def test_every_risk_names_the_findings_it_aggregates(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    index = {item["id"]: item for item in report["findings"]}

    assert report["risks"]
    for risk in report["risks"]:
        assert risk["finding_ids"], risk["title"]
        for finding_id in risk["finding_ids"]:
            assert finding_id in index
            assert index[finding_id]["file"]

    non_compatibility = [
        risk for risk in report["risks"] if risk["category"] != "compatibility"
    ]
    assert non_compatibility
    for risk in non_compatibility:
        assert any(
            index[finding_id]["source"] == "risk evidence"
            for finding_id in risk["finding_ids"]
        )
