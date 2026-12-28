"""Gate 9: an answer without evidence is a defect, not a weaker answer.

The shape is conclusion first, one panel per question, numbered sources, and the
IR is emitted by the engine. The rule is code, not prose: `check` refuses a panel
that claims an answer while citing nothing, and a source that locates nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox.answer import (  # noqa: E402
    AnswerWithoutEvidence,
    build_answer,
    check,
)

REPORT = {
    "summary": {"total_files": 2, "compatibility_findings": 1, "risks": 1},
    "coverage": {
        "files_analysed": 2,
        "input_contract": {"subject_hash": "sha256:abc", "schema_version": "input-manifest/2", "head": "x", "boundary": "manifest"},
    },
    "findings": [
        {"id": "F-0001", "title": "ADO access", "file": "Main.frm", "line": 13},
        {"id": "F-0002", "title": "No line", "file": "Main.frm", "line": None},
    ],
    "risks": [
        {"id": "R-001", "title": "ADO access", "evidence": [{"file": "Main.frm", "line": 13, "excerpt": "Set c = CreateObject(\"ADODB.Connection\")"}]}
    ],
    "priorities": {"items": [{"id": "F-0001", "rank": 1, "band": "high", "finding": "ADO access", "file": "Main.frm", "line": 13}]},
    "probability": {"summary": {"findings": 2, "could_not_estimate": 0}, "items": [{"impact": {"state": "known"}}]},
}


def test_the_conclusion_comes_first_and_points_at_a_numbered_source():
    answer = build_answer(REPORT)
    assert answer["conclusion"].startswith("2 files in the tree")
    assert "at source 1" in answer["conclusion"]
    assert answer["sources"][0]["file"] == "Main.frm"
    assert answer["sources"][0]["number"] == 1


def test_every_answered_panel_cites_a_numbered_source():
    answer = build_answer(REPORT)
    answered = [panel for panel in answer["panels"] if panel["state"] == "answered"]
    assert answered
    numbers = {row["number"] for row in answer["sources"]}
    for panel in answered:
        assert panel["sources"]
        assert set(panel["sources"]) <= numbers


def test_a_question_the_report_cannot_answer_says_so_and_cites_nothing():
    report = dict(REPORT)
    report["probability"] = {"summary": {"findings": 2, "could_not_estimate": 2}, "items": []}
    answer = build_answer(report)
    impact = next(panel for panel in answer["panels"] if panel["question"] == "impact")
    assert impact["state"] == "not answered"
    assert impact["sources"] == []
    assert "owner" in impact["reason"]


def test_a_panel_that_claims_an_answer_with_no_source_is_refused():
    answer = {
        "tree": {"subject_hash": "sha256:abc"},
        "sources": [{"number": 1, "file": "a.py", "line": 1}],
        "panels": [{"question": "problem", "state": "answered", "sources": []}],
    }
    with pytest.raises(AnswerWithoutEvidence) as raised:
        check(answer)
    assert "cites no source" in str(raised.value)


def test_a_source_that_locates_nothing_is_refused():
    answer = {
        "tree": {"subject_hash": "sha256:abc"},
        "sources": [{"number": 1, "file": "a.py", "line": None}],
        "panels": [{"question": "problem", "state": "answered", "sources": [1]}],
    }
    with pytest.raises(AnswerWithoutEvidence) as raised:
        check(answer)
    assert "locates nothing" in str(raised.value)


def test_an_answer_that_cites_locations_must_carry_the_tree():
    answer = {
        "tree": {},
        "sources": [{"number": 1, "file": "a.py", "line": 1}],
        "panels": [{"question": "problem", "state": "answered", "sources": [1]}],
    }
    with pytest.raises(AnswerWithoutEvidence) as raised:
        check(answer)
    assert "tree hash" in str(raised.value)


def test_the_answer_carries_the_tree_it_was_read_from():
    answer = build_answer(REPORT)
    assert answer["tree"]["subject_hash"] == "sha256:abc"
    assert answer["tree"]["schema_version"] == "input-manifest/2"


def test_the_page_carries_the_answer_before_anything_else():
    from blackbox import reports

    html = reports._answer_html(REPORT)
    assert 'class="conclusion"' in html
    # Six question cards, each carrying its own class; the seventh match is the
    # `panel-unknown` card's second class, which is why this counts matches and
    # not cards.
    assert html.count('<article class="panel') == 6
    assert "Not answered:" in html or all(
        'Sources:' in html for _ in range(1)
    )
    assert '<ol class="sources">' in html
    assert "sha256:abc" in html


def test_a_panel_with_nothing_to_cite_is_downgraded_rather_than_refused():
    report = dict(REPORT)
    report["findings"] = []
    report["risks"] = []
    answer = build_answer(report)
    for panel in answer["panels"]:
        if panel["state"] == "answered":
            assert panel["sources"]


def test_two_findings_at_one_place_are_one_source():
    """A number is a location, not a finding."""

    report = dict(REPORT)
    report["findings"] = [
        {"id": "F-0001", "title": "ADO access", "file": "Main.frm", "line": 13},
        {"id": "F-0009", "title": "Same line, another rule", "file": "Main.frm", "line": 13},
    ]
    answer = build_answer(report)
    assert len(answer["sources"]) == 1
    assert answer["sources"][0]["finding_ids"][:2] == ["F-0001", "F-0009"]


def test_a_panel_cites_only_the_locations_that_support_it():
    """Citing every source on every panel satisfies the rule and says nothing."""

    report = dict(REPORT)
    report["findings"] = [
        {"id": "F-0001", "title": "ADO access", "file": "Main.frm", "line": 13},
        {"id": "F-0002", "title": "Elsewhere", "file": "Other.bas", "line": 40},
    ]
    report["risks"] = [
        {"id": "R-001", "title": "ADO access", "evidence": [{"file": "Main.frm", "line": 13, "excerpt": "Set c"}]},
        {"id": "R-002", "title": "Elsewhere", "evidence": [{"file": "Other.bas", "line": 40, "excerpt": "x"}]},
    ]
    report["priorities"] = {
        "items": [
            {"id": "F-0001", "rank": 1, "band": "high", "finding": "ADO access", "file": "Main.frm", "line": 13},
            {"id": "F-0002", "rank": 2, "band": "low", "finding": "Elsewhere", "file": "Other.bas", "line": 40},
        ]
    }
    answer = build_answer(report)
    problem = next(panel for panel in answer["panels"] if panel["question"] == "problem")
    evidence = next(panel for panel in answer["panels"] if panel["question"] == "evidence")
    # The problem panel names the top finding, so it cites that one place.
    assert problem["sources"] == [1]
    # The evidence panel's subject is the locations, so it cites both and says so.
    assert evidence["sources"] == [1, 2]


def test_the_citation_has_its_own_treatment_not_the_empty_one():
    from blackbox import reports

    html = reports._answer_html(REPORT)
    assert 'class="citation"' in html
    assert 'class="empty">Sources:' not in html
    page = Path(reports.__file__).read_text(encoding="utf-8")
    assert ".citation {{" in page
