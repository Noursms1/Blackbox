from __future__ import annotations

from pathlib import Path

from blackbox.reports import write_bundle
from blackbox.scanner import analyse_project

SECRET = "Sup3rS3cretPassw0rd"

BAS = f'''Attribute VB_Name = "modDb"
Option Explicit
Public gConn As ADODB.Connection
Public Sub OpenDatabase()
    Set gConn = New ADODB.Connection
    gConn.ConnectionString = "Provider=SQLOLEDB;Data Source=OLD-SERVER;Initial Catalog=OldStore;User ID=sa;Password={SECRET}"
    gConn.Open
End Sub
'''


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Modules" / "modDatabase.bas").write_text(BAS, encoding="utf-8")
    (root / "Inventory.vbp").write_text(
        "Type=Exe\nModule=modDatabase; Modules\\modDatabase.bas\n",
        encoding="utf-8",
    )
    return root


def test_secret_never_reaches_any_report_file(tmp_path: Path):
    project = _project(tmp_path / "proj")
    report = analyse_project(project)

    out = tmp_path / "out"
    write_bundle(report, out, unlabeled=True)

    written = sorted(path for path in out.rglob("*") if path.is_file())
    assert written

    for path in written:
        content = path.read_text(encoding="utf-8", errors="ignore")
        assert SECRET not in content, f"{path.name} leaks the credential"

    assert "[REDACTED]" in (out / "report.json").read_text(encoding="utf-8")


def test_credential_is_still_reported_with_file_and_line(tmp_path: Path):
    project = _project(tmp_path / "proj")
    report = analyse_project(project)

    risks = [
        risk
        for risk in report["risks"]
        if risk["title"] == "Hardcoded credential in source"
    ]
    assert len(risks) == 1

    risk = risks[0]
    assert risk["severity"] == "high"
    # The secret is confirmed to be there; whether the code runs is a separate
    # question, and this module has no path from a screen.
    assert risk["presence_likelihood"] == "confirmed"
    assert risk["likelihood"] == "possible"
    assert "no execution evidence" in risk["likelihood_basis"]
    assert risk["affected_components"] == ["Modules/modDatabase.bas"]
    assert risk["evidence"][0]["file"] == "Modules/modDatabase.bas"
    assert risk["evidence"][0]["line"] == 6
    assert SECRET not in risk["evidence"][0]["excerpt"]

    # The compatibility fact stays, with the same file and line.
    oledb = [
        finding
        for finding in report["compatibility"]
        if finding["title"] == "Legacy OLEDB provider in a connection string"
    ]
    assert oledb and oledb[0]["evidence"]["line"] == 6
