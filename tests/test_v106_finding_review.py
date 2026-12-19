"""Every finding answers the six questions, or says UNKNOWN."""

from __future__ import annotations

from pathlib import Path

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
EXTRA = '''Attribute VB_Name = "modMisc"
Option Explicit
Public Sub ReadEnv()
    gUser = Environ$("USERNAME")
End Sub
'''


def _report(tmp_path: Path) -> dict:
    root = tmp_path / "proj"
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    (root / "Modules" / "modMisc.bas").write_text(EXTRA, encoding="utf-8")
    return analyse_project(root)


def test_every_finding_answers_all_six(tmp_path: Path):
    report = _report(tmp_path)
    review = report["finding_review"]
    assert len(review) == len(report["findings"])
    for row in review:
        assert row["problem"]
        assert row["evidence"]["location"] != ""
        assert row["evidence"]["excerpt"]
        assert row["probability"]["value"] is not None
        assert row["probability"]["claim"]
        assert row["probability"]["rests_on"]
        assert row["impact"]["state"] in {"known", "UNKNOWN"}
        assert row["severity"]["value"]
        assert row["priority"]["value"]
        assert row["priority"]["justification"]


def test_a_finding_with_no_risk_says_unknown_and_gives_the_reason():
    """The contract, on a finding no rule raised: UNKNOWN, with the reason."""

    from blackbox.review import finding_review

    report = {
        "findings": [
            {
                "id": "F-9001",
                "title": "A finding no rule raised",
                "file": "Modules/modOrphan.bas",
                "line": 7,
                "severity": "low",
            }
        ],
        "compatibility": [
            {
                "id": "F-9001",
                "title": "A finding no rule raised",
                "severity": "low",
                "evidence": {
                    "file": "Modules/modOrphan.bas",
                    "line": 7,
                    "excerpt": "x = 1",
                },
            }
        ],
        "risks": [],
        "probability": {"items": []},
    }

    row = finding_review(report)[0]
    assert row["impact"]["state"] == "UNKNOWN"
    assert row["priority"]["value"] == "UNKNOWN"
    assert "no risk aggregates this finding" in row["impact"]["reason"]
    assert "no risk aggregates this finding" in row["priority"]["justification"]


def test_the_review_carries_the_scores_and_the_change_reason(tmp_path: Path):
    report = _report(tmp_path)
    for row in report["finding_review"]:
        scores = row["scores"]
        assert scores["current"] is not None
        assert scores["probability"] is not None
        assert scores["confidence"] is not None
        assert scores["proposed"] is not None
        assert scores["change"] in {"rose", "fell", "unchanged", "unknown"}
        assert scores["change_reason"]


def test_the_counts_of_unchanged_raised_and_lowered_are_reported(tmp_path: Path):
    report = _report(tmp_path)
    summary = report["probability"]["summary"]
    assert summary["rose"] + summary["fell"] + summary["unchanged"] + summary[
        "could_not_estimate"
    ] == summary["findings"]
