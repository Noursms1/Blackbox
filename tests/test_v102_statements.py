"""The statement, not the line: one construct, one estimate.

His acceptance tests:
1. the same multi-line INSERT gives the same result whichever line was cited;
2. two different statements are not merged because they share words;
3. line numbers and evidence references stay correct;
4. nothing regresses;
5. F-0018 and F-0019 differ only because of the cited line, and that cause is gone.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.probability import estimate
from blackbox.scanner import analyse_project
from blackbox.statements import logical_statement

MULTI = '''Attribute VB_Name = "modProducts"
Option Explicit
Public Sub Save()
    sqlText = "INSERT INTO Products(ProductCode,ProductName) VALUES('" & _
              txtCode.Text & "','" & txtName.Text & "')"
    RunQuery sqlText
    other = "SELECT * FROM Products"
End Sub
'''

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
    Save
End Sub
"""


def _row(body: str, cited: int) -> dict:
    statement = logical_statement(body, cited)
    lines = body.splitlines()
    return estimate(
        finding={"id": "F-0001"},
        severity_value=5,
        detector_confidence=0.8,
        excerpt=lines[cited - 1],
        file="Modules/modProducts.bas",
        line=cited,
        statement=statement,
        path=["Forms/frmMain.frm", "Modules/modProducts.bas"],
        occurrences=[
            {"file": "Modules/modProducts.bas", "line": 4, "screen": "Forms/frmMain.frm", "procedure": "Save"},
            {"file": "Modules/modProducts.bas", "line": 5, "screen": "Forms/frmMain.frm", "procedure": "Save"},
        ],
        method_note="test",
    )


def test_1_the_same_statement_gives_the_same_result_from_either_line():
    from_first = _row(MULTI, 4)
    from_second = _row(MULTI, 5)

    assert from_first["probability"] == from_second["probability"]
    assert from_first["change"] == from_second["change"]


def test_2_two_statements_are_not_merged_because_they_share_words():
    statement = logical_statement(MULTI, 4)

    assert statement.start == 4
    assert statement.end == 5
    assert "INSERT INTO Products" in statement.text
    # The separate SELECT on line 7 is not part of this statement.
    assert "SELECT * FROM Products" not in statement.text


