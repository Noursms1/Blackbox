"""The justification line says which of the four conditions is inferred.

Critical is met by four conditions, one of which is the business impact. That
level is never attested: it is inferred from what the analysis read, and
conditional where it rests on owner facts nobody has supplied. The line used to
read "business impact high" and, on a critical band, "all four hold", which
presented an inference as a fact at the exact place a reader decides whether to
act.

The band is not changed by this. Only the sentence says what the level rests on,
and these tests hold it in both directions: the level never appears without its
source state, and a critical band says the impact is inferred rather than
attested.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.register import justification
from blackbox.scanner import analyse_project

MOD = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public Sub OpenDatabase()
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"
End Sub
'''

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


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Inventory.vbp").write_text(
        'Type=Exe\nForm=Forms\\frmMain.frm\nStartup="frmMain"\n', encoding="utf-8"
    )
    return root


def _expected_phrase(risk: dict) -> str:
    impact = risk["business_impact"]
    if impact["level_status"] == "conditional":
        return (
            f"business impact {impact['level']} "
            "(inferred, conditional on owner facts not supplied)"
        )
    return f"business impact {impact['level']} ({impact['level_status']})"


def test_no_line_prints_the_impact_level_without_its_source_state(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    assert report["risks"]
    for risk in report["risks"]:
        line = risk["justification"]
        impact = risk["business_impact"]
        assert _expected_phrase(risk) in line, line
        # The old form, which presented the level as settled.
        assert f"business impact {impact['level']}," not in line, line


def test_a_critical_band_says_the_impact_is_inferred_and_conditional(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    critical = [risk for risk in report["risks"] if risk["priority"] == "critical"]
    assert critical, "the fixture no longer produces a critical band"
    for risk in critical:
        assert risk["business_impact"]["level_status"] == "conditional"
        line = risk["justification"]
        assert "critical needs all four conditions" in line
        assert "inferred" in line
        assert "conditional on owner facts not supplied" in line
        assert "inferred rather than attested" in line


def test_the_unit_says_which_condition_is_the_inferred_one():
    conditional = justification(
        priority="critical",
        severity="high",
        likelihood="confirmed",
        category="secret",
        impact_level="high",
        finding_count=2,
        impact_status="conditional",
    )
    assert "business impact high (inferred, conditional on owner facts not supplied)" in conditional
    assert "inferred rather than attested" in conditional

    inferred = justification(
        priority="high",
        severity="high",
        likelihood="likely",
        category="security",
        impact_level="high",
        finding_count=2,
        impact_status="inferred",
    )
    assert "business impact high (inferred)" in inferred
    assert "critical needs all four conditions" not in inferred

    # A caller that passes no status keeps the old sentence rather than a claim
    # it cannot make.
    bare = justification(
        priority="high",
        severity="high",
        likelihood="likely",
        category="security",
        impact_level="high",
        finding_count=1,
    )
    assert "business impact high," in bare
