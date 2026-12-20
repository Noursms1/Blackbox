"""An execution trace, and the parser that refuses what it cannot read."""

from __future__ import annotations

from pathlib import Path

import pytest

from blackbox.scanner import analyse_project
from blackbox.trace import TRACE_HEADER, TraceFormatError, load_trace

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


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    return root


def _trace(tmp_path: Path, body: str, name: str = "run.trace") -> Path:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


def test_a_well_formed_trace_is_read(tmp_path: Path):
    path = _trace(
        tmp_path,
        f"{TRACE_HEADER}\n# a comment\n\nModules/modDatabase.bas:12\n"
        "Forms/frmMain.frm:7 3\n",
    )
    trace = load_trace(path)
    assert trace.records == 2
    assert trace.observed("Modules/modDatabase.bas", 12)
    assert trace.observed("Modules/modDatabase.bas", 11, 13)
    assert not trace.observed("Modules/modDatabase.bas", 20)
    assert trace.sha256


@pytest.mark.parametrize(
    "body",
    [
        "Modules/modDatabase.bas:12\n",  # no header
        f"{TRACE_HEADER}\n",  # header and nothing else
        f"{TRACE_HEADER}\nnonsense\n",  # not file:line
        f"{TRACE_HEADER}\nModules/modDatabase.bas:abc\n",  # line is not a number
        f"{TRACE_HEADER}\nModules/modDatabase.bas:12 many\n",  # count is not a number
        f"{TRACE_HEADER}\nModules/modDatabase.bas:12 3 extra\n",  # too many columns
    ],
)
def test_a_file_it_cannot_read_is_refused_whole(tmp_path: Path, body: str):
    path = _trace(tmp_path, body)
    with pytest.raises(TraceFormatError) as error:
        load_trace(path)
    assert str(path) in str(error.value)


def test_a_missing_file_is_refused(tmp_path: Path):
    with pytest.raises(TraceFormatError):
        load_trace(tmp_path / "does-not-exist.trace")


def _claims(report: dict) -> dict[str, dict]:
    return {row["file"]: row for row in report["probability"]["items"]}


def test_a_trace_that_proves_a_path_moves_that_finding(tmp_path: Path):
    project = _project(tmp_path / "proj")
    without = analyse_project(project)
    line = _claims(without)["Modules/modDatabase.bas"]["line"]
    path = _trace(tmp_path, f"{TRACE_HEADER}\nModules/modDatabase.bas:{line}\n")
    with_trace = analyse_project(project, trace=load_trace(path))

    before = _claims(without)["Modules/modDatabase.bas"]
    after = _claims(with_trace)["Modules/modDatabase.bas"]

    assert before["claim"] == "execution"
    assert before["execution_kind"] == "startup"
    assert after["claim"] == "execution"
    assert after["execution_kind"] == "observed"
    assert after["observation"]["observed"] is True
    assert after["observation"]["line"] == line
    assert "trace" in " ".join(after["basis"]).lower()


def test_a_trace_that_does_not_mention_the_path_leaves_it_alone(tmp_path: Path):
    project = _project(tmp_path / "proj")
    without = analyse_project(project)
    path = _trace(tmp_path, f"{TRACE_HEADER}\nModules/other.bas:5\n")
    with_trace = analyse_project(project, trace=load_trace(path))

    before = _claims(without)["Modules/modDatabase.bas"]
    after = _claims(with_trace)["Modules/modDatabase.bas"]
    assert after["claim"] == before["claim"]
    assert after["execution_kind"] == before["execution_kind"]
    assert after["probability"] == before["probability"]
    assert after["observation"]["observed"] is False


def test_the_criterion_block_follows_the_evidence(tmp_path: Path):
    project = _project(tmp_path / "proj")
    without = analyse_project(project)
    likelihood = next(
        item for item in without["criteria_status"] if item["number"] == 3
    )
    assert likelihood["status"] == "partial"
    assert "no execution trace was supplied" in likelihood["reason"].lower()

    # A trace that covers every finding moves the criterion to met for this run.
    items = without["probability"]["items"]
    body = TRACE_HEADER + "\n" + "".join(
        f"{row['file']}:{row['line']}\n" for row in items
    )
    path = _trace(tmp_path, body, name="full.trace")
    with_trace = analyse_project(project, trace=load_trace(path))
    likelihood = next(
        item for item in with_trace["criteria_status"] if item["number"] == 3
    )
    assert likelihood["status"] == "met"
    assert "execution trace was supplied" in likelihood["reason"]


def test_a_partial_trace_keeps_the_criterion_partial(tmp_path: Path):
    project = _project(tmp_path / "proj")
    # A second claim-bearing file, so the trace below covers one of two claims.
    # Without it the fixture holds a single claim and any trace covering it is
    # full coverage, which is what the criterion reports as met.
    (project / "Modules" / "modReport.bas").write_text(
        'Attribute VB_Name = "modReport"\n'
        "Option Explicit\n"
        "Public Sub Save()\n"
        '    ExecuteSQL("DELETE FROM Products WHERE Name='" & txtName.Text & "'")\n'
        "End Sub\n",
        encoding="utf-8",
    )
    line = _claims(analyse_project(project))["Modules/modDatabase.bas"]["line"]
    path = _trace(tmp_path, f"{TRACE_HEADER}\nModules/modDatabase.bas:{line}\n")
    report = analyse_project(project, trace=load_trace(path))
    likelihood = next(
        item for item in report["criteria_status"] if item["number"] == 3
    )
    assert likelihood["status"] == "partial"
    assert "records execution for" in likelihood["reason"]


def test_the_report_records_which_trace_was_used(tmp_path: Path):
    project = _project(tmp_path / "proj")
    line = _claims(analyse_project(project))["Modules/modDatabase.bas"]["line"]
    path = _trace(tmp_path, f"{TRACE_HEADER}\nModules/modDatabase.bas:{line}\n")
    trace = load_trace(path)
    report = analyse_project(project, trace=trace)
    recorded = report["analysis"]["execution_trace"]
    assert recorded["path"] == str(path)
    assert recorded["records"] == 1
    assert recorded["sha256"] == trace.sha256
