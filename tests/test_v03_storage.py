import json
import shutil
import sqlite3
from pathlib import Path

from blackbox.scan import scan_project
from blackbox import storage

FIXTURE = Path(__file__).parent / "fixtures" / "legacy_sample"


def _copy_fixture(tmp_path: Path) -> Path:
    dest = tmp_path / "fixture"
    shutil.copytree(FIXTURE, dest)
    return dest


def test_first_scan_analyses_seven_files(tmp_path: Path):
    db = tmp_path / "bb.db"
    result = scan_project(FIXTURE, project_name="legacy-sample", db=db)

    assert result["status"] == "completed"
    assert result["total_files"] == 7
    assert result["analysed_files"] == 7
    assert result["skipped_files"] == 0
    assert result["removed_files"] == 0
    assert result["dependencies"] == 12
    assert result["evidence_items"] == 12


def test_second_scan_without_changes_skips_all(tmp_path: Path):
    db = tmp_path / "bb.db"
    first = scan_project(FIXTURE, project_name="legacy-sample", db=db)
    second = scan_project(FIXTURE, project_name="legacy-sample", db=db)

    assert first["analysed_files"] == 7
    assert first["skipped_files"] == 0
    assert second["total_files"] == 7
    assert second["analysed_files"] == 0
    assert second["skipped_files"] == 7
    assert second["removed_files"] == 0
    assert second["dependencies"] == 12
    assert second["evidence_items"] == 12


def test_modified_single_file_reanalyses_only_one(tmp_path: Path):
    db = tmp_path / "bb.db"
    project_dir = _copy_fixture(tmp_path)

    first = scan_project(project_dir, project_name="legacy-sample", db=db)
    # Modify one file in a way that keeps it analyzable.
    target = project_dir / "Customer.pas"
    target.write_text(target.read_text(encoding="utf-8") + "\n// changed\n", encoding="utf-8")

    second = scan_project(project_dir, project_name="legacy-sample", db=db)

    assert first["analysed_files"] == 7
    assert second["total_files"] == 7
    assert second["analysed_files"] == 1
    assert second["skipped_files"] == 6
    assert second["removed_files"] == 0
    assert second["dependencies"] == 12
    assert second["evidence_items"] == 12


def test_deleted_file_is_marked_removed(tmp_path: Path):
    db = tmp_path / "bb.db"
    project_dir = _copy_fixture(tmp_path)

    scan_project(project_dir, project_name="legacy-sample", db=db)
    (project_dir / "settings.ini").unlink()

    second = scan_project(project_dir, project_name="legacy-sample", db=db)

    assert second["total_files"] == 6
    assert second["removed_files"] == 1
    assert second["dependencies"] == 12
    assert second["evidence_items"] == 12

    conn = storage.open_db(db)
    try:
        row = conn.execute(
            "SELECT status FROM files WHERE project_id = ? AND path = ?",
            (second["project_id"], "settings.ini"),
        ).fetchone()
    finally:
        conn.close()
    assert row is not None
    assert row["status"] == "removed"


def test_resume_after_checkpoint_completes_scan(tmp_path: Path, monkeypatch):
    db = tmp_path / "bb.db"
    project_dir = _copy_fixture(tmp_path)

    # Baseline uninterrupted result.
    baseline_db = tmp_path / "baseline.db"
    baseline = scan_project(project_dir, project_name="legacy-sample", db=baseline_db)

    real_upsert = storage.upsert_file
    calls = {"n": 0}

    def flaky_upsert(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise KeyboardInterrupt("simulated interruption")
        return real_upsert(*args, **kwargs)

    monkeypatch.setattr(storage, "upsert_file", flaky_upsert)

    interrupted = None
    try:
        scan_project(
            project_dir,
            project_name="legacy-sample",
            db=db,
            checkpoint_every=1,
        )
    except KeyboardInterrupt:
        interrupted = True

    assert interrupted is True

    conn = storage.open_db(db)
    try:
        scan_row = conn.execute(
            "SELECT * FROM scans WHERE project_id = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()
        checkpoint = conn.execute(
            "SELECT * FROM scan_checkpoints WHERE scan_id = ?",
            (int(scan_row["id"]),),
        ).fetchone()
    finally:
        conn.close()

    assert scan_row["status"] == "running"
    assert checkpoint is not None
    assert int(checkpoint["next_index"]) == 1

    # Resume should complete.
    monkeypatch.setattr(storage, "upsert_file", real_upsert)
    resumed = scan_project(
        project_dir,
        project_name="legacy-sample",
        db=db,
        resume=True,
        checkpoint_every=1,
    )

    assert resumed["status"] == "completed"
    assert resumed["total_files"] == baseline["total_files"]
    assert resumed["analysed_files"] + resumed["skipped_files"] == resumed["total_files"]
    assert resumed["removed_files"] == 0
    assert resumed["dependencies"] == baseline["dependencies"] == 12
    assert resumed["evidence_items"] == baseline["evidence_items"] == 12


def test_three_scans_have_no_dependency_or_evidence_duplication(tmp_path: Path):
    db = tmp_path / "bb.db"

    r1 = scan_project(FIXTURE, project_name="legacy-sample", db=db)
    r2 = scan_project(FIXTURE, project_name="legacy-sample", db=db)
    r3 = scan_project(FIXTURE, project_name="legacy-sample", db=db)

    assert (r1["dependencies"], r1["evidence_items"]) == (12, 12)
    assert (r2["dependencies"], r2["evidence_items"]) == (12, 12)
    assert (r3["dependencies"], r3["evidence_items"]) == (12, 12)

    conn = storage.open_db(db)
    try:
        dep_count = conn.execute("SELECT COUNT(*) AS c FROM dependencies").fetchone()["c"]
        ev_count = conn.execute("SELECT COUNT(*) AS c FROM evidence").fetchone()["c"]
        # Active files only should also be 12/12.
        active_dep = conn.execute(
            """
            SELECT COUNT(*) AS c FROM dependencies d
            JOIN files f ON f.id = d.file_id
            WHERE f.status = 'active'
            """
        ).fetchone()["c"]
        active_ev = conn.execute(
            """
            SELECT COUNT(*) AS c FROM evidence e
            JOIN files f ON f.id = e.file_id
            WHERE f.status = 'active'
            """
        ).fetchone()["c"]
    finally:
        conn.close()

    assert int(dep_count) == 12
    assert int(ev_count) == 12
    assert int(active_dep) == 12
    assert int(active_ev) == 12
