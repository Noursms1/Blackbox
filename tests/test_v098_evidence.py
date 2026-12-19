from __future__ import annotations

import html as html_module
from pathlib import Path

from blackbox.register import line_excerpt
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
    ExecuteSQL("INSERT INTO Products(Name) VALUES('" & txtName.Text & "')")
End Sub
"""

MOD = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public Sub OpenDatabase()
    Set gConn = New ADODB.Connection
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


def test_every_risk_evidence_item_shows_the_code_it_cites(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    cited = 0

    for risk in report["risks"]:
        for item in risk["evidence"]:
            if not item.get("file"):
                continue
            cited += 1
            excerpt = str(item.get("excerpt") or "").strip()
            assert excerpt, (risk["id"], item)
            if item.get("title"):
                assert excerpt != item["title"]

    assert cited


def test_every_id_resolves_inside_the_evidence_index(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    index = report["evidence_index"]

    assert index["finding_count"] == len(report["findings"])
    assert index["risk_count"] == len(report["risks"])

    for finding in report["findings"]:
        section, _, key = index["ids"][finding["id"]].partition("/")
        resolved = index[section][key]
        assert resolved["id"] == finding["id"]
        assert resolved["file"]
        assert resolved["line"]

    for risk in report["risks"]:
        section, _, key = index["ids"][risk["id"]].partition("/")
        resolved = index[section][key]
        assert resolved["id"] == risk["id"]
        assert resolved["finding_ids"] == risk["finding_ids"]
        assert resolved["evidence"]


def test_a_finding_points_back_at_the_risks_that_name_it(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    findings = report["evidence_index"]["findings"]

    for risk in report["risks"]:
        for finding_id in risk["finding_ids"]:
            assert risk["id"] in findings[finding_id]["risk_ids"]


def test_an_unavailable_line_says_so_plainly():
    assert line_excerpt({}, "Modules/gone.bas", 12) == (
        "The analysed text of this file is not part of this report."
    )
    assert line_excerpt({"a.bas": "one\ntwo\n"}, "a.bas", 9) == (
        "Line 9 is not present in the analysed text (2 lines)."
    )
    assert line_excerpt({"a.bas": "one\n\n"}, "a.bas", 2) == (
        "Line 2 is blank in the analysed text."
    )
    assert line_excerpt({"a.bas": "one\ntwo\n"}, "a.bas", 2) == "two"


def test_the_html_report_shows_the_code_behind_each_risk(tmp_path: Path):
    from blackbox.reports import write_html

    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")

    assert "Evidence behind each risk" in html
    cited = 0
    for risk in report["risks"]:
        for item in risk["evidence"]:
            excerpt = str(item.get("excerpt") or "").strip()
            if not excerpt or not item.get("file"):
                continue
            cited += 1
            # The excerpt appears, escaped and redacted, in the shared artefact.
            head = excerpt[:20]
            if "[REDACTED" in head:
                head = head.split("[")[0]
            assert html_module.escape(head) in html, head
            assert item["file"] in html
        for finding_id in risk["finding_ids"]:
            assert finding_id in html

    assert cited
