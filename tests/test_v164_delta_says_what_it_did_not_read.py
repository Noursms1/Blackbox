"""A delta may not be silent about a file, and a record says what was read.

Three defects the corpus measurement produced, each with the case that showed it:

- **D2** one of the corpus's 38 findings lived in a file the baseline recorded as
  `not_analysed` with an empty reason, because the detector called its language
  Unknown while the secret scan reads any text inside the budget. The record said
  what the language detector thought, not what was read, so `read_whole` was false
  for a file the tool had read.
- **D3** all 179 not-analysed files in that corpus carried an empty reason, so
  `coverage.reasons` was empty and a delta could say `not_analysed` with no cause.
  The collector had a `continue` before the lines that set the outcome and reason,
  which made them dead code.
- **D4** a literal secret added under `bin/` left the delta at 38 items with no
  entry and no refusal: the file is inside a directory the walk does not enter, so
  it is in neither the file list nor the tree digest, and the shape comparison has
  nothing to look at. A change nothing read is still a change.

The collector tests run the real pass, because the defect was in what the pass
recorded rather than in a rule; the delta tests build the two snapshots directly.
"""
from __future__ import annotations

from pathlib import Path

from blackbox.baseline import from_report
from blackbox.delta import APPEARED, UNVERIFIED, compare
from blackbox.fileoutcome import (
    NOT_ANALYSED,
    READ_AS_TEXT,
    REASON_OVER_BUDGET,
    REASON_UNKNOWN_LANGUAGE,
    FileOutcome,
)
from blackbox.ledger import engine

from tests.test_v151_baseline_delta import file_outcome, item, snapshot

SECRET = 'password = "Sup3rS3cretValue!"\n'


# -- D2 and D3: the record says what was read, and why a file was not --------


def test_a_file_no_analyser_knows_records_the_text_that_was_read(tmp_path: Path):
    root = tmp_path / "tree"
    root.mkdir()
    (root / "Module1.vb").write_text(SECRET, encoding="utf-8")
    collection = engine.collect_with_outcomes(root)
    outcome = collection.outcomes["Module1.vb"]
    assert outcome.language == "Unknown"
    assert outcome.outcome == NOT_ANALYSED
    assert outcome.reason == REASON_UNKNOWN_LANGUAGE
    # What was read, and by what. The language detector's answer stays its own fact.
    assert outcome.read_as == READ_AS_TEXT
    assert outcome.read_whole is True
    assert outcome.findings == 1


