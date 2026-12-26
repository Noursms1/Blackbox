"""The input contract has a version, and the version is checked rather than trusted.

The defect this closes: ``SCHEMA_VERSION`` stood at ``input-manifest/1`` while the
definition it names changed twice - the subject hash took its modes from the commit,
then the source kind left the preimage - so two reports produced under different
rules carried the same version string, and neither recorded it at all. A reader had
a hash with no statement of the rules that produced it.

What replaces it is a version that travels and a comparison that refuses it by name:
``schema_version`` is written into ``input_contract`` from the one constant, never
typed a second time in the scanner, and a delta refuses a record that carries none
(``schema_version_missing``) or a different one (``different_schema_version``), on
the same pattern as ``source_kind``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox.baseline import Baseline, from_tree
from blackbox.delta import DeltaRefused, compare
from blackbox.input_manifest import SCHEMA_VERSION
from blackbox.scanner import analyse_project

ROOT = Path(__file__).parent
FIXTURE = ROOT / "fixtures" / "legacy_sample"
STORED = ROOT / "fixtures" / "baseline_before_collector_digest.json"


def _plain_tree(path: Path) -> Path:
    """A directory with one file in it, read under the directory contract."""

    path.mkdir(parents=True)
    (path / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    return path


def test_the_report_names_the_contract_version_literally() -> None:
    """The value is pinned as a string, not compared with the constant that writes it.

    A test that asserted ``schema_version == SCHEMA_VERSION`` would pass whatever the
    constant said, including a version nobody meant to publish. This one names the
    contract this build writes, so a bump has to be written down here as well.
    """

    report = analyse_project(FIXTURE)
    contract = report["coverage"]["input_contract"]

    assert contract["schema_version"] == "input-manifest/2"


def test_the_version_has_one_source_and_the_scanner_does_not_copy_it() -> None:
    """The string lives in the manifest module; the scanner reads the manifest's value."""

    report = analyse_project(FIXTURE)
    contract = report["coverage"]["input_contract"]
    scanner_source = (ROOT.parent / "blackbox" / "scanner.py").read_text(encoding="utf-8")

    assert contract["schema_version"] == SCHEMA_VERSION
    assert "input-manifest" not in scanner_source, (
        "the contract version is written by the scanner as a string of its own; it has "
        "one source, in blackbox/input_manifest.py"
    )


def test_a_comparison_with_no_schema_version_on_one_side_is_refused(tmp_path: Path) -> None:
    """An unrecorded contract is not the same contract."""

    before = from_tree(_plain_tree(tmp_path / "before"), project="same", name="before")
    after = from_tree(_plain_tree(tmp_path / "after"), project="same", name="after")
    after.schema_version = ""

    with pytest.raises(DeltaRefused) as caught:
        compare(before, after)
    assert caught.value.reason == "schema_version_missing"


def test_a_delta_refuses_a_comparison_across_contract_versions(tmp_path: Path) -> None:
    """Two versions define two contracts, so a difference between them is not the code."""

    before = from_tree(_plain_tree(tmp_path / "before"), project="same", name="before")
    after = from_tree(_plain_tree(tmp_path / "after"), project="same", name="after")
    assert before.schema_version == SCHEMA_VERSION
    after.schema_version = "input-manifest/1"

    with pytest.raises(DeltaRefused) as caught:
        compare(before, after)
    assert caught.value.reason == "different_schema_version"


def test_a_stored_baseline_without_a_version_still_loads_and_is_refused_by_name(
    tmp_path: Path,
) -> None:
    """A record written before the field existed is refused, not accused of being edited.

    The id covers the version only when the version is recorded, so the stored baseline
    below still matches its own id - it is loaded here, which is the proof - and the
    refusal it earns is the one about the missing contract rather than about a body that
    does not match its id.
    """

    stored = Baseline.load(json.loads(STORED.read_text(encoding="utf-8")))
    assert stored.schema_version == ""
    current = from_tree(_plain_tree(tmp_path / "tree"), project=stored.project, name="current")
    # The analyser is the same on both sides, so the refusal reached is the contract's
    # and not the analyser's: the fixture is kept for a different question.
    stored.analyser = dict(current.analyser)
    stored.source_kind = current.source_kind

    with pytest.raises(DeltaRefused) as caught:
        compare(stored, current)
    assert caught.value.reason == "schema_version_missing"


def test_a_recorded_version_is_covered_by_the_baseline_id(tmp_path: Path) -> None:
    """Editing the version of a record that carries one is the tampering the id catches."""

    baseline = from_tree(_plain_tree(tmp_path / "tree"), project="same", name="one")
    document = baseline.document()
    assert document["schema_version"] == SCHEMA_VERSION

    document["schema_version"] = "input-manifest/1"

    with pytest.raises(ValueError, match="baseline_id does not match"):
        Baseline.load(document)
