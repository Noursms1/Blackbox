"""Selection is by identity - proposal and patch digest - and recency is not authority.

A row about a different patch says nothing about this one, and a newer row about another
patch must not decide what this patch may do. Supersession is the other thing: a later
decision on the *same* patch and base replaces the earlier one, because the record is
append-only and a decision is never edited.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest

from blackbox import governance, linkdigest, storage
from blackbox.repo.apply import ApplyError, apply_proposal
from tests.test_v08_helpers import seed_ready_apply


def _record(ctx, *, patch_sha: str, decision: str) -> None:
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ctx["src"], capture_output=True, text=True, check=True
    ).stdout.strip()
    conn = storage.open_db(ctx["db"])
    try:
        governance.record(
            conn,
            project_id=ctx["project_id"],
            action="apply",
            target_type="proposal",
            target_id=ctx["proposal_id"],
            patch_sha256=patch_sha,
            base_sha=head,
            approved_by="Nour Omar",
            requested_by="blackbox",
            decision=decision,
            digest_alg=linkdigest.ALG,
        )
    finally:
        conn.close()


def test_a_newer_decision_about_another_patch_does_not_decide_this_one(
    tmp_path: Path, monkeypatch
) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))

    # Newer, and about a patch that is not this one.
    _record(ctx, patch_sha="f" * 64, decision="rejected")

    applied = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert applied["status"] == "applied", applied


def test_a_later_decision_on_the_same_patch_supersedes_the_earlier_one(
    tmp_path: Path, monkeypatch
) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    patch_sha = linkdigest.digest(Path(ctx["patch_path"]).read_bytes())

    _record(ctx, patch_sha=patch_sha, decision="rejected")

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])

    assert "approval_rejected" in str(refused.value)


def test_no_function_on_the_apply_path_selects_a_verification_by_recency() -> None:
    """The dead recency read is gone, and the one ordering left is not a selection."""

    import inspect

    from blackbox import governance
    from blackbox.repo import apply as apply_mod

    # Removed means not in the tree, not "not on the path": each of these was reported
    # removed once while still being defined.
    assert not hasattr(apply_mod, "_get_latest_verification_any")
    assert not hasattr(apply_mod, "_get_latest_fixed_verification")
    assert not hasattr(governance, "latest")

    source = inspect.getsource(apply_mod._verifications_for)
    # It orders for determinism and returns every row; it does not pick one.
    assert "LIMIT 1" not in source
    assert "fetchall()" in source


def test_the_refusal_names_the_oldest_decision_and_the_message_does_not_move(
    tmp_path: Path, monkeypatch
) -> None:
    """A row named in a refusal decides nothing, and its name must not move.

    The message is evidence a reader acts on. Naming the newest unrelated decision made the
    text change when a later row arrived, which is recency deciding what the reader is told
    even though it decided nothing about the outcome.
    """

    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))

    def refusal(patch_sha: str) -> str:
        conn = storage.open_db(ctx["db"])
        try:
            governance.require(
                conn,
                project_id=ctx["project_id"],
                target_type="proposal",
                target_id=ctx["proposal_id"],
                patch_sha256=patch_sha,
                base_sha=subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    cwd=ctx["src"],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.strip(),
                action="apply",
                applied_by="test-applier",
            )
        except governance.ApprovalRefused as refused:
            return str(refused)
        finally:
            conn.close()
        raise AssertionError("the refusal did not happen")

    first = refusal("c" * 64)
    _record(ctx, patch_sha="a" * 64, decision="rejected")
    _record(ctx, patch_sha="b" * 64, decision="rejected")
    second = refusal("c" * 64)
    assert second == first, "a newer unrelated decision must not change what the refusal says"


def test_a_newer_verification_of_another_patch_does_not_hide_the_matching_one(
    tmp_path: Path, monkeypatch
) -> None:
    """The other direction: an old matching row wins over a newer row about another patch.

    Seeded state, not a verification the real path can produce: a newer row naming this
    proposal but a different patch, with the result that would refuse if recency chose it.
    The apply must still find the row that matches, because selection is by identity.
    """

    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))

    other_sha = linkdigest.digest(b"a patch that is not this one")
    conn = storage.open_db(ctx["db"])
    try:
        conn.execute(
            "INSERT INTO verifications(proposal_id, project_id, item_id, patch_sha256,"
            " digest_alg, created_at, result, exit_code, summary, details_json, actor)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                ctx["proposal_id"], ctx["project_id"], ctx["item_id"], other_sha,
                linkdigest.current_alg(), "2099-01-01T00:00:00Z", "not_fixed", 0,
                "a newer row about a different patch", "{}", "seeding a state",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    applied = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert applied["status"] == "applied", applied
