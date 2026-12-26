"""A verification names the proposal it verified, or the apply that needs it cannot find it.

`repo verify` wrote a row naming the project and the item and no proposal; `repo apply`
looks verifications up by proposal. So the two stages never met: a caller who ran verify
and then apply was told to run verify. The only rows with a proposal were the ones a test
wrote by hand, which is why the suite was green.

These tests hold the link: a real verify with a proposal records the proposal and the patch
digest, an apply after it gets past the verification gate to the approval gate, a
verification of a different patch is refused rather than counted, and the refusal an
unverified apply gets names what is missing.
"""

from __future__ import annotations

import subprocess

import hashlib
import json
import os
from pathlib import Path

import pytest

from blackbox import governance, linkdigest, storage
from blackbox.repo.apply import ApplyError, apply_proposal
from blackbox.repo.verify import VerifyError, verify_patch

from tests.test_v08_helpers import (
    fixed_patch,
    insert_proposal,
    seed_project_and_item,
    seed_workspace,
)


def _seed(tmp_path: Path, *, patch_text: str | None = None, approve: bool = False):
    """A proposal for a real patch, and - when asked - the approval it needs.

    The approval is recorded here so that a test about the verification gate is not
    stopped by the approval gate that runs before it. No verification row is written:
    that is what the test under it produces.
    """

    home, db, src = seed_workspace(tmp_path)
    os.environ["BLACKBOX_HOME"] = str(home)
    project_id, item_id = seed_project_and_item(home, db, "demo", src)
    text = patch_text or fixed_patch()
    patch_path = tmp_path / "fix.patch"
    patch_path.write_text(text, encoding="utf-8")
    conn = storage.open_db(db)
    try:
        proposal_id = insert_proposal(
            conn,
            project_id=project_id,
            item_id=item_id,
            patch_path=patch_path,
            patch_text=text,
            base_sha=subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True
            ).stdout.strip(),
        )
        if approve:
            head = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True
            ).stdout.strip()
            governance.record(
                conn,
                project_id=project_id,
                action="apply",
                target_type="proposal",
                target_id=proposal_id,
                patch_sha256=__import__("blackbox.linkdigest", fromlist=["digest"]).digest(
                    text.encode("utf-8")
                ),
                base_sha=head,
                approved_by="Nour Omar",
                requested_by="blackbox",
                scope={"item_ids": [item_id]},
                # The generation that made this digest, not the bare family name: a new row
                # that recorded the family would be indistinguishable from a pre-rotation one
                # (see test_v179).
                digest_alg=linkdigest.current_alg(),
            )
    finally:
        conn.close()
    return home, db, src, project_id, item_id, proposal_id, patch_path


def _rows(db: Path) -> list[dict]:
    conn = storage.open_db(db)
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM verifications ORDER BY id").fetchall()]
    finally:
        conn.close()


def test_a_real_verify_then_a_real_apply_gets_past_the_verification_gate(tmp_path: Path, monkeypatch) -> None:
    home, db, src, project_id, item_id, proposal_id, patch_path = _seed(tmp_path, approve=True)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    res = verify_patch(
        name="demo", patch_path=patch_path, proposal_id=proposal_id, db=db
    )
    assert res["result"] == "fixed", res

    # Before the link existed this raised "No verification found for proposal (run repo
    # verify first)" on a caller who had just run verify: the row it wrote named no
    # proposal. Now the apply finds the row and applies.
    applied = apply_proposal(actor="test-applier", name="demo", proposal_id=proposal_id, yes=True, db=db)
    assert applied["status"] == "applied", applied
    # The apply links the row it used, and that row is the one verify wrote for this
    # proposal - the pre-apply re-verification writes another, and both name the proposal.
    conn = storage.open_db(db)
    try:
        linked = conn.execute(
            "SELECT verification_id FROM applied_proposals WHERE id = ?", (applied["applied_id"],)
        ).fetchone()[0]
        row = conn.execute("SELECT * FROM verifications WHERE id = ?", (linked,)).fetchone()
    finally:
        conn.close()
    assert row is not None
    assert row["proposal_id"] == proposal_id
    assert row["patch_sha256"] == applied["patch_sha256"]


