"""The report's content, pinned before the writer is changed.

The goldens in `tests/golden/report_*.json` were produced by the build at
`24bd07b`, on the two inputs the work is measured against: the small fixture and
his multi-language conformance project. Any change to how the report is assembled
must keep every section identical to these files, field by field, or fail here.

Only `analysis` is excluded: it carries the project path, the timestamp and the
platform, which are properties of the run rather than of the analysis.

Re-measured when a subdirectory became a source under the directory contract. Both
fixtures sit inside this repository, so both are now read under that contract, and
two things follow from that.

The catalogue is sorted rather than in filesystem order, so a shape that occurs in
two files cites the first in sorted path order. That is the ordering change
`tests/test_v112_occurrence_equivalence.py` records for the probability view: the
same scores and titles, on the same ids, with four citations swapped.

And the analysis now reads the files the manifest marks eligible, as a working-tree
source already did, instead of every file the walk yielded. On `oldsupply` that
removes one responsibility row, for `fortran/INVOICE.f90`, and adds a six-state
inventory that marks it and the three `.csv` files `Unsupported` where the old walk
had no inventory at all. `files_analysed` is 12 on both sides: the old report
counted 12 analysed while carrying a responsibility row for a thirteenth file it
had not counted. The row is gone because nothing parses Fortran here, and the
coverage now says that instead of leaving it out of the count.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox.scanner import analyse_project

from tests.golden_support import stable

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
INPUTS = [
    ("legacy_sample", FIXTURES / "legacy_sample"),
    ("oldsupply", FIXTURES / "oldsupply"),
]


def _stable(report: dict, path) -> dict:
    return stable(report, path)


def _golden(name: str) -> dict:
    return json.loads((GOLDEN_DIR / f"report_{name}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module", params=[name for name, _ in INPUTS])
def produced(request) -> tuple[str, dict]:
    name = request.param
    path = dict(INPUTS)[name]
    return name, _stable(analyse_project(path), path)


def test_the_report_has_exactly_the_sections_the_golden_has(produced):
    name, report = produced
    assert sorted(report) == sorted(_golden(name))


@pytest.mark.parametrize("section", ["findings", "risks", "compatibility", "dependencies", "symbols", "files"])
def test_each_section_is_identical_to_the_golden(produced, section):
    name, report = produced
    golden = _golden(name)
    assert report[section] == golden[section], section


@pytest.mark.parametrize(
    "section",
    ["summary", "summary_check", "priorities", "priorities_by_score", "probability", "evidence_index", "dependency_graph", "coverage", "finding_review", "six_question_check", "criteria_status", "system", "roadmap", "modernization", "capability_gaps", "adapter_limits", "pipeline", "limitations"],
)
def test_each_derived_section_is_identical_to_the_golden(produced, section):
    name, report = produced
    golden = _golden(name)
    assert report[section] == golden[section], section


def test_the_whole_report_matches_the_golden_as_one_document(produced):
    name, report = produced
    golden = _golden(name)
    assert json.dumps(report, sort_keys=True) == json.dumps(golden, sort_keys=True)


def test_the_goldens_describe_real_work(produced):
    name, report = produced
    assert report["summary"]["total_files"] > 0
    assert report["findings"], f"{name} produced no findings; the golden would prove nothing"
