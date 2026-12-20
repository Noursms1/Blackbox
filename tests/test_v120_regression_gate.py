"""The regression gate: the fixture, its goldens, and no secret anywhere.

`docs/REGRESSION_GATE.md` states the gate. This file enforces the two parts of
it that a machine can hold: the fixture still runs and still matches the
approved goldens, and no synthetic value appears in any artefact of the bundle.
"""

from __future__ import annotations

import json
from pathlib import Path

from blackbox.reports import write_bundle
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "oldsupply"
GOLDEN = Path(__file__).resolve().parent / "golden" / "report_oldsupply.json"
RUN_SPECIFIC = {"analysis"}

# Synthetic values that exist in the fixture to be found, classified and hidden.
# None of them is a credential for any system.
FIXTURE_VALUES = ["NOT-A-REAL-PASSWORD"]


def test_the_fixture_still_matches_its_approved_golden():
    produced = {
        key: value
        for key, value in analyse_project(FIXTURE).items()
        if key not in RUN_SPECIFIC
    }
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert produced == golden


def test_no_synthetic_value_reaches_any_artefact(tmp_path: Path):
    write_bundle(analyse_project(FIXTURE), tmp_path / "bundle")
    files = [path for path in (tmp_path / "bundle").rglob("*") if path.is_file()]
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for value in FIXTURE_VALUES:
            assert value not in text, f"{value} reached {path.name}"


def _report() -> dict:
    return analyse_project(FIXTURE)


def test_every_ranked_finding_keeps_its_evidence_claim_and_confidence():
    report = _report()
    items = report["probability"]["items"]
    assert items
    # Findings may share an evidence node; what matters is that every ranked
    # finding names one and carries the claim and the confidence it rests on.
    for item in items:
        assert item["finding_id"]
        assert item["evidence_id"], item["finding_id"]
        assert item["file"] and isinstance(item["line"], int) and item["line"] > 0
        assert item["claim"] in {"none", "structure", "execution"}, item["claim"]
        assert 0.0 < float(item["confidence"]) <= 1.0, item["confidence"]
        assert 0.0 <= float(item["probability"]) <= 1.0, item["probability"]
        # The claim is a statement about what was proven, so it carries its basis.
        assert item["basis"], item["finding_id"]


def test_every_risk_evidence_item_has_a_location_and_an_excerpt():
    report = _report()
    assert report["risks"]
    for risk in report["risks"]:
        for item in risk["evidence"]:
            assert item["file"], risk["title"]
            assert isinstance(item["line"], int) and item["line"] > 0, risk["title"]
            assert str(item["excerpt"]).strip(), risk["title"]


def test_every_path_traced_risk_carries_its_claim_and_trace():
    report = _report()
    traced = [
        risk
        for risk in report["risks"]
        if risk["category"] in {"security", "integrity"}
    ]
    assert traced, "the fixture must exercise at least one traced family"
    for risk in traced:
        for item in risk["evidence"]:
            assert item.get("claim"), risk["title"]
            assert item.get("trace"), risk["title"]
            for step in item["trace"]:
                assert step["role"] and step["line"] and step["excerpt"]
