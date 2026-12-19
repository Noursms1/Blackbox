"""Item 5: a probability estimate per finding, with no band moved."""

from __future__ import annotations

from pathlib import Path

from blackbox.probability import estimate
from blackbox.register import priority_band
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


def test_every_finding_appears_once_in_the_table(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    table = report["probability"]["items"]

    ids = [row["finding_id"] for row in table]
    assert sorted(ids) == sorted(finding["id"] for finding in report["findings"])
    assert len(ids) == len(set(ids))
    for row in table:
        assert row["current_score"] is not None
        assert row["change"] in {"rose", "fell", "unchanged", "unknown"}
        assert row["change_reason"]
        assert row["basis"]


def test_no_band_moves_and_severity_is_untouched(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    summary = report["probability"]["summary"]

    assert summary["severity_changed"] == 0
    assert summary["bands_changed"] == 0

    for risk in report["risks"]:
        expected = priority_band(
            severity=risk["severity"],
            likelihood=risk["likelihood"],
            category=risk["category"],
            impact_level=risk["impact"],
        )
        assert risk["priority"] == expected

    by_id = {finding["id"]: finding for finding in report["findings"]}
    for row in report["probability"]["items"]:
        assert row["severity"] == by_id[row["finding_id"]]["severity"]


def test_probability_alone_never_reaches_critical(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    high_probability = [
        row
        for row in report["probability"]["items"]
        if row["probability"] is not None and row["probability"] >= 0.85
    ]
    assert high_probability

    compatibility = next(
        risk for risk in report["risks"] if risk["category"] == "compatibility"
    )
    assert compatibility["priority"] == "high"


def test_absent_evidence_is_unknown_not_low():
    row = estimate(
        finding={"id": "F-0001"},
        severity_value=5,
        detector_confidence=0.8,
        excerpt="",
        file="Modules/a.bas",
        line=1,
        statement=None,
        path=["Forms/frmMain.frm", "Modules/a.bas"],
        occurrences=[{"file": "Modules/a.bas", "line": 1, "screen": "", "procedure": ""}],
        method_note="test",
    )

    assert row["probability"] is None
    assert row["status"] == "unknown"
    assert row["change"] == "unknown"
    assert "not evidence that the problem is unlikely" in row["change_reason"]
    assert row["confidence"] == 0.0


def test_the_same_title_with_different_evidence_gets_different_estimates():
    strong = estimate(
        finding={"id": "F-0001"},
        severity_value=5,
        detector_confidence=0.6,
        excerpt='gConn.ConnectionString = "Provider=SQLOLEDB;Password=store123"',
        file="Modules/modDatabase.bas",
        line=12,
        statement=None,
        path=["Forms/frmMain.frm", "Modules/modDatabase.bas"],
        occurrences=[
            {"file": "Modules/modDatabase.bas", "line": 12, "screen": "Forms/frmMain.frm", "procedure": "OpenDatabase"},
            {"file": "Modules/b.bas", "line": 3, "screen": "Forms/frmMain.frm", "procedure": "Other"},
            {"file": "Modules/c.bas", "line": 9, "screen": "Forms/frmOther.frm", "procedure": "Third"},
        ],
        method_note="test",
    )
    weak = estimate(
        finding={"id": "F-0002"},
        severity_value=5,
        detector_confidence=0.6,
        excerpt="Dim rs As ADODB.Recordset",
        file="Modules/orphan.bas",
        line=4,
        statement=None,
        path=None,
        occurrences=[{"file": "Modules/orphan.bas", "line": 4, "screen": "", "procedure": "Unused"}],
        method_note="test",
    )

    assert strong["probability"] > weak["probability"]


def test_probability_and_confidence_are_separate_numbers():
    row = estimate(
        finding={"id": "F-0001"},
        severity_value=5,
        detector_confidence=0.5,
        excerpt='gConn.ConnectionString = "Provider=SQLOLEDB;Password=store123"',
        file="Modules/modDatabase.bas",
        line=12,
        statement=None,
        path=None,
        occurrences=[{"file": "Modules/modDatabase.bas", "line": 12, "screen": "", "procedure": "OpenDatabase"}],
        method_note="test",
    )

    # The line shows the problem itself, so the estimate is high; nothing shows
    # it is reachable or repeated, so the estimate is worth less than it reads.
    assert row["probability"] == 0.75
    assert row["confidence"] < row["probability"]


def test_a_placeholder_value_lowers_the_estimate_and_says_so():
    row = estimate(
        finding={"id": "F-0001"},
        severity_value=5,
        detector_confidence=0.5,
        excerpt='gConn.ConnectionString = "Provider=SQLOLEDB;Password=changeme"',
        file="Modules/modDatabase.bas",
        line=12,
        statement=None,
        path=["Forms/frmMain.frm", "Modules/modDatabase.bas"],
        occurrences=[{"file": "Modules/modDatabase.bas", "line": 12, "screen": "", "procedure": "OpenDatabase"}],
        method_note="test",
    )

    assert row["probability"] == 0.32
    assert any("placeholder" in line for line in row["basis"])


def test_the_report_shows_the_table_counts_and_examples(tmp_path: Path):
    from blackbox.reports import write_html

    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")

    assert "Probability estimate per finding" in html
    for header in (
        "Current score",
        "Probability",
        "Confidence in the estimate",
        "Proposed score",
        "Basis of the estimate",
        "Why the score moves",
    ):
        assert header in html
    for row in report["probability"]["items"]:
        assert row["change_reason"][:40] in html
    assert "could not be estimated" in html
    assert "Severity changed: 0" in html
    assert "Priority bands changed: 0" in html
    assert "Worked examples" in html


def test_every_row_starts_from_a_real_score(tmp_path: Path):
    """A finding that belongs to a risk is scored with that risk's confidence."""

    report = analyse_project(_project(tmp_path / "proj"))
    risks = {risk["id"]: risk for risk in report["risks"]}
    by_id = {finding["id"]: finding for finding in report["findings"]}

    for row in report["probability"]["items"]:
        assert row["current_score"] > 0, row["finding_id"]
        finding = by_id[row["finding_id"]]
        if not finding["risk_ids"]:
            continue
        if finding.get("source") != "risk evidence":
            # Compatibility findings are scored by the ledger's own formula.
            continue
        risk = risks[finding["risk_ids"][0]]
        expected = round(
            row["severity_value"]
            * row["exposure"]
            * row["centrality"]
            * float(risk["confidence"]),
            2,
        )
        assert row["current_score"] == expected, row["finding_id"]


def test_the_reason_is_technical_and_not_the_basis_restated(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))

    for row in report["probability"]["items"]:
        reason = row["change_reason"]
        assert "because" in reason
        # Not an arithmetic comparison of the two numbers.
        assert "is lower than" not in reason
        assert "is higher than" not in reason
        # The basis carries the locations; the reason carries the consequence.
        assert any(":".join([row["file"], str(row["line"])]) in line for line in row["basis"])
        assert row["file"] not in reason or "execution path" in reason
        if row["change"] == "fell":
            assert "assumed more than the cited evidence supports" in reason
        if row["change"] == "rose":
            assert "did not account for" in reason