def test_a_file_over_the_text_budget_says_nothing_read_it(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(engine, "TEXT_BUDGET_BYTES", 8)
    root = tmp_path / "tree"
    root.mkdir()
    (root / "Module1.vb").write_text(SECRET, encoding="utf-8")
    outcome = engine.collect_with_outcomes(root).outcomes["Module1.vb"]
    assert outcome.outcome == NOT_ANALYSED
    assert outcome.reason == REASON_OVER_BUDGET
    assert outcome.read_as == ""
    assert outcome.read_whole is False


def test_every_not_analysed_file_carries_its_reason(tmp_path: Path):
    root = tmp_path / "tree"
    root.mkdir()
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (root / "blob.bin").write_bytes(b"\x00\x01\x02\x00")
    (root / "Module1.vb").write_text("Dim x As Integer\n", encoding="utf-8")
    unreadable = root / "locked.py"
    unreadable.write_text("def f():\n    return 2\n", encoding="utf-8")
    unreadable.chmod(0o000)
    try:
        collection = engine.collect_with_outcomes(root)
    finally:
        unreadable.chmod(0o644)
    not_analysed = {
        path: outcome
        for path, outcome in collection.outcomes.items()
        if outcome.outcome == NOT_ANALYSED
    }
    assert not_analysed, "the tree was meant to hold files nothing analysed"
    for path, outcome in not_analysed.items():
        assert outcome.reason, f"{path} is not_analysed and carries no reason"
    from blackbox.baseline import _coverage_of

    coverage = _coverage_of(collection.outcomes, [])
    assert sum(coverage["reasons"].values()) == coverage["not_analysed"]
    read_as_text = {
        path
        for path, outcome in collection.outcomes.items()
        if outcome.read_as == READ_AS_TEXT
    }
    assert "Module1.vb" in read_as_text
    assert coverage["read_as"] == {READ_AS_TEXT: len(read_as_text)}


def test_a_report_baseline_reads_the_file_its_finding_is_in():
    report = {
        "product": {"version": __import__("blackbox").__version__},
        "analysis": {"project_path": "proj"},
        "files": [
            {
                "path": "Model.edmx",
                "language": "Unknown",
                "maturity": "discovery-only",
                "binary": False,
                "sha256": "abc",
            }
        ],
        "findings": [
            {
                "fingerprint": "shape-a",
                "stable_id": "shape-a",
                "category": "SEC-SECRET",
                "title": "Hardcoded value",
                "severity": "3",
                "file": "Model.edmx",
                "line": 4,
            }
        ],
    }
    baseline = from_report(report, project="proj", name="report")
    outcome = baseline.files["Model.edmx"]
    assert outcome.outcome == NOT_ANALYSED
    assert outcome.reason == REASON_UNKNOWN_LANGUAGE
    assert outcome.read_as == READ_AS_TEXT
    assert outcome.read_whole is True


# -- D4: an addition nothing read is an entry or a refusal -------------------


def test_a_file_added_that_nothing_read_is_an_entry_naming_the_reason():
    before = snapshot(items=(), files={"app.py": file_outcome("app.py")})
    after = snapshot(
        items=(),
        files={
            "app.py": file_outcome("app.py"),
            "added.vb": file_outcome(
                "added.vb",
                outcome=NOT_ANALYSED,
                reason=REASON_UNKNOWN_LANGUAGE,
                language="Unknown",
            ),
        },
    )
    delta = compare(before, after)
    entry = [row for row in delta.entries if row.shape == "file:added.vb"]
    assert len(entry) == 1, [row.as_dict() for row in delta.entries]
    assert (entry[0].label, entry[0].cause) == (UNVERIFIED, "coverage_changed")
    assert REASON_UNKNOWN_LANGUAGE in entry[0].basis
    assert delta.refusals["fired"]["coverage_changed"] == 1


def test_a_file_added_and_read_whole_is_an_entry_with_no_shape():
    before = snapshot(items=(), files={"app.py": file_outcome("app.py")})
    after = snapshot(
        items=(),
        files={"app.py": file_outcome("app.py"), "added.py": file_outcome("added.py")},
    )
    entry = [row for row in compare(before, after).entries if row.shape == "file:added.py"]
    assert len(entry) == 1
    assert (entry[0].label, entry[0].cause) == (APPEARED, "file_added")
    assert "read it whole" in entry[0].basis


def test_a_file_added_with_a_shape_is_reported_once():
    before = snapshot(items=(), files={"app.py": file_outcome("app.py")})
    after = snapshot(
        items=(item("shape-a", file="added.py"),),
        files={"app.py": file_outcome("app.py"), "added.py": file_outcome("added.py")},
    )
    delta = compare(before, after)
    assert not [row for row in delta.entries if row.shape == "file:added.py"]
    assert [row.shape for row in delta.entries if row.label == APPEARED] == ["shape-a"]


def test_a_pruned_directory_that_changed_is_an_entry_naming_the_rule():
    before = snapshot(
        items=(),
        files={"app.py": file_outcome("app.py")},
        pruned=[{"path": "bin", "reason": "ignored_directory", "files": 2, "digest": "aaa"}],
    )
    after = snapshot(
        items=(),
        files={"app.py": file_outcome("app.py")},
        pruned=[{"path": "bin", "reason": "ignored_directory", "files": 3, "digest": "bbb"}],
    )
    delta = compare(before, after)
    entry = [row for row in delta.entries if row.shape == "pruned:bin"]
    assert len(entry) == 1
    assert (entry[0].label, entry[0].cause) == (UNVERIFIED, "coverage_changed")
    assert "ignored_directory" in entry[0].basis
    assert "2 files then" in entry[0].basis and "3 now" in entry[0].basis


def test_an_unchanged_pruned_directory_is_silent():
    pruned = [{"path": "bin", "reason": "ignored_directory", "files": 2, "digest": "aaa"}]
    before = snapshot(items=(), files={"app.py": file_outcome("app.py")}, pruned=pruned)
    after = snapshot(
        items=(),
        files={"app.py": file_outcome("app.py", sha="other")},
        pruned=list(pruned),
    )
    assert not [row for row in compare(before, after).entries if row.shape.startswith("pruned:")]
