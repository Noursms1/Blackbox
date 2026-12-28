"""The relations that must hold across evidence, claims, impact and owner facts.

These are the standing gates: each one is a defect that was found once and must
not come back. They are written against the report the engine produces, not
against a module's internals, so a refactor that keeps the meaning keeps them
green and a change that breaks the meaning fails here.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox.claims import CLAIMS, CLASSES, VOCABULARY
from blackbox.export import CLAIM_VOCABULARY, build_export, validate_export
from blackbox.scanner import analyse_project

FIXTURES = Path(__file__).resolve().parent / "fixtures"
INPUTS = [("legacy_sample", FIXTURES / "legacy_sample"), ("oldsupply", FIXTURES / "oldsupply")]


@pytest.fixture(scope="module", params=INPUTS, ids=[name for name, _ in INPUTS])
def report(request) -> tuple[str, dict]:
    name, path = request.param
    return name, analyse_project(path)


def _items(report: dict) -> list[dict]:
    return (report.get("probability") or {}).get("items") or []


# --- the vocabulary ----------------------------------------------------------


def test_every_claim_in_a_report_is_one_the_engine_declares(report):
    _, body = report
    for item in _items(body):
        assert item["claim"] in CLAIMS, item["claim"]


def test_the_export_and_the_engine_share_one_vocabulary():
    assert CLAIM_VOCABULARY == VOCABULARY
    assert set(CLAIMS) <= set(VOCABULARY)


def test_the_model_document_names_every_class_the_engine_uses():
    text = (Path(__file__).resolve().parents[1] / "docs" / "PROBABILITY_MODEL.md").read_text(
        encoding="utf-8"
    )
    for name in CLASSES:
        assert name in text.lower(), f"{name} is not named in the model document"


def test_the_export_still_validates_with_the_shared_vocabulary(report):
    _, body = report
    document = build_export(body, input_label="fixture")
    assert validate_export(document) == []


# --- claims and reachability agree ------------------------------------------


def test_no_path_never_carries_a_reachability_claim(report):
    _, body = report
    for item in _items(body):
        if item["claim"] == "none":
            assert item["reachability_established"] is False, item["finding_id"]
        if item["claim"] == "execution":
            assert item["reachability_established"] is True, item["finding_id"]


def test_a_graph_path_alone_never_raises_the_probability_of_execution(report):
    """Without execution evidence the estimate is the reachability estimate."""

    _, body = report
    for item in _items(body):
        if item.get("execution_weight"):
            continue
        assert item["probability"] <= item["reachability"] + 1e-9, item["finding_id"]


# --- impact rests on what it says it rests on -------------------------------


def test_a_high_or_medium_impact_has_a_proven_reach_entry(report):
    _, body = report
    for risk in body["risks"]:
        impact = risk["business_impact"]
        if impact["level"] not in {"high", "medium"}:
            continue
        proven = " ".join(entry["statement"] for entry in impact["proven"])
        assert (
            "screens that reach a file other than themselves: 0 of" not in proven
            or "startup screen" in proven
            or "read or written" in proven
        ), (risk["id"], proven)


def test_a_screen_that_is_affected_is_named_as_excluded(report):
    _, body = report
    for risk in body["risks"]:
        impact = risk["business_impact"]
        affected = set(risk.get("affected_components") or [])
        excluded = set(impact.get("screens_that_are_affected") or [])
        assert excluded <= affected
        for screen in excluded:
            assert screen not in (impact.get("screens") or [])


# --- owner facts ------------------------------------------------------------


def test_an_owner_fact_is_either_answered_or_not_provided(report):
    _, body = report
    for risk in body["risks"]:
        for row in risk["business_impact"].get("owner") or []:
            assert row["status"] in {"provided", "NOT PROVIDED"}, row
            if row["status"] == "NOT PROVIDED":
                assert row["value"] is None, row
                assert row["source"] == "", row
            else:
                assert row["value"] not in {None, "", 0}, row
                assert row["source"], row


# --- the same input gives the same report -----------------------------------


def _without_the_run(report: dict) -> dict:
    """The report with the run's own date and the ids derived from it neutralised.

    The measurement date is a property of the run, like `analysis.generated_at_utc`,
    and every provenance id is a hash of the entry that carries it. Everything
    else - the manifest, the digests, the states, the keys and the values - must
    be identical between two runs of the same tree, and that is what the
    comparison below holds.
    """

    body = json.loads(json.dumps({k: v for k, v in report.items() if k != "analysis"}))
    block = body.get("provenance") or {}
    mapping: dict[str, str] = {}
    for index, entry in enumerate(block.get("entries") or [], start=1):
        placeholder = f"PB-<{index}>"
        mapping[str(entry.get("provenance_id"))] = placeholder
        entry["provenance_id"] = placeholder
        (entry.get("source") or {})["measured_at"] = "<run>"
    for key in ("measurements", "capability_measurements"):
        for row in body.get(key) or []:
            row["provenance_id"] = mapping.get(str(row.get("provenance_id")), row.get("provenance_id"))
    return body


def test_two_runs_of_the_same_project_are_identical():
    path = FIXTURES / "oldsupply"
    first = _without_the_run(analyse_project(path))
    second = _without_the_run(analyse_project(path))
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
