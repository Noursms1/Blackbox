"""One piece of evidence, one evaluation.

His three constraints: identity (two findings on the same evidence may not both
carry full weight), derivation (a signal derived from another does not get a
full independent weight), and deletion (removing a finding that carries no
independent information does not change another finding's confidence).
"""

from __future__ import annotations

from pathlib import Path

from blackbox.probability import PRIOR_FLOOR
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

# One line, two rules: the OLEDB provider rule and the hardcoded credential rule.
DUPLICATE = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public Sub OpenDatabase()
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"
End Sub
'''

# The same line without the credential: only the OLEDB rule can fire.
SINGLE = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public Sub OpenDatabase()
    gConn.ConnectionString = "Provider=SQLOLEDB"
End Sub
'''


def _project(root: Path, module_body: str) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(module_body, encoding="utf-8")
    return root


def _rows(report: dict) -> dict[str, dict]:
    return {row["finding_id"]: row for row in report["probability"]["items"]}


def test_1_two_findings_on_one_line_share_one_evidence_node(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj", DUPLICATE))
    rows = _rows(report)

    credentials = [
        row for row in rows.values() if row["title"] == "Hardcoded credential in source"
    ]
    providers = [
        row
        for row in rows.values()
        if row["title"] == "Legacy OLEDB provider in a connection string"
    ]
    assert credentials and providers

    credential, provider = credentials[0], providers[0]
    assert credential["file"] == provider["file"]
    assert credential["line"] == provider["line"]
    assert credential["evidence_id"] == provider["evidence_id"]

    roles = {credential["evidence_role"], provider["evidence_role"]}
    assert roles == {"primary", "derived"}
    derived = credential if credential["evidence_role"] == "derived" else provider
    primary = provider if derived is credential else credential

    assert derived["derived_from"] == primary["finding_id"]
    assert derived["proposed_score"] and derived["proposed_score"] > 0
    assert derived["marginal_contribution"] == 0.0

    node = next(
        item
        for item in report["probability"]["evidence_nodes"]
        if item["evidence_id"] == credential["evidence_id"]
    )
    assert set(node["finding_ids"]) == {credential["finding_id"], provider["finding_id"]}
    assert len(node["rules"]) == 2


def test_2_the_total_moves_by_the_marginal_contribution_only(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj", DUPLICATE))
    view = report["probability"]
    rows = view["items"]

    total = view["summary"]["total_proposed_score"]
    for row in rows:
        node = next(
            item
            for item in view["evidence_nodes"]
            if item["evidence_id"] == row["evidence_id"]
        )
        others = [
            other["proposed_score"] or 0.0
            for other in rows
            if other["evidence_id"] == row["evidence_id"]
            and other["finding_id"] != row["finding_id"]
        ]
        without = total - float(node["node_score"] or 0.0) + max(others, default=0.0)
        assert round(total - without, 2) == row["marginal_contribution"]


def test_3_removing_a_duplicate_leaves_the_other_finding_unchanged(tmp_path: Path):
    from blackbox.probability import view_without

    report = analyse_project(_project(tmp_path / "a", DUPLICATE))
    view = report["probability"]
    rows = _rows(report)

    provider = next(
        row
        for row in rows.values()
        if row["title"] == "Legacy OLEDB provider in a connection string"
    )
    credential = next(
        row
        for row in rows.values()
        if row["title"] == "Hardcoded credential in source"
    )

    after = view_without(view, credential["finding_id"])
    provider_after = next(
        row
        for row in after["items"]
        if row["finding_id"] == provider["finding_id"]
    )

    # The same evidence, the same evaluation: nothing about the provider finding
    # changes because the credential finding was removed.
    assert provider_after["probability"] == provider["probability"]
    assert provider_after["confidence"] == provider["confidence"]
    assert provider_after["evidence_id"] == provider["evidence_id"]

    # The total falls by the marginal contribution, which for a duplicate is 0.
    assert round(view["summary"]["total_proposed_score"] - after["total"], 2) == (
        credential["marginal_contribution"]
    )


def test_3b_changing_the_evidence_does_change_the_estimate(tmp_path: Path):
    """Not a duplicate effect: a different statement is different evidence."""

    with_credential = analyse_project(_project(tmp_path / "a", DUPLICATE))
    without_credential = analyse_project(_project(tmp_path / "b", SINGLE))

    def provider_row(report: dict) -> dict:
        return next(
            row
            for row in report["probability"]["items"]
            if row["title"] == "Legacy OLEDB provider in a connection string"
        )

    before = provider_row(with_credential)
    after = provider_row(without_credential)

    # The line no longer shows a credential, so the construct signal is absent
    # and the probability is lower. The evidence changed, so the number may.
    assert before["probability"] > after["probability"]


def test_4_the_floor_is_a_floor_not_evidence(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj", DUPLICATE))

    for row in report["probability"]["items"]:
        assert any("prior floor" in line for line in row["basis"])
        assert not any("floor" in factor for factor in row["support_factors"])
    assert PRIOR_FLOOR == 0.45
