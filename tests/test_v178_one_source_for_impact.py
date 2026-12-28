"""One source of truth for a criterion, and one statement of what read a language.

Two disagreements were visible on a single page of a real run:

- the criteria block reported criterion 4 (business impact) as MET, 11 of 11,
  while the answer panel reported it as not answered, for the same findings.
  `review._impact` called a finding's impact "known" whenever a risk aggregated
  it, whatever the level said; `answer.py` read the probability view, which
  carried no impact at all.
- `adapter_limits` said Python was read with regular expressions while the call
  graph said `ast`.

Both are fixed by making the two sides read one place: `probability.impact_state`
for impact, and the call layer's own language table for the parser.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox import scanner  # noqa: E402
from blackbox.adapters.registry import default_registry  # noqa: E402
from blackbox.answer import build_answer  # noqa: E402
from blackbox.callgraph import LANGUAGES  # noqa: E402
from blackbox.gaps import adapter_limits  # noqa: E402
from blackbox.probability import impact_state  # noqa: E402
from blackbox.review import _impact  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"


def test_impact_is_known_only_when_the_level_is_known():
    unknown_level = {
        "id": "risk-1",
        "title": "a risk",
        "business_impact": {"level": "UNKNOWN", "owner": [{"field": "downtime"}]},
    }
    known_level = {
        "id": "risk-2",
        "title": "another risk",
        "business_impact": {"level": "high", "level_basis": "the owner said so"},
    }
    assert impact_state(unknown_level)["state"] == "UNKNOWN"
    assert impact_state(unknown_level)["reason"].startswith("impact comes from the owner")
    assert impact_state(known_level)["state"] == "known"
    assert impact_state(None)["state"] == "UNKNOWN"
    assert "no risk aggregates" in impact_state(None)["reason"]


def test_a_finding_with_no_probability_row_does_not_claim_a_known_impact():
    assert _impact(None)["state"] == "UNKNOWN"
    assert _impact(impact_state(None))["state"] == "UNKNOWN"
    assert _impact(impact_state({"business_impact": {"level": "high"}}))["state"] == "known"


def test_the_criteria_block_and_the_answer_count_the_same_findings():
    report = scanner.analyse_project(FIXTURE, include_review=True)
    items = report["probability"]["items"]
    from_items = sum(
        1 for item in items if (item.get("impact") or {}).get("state") == "known"
    )
    from_review = sum(
        1
        for row in report["finding_review"]
        if (row.get("impact") or {}).get("state") == "known"
    )
    criterion = [
        row
        for row in report["criteria_status"]
        if row["criterion"] == "the business impact"
    ][0]
    assert from_items == from_review
    assert criterion["answered"].startswith(f"{from_items} of ")
    panel = [p for p in build_answer(report)["panels"] if p["question"] == "impact"][0]
    # One number, three readers: the panel answers when the criterion counts any.
    assert (panel["state"] == "answered") is (from_items > 0)


def test_every_language_the_call_layer_reads_names_its_parser_in_the_limits_row():
    class Record:
        def __init__(self, language: str) -> None:
            self.language = language
            self.maturity = "heuristic"

    files = [Record(language) for language, _ in LANGUAGES]
    rows = {
        row["language"]: row
        for row in adapter_limits(
            files, {language: 1 for language, _ in LANGUAGES}, default_registry()
        )
    }
    for language, grammar in LANGUAGES:
        row = rows[language]
        assert row.get("parser"), f"{language} names no parser"
        assert grammar in row["what_a_zero_means"], language


def test_python_says_both_what_parsed_it_and_what_did_not():
    class Record:
        language = "Python"
        maturity = "heuristic"

    row = adapter_limits([Record()], {"Python": 1}, default_registry())[0]
    assert row["parser"] == "ast"
    assert "regular expressions for symbols" in row["what_a_zero_means"]
