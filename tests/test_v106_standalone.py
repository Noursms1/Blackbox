"""The deliverable is one local HTML file, and any external load is a failure."""

from __future__ import annotations

import re
from pathlib import Path

from blackbox.reports import write_html
from blackbox.scanner import analyse_project

VBP = 'Type=Exe\nForm=Forms\\frmMain.frm\nStartup="frmMain"\n'
FRM = """VERSION 5.00
Begin VB.Form frmMain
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
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"
End Sub
'''


def _html(tmp_path: Path) -> str:
    root = tmp_path / "proj"
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    report = analyse_project(root)
    target = tmp_path / "standalone.html"
    write_html(report, target)
    return target.read_text(encoding="utf-8")


def test_the_report_loads_nothing_from_outside_the_file(tmp_path: Path):
    html = _html(tmp_path)
    for pattern in (
        "http://",
        "https://",
        "<link",
        "<script",
        "@import",
        "url(",
        "src=",
    ):
        assert pattern not in html, f"the report loads something external: {pattern}"


def test_every_internal_link_resolves(tmp_path: Path):
    html = _html(tmp_path)
    ids = set(re.findall(r'id="([^"]+)"', html))
    targets = set(re.findall(r'href="#([^"]+)"', html))
    assert targets, "the report has no navigation at all"
    assert not (targets - ids), f"broken links: {sorted(targets - ids)}"


def test_the_file_carries_its_own_style_and_navigation(tmp_path: Path):
    html = _html(tmp_path)
    assert "<style>" in html
    assert 'class="toc"' in html
    assert html.startswith("<!doctype html>")
    # No sibling file is required to read it.
    assert "report.json" not in html
    assert "dependency_graph.json" not in html
