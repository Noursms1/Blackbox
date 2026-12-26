from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from blackbox.cli import main
from tests.test_v08_helpers import seed_ready_apply


def _head(src: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True).stdout.strip()


def _branch(src: Path) -> str:
    return subprocess.run(["git", "branch", "--show-current"], cwd=src, capture_output=True, text=True, check=True).stdout.strip()


def test_apply_rollback_roundtrip_cli(tmp_path: Path, monkeypatch, capsys) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    base_sha = _head(ctx["src"])

    # Apply via CLI
    res = main(
        [
            "repo",
            "apply",
            "--applied-by",
            "test-applier",
            ctx["name"],
            "--proposal",
            str(ctx["proposal_id"]),
            "--yes",
            "--db",
            str(ctx["db"]),
        ]
    )
    assert res == 0
    captured = capsys.readouterr()
    m = re.search(r"applied_id:\s*(\d+)", captured.out)
    assert m is not None
    applied_id = int(m.group(1))
    applied_branch = _branch(ctx["src"])
    assert applied_branch.startswith("blackbox/apply/")
    assert _head(ctx["src"]) != base_sha

    # The decision a rollback needs, recorded before the act it authorises.
    from blackbox import governance, linkdigest, storage

    conn = storage.open_db(ctx["db"])
    try:
        row = conn.execute(
            "SELECT * FROM applied_proposals WHERE id=?", (int(applied_id),)
        ).fetchone()
        governance.record(
            conn,
            project_id=ctx["project_id"],
            action="rollback",
            target_type="applied_proposal",
            target_id=int(applied_id),
            patch_sha256=str(row["patch_sha256"]),
            base_sha=str(row["base_sha"]),
            target_commit_sha=str(row["apply_commit_sha"]),
            target_branch=str(row["branch_name"]),
            approved_by="Nour Omar",
            requested_by="blackbox",
            digest_alg=linkdigest.current_alg(),
        )
    finally:
        conn.close()

    # Rollback via CLI using captured applied_id
    capsys.readouterr()  # clear
    res = main(
        [
            "repo",
            "rollback",
            ctx["name"],
            "--rollback",
            str(applied_id),
            "--rolled-back-by",
            "test-applier",
            "--yes",
            "--db",
            str(ctx["db"]),
        ]
    )
    assert res == 0
    captured = capsys.readouterr()
    assert res == 0

    # HEAD restored to base, still on apply branch
    assert _head(ctx["src"]) == base_sha
    assert _branch(ctx["src"]) == applied_branch
