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
# `analysis` carries the run's own timestamp and platform; the provenance block
# carries the run's measurement date and engine commit, and its rows are keyed by
# the entry that date produced. The block's content is pinned by
# `tests/test_v189_provenance_contract.py`, not by comparing two runs.
# `redaction` is the writer's declaration of the mark scheme, which is decided when the
# bundle is written (a run without an engagement has no numbers to declare), so analysis
# cannot produce it and it is not part of the document's own order.
RUN_SPECIFIC = {
    "analysis",
    "provenance",
    "measurements",
    "capability_measurements",
    "redaction",
}


def test_the_streamed_report_equals_the_assembled_one(tmp_path: Path):
    streamed = analyse_project(FIXTURE, include_review=False)
    assert "finding_review" not in streamed
    write_bundle(streamed, tmp_path / "out", unlabeled=True)

    written = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assembled = analyse_project(FIXTURE)

    assert {k: v for k, v in written.items() if k not in RUN_SPECIFIC} == {
        k: v for k, v in assembled.items() if k not in RUN_SPECIFIC
    }
    # The order is the report's own order, with the derived sections last,
    # which is where they already were.
    assert [key for key in written if key != "redaction"] == list(assembled)


def test_the_derived_sections_are_the_last_three_keys(tmp_path: Path):
    report = analyse_project(FIXTURE, include_review=False)
    write_bundle(report, tmp_path / "out", unlabeled=True)
    written = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert list(written)[-3:] == [
        "finding_review",
        "six_question_check",
        "criteria_status",
    ]


def test_the_page_is_written_in_chunks_and_still_one_document(tmp_path: Path):
    from blackbox.reports import write_html

    report = analyse_project(FIXTURE)
    write_html(report, tmp_path / "page.html")
    page = (tmp_path / "page.html").read_text(encoding="utf-8")

    # One document: it opens and closes once, the contents list sits directly
    # after <main>, every section carries an id, and the file ends with a
    # newline exactly as the assembled page did.
    assert page.startswith("<!doctype html>")
    assert page.rstrip().endswith("</html>")
    assert page.endswith("\n")
    assert page.count("<nav class=\"toc\">") == 1
    assert page.index("<nav class=\"toc\">") > page.index("<main>")
    assert page.count("<section") == page.count('<section id="')
