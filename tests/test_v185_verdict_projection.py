"""The verdict vocabulary is a projection, not a second language.

`blackbox/verdicts.py` maps the recorder's four evidence states to the three words a
case report uses. This test holds the invariant from both ends: every state maps,
every verdict is produced by a state, and the schema agrees with the vocabulary.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox import verdicts
from blackbox.trace import STATES

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "blackbox" / "schema" / "evidence-case-v1.json"


def test_the_projection_covers_every_state_and_reaches_every_verdict():
    assert verdicts.check_projection() == []


def test_every_state_maps_to_a_word_the_report_may_print():
    for state in STATES:
        assert verdicts.verdict_for(state) in verdicts.VERDICTS


def test_the_two_non_answers_stay_distinguishable():
    assert verdicts.verdict_for("NOT_OBSERVED") == verdicts.CANNOT_DETERMINE
    assert verdicts.verdict_for("INSUFFICIENT_COVERAGE") == verdicts.CANNOT_DETERMINE
    assert verdicts.states_for(verdicts.CANNOT_DETERMINE) == (
        "NOT_OBSERVED",
        "INSUFFICIENT_COVERAGE",
    )


def test_an_unknown_state_is_refused_rather_than_mapped():
    with pytest.raises(ValueError):
        verdicts.verdict_for("PROBABLY")


def test_the_schema_requires_what_the_split_evidence_fields_need():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    assert schema["properties"]["schema"]["const"] == "blackbox.evidence_case.v1"
    verdict = schema["properties"]["verdicts"]["items"]
    required = set(verdict["required"])
    for key in ("rule_id", "temporal_scope", "evidence_for", "evidence_against",
                "evidence_refused", "evidence_considered", "assumptions", "witnesses"):
        assert key in required, f"{key} is not required by the schema"
    assert "evidence_ids" not in verdict["properties"], (
        "a flat evidence list is what the four split fields replace"
    )
    assert "none_covering" in verdict["properties"]["temporal_basis"]["enum"]


def test_the_schema_and_the_vocabulary_agree_on_the_verdict_words():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    allowed = schema["properties"]["verdicts"]["items"]["properties"]["verdict"]["enum"]
    assert tuple(allowed) == verdicts.VERDICTS
