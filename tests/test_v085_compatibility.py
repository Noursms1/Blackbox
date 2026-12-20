from __future__ import annotations

from collections import Counter
from pathlib import Path

from blackbox.compatibility import (
    RULE_COVERAGE_NOTE,
    analyse_compatibility,
    rule_coverage,
)
from blackbox.reports import write_html
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).parent / "fixtures" / "legacy_sample"

VB_MODULE = '''Attribute VB_Name = "modDb"
Option Explicit
Public gConn As ADODB.Connection
Public Sub OpenDatabase()
    Set gConn = New ADODB.Connection
    gConn.ConnectionString = "Provider=SQLOLEDB;Data Source=S;Initial Catalog=D;User ID=sa;Password=x"
    On Error Resume Next
    gConn.Open
End Sub
Public Function ReportPath() As String
    ReportPath = App.Path & "\\Reports\\x.txt"
    ReportPath = Environ$("USERNAME")
End Function
Private Declare Function GetTickCount Lib "kernel32" () As Long
Public Function GetRows() As ADODB.Recordset
    Dim rs As ADODB.Recordset
    Set rs = New ADODB.Recordset
    rs.Open "select 1", gConn, adOpenKeyset, adLockOptimistic
    Set GetRows = rs
End Function
'''

VB_ONLY_TITLES = {
    "Legacy OLEDB provider in a connection string",
    "App.Path / App.ExeName relative file IO",
    "Environment variable read (Environ$)",
    "Error suppression (On Error Resume Next)",
    "Win32 API declaration (Declare Function)",
    "Classic ADO recordset usage",
    "ADO cursor and locking constants",
    "COM object instantiation (Set ... = New ...)",
}


def _titles_at(findings) -> set[tuple[str, int]]:
    return {(finding.title, finding.evidence.line) for finding in findings}


def test_ado_created_with_new_is_detected():
    """VB6 creates COM objects with `New`, not only CreateObject."""
    findings = analyse_compatibility("modDb.bas", "Visual Basic 6 Module", VB_MODULE)
    ado_lines = {
        finding.evidence.line
        for finding in findings
        if finding.title == "Classic ADO database access"
    }
    assert 5 in ado_lines
    assert 17 in ado_lines


def test_vb6_signatures_are_detected_with_lines():
    findings = analyse_compatibility("modDb.bas", "Visual Basic 6 Module", VB_MODULE)
    found = _titles_at(findings)

    assert ("Legacy OLEDB provider in a connection string", 6) in found
    assert ("Error suppression (On Error Resume Next)", 7) in found
    assert ("App.Path / App.ExeName relative file IO", 11) in found
    assert ("Environment variable read (Environ$)", 12) in found
    assert ("Win32 API declaration (Declare Function)", 14) in found
    assert ("ADO cursor and locking constants", 18) in found


def test_repeated_signature_collapses_with_count():
    findings = analyse_compatibility("modDb.bas", "Visual Basic 6 Module", VB_MODULE)
    recordset = [
        finding
        for finding in findings
        if finding.title == "Classic ADO recordset usage"
    ]
    assert len(recordset) == 1
    assert recordset[0].evidence.line == 15
    assert recordset[0].occurrences == 2


def test_set_new_com_class_is_detected():
    text = 'Set dom = New MSXML2.DOMDocument\nSet items = New Collection\n'
    findings = analyse_compatibility("modX.bas", "Visual Basic 6 Module", text)
    com = [
        finding
        for finding in findings
        if finding.title == "COM object instantiation (Set ... = New ...)"
    ]
    assert len(com) == 1
    assert com[0].evidence.line == 1


def test_createobject_still_detected():
    text = 'Set cn = CreateObject("ADODB.Connection")\n'
    findings = analyse_compatibility("x.asp", "Classic ASP", text)
    titles = {finding.title for finding in findings}
    assert "Classic ADO database access" in titles
    assert "COM or ActiveX dependency" in titles


def test_form_and_project_formats_are_not_findings():
    # A file-format property is a fact about the file, not a risk in the system.
    # `VERSION 5.00` says the file is a VB6 form; it does not say anything is
    # wrong, and reporting it produced a phantom risk (R-001) in the OldSupply
    # fixture with a confidence of 0.86. The formats are still recognised and
    # still named on the file record; they are no longer compatibility findings.
    frm = analyse_compatibility(
        "frmMain.frm",
        "Visual Basic 6 Form",
        'VERSION 5.00\nBegin VB.Form frmMain\nEnd\n',
    )
    assert _titles_at(frm) == set()

    vbp = analyse_compatibility("Project1.vbp", "Visual Basic 6 Project", "Type=Exe\n")
    assert _titles_at(vbp) == set()


def test_vb6_rules_do_not_fire_on_other_languages():
    findings = analyse_compatibility("script.py", "Python", VB_MODULE)
    titles = {finding.title for finding in findings}
    assert not (titles & VB_ONLY_TITLES)


def test_rule_coverage_separates_targeted_and_limited_languages():
    coverage = rule_coverage(
        Counter({"Visual Basic 6 Module": 2, "COBOL": 3}),
        Counter({"Unknown": 4}),
    )

    assert {"language": "Visual Basic 6 Module", "files": 2} in coverage["targeted"]
    assert {"language": "COBOL", "files": 3} in coverage["limited"]
    assert {"language": "Unknown", "files": 4} in coverage["uncovered"]
    assert coverage["note"] == RULE_COVERAGE_NOTE


def test_report_carries_rule_coverage():
    report = analyse_project(FIXTURE)
    coverage = report["coverage"]["compatibility_rules"]

    assert coverage["targeted"]
    assert coverage["note"]

    out = Path("/tmp") / "bb-coverage-report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")
    assert "Rule coverage." in html
    assert "Targeted:" in html


def test_zero_findings_are_qualified_by_coverage(tmp_path: Path):
    """Silence is only a result when the rule set can be shown to fire."""
    project = tmp_path / "cobol-only"
    project.mkdir()
    (project / "program.cob").write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. HELLO.\n",
        encoding="utf-8",
    )

    report = analyse_project(project)
    assert report["summary"]["compatibility_findings"] == 0
    coverage = report["coverage"]["compatibility_rules"]
    assert coverage["limited"] == [{"language": "COBOL", "files": 1}]

    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")
    assert "No compatibility finding matched." in html
    assert "not evidence that the code is compatible" in html
