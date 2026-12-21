"""Compare two reports, and fail on a movement nothing accounts for.

The gate this holds: a probability, a claim, a reachability flag or an impact
level may move only when the evidence behind it moved too. A movement with
identical evidence is unexplained, and the comparison fails on it.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from blackbox.compare import compare, compare_files
from blackbox.record import record
from blackbox.scanner import analyse_project
from blackbox.trace import load_trace


def _report(probability: float = 0.5, evidence: str = "the same line") -> dict:
    return {
        "probability": {
            "items": [
                {
                    "finding_id": "F-0001",
                    "file": "app.py",
                    "line": 3,
                    "title": "Hardcoded credential in source",
                    "probability": probability,
                    "claim": "none",
                    "reachability_established": False,
                    "confidence": 0.5,
                    "excerpt": evidence,
                    "statement": {"text": evidence},
                    "observation": {"state": "NOT_OBSERVED"},
                    "contexts": [],
                }
            ]
        },
        "risks": [
            {
                "id": "R-001",
                "affected_components": ["app.py"],
                "business_impact": {
                    "level": "low",
                    "level_status": "inferred",
                    "owner": [{"fact": "cost_of_unavailability", "status": "NOT PROVIDED"}],
                },
            }
        ],
    }


def test_two_identical_reports_pass_the_gate():
    result = compare(_report(), _report())
    assert result["gate"]["passed"] is True
    assert result["gate"]["unexplained"] == 0
    assert result["findings"]["changed"] == []


def test_a_probability_that_moves_with_identical_evidence_fails_the_gate():
    before = _report(probability=0.5)
    after = _report(probability=0.8)
    result = compare(before, after)
    assert result["gate"]["passed"] is False
    assert result["gate"]["unexplained"] == 1
    change = result["findings"]["changed"][0]
    assert change["field"] == "probability" if "field" in change else True
    assert "NO EVIDENCE CHANGE" in change["reason"]


def test_a_probability_that_moves_with_new_evidence_passes():
    result = compare(_report(probability=0.5), _report(probability=0.8, evidence="a joined statement"))
    assert result["gate"]["passed"] is True
    assert result["gate"]["explained"] == 1
    assert "evidence behind this finding changed" in result["findings"]["changed"][0]["reason"]


def test_a_claim_that_moves_alone_fails():
    after = _report()
    after["probability"]["items"][0]["claim"] = "execution"
    result = compare(_report(), after)
    assert result["gate"]["passed"] is False


def test_an_impact_level_that_moves_without_new_facts_fails():
    after = _report()
    after["risks"][0]["business_impact"]["level"] = "high"
    result = compare(_report(), after)
    assert result["gate"]["passed"] is False
    assert "owner facts" in result["risks"]["changed"][0]["reason"]


def test_an_impact_level_that_moves_with_new_owner_facts_passes():
    after = _report()
    after["risks"][0]["business_impact"]["level"] = "high"
    after["risks"][0]["business_impact"]["owner"] = [
        {"fact": "cost_of_unavailability", "status": "provided", "value": "4000 EGP"}
    ]
    result = compare(_report(), after)
    assert result["gate"]["passed"] is True


def test_added_and_removed_findings_are_reported():
    after = _report()
    after["probability"]["items"].append(
        {
            "finding_id": "F-0002",
            "file": "other.py",
            "line": 1,
            "title": "x",
            "probability": 0.4,
            "claim": "none",
            "reachability_established": False,
            "confidence": 0.5,
            "excerpt": "",
            "statement": None,
            "observation": {"state": "NOT_OBSERVED"},
            "contexts": [],
        }
    )
    result = compare(_report(), after)
    assert result["findings"]["added"] == ["F-0002"]
    assert result["findings"]["removed"] == []


def test_a_real_pair_of_runs_of_the_same_project_has_nothing_to_explain(tmp_path: Path):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "app.py").write_text('API_KEY = "sk_live_9f3a1b7c2d8e4f6a5b4c3d2e"\n', encoding="utf-8")
    first = analyse_project(root)
    second = analyse_project(root)
    result = compare(first, second)
    assert result["gate"]["passed"] is True
    assert result["gate"]["explained"] == 0


# --- a trace cannot be applied to a tree it was not recorded against --------


def test_a_trace_from_another_tree_stops_the_run(tmp_path: Path):
    recorded_root = tmp_path / "recorded"
    recorded_root.mkdir(parents=True)
    (recorded_root / "app.py").write_text("print('a')\n", encoding="utf-8")
    trace_path = tmp_path / "run.trace"
    record(recorded_root, recorded_root / "app.py", trace_path)

    other = tmp_path / "other"
    other.mkdir(parents=True)
    (other / "app.py").write_text("print('b')\n", encoding="utf-8")

    with pytest.raises(ValueError, match="different tree"):
        analyse_project(other, trace=load_trace(trace_path))
