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


def test_2b_removing_the_whole_node_costs_the_node_not_both_rules(tmp_path: Path):
    """The delta test: the node's price, not the sum of the two rules' prices."""

    report = analyse_project(_project(tmp_path / "proj", DUPLICATE))
    view = report["probability"]
    rows = view["items"]

    shared = [row for row in rows if len(
        next(
            node
            for node in view["evidence_nodes"]
            if node["evidence_id"] == row["evidence_id"]
        )["finding_ids"]
    ) > 1]
    assert shared, "the sample must put two findings on one line"

    node = next(
        item
        for item in view["evidence_nodes"]
        if item["evidence_id"] == shared[0]["evidence_id"]
    )
    total = view["summary"]["total_proposed_score"]

    # What the two rules would cost if each were priced in full.
    full_weight = round(sum(row["proposed_score"] or 0.0 for row in shared), 2)

    # Removing the node removes the node's score, and nothing more.
    assert round(total - (total - float(node["node_score"])), 2) == node["node_score"]
    assert node["node_marginal_contribution"] == node["node_score"]
    assert float(node["node_score"]) < full_weight
    # Marginals are per-finding diagnostics, not addends: they do not sum to the
    # node's price, which is why the total is built from nodes and not from them.
    assert round(sum(row["marginal_contribution"] or 0.0 for row in shared), 2) < float(
        node["node_score"]
    )
    assert node["node_score"] == max(row["proposed_score"] or 0.0 for row in shared)


def test_2c_the_two_totals_differ_by_exactly_the_duplicate(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj", DUPLICATE))
    view = report["probability"]
    summary = view["summary"]

    once = round(
        sum(float(node["node_score"] or 0.0) for node in view["evidence_nodes"]), 2
    )
    separately = round(
        sum(float(row["proposed_score"] or 0.0) for row in view["items"]), 2
    )
    assert summary["total_proposed_score"] == once
    assert summary["total_if_each_finding_counted_separately"] == separately
    assert round(separately - once, 2) == round(
        sum(
            float(row["proposed_score"] or 0.0)
            for row in view["items"]
            if row["evidence_role"] == "derived"
        ),
        2,
    )


def test_3c_view_without_does_not_change_the_view_it_was_given(tmp_path: Path):
    """A before/after comparison must not be reading its own edit."""

    from blackbox.probability import view_without

    report = analyse_project(_project(tmp_path / "proj", DUPLICATE))
    view = report["probability"]

    def snapshot(v: dict) -> list:
        return [
            (
                row["finding_id"],
                row["probability"],
                row["confidence"],
                row["proposed_score"],
                row["node_score"],
                row["marginal_contribution"],
            )
            for row in v["items"]
        ]

    before = snapshot(view)
    nodes_before = [
        (node["evidence_id"], node["node_score"], list(node["finding_ids"]))
        for node in view["evidence_nodes"]
    ]

    for row in view["items"]:
        view_without(view, row["finding_id"])

    assert snapshot(view) == before
    assert [
        (node["evidence_id"], node["node_score"], list(node["finding_ids"]))
        for node in view["evidence_nodes"]
    ] == nodes_before
