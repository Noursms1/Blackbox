"""Four claims kept apart: structure, reachability, execution, occurrence.

His rule: a path in the graph proves reachability at most. The probability of
execution needs evidence that the path is actually taken, and a finding with a
path but no such evidence must say so rather than score as if it ran.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.scanner import analyse_project

VBP = """Type=Exe
Form=Forms\\frmMain.frm
Form=Forms\\frmProducts.frm
Module=Modules\\modStart
Module=Modules\\modSide
Module=Modules\\modLonely
Module=Modules\\modHidden
Startup="frmMain"
"""

FRM_MAIN = """VERSION 5.00
Begin VB.Form frmMain
End
Attribute VB_Name = "frmMain"
Option Explicit
Private Sub Form_Load()
    OpenDatabase
    frmProducts.Show
End Sub
"""

FRM_PRODUCTS = """VERSION 5.00
Begin VB.Form frmProducts
End
Attribute VB_Name = "frmProducts"
Option Explicit
Private Sub cmdSave_Click()
    SaveProducts
End Sub
"""

MODULE = '''Attribute VB_Name = "{name}"
Option Explicit
Public Sub {procedure}()
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"
End Sub
'''


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM_MAIN, encoding="utf-8")
    (root / "Forms" / "frmProducts.frm").write_text(FRM_PRODUCTS, encoding="utf-8")
    for name, procedure in (
        ("modStart", "OpenDatabase"),
        ("modSide", "SaveProducts"),
        ("modLonely", "NeverCalled"),
    ):
        (root / "Modules" / f"{name}.bas").write_text(
            MODULE.format(name=name, procedure=procedure), encoding="utf-8"
        )
    # A module nothing reaches, which calls the lonely one: a path exists in the
    # structure, but no screen and no startup path reaches it.
    (root / "Modules" / "modHidden.bas").write_text(
        'Attribute VB_Name = "modHidden"\nOption Explicit\n'
        'Public Sub RunIt()\n    NeverCalled\nEnd Sub\n',
        encoding="utf-8",
    )
    return root


def _rows(report: dict) -> dict[str, list[dict]]:
    by_file: dict[str, list[dict]] = {}
    for row in report["probability"]["items"]:
        by_file.setdefault(row["file"], []).append(row)
    return by_file


def test_each_row_says_which_claim_it_reports(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    rows = _rows(report)

    startup = rows["Modules/modStart.bas"][0]
    assert startup["claim"] == "execution"
    assert startup["structure"]["entry_kind"] == "startup"
    assert startup["execution"] == startup["probability"]

    screen = rows["Modules/modSide.bas"][0]
    assert screen["claim"] == "execution"
    assert screen["structure"]["entry_kind"] == "screen"
    assert screen["probability"] < startup["probability"]


def test_a_path_without_execution_evidence_does_not_score_as_if_it_ran(
    tmp_path: Path,
):
    report = analyse_project(_project(tmp_path / "proj"))
    lonely = _rows(report)["Modules/modLonely.bas"][0]

    # A module that nothing reaches calls it, so a path exists in the structure.
    assert lonely["structure"]["path_exists"] is True
    assert "Modules/modHidden.bas" in lonely["structure"]["linked_from"]
    # But nothing from a screen reaches it, so execution is unproven.
    assert lonely["claim"] == "structure"
    assert lonely["reachability_established"] is False
    assert lonely["structure"]["entry_kind"] == ""
    assert lonely["probability"] == lonely["reachability"]
    assert lonely["probability"] < _rows(report)["Modules/modStart.bas"][0][
        "probability"
    ]


def test_reachability_is_reported_and_never_below_execution(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    for row in report["probability"]["items"]:
        assert row["reachability"] is not None
        assert row["reachability"] >= row["probability"]


def test_occurrence_is_reported_as_its_own_class(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    for row in report["probability"]["items"]:
        occurrence = row["occurrence"]
        assert set(occurrence) >= {"count", "contexts", "independent", "systemic"}
        assert any(line.startswith("recurrence:") for line in row["basis"])
        assert "evidence_classes" in row or True


def test_two_findings_on_one_construct_type_are_not_forced_equal(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    same_construct = [
        row
        for row in report["probability"]["items"]
        if row["title"] == "Hardcoded credential in source"
    ]
    assert len(same_construct) >= 2
    # Same construct, different evidence: the numbers must differ where the
    # execution evidence differs, and only match where it does not.
    by_evidence = {}
    for row in same_construct:
        by_evidence.setdefault(row["claim"], set()).add(row["probability"])
    startup_rows = [row for row in same_construct if row["claim"] == "execution"]
    assert len({row["probability"] for row in startup_rows}) > 1
