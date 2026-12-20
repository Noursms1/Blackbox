from __future__ import annotations

from pathlib import Path

from blackbox.quality import analyse_quality
from blackbox.reports import write_html
from blackbox.scanner import analyse_project

VB = '''Attribute VB_Name = "modInventory"
Option Explicit
Public Function Balance(ByVal productID As Long) As Double
    Dim rs As ADODB.Recordset
    Set rs = RunQuery("SELECT SUM(QtyIn) AS B FROM StockMoves WHERE ProductID=" & productID)
End Function
Public Sub Save(ByVal productID As Long, ByVal qty As Long)
    ExecuteSQL("INSERT INTO StockMoves(ProductID,QtyIn) VALUES(" & productID & "," & qty & ")")
End Sub
'''

STATIC_VB = '''Attribute VB_Name = "modSafe"
Option Explicit
Public Sub Save()
    ExecuteSQL("INSERT INTO StockMoves(ProductID,QtyIn) VALUES(1,1)")
End Sub
'''

TXN_VB = '''Attribute VB_Name = "modSafe"
Option Explicit
Public Sub Save(ByVal productID As Long)
    On Error GoTo Fail
    BeginTrans
    ExecuteSQL("INSERT INTO StockMoves(ProductID,QtyIn) VALUES(1,1)")
    CommitTrans
    Exit Sub
Fail:
    RollbackTrans
End Sub
'''


def _project(root: Path, body: str) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Modules" / "modInventory.bas").write_text(body, encoding="utf-8")
    (root / "Inventory.vbp").write_text("Type=Exe\n", encoding="utf-8")
    return root


def test_concatenated_sql_is_a_security_finding():
    findings = analyse_quality("Modules/modInventory.bas", "Visual Basic 6 Module", VB)
    security = [item for item in findings if item["category"] == "security"]

    assert security
    assert security[0]["title"] == "SQL built from a value and used as a statement"
    assert security[0]["impact"] == "high"
    assert security[0]["likelihood"] == "likely"
    assert {item["line"] for item in security} == {5, 8}


def test_static_sql_is_not_flagged():
    findings = analyse_quality("Modules/modSafe.bas", "Visual Basic 6 Module", STATIC_VB)
    assert [item for item in findings if item["category"] == "security"] == []


def test_missing_transaction_is_an_integrity_finding():
    findings = analyse_quality("Modules/modInventory.bas", "Visual Basic 6 Module", VB)
    integrity = [item for item in findings if item["category"] == "integrity"]

    assert len(integrity) == 1
    assert integrity[0]["impact"] == "high"
    assert integrity[0]["line"] == 8


def test_transaction_closes_the_integrity_gap():
    findings = analyse_quality("Modules/modSafe.bas", "Visual Basic 6 Module", TXN_VB)
    assert [item for item in findings if item["category"] == "integrity"] == []


def test_risk_register_carries_impact_and_likelihood(tmp_path: Path):
    project = _project(tmp_path / "proj", VB)
    report = analyse_project(project)

    register = report["risks"]
    assert register
    for risk in register:
        assert risk["impact"] in {"high", "medium", "low", "unknown"}
        assert risk["likelihood"]
        assert risk["category"]

    categories = {risk["category"] for risk in register}
    assert "security" in categories
    assert "integrity" in categories

    injection = next(
        risk for risk in register if risk["title"] == "SQL built from a value and used as a statement"
    )
    assert injection["evidence"][0]["file"] == "Modules/modInventory.bas"
    assert injection["evidence"][0]["line"] == 5

    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")
    assert "Business impact" in html
    assert "SQL built from a value and used as a statement" in html
