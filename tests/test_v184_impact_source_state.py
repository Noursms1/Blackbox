"""Each row of the owner's class sits under the heading that is true of it.

The owner's class in the business impact block holds rows from three sources: a
fact the analysis established itself (the technical half of the table fact), a
fact the owner attested with a source and a date, and a question nobody has
answered. One heading over all three was false of whichever kind it did not name,
and the attested row was labelled by its source string rather than as the owner's
answer.

These tests hold all three directions. An attested fact is under the attested
heading, labelled owner-attested, with its source and date, and appears in no
other list. A fact the analysis established is under its own heading and is not
called owner-attested. A project with no recorded answer carries no attested
heading at all, and its questions stay in the unknown list.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.ownerfacts import OwnerFacts, entry
from blackbox.reports import write_html
from blackbox.scanner import analyse_project

VBP = 'Type=Exe\nForm=Forms\\frmMain.frm\nStartup="frmMain"\n'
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
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"
    gConn.Execute "SELECT * FROM SalesLines"
End Sub
'''
SCHEMA = "CREATE TABLE SalesLines (LineTotal DECIMAL(10,2));\n"


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    (root / "schema.sql").write_text(SCHEMA, encoding="utf-8")
    return root


def _section(body: str, heading: str) -> str:
    """The list printed under one heading, from the heading to its closing tag."""

    marker = f"<p><b>{heading}</b></p>"
    start = body.index(marker)
    return body[start : body.index("</ul>", start)]


def test_the_owner_row_says_who_established_it():
    asked = entry("cost_of_unavailability")
    assert asked["status"] == "NOT PROVIDED"
    assert asked["established_by"] == ""

    derived = entry("table_dependents_technical", subject="SalesLines", derived="2 files name it")
    assert derived["status"] == "provided"
    assert derived["established_by"] == "analysis"


def test_an_attested_fact_is_attested_and_not_unknown(tmp_path: Path):
    root = _project(tmp_path / "proj")
    store = OwnerFacts(tmp_path / "facts.json")
    store.record(
        root,
        "tolerable_downtime",
        "two hours",
        "owner, kickoff meeting",
        recorded_at="2026-12-21T09:00:00+00:00",
    )

    html = tmp_path / "report.html"
    write_html(analyse_project(root, facts=store), html)
    body = html.read_text(encoding="utf-8")

    attested = _section(body, "Attested by the owner")
    assert "tolerable downtime: two hours" in attested
    assert "owner-attested commercial fact" in attested
    assert "owner, kickoff meeting" in attested
    assert "recorded 2026-12-21" in attested
    assert "NOT PROVIDED" not in attested

    unknown = _section(body, "Unknown until the owner answers")
    assert "two hours" not in unknown
    assert "NOT PROVIDED" in unknown

    # The table fact the tree established is not the owner's answer, and is not
    # printed as one.
    established = _section(body, "Established by the analysis")
    assert "established by the analysis" in established
    assert "owner-attested" not in established


def test_a_project_with_no_recorded_answer_has_no_attested_heading(tmp_path: Path):
    root = _project(tmp_path / "proj")

    html = tmp_path / "report.html"
    write_html(analyse_project(root), html)
    body = html.read_text(encoding="utf-8")

    assert "Attested by the owner" not in body
    assert "Established by the analysis" in body
    unknown = _section(body, "Unknown until the owner answers")
    assert "cost of unavailability: <b>NOT PROVIDED</b>" in unknown
    assert "question for the owner: What does one hour of this system" in unknown
