"""A run budget is a refusal, and a refusal is a verdict of cannot_determine.

The owner's ruling of 28 December 2026: exceeding a budget stops before the
analysis or at it, the report comes out incomplete with a declared reason, the
affected verdict becomes `cannot_determine`, and an override is recorded in the
report with the permission it was given.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox import limits, reports, scanner  # noqa: E402
from blackbox.limits import Bound  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"


@pytest.fixture
def tiny_files_budget(monkeypatch):
    monkeypatch.setitem(
        limits.BOUNDS,
        "files",
        Bound(name="files", value=2, unit="files", kind="run", consequence="over the bound"),
    )


def test_a_tree_over_a_run_budget_is_not_analysed(tiny_files_budget):
    report = scanner.analyse_project(FIXTURE, include_review=False)
    assert report["verdict"] == "cannot_determine"
    assert report["refused"][0]["budget"] == "files"
    assert report["refused"][0]["observed"] > report["refused"][0]["limit"]
    assert report["summary"]["total_files"] == 0
    assert "files" in report["limits"]["reached"]


def test_a_refused_report_says_so_on_the_page(tiny_files_budget):
    report = scanner.analyse_project(FIXTURE, include_review=False)
    html = reports._refusal_html(report)
    assert "This run was refused" in html
    assert "cannot_determine" in html
    assert "--allow-over-budget" in html
    assert reports._refusal_html({"refused": []}) == ""


def test_an_override_is_recorded_with_the_permission_it_names(tiny_files_budget):
    report = scanner.analyse_project(
        FIXTURE, include_review=False, allow_over_budget={"files"}
    )
    assert report.get("verdict") is None
    assert report["override"]["budgets"] == ["files"]
    assert report["override"]["basis"] == "explicit permission for this run"
    assert report["summary"]["total_files"] > 0


def test_an_override_for_one_budget_does_not_permit_another(tiny_files_budget, monkeypatch):
    monkeypatch.setitem(
        limits.BOUNDS,
        "bytes",
        Bound(name="bytes", value=1, unit="bytes", kind="run", consequence="over the bound"),
    )
    report = scanner.analyse_project(
        FIXTURE, include_review=False, allow_over_budget={"files"}
    )
    assert report["verdict"] == "cannot_determine"
    assert [item["budget"] for item in report["refused"]] == ["bytes"]
