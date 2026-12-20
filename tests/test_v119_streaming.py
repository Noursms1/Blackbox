"""The streamed writer produces the same document as the assembled one.

`analyse_project(include_review=False)` leaves the three derived sections out,
and `write_bundle` builds them while writing. This test holds the two paths to
the same document, key order included, so the memory work cannot change what a
reader sees.
"""

from __future__ import annotations

import json
from pathlib import Path

from blackbox.reports import write_bundle
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"
RUN_SPECIFIC = {"analysis"}


def test_the_streamed_report_equals_the_assembled_one(tmp_path: Path):
    streamed = analyse_project(FIXTURE, include_review=False)
    assert "finding_review" not in streamed
    write_bundle(streamed, tmp_path / "out")

    written = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assembled = analyse_project(FIXTURE)

    assert {k: v for k, v in written.items() if k not in RUN_SPECIFIC} == {
        k: v for k, v in assembled.items() if k not in RUN_SPECIFIC
    }
    # The order is the report's own order, with the derived sections last,
    # which is where they already were.
    assert list(written) == list(assembled)


def test_the_derived_sections_are_the_last_three_keys(tmp_path: Path):
    report = analyse_project(FIXTURE, include_review=False)
    write_bundle(report, tmp_path / "out")
    written = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert list(written)[-3:] == [
        "finding_review",
        "six_question_check",
        "criteria_status",
    ]
