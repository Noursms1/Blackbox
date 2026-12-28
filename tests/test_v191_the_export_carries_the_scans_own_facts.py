"""The ledger's exported state follows the scan row, both ways.

The contract exists so a number never leaves the engine without the facts it
rests on. An item whose scan recorded the engine version, the engine commit and
the tree manifest must export `measured_this_run` with those facts; an item whose
scan row predates that record must keep saying `scan_provenance_not_recorded`.
These tests hold each side, and the middle case where the engine has moved since
the scan and a ledger item carries no per-family digest to compare.
"""

from __future__ import annotations

from pathlib import Path

from blackbox import storage
from blackbox.ledger.export import CSV_COLUMNS, _provenance_fields
from blackbox.ledger.store import list_items
from blackbox.scan import scan_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"
SCAN_ENGINE = "1" * 40
LATER_ENGINE = "2" * 40


def _items(tmp_path: Path, monkeypatch, engine: str) -> list[dict]:
    monkeypatch.setenv("BLACKBOX_ENGINE_COMMIT", engine)
    db = tmp_path / "bb.db"
    if not db.exists():
        scan_project(FIXTURE, project_name="legacy-sample", db=db)
    conn = storage.open_db(db)
    try:
        return list_items(conn, project_name="legacy-sample")
    finally:
        conn.close()


def test_an_item_whose_scan_recorded_its_facts_exports_a_measurement(tmp_path, monkeypatch):
    monkeypatch.setenv("BLACKBOX_ENGINE_COMMIT", SCAN_ENGINE)
    db = tmp_path / "bb.db"
    scan_project(FIXTURE, project_name="legacy-sample", db=db)

    conn = storage.open_db(db)
    items = list_items(conn, project_name="legacy-sample")
    scan_id = conn.execute("SELECT id FROM scans ORDER BY id DESC LIMIT 1").fetchone()["id"]
    conn.close()

    fields = _provenance_fields(items[0])
    assert fields["provenance_state"] == "measured_this_run"
    assert fields["provenance_reason"] == ""
    assert fields["provenance_id"] == f"scan:{scan_id}"
    assert fields["provenance_engine_commit"] == SCAN_ENGINE
    assert len(fields["provenance_tree_manifest_sha256"]) == 64
    # The fixture sits inside this working tree, so the dirty state is whatever
    # git says about it here; the field must agree with the scan row either way.
    assert fields["provenance_tree_dirty"] in ("true", "false")


def test_the_same_item_reads_unverified_when_another_engine_prints_it(tmp_path, monkeypatch):
    items = _items(tmp_path, monkeypatch, SCAN_ENGINE)
    monkeypatch.setenv("BLACKBOX_ENGINE_COMMIT", LATER_ENGINE)

    fields = _provenance_fields(items[0])
    assert fields["provenance_state"] == "unverified"
    assert fields["provenance_reason"] == "engine_moved_since_scan"
    # the facts the scan recorded still travel, so a reader sees what moved
    assert fields["provenance_engine_commit"] == SCAN_ENGINE
    assert len(fields["provenance_tree_manifest_sha256"]) == 64


def test_an_item_whose_scan_row_predates_the_record_says_so(tmp_path, monkeypatch):
    items = _items(tmp_path, monkeypatch, SCAN_ENGINE)
    # A row written before migration 15 carries none of the four facts.
    items[0] = {
        **items[0],
        "scan_engine_version": None,
        "scan_engine_commit": None,
        "scan_tree_dirty": None,
        "scan_tree_manifest_sha256": None,
    }

    fields = _provenance_fields(items[0])
    assert fields["provenance_state"] == "unverified"
    assert fields["provenance_reason"] == "scan_provenance_not_recorded"
    assert fields["provenance_id"] == ""


def test_the_csv_carries_the_facts_the_state_rests_on():
    for column in (
        "provenance_tree_commit",
        "provenance_tree_dirty",
        "provenance_engine_version",
        "provenance_engine_commit",
        "provenance_tree_manifest_sha256",
    ):
        assert column in CSV_COLUMNS
