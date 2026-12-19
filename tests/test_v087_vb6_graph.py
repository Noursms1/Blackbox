from __future__ import annotations

from pathlib import Path

from blackbox.dependencies import extract_dependencies
from blackbox.scanner import analyse_project
from blackbox.vb6 import build_reference_edges, companion_edges, parse_vbp

VBP = """Type=Exe
Form=Forms\\frmMain.frm
Module=modDatabase; Modules\\modDatabase.bas
Module=modMain; Modules\\modMain.bas
Object={831FDD16-0C5C-11D2-A9FC-0000F8754DA1}#2.0#0; MSCOMCTL.OCX
Reference=*\\G{00000205-0000-0010-8000-00AA006D2EA4}#2.8#0#C:\\Windows\\System32\\stdole2.tlb#OLE Automation
"""

MOD_DB = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public gConn As ADODB.Connection
Public Sub OpenDatabase()
    Set gConn = New ADODB.Connection
End Sub
Public Function RunQuery(ByVal sqlText As String) As ADODB.Recordset
    Set RunQuery = Nothing
End Function
'''

MOD_MAIN = '''Attribute VB_Name = "modMain"
Option Explicit
Public Sub Main()
    OpenDatabase
    Dim rs As ADODB.Recordset
    Set rs = RunQuery("SELECT 1")
    gConn.Close
    ' OpenDatabase in a comment is not a call
    Debug.Print "RunQuery is only a string here"
End Sub
'''

FRM_MAIN = '''VERSION 5.00
Begin VB.Form frmMain
   Caption         =   "Main"
End
Attribute VB_Name = "frmMain"
Option Explicit
Private Sub Form_Load()
    OpenDatabase
    frmOther.Show vbModal
End Sub
'''

FRM_OTHER = '''VERSION 5.00
Begin VB.Form frmOther
   Caption         =   "Other"
End
Attribute VB_Name = "frmOther"
Option Explicit
'''


def _write_project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD_DB, encoding="utf-8")
    (root / "Modules" / "modMain.bas").write_text(MOD_MAIN, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM_MAIN, encoding="utf-8")
    (root / "Forms" / "frmOther.frm").write_text(FRM_OTHER, encoding="utf-8")
    (root / "Forms" / "frmOther.frx").write_bytes(b"\x00binary")
    return root


def test_vbp_module_entry_resolves_to_one_file():
    edges = parse_vbp("Inventory.vbp", VBP)

    modules = [edge for edge in edges if edge.target.endswith("modDatabase.bas")]
    assert len(modules) == 1
    assert modules[0].target == "Modules/modDatabase.bas"
    assert ";" not in modules[0].target
    assert modules[0].evidence.line == 3

    forms = [edge for edge in edges if edge.target.endswith("frmMain.frm")]
    assert [edge.target for edge in forms] == ["Forms/frmMain.frm"]


def test_vbp_component_references_are_edges():
    edges = parse_vbp("Inventory.vbp", VBP)
    components = {edge.target for edge in edges if edge.dependency_type == "component-reference"}

    assert "MSCOMCTL.OCX" in components
    assert "OLE Automation" in components


def test_vbp_goes_through_the_adapter_path():
    edges = extract_dependencies("Inventory.vbp", "Visual Basic 6 Project", VBP)
    assert all(";" not in edge.target for edge in edges)
    assert any(edge.target == "Modules/modDatabase.bas" for edge in edges)


def test_module_to_module_calls_and_variables_are_edges():
    texts = {
        "Modules/modDatabase.bas": MOD_DB,
        "Modules/modMain.bas": MOD_MAIN,
    }
    languages = {path: "Visual Basic 6 Module" for path in texts}

    edges = build_reference_edges(texts, languages)
    pairs = {(edge.source, edge.target, edge.dependency_type) for edge in edges}

    assert ("Modules/modMain.bas", "Modules/modDatabase.bas", "procedure-call") in pairs
    assert ("Modules/modMain.bas", "Modules/modDatabase.bas", "variable-reference") in pairs


def test_comments_and_strings_do_not_create_edges():
    texts = {
        "Modules/modDatabase.bas": MOD_DB,
        "Modules/modMain.bas": MOD_MAIN,
    }
    languages = {path: "Visual Basic 6 Module" for path in texts}

    edges = build_reference_edges(texts, languages)
    calls = [edge for edge in edges if edge.dependency_type == "procedure-call"]

    # OpenDatabase and RunQuery are called on lines 4 and 6; the comment on
    # line 8 and the string on line 9 must not add edges.
    assert sorted(edge.evidence.line for edge in calls) == [4, 6]


def test_form_references_and_companion_file():
    texts = {
        "Modules/modDatabase.bas": MOD_DB,
        "Forms/frmMain.frm": FRM_MAIN,
        "Forms/frmOther.frm": FRM_OTHER,
    }
    languages = {
        "Modules/modDatabase.bas": "Visual Basic 6 Module",
        "Forms/frmMain.frm": "Visual Basic 6 Form",
        "Forms/frmOther.frm": "Visual Basic 6 Form",
    }

    edges = build_reference_edges(texts, languages)
    pairs = {(edge.source, edge.target, edge.dependency_type) for edge in edges}

    assert ("Forms/frmMain.frm", "Modules/modDatabase.bas", "procedure-call") in pairs
    assert ("Forms/frmMain.frm", "Forms/frmOther.frm", "module-reference") in pairs

    companions = companion_edges(
        "Forms/frmOther.frm",
        "Visual Basic 6 Form",
        FRM_OTHER,
        ["Forms/frmOther.frm", "Forms/frmOther.frx"],
    )
    assert [edge.target for edge in companions] == ["Forms/frmOther.frx"]
    assert companions[0].dependency_type == "companion-file"


def test_project_graph_puts_the_shared_module_first(tmp_path: Path):
    project = _write_project(tmp_path / "proj")
    report = analyse_project(project)

    pairs = {
        (edge["source"], edge["target"], edge["dependency_type"])
        for edge in report["dependencies"]
    }
    assert ("Modules/modMain.bas", "Modules/modDatabase.bas", "procedure-call") in pairs
    assert ("Forms/frmMain.frm", "Modules/modDatabase.bas", "procedure-call") in pairs
    assert ("Forms/frmOther.frm", "Forms/frmOther.frx", "companion-file") in pairs

    # The data layer is what everything calls, so it must outrank the forms.
    assert report["summary"]["top_priority_file"] == "Modules/modDatabase.bas"

    targets = [
        edge["target"] for edge in report["dependencies"] if edge["source"] == "Inventory.vbp"
    ]
    assert "Modules/modDatabase.bas" in targets
    assert not any(";" in target for target in targets)
