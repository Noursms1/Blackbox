"""A perspective asks; it never concludes on its own, and a refusal says what was missing.

The rule the layer exists for is one sentence: a perspective may shape what the
judge looks for and how it asks, and may never assert a fact the run does not
hold. A conclusion that would be printed with no line behind it is withheld, and
the run records a refusal naming the perspective, the question, and the evidence
that was missing.

These tests hold each side of it. A record that carries a conclusion does not
load; a conclusion that does not name the rows it rests on does not load; a
conclusion whose named rows are absent is refused and the refusal is readable;
`check` refuses a section in which a conclusion cites nothing, a refusal also
concluded, or a refusal names nothing missing. The last two tests hold the other
half of the contract: a run with no perspective is unchanged, and the records
this repository ships all load.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from blackbox.perspective import (
    ConclusionWithoutEvidence,
    PerspectiveRecordError,
    check,
    load,
    review,
    validate,
)

ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT / "perspectives"

# A report with a security row on a VB6 form, a compatibility row on the same
# line, and a row in a configuration file. It is small on purpose: every
# assertion below is about which of these rows a question may stand on.
REPORT = {
    "summary": {"languages": {"Visual Basic 6 Form": 1, "INI Configuration": 1}},
    "files": [
        {"path": "Main.frm", "language": "Visual Basic 6 Form"},
        {"path": "settings.ini", "language": "INI Configuration"},
    ],
    "findings": [
        {
            "id": "F-0001",
            "title": "SQL built from a value and used as a statement",
            "file": "Main.frm",
            "line": 42,
            "category": "security",
            "severity": "high",
        },
        {
            "id": "F-0002",
            "title": "Explicit 32-bit assumption",
            "file": "settings.ini",
            "line": 3,
            "category": "compatibility",
            "severity": "medium",
        },
        {
            "id": "F-0003",
            "title": "No line recorded",
            "file": "Main.frm",
            "line": None,
            "category": "security",
            "severity": "low",
        },
    ],
    "risks": [
        {
            "id": "R-001",
            "title": "High-severity runtime compatibility constraints",
            "severity": "high",
            "evidence": [
                {
                    "title": "Classic ADO database access",
                    "file": "Main.frm",
                    "line": 13,
                    "excerpt": 'Set c = CreateObject("ADODB.Connection")',
                }
            ],
        }
    ],
    "coverage": {
        "input_contract": {
            "subject_hash": "sha256:abc",
            "schema_version": "input-manifest/2",
            "head": "no_git",
            "boundary": "manifest",
        }
    },
}


def _record(**overrides):
    record = {
        "schema": "blackbox.perspective.v1",
        "id": "test-reviewer",
        "title": "A test reviewer",
        "summary": "A record written by a test.",
        "distilled_from": {
            "source": "the test that writes it",
            "date": "2026-12-30",
            "note": "Written for a test, not distilled from a person.",
        },
        "mental_models": [{"name": "a model", "model": "a model", "asks": "a question"}],
        "heuristics": [{"id": "h1", "when": "a row is read", "then": "read the line"}],
        "refuses_to_accept": ["a severity with no line behind it"],
        "boundaries": ["this record cannot decide anything"],
        "owner": "the test",
        "review_by": "2027-01-15",
        "questions": [
            {
                "id": "a-value-reaches-a-statement",
                "ask": "Which value reaches a statement?",
                "when": ["category:security"],
                "rows": {"sections": ["findings"], "match": ["category:security"]},
                "rests_on": {
                    "sections": ["findings"],
                    "match": ["category:security"],
                    "title_contains": ["SQL"],
                },
                "concludes": "A value from outside the statement is used as the statement.",
            }
        ],
    }
    record.update(overrides)
    return record


def _write(tmp_path: Path, record) -> Path:
    import json

    path = tmp_path / f"{record['id']}.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


# --- the record: a perspective may not carry a conclusion -------------------


def test_a_record_that_carries_a_conclusion_does_not_load(tmp_path):
    record = _record()
    record["conclusion"] = "This tree is unsafe."
    problems = validate(record)
    assert any("'conclusion'" in problem for problem in problems)
    assert any("may not carry a conclusion" in problem for problem in problems)

    with pytest.raises(PerspectiveRecordError) as refused:
        load(_write(tmp_path, record))
    assert "may not carry a conclusion" in str(refused.value)


def test_a_conclusion_that_names_no_rows_does_not_load(tmp_path):
    record = _record()
    del record["questions"][0]["rests_on"]
    problems = validate(record)
    assert any("must name the rows it rests on" in problem for problem in problems)

    with pytest.raises(PerspectiveRecordError):
        load(_write(tmp_path, record))


def test_a_selector_with_no_sentence_behind_it_does_not_load(tmp_path):
    record = _record()
    del record["questions"][0]["concludes"]
    problems = validate(record)
    assert any("says what a sentence would rest on" in problem for problem in problems)


def test_a_signal_the_run_does_not_measure_does_not_load(tmp_path):
    record = _record()
    record["questions"][0]["when"] = ["framework:something-invented"]
    problems = validate(record)
    assert any("is a fact this run measures" in problem for problem in problems)

    with pytest.raises(PerspectiveRecordError):
        load(_write(tmp_path, record))


# --- the run: asked, answered, or refused ----------------------------------


def test_a_question_is_asked_only_when_this_run_records_its_signal():
    record = _record()
    record["questions"].append(
        {
            "id": "a-plsql-package-body",
            "ask": "Which package body is in this tree?",
            "when": ["stack:plsql"],
        }
    )
    section = review(REPORT, [record])

    asked = section["perspectives"][0]["questions"][1]
    assert asked["state"] == "not asked"
    assert "stack:plsql" in asked["reason"]
    # The record is still invoked: one of its questions applies.
    assert section["perspectives"][0]["state"] == "invoked"


def test_a_conclusion_is_printed_beside_the_row_it_names():
    section = review(REPORT, [_record()])

    conclusion = section["conclusions"][0]
    assert conclusion["question"] == "a-value-reaches-a-statement"
    # It rests on the SQL row at Main.frm:42, not on the security row that has
    # no line at all, and not on the compatibility row that shares the file.
    assert conclusion["rests_on"] == (
        "SQL built from a value and used as a statement at Main.frm:42"
    )
    numbers = conclusion["sources"]
    cited = [row for row in section["sources"] if row["number"] in numbers]
    assert [(row["file"], row["line"]) for row in cited] == [("Main.frm", 42)]


def test_a_conclusion_the_run_cannot_locate_is_refused_and_the_refusal_is_readable():
    record = _record()
    # A sentence the record would state, resting on a fact this run does not hold.
    record["questions"].append(
        {
            "id": "a-credential-sits-in-the-tree",
            "ask": "Does a credential sit in a source file?",
            "when": ["stack:vb6"],
            "rows": {"sections": ["findings", "risks"], "match": ["category:secret"]},
            "rests_on": {"sections": ["findings", "risks"], "match": ["category:secret"]},
            "concludes": "A credential sits in a source file in this tree.",
        }
    )
    section = review(REPORT, [record])

    refusal = section["refusals"][0]
    assert refusal["perspective"] == "test-reviewer"
    assert refusal["question"] == "a-credential-sits-in-the-tree"
    assert refusal["would_have_concluded"] == (
        "A credential sits in a source file in this tree."
    )
    # What was missing is named in the reader's terms, not as a bare failure.
    missing = refusal["missing"]
    assert missing["what"] == (
        "a row in findings, risks that carries a file and a line and matches "
        "category:secret"
    )
    assert missing["rows_matched"] == 0
    assert missing["asked_because"] == ["stack:vb6"]

    # The conclusion is withheld: the section holds no conclusion for that question.
    assert all(
        item["question"] != "a-credential-sits-in-the-tree"
        for item in section["conclusions"]
    )
    assert section["perspectives"][0]["questions"][1]["state"] == "refused"


def test_a_row_that_matches_and_carries_no_line_is_not_a_source():
    record = _record()
    record["questions"][0]["rests_on"] = {
        "sections": ["findings"],
        "match": ["severity:low"],
    }
    section = review(REPORT, [record])

    refusal = section["refusals"][0]
    assert refusal["missing"]["rows_matched"] == 1
    assert refusal["missing"]["rows_with_a_location"] == 0
    assert section["conclusions"] == []


def test_a_question_with_no_selector_is_asked_of_the_reader():
    record = _record()
    record["questions"].append(
        {
            "id": "what-the-rules-did-not-read",
            "ask": "What did the rules not look for?",
            "when": ["category:security"],
        }
    )
    section = review(REPORT, [record])

    question = section["perspectives"][0]["questions"][1]
    assert question["state"] == "not answered"
    assert "asks this of the reader" in question["reason"]
    assert section["refusals"] == []


# --- the invariant: check refuses a section that broke the rule -------------


def _section(**overrides):
    record = _record()
    section = review(REPORT, [record])
    section.update(overrides)
    return section


def test_check_refuses_a_conclusion_that_cites_nothing():
    section = _section()
    section["conclusions"][0]["sources"] = []
    with pytest.raises(ConclusionWithoutEvidence) as refused:
        check(section)
    message = str(refused.value)
    assert "test-reviewer" in message
    assert "a-value-reaches-a-statement" in message
    assert "cites no source" in message


def test_check_refuses_a_source_that_locates_nothing():
    section = _section()
    section["conclusions"][0]["sources"] = [999]
    with pytest.raises(ConclusionWithoutEvidence) as refused:
        check(section)
    assert "which the section does not list" in str(refused.value)


def test_check_refuses_a_conclusion_with_no_row_it_rests_on():
    section = _section()
    section["conclusions"][0]["rests_on"] = ""
    with pytest.raises(ConclusionWithoutEvidence) as refused:
        check(section)
    assert "does not say which row it rests on" in str(refused.value)


def test_check_refuses_a_question_that_refused_and_also_concluded():
    section = _section()
    section["refusals"] = [
        {
            "refused": True,
            "perspective": "test-reviewer",
            "question": "a-value-reaches-a-statement",
            "ask": "Which value reaches a statement?",
            "would_have_concluded": "something",
            "missing": {"what": "a row"},
        }
    ]
    with pytest.raises(ConclusionWithoutEvidence) as refused:
        check(section)
    assert "is not a refusal" in str(refused.value)


def test_check_refuses_a_refusal_that_names_nothing_missing():
    section = _section()
    section["refusals"] = [
        {
            "refused": True,
            "perspective": "test-reviewer",
            "question": "another-question",
            "ask": "Another question?",
            "would_have_concluded": "something",
            "missing": {},
        }
    ]
    with pytest.raises(ConclusionWithoutEvidence) as refused:
        check(section)
    assert "does not say what was missing" in str(refused.value)


# --- the records this repository ships, and the report it does not change ---


def test_the_shipped_records_all_load_and_each_names_its_source():
    records = load(SHIPPED)
    assert {record["id"] for record in records} == {
        "compliance-reviewer",
        "security-reviewer",
        "vb6-maintainer",
    }
    for record in records:
        assert record["distilled_from"]["note"]
        assert record["boundaries"]


def test_a_run_with_no_perspective_has_no_perspective_section(tmp_path):
    from blackbox.scanner import analyse_project

    fixture = ROOT / "tests" / "fixtures" / "legacy_sample"
    plain = analyse_project(fixture, include_review=False)
    assert "perspective_review" not in plain

    with_perspective = analyse_project(
        fixture, include_review=False, perspectives=SHIPPED
    )
    section = with_perspective["perspective_review"]
    assert section["schema"] == "blackbox.perspective_review.v1"
    # The record's conclusion sits on a row of the run, and the run's own numbers
    # are untouched by the section beside them.
    assert plain["summary"]["total_files"] == with_perspective["summary"]["total_files"]
    assert plain["findings"] == with_perspective["findings"]
    for conclusion in section["conclusions"]:
        assert conclusion["sources"]
