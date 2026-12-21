"""Calibration: the estimate scored against what a trace observed.

The harness is the deliverable here. A number from a synthetic trace measures the
harness, and these tests say so: they pin that the arithmetic is right, that the
same inputs give the same document, that the inputs are hashed into it, and that
the corpus states what kind of traces it was given.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox.calibration import calibrate, calibrate_corpus, load_manifest

FIXTURES = Path(__file__).resolve().parent / "fixtures"
CALIBRATION = FIXTURES / "calibration"
PROJECT = FIXTURES / "oldsupply"
MANIFEST = CALIBRATION / "manifest.json"


@pytest.fixture(scope="module")
def result() -> dict:
    return calibrate(PROJECT, CALIBRATION / "oldsupply_all.trace")


def test_the_arithmetic_is_the_brier_score(result):
    rows = result["rows"]
    expected = sum((row["probability"] - row["observed"]) ** 2 for row in rows) / len(rows)
    assert result["brier"] == pytest.approx(round(expected, 6))
    assert result["scored"] == len(rows)
    assert result["observed"] == sum(row["observed"] for row in rows)


def test_the_bands_account_for_every_scored_finding(result):
    assert sum(band["findings"] for band in result["bands"]) == result["scored"]
    for band in result["bands"]:
        if band["findings"]:
            assert 0 <= band["observed"] <= band["findings"]


def test_the_same_inputs_give_the_same_document(result):
    again = calibrate(PROJECT, CALIBRATION / "oldsupply_all.trace")
    assert json.dumps(result, sort_keys=True) == json.dumps(again, sort_keys=True)


def test_the_inputs_are_hashed_into_the_result(result):
    assert len(result["inputs"]["project_sha256"]) == 64
    assert len(result["inputs"]["trace_sha256"]) == 64


def test_a_line_the_trace_never_watched_is_not_scored_as_not_executed(tmp_path: Path):
    """Absence of an event is not evidence that the code did not run.

    A line format trace records only what it saw. Every finding it did not
    mention is NOT_OBSERVED, which says nothing about execution, so it is left
    out of the arithmetic and counted apart instead of being scored as a zero.
    """

    empty = tmp_path / "none.trace"
    empty.write_text("blackbox-trace v1\nREADME.md:1\n", encoding="utf-8")
    scored = calibrate(PROJECT, empty)

    assert scored["scored"] == 0
    assert scored["observed"] == 0
    assert scored["unestimated"] == 0
    assert scored["not_scored_by_state"], scored
    assert set(scored["not_scored_by_state"]) <= {"NOT_OBSERVED", "INSUFFICIENT_COVERAGE"}


def test_the_four_states_are_reported_separately():
    result = calibrate(FIXTURES / "legacy_sample", CALIBRATION / "legacy_sample_v2.trace")
    states = {row["state"] for row in result["rows"]}
    assert states <= {"OBSERVED_EXECUTION", "OBSERVED_NOT_EXECUTED"}
    assert result["not_scored_by_state"], (
        "the fixture has findings in files the trace did not watch, and they must "
        "be counted as insufficient coverage rather than as not executed"
    )
    assert result["observed"] == sum(row["observed"] for row in result["rows"])


def test_a_corpus_pools_its_pairs_and_states_what_the_traces_are():
    manifest = load_manifest(MANIFEST)
    document = calibrate_corpus(manifest["pairs"], corpus_kind=manifest["kind"])
    assert document["schema"] == "blackbox.calibration.v1"
    assert document["corpus_kind"] == "synthetic"
    assert document["pairs"] == len(manifest["pairs"]) == len(document["results"])
    assert document["scored"] == sum(result["scored"] for result in document["results"])
    assert document["observed"] == sum(result["observed"] for result in document["results"])


def test_the_manifest_resolves_paths_relative_to_itself():
    manifest = load_manifest(MANIFEST)
    for pair in manifest["pairs"]:
        assert Path(pair["project"]).is_absolute()
        assert Path(pair["trace"]).exists()
