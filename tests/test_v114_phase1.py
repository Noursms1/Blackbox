"""Phase 1: severity vocabulary and offline advisory mapping.

The two rules under test: a severity word means one thing everywhere, and a
dependency is only matched to an advisory when its package identity is known.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from blackbox.advisories import load_advisories, map_inventory, read_manifest
from blackbox.scanner import analyse_project
from blackbox.severity import (
    LEVELS,
    MEANING,
    band_for_cvss,
    band_for_severity,
    describe,
    value_for,
    vocabulary,
)

SNAPSHOT = Path(__file__).resolve().parents[1] / "blackbox" / "advisory_data" / "sample-2026-12-20.json"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"


# ---- severity vocabulary
def test_cvss_scores_land_in_the_band_cvss_itself_uses():
    assert band_for_cvss(10.0) == "critical"
    assert band_for_cvss(9.0) == "critical"
    assert band_for_cvss(8.9) == "high"
    assert band_for_cvss(7.0) == "high"
    assert band_for_cvss(4.0) == "medium"
    assert band_for_cvss(0.1) == "low"
    assert band_for_cvss(0.0) == "unranked"
    assert band_for_cvss(None) == "unranked"


def test_unranked_is_not_a_low_severity():
    assert band_for_severity("info") == "unranked"
    assert band_for_severity("") == "unranked"
    assert band_for_severity("moderate") == "medium"
    assert value_for("unranked") < value_for("low")
    assert "not a low severity" in MEANING["unranked"]


def test_the_engine_s_own_severities_are_all_in_the_vocabulary():
    report = analyse_project(FIXTURE)
    seen = {item.get("severity") for item in report["findings"]}
    seen |= {risk.get("severity") for risk in report["risks"]}
    assert seen, "the fixture must produce severities or this proves nothing"
    for severity in seen:
        assert band_for_severity(severity) in LEVELS
        assert band_for_severity(severity) == severity, severity


def test_the_vocabulary_carries_its_meanings_for_an_export():
    document = vocabulary()
    assert document["levels"] == list(LEVELS)
    assert set(document["meaning"]) == set(LEVELS)
    assert document["cvss_thresholds"][0] == {"at_or_above": 9.0, "band": "critical"}
    assert describe("high") == MEANING["high"]


# ---- the snapshot
def test_the_snapshot_records_where_it_came_from_and_its_hash():
    snapshot = load_advisories(SNAPSHOT)
    assert snapshot["snapshot"] == "2026-12-20"
    assert snapshot["source"]
    assert snapshot["sha256"] == hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()
    assert len(snapshot["advisories"]) == 3


def test_a_file_that_is_not_a_snapshot_is_refused(tmp_path):
    path = tmp_path / "not-a-snapshot.json"
    path.write_text('{"packages": []}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_advisories(path)


# ---- matching
def test_a_version_inside_the_affected_range_matches_and_one_after_it_does_not():
    snapshot = load_advisories(SNAPSHOT)
    mapping = map_inventory(
        [
            {"name": "lodash", "version": "4.17.20", "ecosystem": "npm", "source": "package.json"},
            {"name": "lodash", "version": "4.17.21", "ecosystem": "npm", "source": "package.json"},
        ],
        snapshot,
    )
    assert [match["version"] for match in mapping["matches"]] == ["4.17.20"]
    assert mapping["matches"][0]["advisory_id"] == "CVE-2021-23337"
    assert mapping["matches"][0]["band"] == "high"
    assert [item["version"] for item in mapping["no_advisory"]] == ["4.17.21"]


def test_a_dependency_without_a_package_identity_is_never_matched():
    snapshot = load_advisories(SNAPSHOT)
    mapping = map_inventory(
        [
            {"name": "Main.frm", "version": "", "source": "engine inventory"},
            {"name": "ADODB", "version": "", "source": "engine inventory"},
        ],
        snapshot,
    )
    assert mapping["matches"] == []
    assert len(mapping["unresolved"]) == 2
    assert "no package identity" in mapping["unresolved"][0]["reason"]
    assert mapping["summary"] == {"packages": 2, "matched": 0, "unresolved": 2, "no_advisory": 0}


def test_a_match_states_what_it_proves_and_no_more():
    snapshot = load_advisories(SNAPSHOT)
    mapping = map_inventory(
        [{"name": "requests", "version": "2.19.0", "ecosystem": "pypi", "source": "requirements.txt"}],
        snapshot,
    )
    match = mapping["matches"][0]
    assert match["claim"] == "structure"
    assert "not that the vulnerable path is reachable" in match["basis"]
    assert match["provenance"]["snapshot"] == "2026-12-20"
    assert match["provenance"]["snapshot_sha256"] == snapshot["sha256"]


def test_no_advisory_is_not_reported_as_safe():
    snapshot = load_advisories(SNAPSHOT)
    mapping = map_inventory(
        [{"name": "express", "version": "4.18.2", "ecosystem": "npm", "source": "package.json"}],
        snapshot,
    )
    assert mapping["matches"] == []
    assert mapping["no_advisory"][0]["note"] == "this is not a statement that the package is not vulnerable"


def test_the_mapping_carries_the_export_claim_vocabulary():
    from blackbox.export import CLAIM_VOCABULARY

    mapping = map_inventory([], load_advisories(SNAPSHOT))
    assert mapping["claim_vocabulary"] == CLAIM_VOCABULARY


# ---- manifest readers
def test_a_package_json_is_read_without_resolving_anything(tmp_path):
    path = tmp_path / "package.json"
    path.write_text(
        json.dumps({"dependencies": {"lodash": "^4.17.20"}, "devDependencies": {"express": "4.18.2"}}),
        encoding="utf-8",
    )
    packages = read_manifest(path)
    assert {(item["name"], item["version"]) for item in packages} == {
        ("lodash", "4.17.20"),
        ("express", "4.18.2"),
    }
    assert all(item["ecosystem"] == "npm" for item in packages)


def test_a_requirements_file_is_read(tmp_path):
    path = tmp_path / "requirements.txt"
    path.write_text("# comment\nrequests==2.19.0\nflask>=2.0\n-r other.txt\n", encoding="utf-8")
    packages = read_manifest(path)
    assert [(item["name"], item["version"]) for item in packages] == [
        ("requests", "2.19.0"),
        ("flask", "2.0"),
    ]


def test_an_unknown_manifest_is_refused_rather_than_guessed(tmp_path):
    path = tmp_path / "pom.xml"
    path.write_text("<project/>", encoding="utf-8")
    with pytest.raises(ValueError):
        read_manifest(path)
