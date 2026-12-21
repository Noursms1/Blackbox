"""Owner facts belong to a project, carry their source, and stay missing when missing.

Six facts the code cannot know. The rules these tests hold: an unanswered fact is
reported as NOT PROVIDED and never as zero; an answer carries its source, its
date and the project it belongs to; an answer given for one project is never
applied to another without an explicit copy; and the technical half of the table
fact is established from the whole tree while the obligation half is asked for.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox.ownerfacts import (
    FACT_CATALOGUE,
    NOT_PROVIDED,
    OwnerFacts,
    OwnerFactError,
    project_identity,
)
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
REPORT_MODULE = '''Attribute VB_Name = "modReports"
Option Explicit
Public Sub RunReport()
    gConn.Execute "SELECT SUM(LineTotal) FROM SalesLines"
End Sub
'''
SCHEMA = "CREATE TABLE SalesLines (LineTotal DECIMAL(10,2));\n"


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    (root / "Modules" / "modReports.bas").write_text(REPORT_MODULE, encoding="utf-8")
    (root / "schema.sql").write_text(SCHEMA, encoding="utf-8")
    return root


def _owner_rows(report: dict) -> list[dict]:
    rows: list[dict] = []
    for risk in report["risks"]:
        rows.extend(risk["business_impact"].get("owner") or [])
    return rows


def _row(report: dict, fact: str, subject: str = "") -> dict:
    for row in _owner_rows(report):
        if row["fact"] == fact and row["subject"] == subject:
            return row
    raise AssertionError(f"{fact}/{subject!r} is not among the questions asked")


# --- missing stays missing ---------------------------------------------------


def test_an_unanswered_fact_is_not_provided_and_never_zero(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    rows = _owner_rows(report)
    assert rows
    for row in rows:
        if row["status"] == NOT_PROVIDED:
            assert row["value"] is None, row
            assert row["source"] == ""
        assert row["value"] not in {0, "0", "", "0.0"}, row


def test_the_six_facts_are_the_ones_asked_for(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    asked = {row["fact"] for row in _owner_rows(report)}
    assert "cost_of_unavailability" in asked
    assert "hard_deadline" in asked
    assert "tolerable_downtime" in asked
    assert "screen_usage" in asked
    assert "downtime_effect" in asked
    assert "table_dependents_obligations" in asked
    assert asked <= set(FACT_CATALOGUE)


def test_the_open_questions_are_the_unanswered_ones_only(tmp_path: Path):
    root = _project(tmp_path / "proj")
    store = OwnerFacts(tmp_path / "facts.json")
    store.record(
        root,
        "cost_of_unavailability",
        "4000 EGP per hour",
        "owner email, 2026-12-21",
    )
    report = analyse_project(root, facts=store)

    assert "What does one hour of this system being unavailable cost?" not in report[
        "owner_facts_needed"
    ]
    assert any(
        "how long may this system be unavailable" in question.lower()
        for question in report["owner_facts_needed"]
    )


# --- an answer carries its provenance ---------------------------------------


def test_a_recorded_answer_appears_with_its_source_and_date(tmp_path: Path):
    root = _project(tmp_path / "proj")
    store = OwnerFacts(tmp_path / "facts.json")
    store.record(
        root,
        "cost_of_unavailability",
        "4000 EGP per hour",
        "owner email, 2026-12-21",
        recorded_at="2026-12-21T09:00:00+00:00",
    )

    report = analyse_project(root, facts=store)
    row = _row(report, "cost_of_unavailability")

    assert row["status"] == "provided"
    assert row["value"] == "4000 EGP per hour"
    assert row["source"] == "owner email, 2026-12-21"
    assert row["recorded_at"] == "2026-12-21T09:00:00+00:00"
    assert row["class"] == "commercial"
    assert str(root.resolve()) == row["project"]


def test_an_answer_without_a_source_is_refused(tmp_path: Path):
    store = OwnerFacts(tmp_path / "facts.json")
    with pytest.raises(OwnerFactError):
        store.record(tmp_path / "proj", "cost_of_unavailability", "4000", "")


def test_an_empty_value_is_refused_rather_than_stored_as_missing(tmp_path: Path):
    store = OwnerFacts(tmp_path / "facts.json")
    with pytest.raises(OwnerFactError):
        store.record(tmp_path / "proj", "cost_of_unavailability", "   ", "owner email")


# --- an answer belongs to one project ---------------------------------------


def test_an_answer_for_one_project_is_not_applied_to_another(tmp_path: Path):
    first = _project(tmp_path / "one")
    second = _project(tmp_path / "two")
    store = OwnerFacts(tmp_path / "facts.json")
    store.record(first, "tolerable_downtime", "2 hours", "owner, kickoff meeting")

    assert _row(analyse_project(first, facts=store), "tolerable_downtime")["status"] == "provided"
    assert _row(analyse_project(second, facts=store), "tolerable_downtime")["status"] == NOT_PROVIDED
    assert project_identity(first) != project_identity(second)


def test_copying_to_another_project_needs_explicit_approval(tmp_path: Path):
    first = _project(tmp_path / "one")
    second = _project(tmp_path / "two")
    store = OwnerFacts(tmp_path / "facts.json")
    store.record(first, "tolerable_downtime", "2 hours", "owner, kickoff meeting")

    with pytest.raises(OwnerFactError):
        store.copy(first, second, "tolerable_downtime")

    copied = store.copy(first, second, "tolerable_downtime", confirm=True)
    assert copied.value == "2 hours"
    assert "copied from" in copied.source
    assert _row(analyse_project(second, facts=store), "tolerable_downtime")["status"] == "provided"


def test_a_store_written_for_one_project_keeps_the_other_rows(tmp_path: Path):
    first = _project(tmp_path / "one")
    second = _project(tmp_path / "two")
    path = tmp_path / "facts.json"
    store = OwnerFacts(path)
    store.record(first, "tolerable_downtime", "2 hours", "owner")
    store.record(second, "tolerable_downtime", "30 minutes", "owner")

    document = json.loads(path.read_text(encoding="utf-8"))
    assert len(document["answers"]) == 2
    assert OwnerFacts(path).get(first, "tolerable_downtime").value == "2 hours"
    assert OwnerFacts(path).get(second, "tolerable_downtime").value == "30 minutes"


# --- technical and commercial are separate ----------------------------------


def test_the_table_fact_is_answered_by_the_tree_and_by_the_owner(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    technical = _row(report, "table_dependents_technical", "SalesLines")
    obligations = _row(report, "table_dependents_obligations", "SalesLines")

    assert technical["status"] == "provided"
    assert technical["class"] == "technical"
    assert "Modules/modReports.bas" in technical["value"]
    assert "not proof of a SQL reference" in technical["source"]

    assert obligations["status"] == NOT_PROVIDED
    assert obligations["class"] == "regulatory"
    assert obligations["value"] is None


def test_the_whole_tree_is_searched_not_only_the_affected_files(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    technical = _row(report, "table_dependents_technical", "SalesLines")
    # modDatabase.bas carries the finding; modReports.bas does not, and it is the
    # file the old search could not see.
    assert "Modules/modReports.bas" in technical["value"]


# --- the page says NOT PROVIDED ---------------------------------------------


def test_the_page_shows_not_provided_and_a_provided_answer_with_its_source(tmp_path: Path):
    root = _project(tmp_path / "proj")
    store = OwnerFacts(tmp_path / "facts.json")
    store.record(root, "tolerable_downtime", "2 hours", "owner, kickoff meeting")

    report = analyse_project(root, facts=store)
    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")

    assert "NOT PROVIDED" in html
    assert "2 hours" in html
    assert "owner, kickoff meeting" in html
