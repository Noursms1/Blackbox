"""A budget known only from the work stops the work, not the report's honesty.

The owner's ruling of 28 December 2026: a run does not discard all its effect, it
discards its conclusions. The count happens during the work as far as it can, the
run stops at the first exceedance, the observation is a minimum ("more than the
bound") rather than a total discovered after the whole tree was read, no result is
presented as complete, and the override stays `--allow-over-budget` and is
recorded in the report.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox import limits, reports, scanner  # noqa: E402
from blackbox.limits import Bound  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"


def bind(monkeypatch, name: str, value: int) -> None:
    monkeypatch.setitem(
        limits.BOUNDS,
        name,
        Bound(
            name=name,
            value=value,
            unit=name,
            kind="run",
            consequence="over the bound, so the run is refused",
        ),
    )


def test_the_definitions_budget_stops_the_read_pass_at_the_first_file_over(monkeypatch):
    bind(monkeypatch, "definitions", 5)
    report = scanner.analyse_project(FIXTURE, include_review=False)
    refused = report["refused"]
    assert report["verdict"] == "cannot_determine"
    assert [item["budget"] for item in refused] == ["definitions"]
    assert refused[0]["observed"] >= refused[0]["limit"]
    # A minimum, not a total: counting stopped at the file that reached the bound.
    assert refused[0]["observed_is_at_least"] is True
    assert refused[0]["stage"].startswith("the read pass")
    assert "definitions" in report["limits"]["reached"]


def test_the_stop_happens_before_the_tree_is_finished(monkeypatch):
    bind(monkeypatch, "definitions", 5)
    stopped = scanner.analyse_project(FIXTURE, include_review=False)
    whole = scanner.analyse_project(
        FIXTURE, include_review=False, allow_over_budget={"definitions"}
    )
    # The refused run counted only as far as the crossing file; the whole tree
    # has many more definitions than that, which is what "stopped" means.
    assert stopped["refused"][0]["observed"] < len(whole["symbols"])
    assert stopped["refused"][0]["observed"] <= 5 + 40


def test_a_refused_run_carries_no_conclusion_from_the_files_it_did_read(monkeypatch):
    bind(monkeypatch, "records", 5)
    report = scanner.analyse_project(FIXTURE, include_review=False)
    assert report["verdict"] == "cannot_determine"
    assert report["refused"][0]["budget"] == "records"
    assert report["refused"][0]["observed_is_at_least"] is True
    # Nothing read before the stop is presented as the tree's.
    assert report["summary"]["total_files"] == 0
    assert report["files"] == []
    assert report["symbols"] == []
    assert report["dependencies"] == []
    assert report["findings"] == []
    assert report["risks"] == []


def test_an_override_for_a_midtree_budget_lets_the_run_finish(monkeypatch):
    bind(monkeypatch, "records", 5)
    report = scanner.analyse_project(
        FIXTURE, include_review=False, allow_over_budget={"records"}
    )
    assert report.get("verdict") is None
    assert not report.get("refused")
    assert report["override"]["budgets"] == ["records"]
    assert report["override"]["basis"] == "explicit permission for this run"
    assert report["summary"]["total_files"] > 0


def test_the_page_says_the_observation_is_a_minimum(monkeypatch):
    bind(monkeypatch, "definitions", 5)
    report = scanner.analyse_project(FIXTURE, include_review=False)
    html = reports._refusal_html(report)
    assert "This run was refused" in html
    assert "observed at least" in html
    assert "cannot_determine" in html
    assert "the read pass" in html


def test_the_answer_states_the_refusal_and_no_count_of_the_tree(monkeypatch):
    from blackbox.answer import build_answer

    bind(monkeypatch, "definitions", 5)
    report = scanner.analyse_project(FIXTURE, include_review=False)
    answer = build_answer(report)
    assert answer["conclusion"].startswith("This run was refused")
    assert "no count of the tree" in answer["conclusion"]
    assert answer["answered"] == 0
    assert answer["sources"] == []
    assert all(panel["state"] == "not answered" for panel in answer["panels"])
    # The conclusion never says how many files the tree has: it was not counted.
    assert " files in the tree" not in answer["conclusion"]
