"""A scan record names the tree it read and the engine that read it.

Before this, a scan row carried a commit and nothing else: no engine commit, no
manifest, and no statement of whether the tree was dirty. The only place both
commits sat together was the analysis record around the scan, so an item exported
from the ledger could not say what produced it. These tests hold the row itself.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from blackbox import provenance, storage
from blackbox.scan import scan_project
from blackbox.scanner import analyse_project

ENGINE = "a" * 40


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True
    ).stdout


def _repo(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text("print('hello')\n", encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "scan@example.invalid")
    _git(root, "config", "user.name", "scan test")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "the tree as it was")


def _scan(tree: Path, db: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setenv("BLACKBOX_ENGINE_COMMIT", ENGINE)
    return scan_project(tree, project_name="p", db=db)


def _row(db: Path) -> dict:
    conn = storage.open_db(db)
    row = conn.execute(
        "SELECT commit_sha, engine_version, engine_commit, tree_dirty, tree_manifest_sha256"
        " FROM scans ORDER BY id DESC LIMIT 1"
    ).fetchone()
    conn.close()
    return dict(row)


def test_a_scan_records_the_tree_the_engine_and_the_manifest(tmp_path, monkeypatch):
    tree = tmp_path / "tree"
    _repo(tree)
    db = tmp_path / "b.db"
    _scan(tree, db, monkeypatch)

    row = _row(db)
    assert row["commit_sha"] == _git(tree, "rev-parse", "HEAD").strip()
    assert row["engine_commit"] == ENGINE
    assert row["engine_version"].startswith("0.8.")
    assert row["tree_dirty"] == 0
    assert len(row["tree_manifest_sha256"]) == 64


def test_the_manifest_is_the_one_the_report_computes_for_the_same_tree(tmp_path, monkeypatch):
    tree = tmp_path / "tree"
    _repo(tree)
    db = tmp_path / "b.db"
    _scan(tree, db, monkeypatch)

    report = analyse_project(tree)
    measured = next(
        entry for entry in report["provenance"]["entries"] if entry["state"] == "measured_this_run"
    )
    assert _row(db)["tree_manifest_sha256"] == measured["source"]["manifest_sha256"]


def test_a_dirty_tree_is_recorded_as_dirty_and_moves_the_manifest(tmp_path, monkeypatch):
    tree = tmp_path / "tree"
    _repo(tree)
    db = tmp_path / "b.db"
    _scan(tree, db, monkeypatch)
    clean = _row(db)

    (tree / "app.py").write_text("print('hello, world')\n", encoding="utf-8")
    _scan(tree, db, monkeypatch)
    dirty = _row(db)

    assert clean["tree_dirty"] == 0 and dirty["tree_dirty"] == 1
    assert dirty["commit_sha"] == clean["commit_sha"]
    assert dirty["tree_manifest_sha256"] != clean["tree_manifest_sha256"]


def test_a_scan_of_a_directory_that_is_not_a_checkout_records_no_commit(tmp_path, monkeypatch):
    tree = tmp_path / "plain"
    tree.mkdir()
    (tree / "app.py").write_text("print('hello')\n", encoding="utf-8")
    db = tmp_path / "b.db"
    _scan(tree, db, monkeypatch)

    row = _row(db)
    assert row["commit_sha"] is None
    assert row["tree_dirty"] is None
    assert row["engine_commit"] == ENGINE
    assert len(row["tree_manifest_sha256"]) == 64


def test_the_manifest_matches_the_contracts_own_construction(tmp_path, monkeypatch):
    tree = tmp_path / "tree"
    _repo(tree)
    db = tmp_path / "b.db"
    _scan(tree, db, monkeypatch)

    conn = storage.open_db(db)
    pairs = [
        {"path": path, "sha256": value}
        for path, value in storage.get_active_file_hashes(conn, 1).items()
    ]
    conn.close()
    assert provenance.manifest(pairs) == _row(db)["tree_manifest_sha256"]
