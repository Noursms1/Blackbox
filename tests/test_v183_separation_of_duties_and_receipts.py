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
        conn, approval=approval, applied_by="test-applier", request_digest=digest, digest_alg=linkdigest.ALG
    )
    assert reserved["state"] == "reserved"
    again = governance.reserve(
        conn, approval=approval, applied_by="test-applier", request_digest=digest, digest_alg=linkdigest.ALG
    )
    assert again["state"] == "existing"
    other = linkdigest.digest(b"a different request")
    with pytest.raises(governance.ApprovalRefused) as reused:
        governance.reserve(
            conn, approval=approval, applied_by="test-applier", request_digest=other, digest_alg=linkdigest.ALG
        )
    assert reused.value.reason == governance.NONCE_REUSE
