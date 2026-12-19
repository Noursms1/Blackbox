"""The four regressions he asked to keep, each named as he named it."""

from __future__ import annotations

from pathlib import Path

from blackbox.probability import BASE, CEILING, estimate
from blackbox.scanner import analyse_project
from blackbox.statements import logical_statement

BODY = '''Attribute VB_Name = "modProducts"
Option Explicit
Public Sub Save()
    sqlText = "INSERT INTO Products(Code) VALUES('" & _
              txtCode.Text & "')"
    RunQuery sqlText
End Sub
'''

PARAMETER_BODY = '''Attribute VB_Name = "modProducts"
Option Explicit
Public Sub Save(ByVal code As String)
    sqlText = "INSERT INTO Products(Code) VALUES('" & code & "')"
    RunQuery sqlText
End Sub
'''

VBP = 'Type=Exe\nForm=Forms\\frmMain.frm\nStartup="frmMain"\n'
FRM = """VERSION 5.00
Begin VB.Form frmMain
End
Attribute VB_Name = "frmMain"
Option Explicit
Private Sub Form_Load()
    Save
End Sub
"""


def _project(root: Path, body: str = BODY) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modProducts.bas").write_text(body, encoding="utf-8")
    return root


def _row(body: str, occurrences: list[dict], cited: int = 4) -> dict:
    return estimate(
        finding={"id": "F-0001"},
        severity_value=5,
        detector_confidence=0.8,
        excerpt=body.splitlines()[cited - 1],
        file="Modules/modProducts.bas",
        line=cited,
        statement=logical_statement(body, cited),
        path=["Forms/frmMain.frm", "Modules/modProducts.bas"],
        occurrences=occurrences,
        method_note="test",
    )


def _occurrences(count: int, *, screens: int = 1, procedures: int = 1) -> list[dict]:
    return [
        {
            "file": f"Modules/mod{index}.bas",
            "line": 4,
            "screen": f"Forms/frm{index % screens}.frm",
            "procedure": f"Save{index % procedures}",
            "shape": 'sqlText = "<str>" & <control>',
        }
        for index in range(count)
    ]


def test_1_rename_invariance(tmp_path: Path):
    """Renaming the project and its files changes no context or score."""

    import shutil

    original = _project(tmp_path / "original")
    renamed = tmp_path / "renamed"
    shutil.copytree(original, renamed)

    renames = {}
    for index, path in enumerate(sorted(renamed.rglob("*"))):
        if path.is_file():
            renames[path] = path.with_name(f"r{index}_{path.name}")
    vbp = renamed / "Inventory.vbp"
    text = vbp.read_text(encoding="utf-8")
    for old, new in renames.items():
        text = text.replace(old.name, new.name)
    for old, new in renames.items():
        old.rename(new)
    renames[vbp].write_text(text, encoding="utf-8")

    before = analyse_project(original)["probability"]["items"]
    after = analyse_project(renamed)["probability"]["items"]

    assert len(before) == len(after)
    for first, second in zip(before, after):
        assert first["context_partition"] == second["context_partition"]
        assert first["context_count"] == second["context_count"]
        assert first["independence_score"] == second["independence_score"]
        assert first["confidence"] == second["confidence"]
        assert first["probability"] == second["probability"]
    assert before[0]["file"] != after[0]["file"]


def test_2_context_independence():
    """Seven occurrences in one context are not seven independent contexts."""

    one_context = _row(BODY, _occurrences(7))
    seven_contexts = _row(BODY, _occurrences(7, screens=7, procedures=7))

    assert one_context["context_count"] == 1
    assert seven_contexts["context_count"] == 7
    assert one_context["probability"] < seven_contexts["probability"]
    assert one_context["confidence"] < seven_contexts["confidence"]


def test_3_evidence_sensitivity():
    """Matching context profiles may still give different scores."""

    control = _row(BODY, _occurrences(3, screens=3, procedures=3))
    parameter = _row(PARAMETER_BODY, _occurrences(3, screens=3, procedures=3))

    assert control["context_count"] == parameter["context_count"]
    assert control["independence_score"] == parameter["independence_score"]
    assert control["probability"] != parameter["probability"]


def test_4_no_premature_saturation():
    """Nothing reaches the ceiling before every component is counted."""

    without_contexts = _row(BODY, _occurrences(1))
    with_contexts = _row(BODY, _occurrences(7, screens=7, procedures=7))

    assert without_contexts["probability"] < CEILING
    assert without_contexts["probability"] == round(BASE + 0.30 + 0.12, 2)
    assert with_contexts["probability"] == CEILING


def test_removing_a_duplicate_representation_does_not_lower_confidence():
    """His acceptance criterion for the double-counting review."""

    cited = {
        "file": "Modules/modProducts.bas",
        "line": 4,
        "screen": "Forms/frmMain.frm",
        "procedure": "Save",
        "shape": 'sqlText = "<str>" & <control>',
    }
    other = dict(cited, file="Modules/modStock.bas", line=9, procedure="Issue")

    once = _row(BODY, [cited, other])
    # The same occurrence counted twice: the duplicate adds no information.
    duplicated = _row(BODY, [cited, other, dict(cited)])

    assert duplicated["confidence"] == once["confidence"]
    assert duplicated["probability"] == once["probability"]
    assert duplicated["context_count"] == once["context_count"]


def test_the_cited_context_is_not_counted_as_independent_evidence():
    cited = {
        "file": "Modules/modProducts.bas",
        "line": 4,
        "screen": "Forms/frmMain.frm",
        "procedure": "Save",
        "shape": 'sqlText = "<str>" & <control>',
    }
    same_context = dict(cited, file="Modules/modStock.bas", line=9)

    row = _row(BODY, [cited, same_context])

    assert row["context_count"] == 1
    assert row["further_contexts"] == 0
    assert row["independence_score"] == 0.0
    assert "1 further independent context" not in " ".join(row["basis"])


def test_a_placeholder_is_one_reading_of_one_line_not_two_weights():
    credential_body = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public Sub OpenDatabase()
    gConn.ConnectionString = "Provider=SQLOLEDB;Password=changeme"
End Sub
'''
    row = _row(credential_body, [
        {
            "file": "Modules/modProducts.bas",
            "line": 4,
            "screen": "Forms/frmMain.frm",
            "procedure": "OpenDatabase",
            "shape": 'gConn.ConnectionString = "<str>"',
        }
    ], cited=4)

    working = next(line for line in row["basis"] if line.startswith("working"))
    # One line, one reading: the placeholder holds the construct weight at zero
    # instead of the two weights being added together.
    assert "+0.30" not in working
    assert "-0.25" in working