def test_the_verification_records_the_proposal_and_the_patch(tmp_path: Path, monkeypatch) -> None:
    home, db, src, project_id, item_id, proposal_id, patch_path = _seed(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    res = verify_patch(name="demo", patch_path=patch_path, proposal_id=proposal_id, db=db)

    rows = _rows(db)
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["proposal_id"] == proposal_id
    from blackbox import linkdigest

    assert row["patch_sha256"] == linkdigest.digest(patch_path.read_bytes())
    assert row["digest_alg"] == linkdigest.current_alg(create=False)
    assert row["result"] == "fixed"
    assert res["proposal_id"] == proposal_id
    assert res["patch_sha256"] == row["patch_sha256"]
    # The item came from the proposal, so a caller does not have to name it twice.
    assert row["item_id"] == item_id


def test_a_verification_of_another_patch_is_refused(tmp_path: Path, monkeypatch) -> None:
    home, db, src, project_id, item_id, proposal_id, patch_path = _seed(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    other = tmp_path / "other.patch"
    other.write_text(fixed_patch() + "\n", encoding="utf-8")

    with pytest.raises(VerifyError) as refused:
        verify_patch(name="demo", patch_path=other, proposal_id=proposal_id, db=db)

    assert "not evidence about another" in str(refused.value)
    assert _rows(db) == [], "a refused verification must not record a row"


def test_the_refusal_names_what_is_missing(tmp_path: Path, monkeypatch) -> None:
    home, db, src, project_id, item_id, proposal_id, patch_path = _seed(tmp_path, approve=True)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", name="demo", proposal_id=proposal_id, yes=True, db=db)

    message = str(refused.value)
    from blackbox import linkdigest

    digest = linkdigest.digest(patch_path.read_bytes())
    assert str(proposal_id) in message
    assert digest[:12] in message
    assert "run repo verify first" not in message
    assert "run repo verify first" not in json.dumps({"m": message})


def test_an_unlinked_verification_is_a_different_refusal(tmp_path: Path, monkeypatch) -> None:
    """A verification that exists but names no proposal is not "no verification".

    One message for both facts is how a caller who had just run verify was told to run it.
    """

    home, db, src, project_id, item_id, proposal_id, patch_path = _seed(tmp_path, approve=True)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    conn = storage.open_db(db)
    try:
        conn.execute(
            "INSERT INTO verifications(proposal_id, project_id, item_id, patch_sha256,"
            " created_at, result, exit_code, summary, details_json, actor)"
            " VALUES (NULL, ?, ?, '', '2026-01-01T00:00:00Z', 'fixed', 0, 'unlinked', '{}', 'test')",
            (project_id, item_id),
        )
        conn.commit()
        unlinked_id = int(conn.execute("SELECT MAX(id) FROM verifications").fetchone()[0])
    finally:
        conn.close()

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", name="demo", proposal_id=proposal_id, yes=True, db=db)

    message = str(refused.value)
    assert "verification_unlinked" in message, message
    assert str(unlinked_id) in message
    # The message must say a verification exists that cannot be attributed to this
    # proposal, not that nothing was verified.
    assert "cannot be attributed" in message
    assert "verification_missing" not in message
    assert "run repo verify first" not in message


def test_a_seeded_state_cannot_be_fixed() -> None:
    """The helper that seeds a state refuses the one result that must be earned."""

    import sqlite3

    from tests.test_v08_helpers import seed_verification_state

    conn = sqlite3.connect(":memory:")
    try:
        with pytest.raises(AssertionError):
            seed_verification_state(
                conn, project_id=1, proposal_id=1, item_id=1, result="fixed"
            )
    finally:
        conn.close()


def test_a_verification_of_a_different_patch_is_its_own_refusal(tmp_path: Path, monkeypatch) -> None:
    """A row that names this proposal but not this patch is neither missing nor unlinked."""

    home, db, src, project_id, item_id, proposal_id, patch_path = _seed(tmp_path, approve=True)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    # The real path verifies patch A, so the row names the proposal and digest A.
    first = verify_patch(name="demo", patch_path=patch_path, proposal_id=proposal_id, db=db)
    assert first["result"] == "fixed", first

    # The proposal moves to patch B without a new verification: the state under test.
    second = tmp_path / "second.patch"
    second.write_text(fixed_patch() + "\n", encoding="utf-8")
    import subprocess

    from blackbox import linkdigest

    second_sha = linkdigest.digest(second.read_bytes())
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True
    ).stdout.strip()
    conn = storage.open_db(db)
    try:
        conn.execute(
            "UPDATE proposals SET patch_path = ?, patch_sha256 = ? WHERE id = ?",
            (str(second), second_sha, proposal_id),
        )
        # The proposer record is bound to the patch, so a fixture that moves the proposal to
        # another patch has to move the record with it or the apply refuses the attribution
        # before the gate under test is reached. This is fixture state, not a product path:
        # the product binds one patch per proposal and a new patch means a new proposal.
        conn.execute("DELETE FROM proposal_proposers WHERE proposal_id = ?", (proposal_id,))
        conn.commit()
        governance.record_proposer(
            conn,
            project_id=project_id,
            proposal_id=proposal_id,
            patch_sha256=second_sha,
            base_sha=head,
            proposer="blackbox",
        )
        # The new patch is approved, so the approval gate lets the apply through and the
        # verification gate is the one that speaks.
        governance.record(
            conn,
            project_id=project_id,
            action="apply",
            target_type="proposal",
            target_id=proposal_id,
            patch_sha256=second_sha,
            base_sha=head,
            approved_by="Nour Omar",
            requested_by="blackbox",
            digest_alg=linkdigest.current_alg(),
        )
    finally:
        conn.close()

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", name="demo", proposal_id=proposal_id, yes=True, db=db)

    message = str(refused.value)
    assert "verification_patch_mismatch" in message, message
    assert "verification_missing" not in message
    assert "verification_unlinked" not in message
