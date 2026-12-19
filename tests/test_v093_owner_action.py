from __future__ import annotations

from pathlib import Path

from blackbox.reports import write_bundle
from blackbox.scanner import analyse_project

BAS = '''Attribute VB_Name = "modDb"
Option Explicit
Public Sub Open()
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=fake-fixture-credential"
End Sub
'''


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Modules" / "modDb.bas").write_text(BAS, encoding="utf-8")
    (root / "Inventory.vbp").write_text("Type=Exe\n", encoding="utf-8")
    return root


def test_secret_findings_tell_the_owner_to_rotate(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    secrets = [risk for risk in report["risks"] if risk["category"] == "secret"]
    assert secrets

    for risk in secrets:
        action = risk["owner_action"]
        assert "Rotate this credential" in action
        assert "protects the report, not the system" in action


def test_owner_action_is_not_part_of_the_evidence(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    for risk in report["risks"]:
        if risk["category"] == "secret":
            assert risk["owner_action"]
        for item in risk["evidence"]:
            excerpt = str(item.get("excerpt", ""))
            assert "Rotate this credential" not in excerpt

    out = tmp_path / "out"
    written = write_bundle(report, out)
    html = (out / "report.html").read_text(encoding="utf-8")
    assert "protects the report, not the system" in html
    assert all("fake-fixture-credential" not in path.read_text(encoding="utf-8") for path in written)
