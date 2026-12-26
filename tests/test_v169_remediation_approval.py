"""The approval record, and an apply that refuses without one.

`docs/REMEDIATION_POLICY.md` states the shape before the code existed: an approval is a
row naming a person, the exact patch digest and the exact base revision, and the apply
path enforces it in a fixed order - presence, patch, base, decision, expiry. Passing
verification is evidence for the approver, never authority for the tool, so a green
verification with no approval is a refusal.

These tests hold the record's own rules and the refusal an unapproved apply gets. They
fail on the commit before this one, where `blackbox/governance.py` does not exist and
apply proceeds on `--yes` alone.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from blackbox import governance, storage
from blackbox.repo.apply import ApplyError, apply_proposal
from tests.test_v08_helpers import seed_ready_apply

PATCH = "a" * 64
BASE = "b" * 40


def _db(tmp_path: Path):
    conn = storage.open_db(tmp_path / "approvals.db")
    conn.execute(
        "INSERT INTO projects(name, root_path, created_at) VALUES ('p', '/tmp/p', '2026-12-26T00:00:00+00:00')"
    )
    conn.commit()
    # Proposal 7 records who proposed it, bound to this patch and this base: an approval is
    # recorded against that record, and an apply reads it.
    governance.record_proposer(
        conn, project_id=1, proposal_id=7, patch_sha256=PATCH, base_sha=BASE, proposer="blackbox"
    )
    return conn


def _record(conn, **overrides):
    kwargs = dict(
        project_id=1,
        action="apply",
        target_type="proposal",
        target_id=7,
        patch_sha256=PATCH,
        base_sha=BASE,
        approved_by="Nour Omar",
        digest_alg="sha256",
    )
    kwargs.update(overrides)
    kwargs.setdefault("requested_by", "blackbox")
    return governance.record(conn, **kwargs)


def _require(conn, **overrides):
    kwargs = dict(
        project_id=1,
        target_type="proposal",
        target_id=7,
        patch_sha256=PATCH,
        base_sha=BASE,
        applied_by="test-applier",
    )
    kwargs.update(overrides)
    return governance.require(conn, **kwargs)


def test_an_approved_row_covers_its_patch_and_base(tmp_path: Path):
    conn = _db(tmp_path)
    approval = _record(conn)
    assert approval["decision"] == "approved"
    assert approval["approved_by"] == "Nour Omar"
    assert approval["expires_at"], "an approval that never expires is not a decision"
    assert _require(conn)["id"] == approval["id"]


def test_no_row_is_a_refusal_not_a_prompt(tmp_path: Path):
    conn = _db(tmp_path)
    with pytest.raises(governance.ApprovalRefused) as caught:
        _require(conn)
    assert caught.value.reason == governance.MISSING


def test_a_changed_byte_voids_the_approval(tmp_path: Path):
    conn = _db(tmp_path)
    _record(conn)
    with pytest.raises(governance.ApprovalRefused) as caught:
        _require(conn, patch_sha256="c" * 64)
    assert caught.value.reason == governance.PATCH_MISMATCH


def test_a_moved_base_voids_the_approval(tmp_path: Path):
    conn = _db(tmp_path)
    _record(conn)
    with pytest.raises(governance.ApprovalRefused) as caught:
        _require(conn, base_sha="d" * 40)
    assert caught.value.reason == governance.BASE_MISMATCH


def test_an_expired_approval_is_a_refusal(tmp_path: Path):
    conn = _db(tmp_path)
    _record(conn, now="2026-01-01T00:00:00+00:00", expires_in_days=1)
    with pytest.raises(governance.ApprovalRefused) as caught:
        _require(conn, now="2026-06-01T00:00:00+00:00")
    assert caught.value.reason == governance.EXPIRED_APPROVAL


def test_a_rejected_row_is_not_an_approval(tmp_path: Path):
    conn = _db(tmp_path)
    _record(conn, decision="rejected")
    with pytest.raises(governance.ApprovalRefused) as caught:
        _require(conn)
    assert caught.value.reason == governance.REJECTED_APPROVAL


@pytest.mark.parametrize("identity", ["", "   ", "local-user", "agent", "system"])
def test_an_approval_must_name_a_person(tmp_path: Path, identity: str):
    conn = _db(tmp_path)
    with pytest.raises(governance.ApprovalRefused) as caught:
        _record(conn, approved_by=identity)
    assert caught.value.reason == governance.NOT_AN_IDENTITY


def test_approvals_are_append_only_and_a_new_row_supersedes(tmp_path: Path):
    conn = _db(tmp_path)
    first = _record(conn)
    second = _record(conn, decision="rejected", supersedes_id=first["id"])
    # the first row is untouched: a decision is never edited
    assert governance.get(conn, first["id"])["decision"] == "approved"
    assert governance.get(conn, second["id"])["supersedes_id"] == first["id"]
    with pytest.raises(governance.ApprovalRefused) as caught:
        _require(conn)
    assert caught.value.reason == governance.REJECTED_APPROVAL, "the later row decides"


def test_every_decision_writes_an_audit_row(tmp_path: Path):
    conn = _db(tmp_path)
    approval = _record(conn)
    _record(conn, decision="rejected", supersedes_id=approval["id"])
    actions = [row["action"] for row in conn.execute("SELECT action FROM audit_log ORDER BY id")]
    assert actions == ["approval.approved", "approval.rejected"]
    detail = conn.execute("SELECT detail FROM audit_log ORDER BY id LIMIT 1").fetchone()["detail"]
    assert str(approval["id"]) in detail and PATCH in detail


# -- the refusal an unapproved apply gets ----------------------------------


def _head(src: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True
    ).stdout.strip()


def test_an_apply_with_no_approval_row_refuses_and_changes_nothing(tmp_path: Path, monkeypatch):
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    conn = storage.open_db(ctx["db"])
    conn.execute("DELETE FROM approvals")
    conn.commit()
    conn.close()
    head_before = _head(ctx["src"])

    with pytest.raises(ApplyError) as caught:
        apply_proposal(actor="test-applier", 
            name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"]
        )
    message = str(caught.value)
    assert governance.MISSING in message, message
    assert _head(ctx["src"]) == head_before, "nothing may be written before the gate"


def test_an_apply_whose_approval_covers_another_base_refuses(tmp_path: Path, monkeypatch):
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    conn = storage.open_db(ctx["db"])
    conn.execute("DELETE FROM approvals")
    conn.commit()
    governance.record(
        conn,
        project_id=ctx["project_id"],
        action="apply",
        target_type="proposal",
        target_id=ctx["proposal_id"],
        patch_sha256=__import__("blackbox.linkdigest", fromlist=["digest"]).digest(
            ctx["patch_text"].encode()
        ),
        base_sha="0" * 40,
        approved_by="Nour Omar",
        requested_by="blackbox",
        digest_alg="hmac-sha256",
    )
    conn.close()
    head_before = _head(ctx["src"])

    with pytest.raises(ApplyError) as caught:
        apply_proposal(actor="test-applier", 
            name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"]
        )
    assert governance.BASE_MISMATCH in str(caught.value)
    assert _head(ctx["src"]) == head_before
