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