def test_3_line_numbers_and_evidence_references_stay_correct(tmp_path: Path):
    statement = logical_statement(MULTI, 5)
    assert (statement.start, statement.end) == (4, 5)
    assert statement.lines == [4, 5]
    assert statement.line_texts[0].strip().endswith("_")

    project = tmp_path / "proj"
    (project / "Modules").mkdir(parents=True)
    (project / "Forms").mkdir(parents=True)
    (project / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (project / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (project / "Modules" / "modProducts.bas").write_text(MULTI, encoding="utf-8")

    report = analyse_project(project)
    for row in report["probability"]["items"]:
        assert row["line"]
        cited = f"cited line {row['file']}:{row['line']}"
        assert any(cited in line for line in row["basis"])


def test_5_a_construct_on_the_continuation_line_counts_the_same():
    """F-0018 and F-0019: same construct, cited on different lines."""

    first_line = _row(MULTI, 4)  # the concatenation is on line 5
    second_line = _row(MULTI, 5)

    assert first_line["probability"] == second_line["probability"]
    assert any(
        "not on the cited line" in line for line in first_line["basis"]
    )


def test_5b_a_real_difference_still_produces_a_different_number():
    """Equality is never forced: an unreachable statement stays lower."""

    reachable = _row(MULTI, 4)
    statement = logical_statement(MULTI, 4)
    unreachable = estimate(
        finding={"id": "F-0002"},
        severity_value=5,
        detector_confidence=0.8,
        excerpt=MULTI.splitlines()[3],
        file="Modules/modProducts.bas",
        line=4,
        statement=statement,
        path=None,
        occurrences=[{"file": "Modules/modProducts.bas", "line": 4, "screen": "Forms/frmMain.frm", "procedure": "Save"}],
        method_note="test",
    )

    assert unreachable["probability"] < reachable["probability"]
    assert any("reachability is unproven" in line.lower() for line in unreachable["basis"])
    assert unreachable["confidence"] < reachable["confidence"]


def test_a_statement_inside_parentheses_is_joined_too():
    body = "x = CallThing(a, b,\n  c)\ny = 1\n"
    statement = logical_statement(body, 1)

    assert statement.start == 1
    assert statement.end == 2
    assert "c)" in statement.text


def _row_with(occurrences: list[dict], cited: int = 4) -> dict:
    statement = logical_statement(MULTI, cited)
    return estimate(
        finding={"id": "F-0001"},
        severity_value=5,
        detector_confidence=0.8,
        excerpt=MULTI.splitlines()[cited - 1],
        file="Modules/modProducts.bas",
        line=cited,
        statement=statement,
        path=["Forms/frmMain.frm", "Modules/modProducts.bas"],
        occurrences=occurrences,
        method_note="test",
    )


def test_7_in_one_file_is_not_the_same_as_7_across_seven_files():
    one_file = [
        {"file": "Modules/modProducts.bas", "line": number, "screen": "Forms/frmMain.frm", "procedure": "Save"}
        for number in (4, 5, 9, 12, 15, 18, 21)
    ]
    seven_files = [
        {
            "file": f"Modules/mod{index}.bas",
            "line": 4,
            "screen": f"Forms/frm{index}.frm",
            "procedure": "Save",
        }
        for index in range(7)
    ]

    same_context = _row_with(one_file)
    spread = _row_with(seven_files)

    assert spread["probability"] > same_context["probability"]
    assert same_context["probability"] == 0.87  # 0.45 + 0.30 + 0.12 + 0.00
    assert spread["probability"] == 0.95  # 0.45 + 0.30 + 0.12 + 0.08
    assert same_context["confidence"] < spread["confidence"]
    assert any("one context" in line for line in same_context["basis"])
    assert any("1 distinct context" in line for line in same_context["basis"])
    assert any("7 distinct context" in line for line in spread["basis"])


def test_the_same_raw_count_with_more_contexts_cannot_score_the_same():
    """His assertion: same count, different diversity, different confidence."""

    one_context = [
        {"file": "Modules/a.bas", "line": n, "screen": "Forms/frmMain.frm", "procedure": "Save", "shape": "s"}
        for n in range(1, 8)
    ]
    three_contexts = [
        {"file": "Modules/a.bas", "line": 1, "screen": "Forms/frmMain.frm", "procedure": "Save", "shape": "s"},
        {"file": "Modules/b.bas", "line": 1, "screen": "Forms/frmStock.frm", "procedure": "Issue", "shape": "s"},
        {"file": "Modules/c.bas", "line": 1, "screen": "Forms/frmReports.frm", "procedure": "Build", "shape": "s"},
    ] + [
        {"file": "Modules/a.bas", "line": n, "screen": "Forms/frmMain.frm", "procedure": "Save", "shape": "s"}
        for n in range(2, 6)
    ]

    same = _row_with(one_context)
    spread = _row_with(three_contexts)

    assert len(one_context) == len(three_contexts)
    assert spread["probability"] != same["probability"]
    assert spread["confidence"] != same["confidence"]


def test_repeats_in_different_procedures_of_one_file_add_a_little():
    two_procedures = [
        {"file": "Modules/modProducts.bas", "line": 4, "screen": "Forms/frmMain.frm", "procedure": "Save"},
        {"file": "Modules/modProducts.bas", "line": 12, "screen": "Forms/frmMain.frm", "procedure": "Update"},
    ]
    one_procedure = [
        {"file": "Modules/modProducts.bas", "line": 4, "screen": "Forms/frmMain.frm", "procedure": "Save"},
        {"file": "Modules/modProducts.bas", "line": 5, "screen": "Forms/frmMain.frm", "procedure": "Save"},
    ]

    # The procedure is part of the context: two procedures are two contexts,
    # worth the smallest step, while two lines in one procedure add nothing.
    assert _row_with(two_procedures)["probability"] == 0.92
    assert _row_with(one_procedure)["probability"] == 0.87


def test_renaming_the_files_changes_nothing():
    """His anti-gaming guard: same paths, screens and constructs, new names."""

    original = [
        {
            "file": f"Modules/mod{index}.bas",
            "line": 10 + index,
            "screen": f"Forms/frm{index}.frm",
            "procedure": "Save",
            "shape": 'sqlText = "<str>" & <control>',
        }
        for index in range(7)
    ]
    renamed = [
        dict(item, file=f"Modules/renamed_{index}.bas") for index, item in enumerate(original)
    ]

    before = _row_with(original)
    after = _row_with(renamed)

    assert before["confidence"] == after["confidence"]
    assert before["probability"] == after["probability"]
    assert before["change"] == after["change"]


def test_the_basis_names_the_dimensions_that_differ_and_those_that_do_not():
    same_context = [
        {
            "file": f"Modules/mod{index}.bas",
            "line": 4,
            "screen": "Forms/frmMain.frm",
            "procedure": "Save",
            "shape": 'sqlText = "<str>" & <control>',
        }
        for index in range(7)
    ]
    row = _row_with(same_context)
    line = next(item for item in row["basis"] if item.startswith("recurrence"))

    assert "7 occurrences in 1 distinct context" in line
    assert "Does not differ" in line
    assert "construct shape" in line


def _write_project(root: Path, module_names: list[str], form_names: list[str]) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    vbp = ["Type=Exe", 'Startup="frmMain"']
    for form in form_names:
        vbp.append(f"Form=Forms\\{form}.frm")
    for module in module_names:
        vbp.append(f"Module={module}; Modules\\{module}.bas")
    (root / "Inventory.vbp").write_text("\n".join(vbp) + "\n", encoding="utf-8")

    for index, form in enumerate(form_names):
        body = [
            "VERSION 5.00",
            f"Begin VB.Form {form}",
            '   Caption         =   "Screen ' + str(index) + '"',
            "End",
            f'Attribute VB_Name = "{form}"',
            "Option Explicit",
            "Private Sub Form_Load()",
            "    RunQuery \"SELECT * FROM Products WHERE Code='\" & txtCode.Text & \"'\"",
            "End Sub",
            "Private Sub cmdSave_Click()",
            "    RunQuery \"SELECT * FROM Products WHERE Code='\" & txtCode.Text & \"'\"",
            "End Sub",
        ]
        (root / "Forms" / f"{form}.frm").write_text("\n".join(body) + "\n", encoding="utf-8")

    for module in module_names:
        body = [
            f'Attribute VB_Name = "{module}"',
            "Option Explicit",
            "Public Function RunQuery(ByVal sqlText As String) As Long",
            "    RunQuery = 1",
            "End Function",
        ]
        (root / "Modules" / f"{module}.bas").write_text("\n".join(body) + "\n", encoding="utf-8")
    return root


def _renamed_copy(source: Path, target: Path) -> Path:
    """Every file renamed, every path, screen and construct left as it was."""

    import shutil

    shutil.copytree(source, target)
    renames = {}
    for index, path in enumerate(sorted(target.rglob("*"))):
        if path.is_file():
            # A distinct prefix per file: if any identity were derived from a
            # file name, the partition below would change with it.
            new_name = f"f{index:02d}_{path.name}"
            renames[path] = path.with_name(new_name)
    vbp = target / "Inventory.vbp"
    text = vbp.read_text(encoding="utf-8")
    for old, new in renames.items():
        text = text.replace(old.name, new.name)
    renamed_vbp = renames[vbp]
    for old, new in renames.items():
        old.rename(new)
    renamed_vbp.write_text(text, encoding="utf-8")
    return target


def test_renaming_the_whole_project_leaves_the_confidence_vector_identical(tmp_path: Path):
    original = _write_project(
        tmp_path / "original",
        ["modData", "modStock"],
        ["frmMain", "frmProducts", "frmStock"],
    )
    renamed = _renamed_copy(original, tmp_path / "renamed")

    before = analyse_project(original)
    after = analyse_project(renamed)

    def by_title(report: dict) -> dict[str, list[dict]]:
        grouped: dict[str, list[dict]] = {}
        for row in report["probability"]["items"]:
            grouped.setdefault(row["title"], []).append(row)
        return grouped

    before_rows, after_rows = by_title(before), by_title(after)
    assert before_rows.keys() == after_rows.keys()

    for title in before_rows:
        first = sorted(
            before_rows[title], key=lambda row: (row["line"] or 0, row["file"])
        )
        second = sorted(
            after_rows[title], key=lambda row: (row["line"] or 0, row["file"])
        )
        assert len(first) == len(second), title

        # The intermediate values of the context computation, not only the
        # result: identity partition, diversity count, independence score.
        assert [row["context_partition"] for row in first] == [
            row["context_partition"] for row in second
        ], title
        assert [row["context_count"] for row in first] == [
            row["context_count"] for row in second
        ], title
        assert [row["independence_score"] for row in first] == [
            row["independence_score"] for row in second
        ], title

        # And the numbers that come out of it.
        assert [row["confidence"] for row in first] == [
            row["confidence"] for row in second
        ], title
        assert [row["probability"] for row in first] == [
            row["probability"] for row in second
        ], title
        assert [row["change"] for row in first] == [
            row["change"] for row in second
        ], title

    # The files really are renamed, so the invariance is not a no-op: the labels
    # move, the partition does not.
    assert any(
        before_rows[title][0]["file"] != after_rows[title][0]["file"]
        for title in before_rows
    )
    def labels(report: dict) -> list[str]:
        from blackbox.occurrences import contexts_for

        view = report["probability"]
        return [
            item["screen"]
            for row in view["items"]
            for item in contexts_for(view, row)
            if item["screen"]
        ]

    assert labels(before) and labels(after)
    assert labels(before) != labels(after)
