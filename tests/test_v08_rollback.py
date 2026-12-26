from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.repo.apply import ApplyError, apply_proposal, rollback_proposal
from tests.test_v08_helpers import seed_ready_apply
from blackbox.repo.workspace import make_writable_best_effort


def _head(src: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True).stdout.strip()


def _branch(src: Path) -> str:
    return subprocess.run(["git", "branch", "--show-current"], cwd=src, capture_output=True, text=True, check=True).stdout.strip()


def _approve_rollback(ctx: dict, applied: dict) -> int:
    """The decision a rollback now needs, recorded the way the product records one."""

    from blackbox import governance, linkdigest

    conn = storage.open_db(ctx["db"])
    try:
        row = conn.execute(
            "SELECT * FROM applied_proposals WHERE id=?", (int(applied["applied_id"]),)
        ).fetchone()
        return int(
            governance.record(
                conn,
                project_id=ctx["project_id"],
                action="rollback",
                target_type="applied_proposal",
                target_id=int(applied["applied_id"]),
                patch_sha256=str(row["patch_sha256"]),
                base_sha=str(row["base_sha"]),
                target_commit_sha=str(row["apply_commit_sha"]),
                target_branch=str(row["branch_name"]),
                approved_by="Nour Omar",
                requested_by="blackbox",
                digest_alg=linkdigest.current_alg(),
            )["id"]
        )
    finally:
        conn.close()


def test_rollback_happy_path(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    base_sha = _head(ctx["src"])
    applied = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    _approve_rollback(ctx, applied)
    assert applied["status"] == "applied"

    rb = rollback_proposal(name=ctx["name"], applied_id=applied["applied_id"], yes=True, db=ctx["db"], actor="test-applier")
    assert rb["status"] == "rolled_back"
    assert _head(ctx["src"]) == base_sha
    assert _branch(ctx["src"]) == applied["branch"]

    conn = storage.open_db(ctx["db"])
    try:
        row = conn.execute("SELECT * FROM applied_proposals WHERE id=?", (applied["applied_id"],)).fetchone()
        assert row["status"] == "rolled_back"
    finally:
        conn.close()


def test_rollback_refuses_without_yes(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    applied = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    _approve_rollback(ctx, applied)
    with pytest.raises(ApplyError) as e:
        rollback_proposal(name=ctx["name"], applied_id=applied["applied_id"], yes=False, db=ctx["db"], actor="test-applier")
    assert e.value.exit_code == 2


def test_rollback_refuses_dirty_tree(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    applied = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    _approve_rollback(ctx, applied)
    make_writable_best_effort(ctx["src"])
    (ctx["src"] / "dirty.txt").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "add", "dirty.txt"], cwd=ctx["src"], check=True, capture_output=True)
    with pytest.raises(ApplyError) as e:
        rollback_proposal(name=ctx["name"], applied_id=applied["applied_id"], yes=True, db=ctx["db"], actor="test-applier")
    assert e.value.exit_code == 2


def test_rollback_refuses_wrong_status(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    applied = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    _approve_rollback(ctx, applied)
    # mark as failed manually
    conn = storage.open_db(ctx["db"])
    try:
        conn.execute("UPDATE applied_proposals SET status='failed' WHERE id=?", (applied["applied_id"],))
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(ApplyError) as e:
        rollback_proposal(name=ctx["name"], applied_id=applied["applied_id"], yes=True, db=ctx["db"], actor="test-applier")
    assert e.value.exit_code == 2


def test_rollback_refuses_head_mismatch(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    applied = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    _approve_rollback(ctx, applied)
    # create another commit on top
    make_writable_best_effort(ctx["src"])
    (ctx["src"] / "extra.txt").write_text("extra\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=ctx["src"], check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "extra", "--no-gpg-sign"], cwd=ctx["src"], check=True, capture_output=True)
    with pytest.raises(ApplyError) as e:
        rollback_proposal(name=ctx["name"], applied_id=applied["applied_id"], yes=True, db=ctx["db"], actor="test-applier")
    assert e.value.exit_code == 2


def test_rollback_refuses_wrong_branch(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    applied = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    _approve_rollback(ctx, applied)
    # switch to base branch
    make_writable_best_effort(ctx["src"])
    subprocess.run(["git", "checkout", "master"], cwd=ctx["src"], check=True, capture_output=True)
    with pytest.raises(ApplyError) as e:
        rollback_proposal(name=ctx["name"], applied_id=applied["applied_id"], yes=True, db=ctx["db"], actor="test-applier")
    assert e.value.exit_code == 2


def test_rollback_restores_base_sha(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    base_sha = _head(ctx["src"])
    applied = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    _approve_rollback(ctx, applied)
    assert _head(ctx["src"]) != base_sha
    rollback_proposal(name=ctx["name"], applied_id=applied["applied_id"], yes=True, db=ctx["db"], actor="test-applier")
    assert _head(ctx["src"]) == base_sha
