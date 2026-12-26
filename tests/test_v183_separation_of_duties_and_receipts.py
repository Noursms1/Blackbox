"""Separation of duties, and a receipt that says what happened rather than claiming atomicity.

Three identities have to be distinct - the thing that proposed, the person who approved, and the
thing that applied - and each way of failing that is a refusal with its own name. The apply itself
is a git commit and a database row, which are not one transaction, so the record reserves a receipt
under the approval's nonce before anything runs and settles it afterwards. A crash between those
two points leaves `reserved`, and `reconcile` settles it from git rather than guessing.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from blackbox import governance, linkdigest, storage
from blackbox.repo.apply import ApplyError, apply_proposal
from tests.test_v08_helpers import seed_ready_apply

PATCH = "a" * 64
BASE = "b" * 40


def _record(conn, **overrides):
    kwargs = dict(
        project_id=1,
        action="apply",
        target_type="proposal",
        target_id=7,
        patch_sha256=PATCH,
        base_sha=BASE,
        approved_by="Nour Omar",
        requested_by="blackbox",
        digest_alg=linkdigest.ALG,
    )
    kwargs.update(overrides)
    return governance.record(conn, **kwargs)


def _db(tmp_path: Path):
    conn = storage.open_db(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO projects(id, name, source_type, source_ref, root_path, created_at) VALUES"
        " (1, 'demo', 'local', 'local', '/tmp/demo', '2026-01-01T00:00:00Z')"
    )
    conn.commit()
    # Who proposed proposal 7, recorded where a proposal records it: bound to this patch and
    # this base, and read by both the approval and the apply.
    governance.record_proposer(
        conn, project_id=1, proposal_id=7, patch_sha256=PATCH, base_sha=BASE, proposer="blackbox"
    )
    return conn


def test_the_proposer_must_be_an_identity_and_not_the_approver(tmp_path: Path) -> None:
    conn = _db(tmp_path)
    with pytest.raises(governance.ApprovalRefused) as empty:
        _record(conn, requested_by="")
    assert empty.value.reason == governance.REQUESTED_BY_NOT_AN_IDENTITY
    with pytest.raises(governance.ApprovalRefused) as placeholder:
        _record(conn, requested_by="local-user")
    assert placeholder.value.reason == governance.REQUESTED_BY_NOT_AN_IDENTITY
    with pytest.raises(governance.ApprovalRefused) as same:
        _record(conn, requested_by="Nour Omar")
    assert same.value.reason == governance.NOT_SEPARATED


def test_require_refuses_an_applier_who_is_the_proposer_or_a_placeholder(tmp_path: Path) -> None:
    conn = _db(tmp_path)
    _record(conn)
    with pytest.raises(governance.ApprovalRefused) as same:
        governance.require(
            conn,
            project_id=1,
            target_type="proposal",
            target_id=7,
            patch_sha256=PATCH,
            base_sha=BASE,
            applied_by="blackbox",
        )
    assert same.value.reason == governance.APPLIER_IS_THE_PROPOSER
    with pytest.raises(governance.ApprovalRefused) as placeholder:
        governance.require(
            conn,
            project_id=1,
            target_type="proposal",
            target_id=7,
            patch_sha256=PATCH,
            base_sha=BASE,
            applied_by="local-user",
        )
    assert placeholder.value.reason == governance.APPLIER_NOT_AN_IDENTITY


def test_a_row_written_before_the_rule_is_refused_by_name(tmp_path: Path) -> None:
    """The same shape as the legacy digest rows: unprovable is refused, not assumed."""

    conn = _db(tmp_path)
    _record(conn)
    conn.execute("UPDATE approvals SET separation_version = 0")
    conn.commit()
    with pytest.raises(governance.ApprovalRefused) as refused:
        governance.require(
            conn,
            project_id=1,
            target_type="proposal",
            target_id=7,
            patch_sha256=PATCH,
            base_sha=BASE,
            applied_by="test-applier",
        )
    assert refused.value.reason == governance.SEPARATION_UNPROVABLE


def test_each_approval_carries_its_own_nonce(tmp_path: Path) -> None:
    conn = _db(tmp_path)
    first = _record(conn)
    second = _record(conn)
    assert first["nonce"] and second["nonce"]
    assert first["nonce"] != second["nonce"], "the nonce comes from the act, not from a caller"


def test_one_nonce_is_one_request(tmp_path: Path) -> None:
    conn = _db(tmp_path)
    approval = _record(conn)
    fields = governance.receipt_fields(
        project_id=1,
        action="apply",
        target_type="proposal",
        target_id=7,
        patch_sha256=PATCH,
        base_sha=BASE,
        approved_by="Nour Omar",
    )
    digest = linkdigest.digest(json.dumps(fields, sort_keys=True).encode())
    reserved = governance.reserve(
        conn,
        approval=approval,
        applied_by="test-applier",
        request_digest=digest,
        digest_alg=linkdigest.ALG,
        patch_sha256=PATCH,
        branch_name="blackbox/apply/p7-i1-aaaaaaaa",
    )
    assert reserved["state"] == "reserved"
    again = governance.reserve(
        conn,
        approval=approval,
        applied_by="test-applier",
        request_digest=digest,
        digest_alg=linkdigest.ALG,
        patch_sha256=PATCH,
        branch_name="blackbox/apply/p7-i1-aaaaaaaa",
    )
    assert again["state"] == "existing"
    other = linkdigest.digest(b"a different request")
    with pytest.raises(governance.ApprovalRefused) as reused:
        governance.reserve(
            conn,
            approval=approval,
            applied_by="test-applier",
            request_digest=other,
            digest_alg=linkdigest.ALG,
            patch_sha256=PATCH,
            branch_name="blackbox/apply/p7-i1-aaaaaaaa",
        )
    assert reused.value.reason == governance.NONCE_REUSE


# -- reconciliation, the half a crash needs ----------------------------------------------
#
# What these two hold is the settling, not the crash: the state is built here and the commit
# is real, so a probe that invented an outcome would fail them. The crash-point tests - a
# child killed at each of the three points, with the assertion in the parent - are the other
# half of B-10 and are not written here.


def test_the_probe_answers_from_the_commit_and_not_from_the_receipt(tmp_path: Path) -> None:
    from blackbox.repo.apply import _reconcile_probe

    ctx = seed_ready_apply(tmp_path)
    src = ctx["src"]
    base = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True
    ).stdout.strip()
    branch = "blackbox/apply/p1-i1-aaaaaaaa"
    receipt = {
        "branch_name": branch,
        "base_sha": base,
        "target_id": ctx["proposal_id"],
        "patch_sha256": "a" * 64,
    }

    # No branch: the attempt never reached its commit.
    state, result = _reconcile_probe(receipt, src, ctx["home"])
    assert state == governance.FAILED
    assert "no commit" in result["reason"]

    # A branch at the base and no commit on it: interrupted, not failed and not applied.
    subprocess.run(["git", "branch", branch], cwd=src, check=True)
    state, result = _reconcile_probe(receipt, src, ctx["home"])
    assert state == governance.INTERRUPTED
    assert "holds no commit" in result["reason"]

    # A commit whose parent is the base: applied, and the commit is named.
    subprocess.run(["git", "checkout", branch], cwd=src, check=True)
    (Path(src) / "applied.txt").write_text("applied\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=src, check=True)
    subprocess.run(["git", "commit", "-m", "apply", "--no-gpg-sign"], cwd=src, check=True)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True
    ).stdout.strip()
    state, result = _reconcile_probe(receipt, src, ctx["home"])
    assert state == governance.APPLIED
    assert result["apply_commit_sha"] == commit


def test_an_apply_that_died_after_its_commit_is_settled_from_that_commit(
    tmp_path: Path, monkeypatch
) -> None:
    """The state a kill after the commit leaves, reached through the real apply first."""

    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    applied = apply_proposal(
        actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"]
    )
    commit = applied["apply_commit_sha"]

    # Nothing in the repository is rewound: HEAD is the apply commit, exactly as a kill
    # after the commit leaves it. Only the record is put back to "an attempt, outcome
    # unknown", which is what the process that died would have left.
    conn = storage.open_db(ctx["db"])
    conn.execute("UPDATE apply_receipts SET state='reserved', result_json='', apply_commit_sha=''")
    conn.execute("UPDATE applied_proposals SET status='applying', apply_commit_sha=NULL")
    conn.commit()
    conn.close()

    again = apply_proposal(
        actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"]
    )
    assert again["status"] == governance.ALREADY_APPLIED
    assert again["apply_commit_sha"] == commit

    conn = storage.open_db(ctx["db"])
    try:
        receipt = conn.execute("SELECT * FROM apply_receipts").fetchone()
        row = conn.execute("SELECT status, apply_commit_sha FROM applied_proposals").fetchone()
    finally:
        conn.close()
    assert receipt["state"] == governance.APPLIED
    assert receipt["apply_commit_sha"] == commit
    assert row["status"] == "applied" and row["apply_commit_sha"] == commit
