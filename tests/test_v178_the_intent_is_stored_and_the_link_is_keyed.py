"""A proposal stores its replacement kind, and the link is a keyed digest with its algorithm.

The oracle this closes: a plain sha256 over a patch that carries a real secret lets anyone
holding the digest try candidates against it offline. So the digest is keyed, the algorithm
travels beside every digest, a comparison between two different algorithms is refused, and a
row written before the key existed is refused by name rather than accepted down a second path.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from blackbox import linkdigest, storage
from blackbox.repo.apply import ApplyError, apply_proposal
from blackbox.repo.propose import propose_fix
from blackbox.repo.verify import VerifyError, verify_patch
from blackbox.scan import scan_project
from tests.test_v08_helpers import fixed_patch, seed_ready_apply


def _seed_proposal(home: Path) -> tuple[Path, Path, int, int]:
    os.environ["BLACKBOX_HOME"] = str(home)
    db = home / "blackbox.db"
    ws = home / "workspaces" / "demo"
    src = ws / "source"
    src.mkdir(parents=True)
    (ws / "logs").mkdir(parents=True)
    (src / "config.ini").write_text("password=SuperSecret123\n", encoding="utf-8")
    (ws / "meta.json").write_text(
        '{"name":"demo","source_type":"local","source_ref":"local","commit_sha":"abc"}\n',
        encoding="utf-8",
    )
    scan_project(src, project_name="demo", db=db)
    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT id FROM projects WHERE name='demo'").fetchone()
        conn.execute("UPDATE projects SET workspace_path=? WHERE id=?", (str(ws), row["id"]))
        conn.commit()
        item = conn.execute(
            "SELECT id FROM update_items WHERE project_id=? AND reason_code='SEC-SECRET' LIMIT 1",
            (row["id"],),
        ).fetchone()
    finally:
        conn.close()
    res = propose_fix(name="demo", item_id=int(item["id"]), requested_by="blackbox", db=db)
    return ws, db, int(item["id"]), res["proposal_id"]


def test_a_proposal_stores_its_kind_and_a_keyed_digest(tmp_path: Path) -> None:
    home = tmp_path / "home"
    ws, db, item_id, proposal_id = _seed_proposal(home)

    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
        assert row["replacement_kind"] == "redact_placeholder"
        assert row["replacement_ref"] == "REDACTED_SECRET"
        # The recorded algorithm names the key generation that made the digests, so a
        # rotation is visible in the row itself.
        assert row["digest_alg"].startswith(linkdigest.ALG + ":")
        # No patch is stored: the row records the intent and the source it was made
        # against, and the digest names the patch materialised from that file.
        assert str(row["patch_path"] or "") == ""
        assert row["source_path"] == "config.ini"
        assert row["source_line"] == 1
        from blackbox.repo import intent as intent_mod

        again = intent_mod.from_proposal(conn, proposal=row, source_root=ws / "source")
        assert row["patch_sha256"] == linkdigest.digest(
            again.patch_text.encode("utf-8"), alg=row["digest_alg"]
        )
        assert row["patch_sha256"] != __import__("hashlib").sha256(
            again.patch_text.encode("utf-8")
        ).hexdigest()
        evidence = json.loads(row["evidence_json"])
        assert evidence["replacement"]["kind"] == "redact_placeholder"
        assert evidence["materialisation"]["patch_stored"] is False
        assert "SuperSecret123" not in json.dumps(evidence)
    finally:
        conn.close()


def test_a_proposal_without_a_kind_is_refused_not_defaulted(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    conn = storage.open_db(ctx["db"])
    try:
        conn.execute("UPDATE proposals SET replacement_kind = '' WHERE id = ?", (ctx["proposal_id"],))
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])

    assert "proposal_kind_missing" in str(refused.value)


def test_a_legacy_plain_digest_is_refused_rather_than_accepted(tmp_path: Path, monkeypatch) -> None:
    """A dual path would keep the oracle alive: the old row is refused, not tolerated."""

    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    conn = storage.open_db(ctx["db"])
    try:
        conn.execute(
            "UPDATE proposals SET digest_alg = 'sha256', patch_sha256 = ? WHERE id = ?",
            (
                __import__("hashlib").sha256(ctx["patch_text"].encode()).hexdigest(),
                ctx["proposal_id"],
            ),
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])

    assert "proposal_digest_legacy" in str(refused.value)


def test_a_verification_of_a_legacy_proposal_is_refused(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    conn = storage.open_db(ctx["db"])
    try:
        conn.execute(
            "UPDATE proposals SET digest_alg = 'sha256', patch_sha256 = ? WHERE id = ?",
            (
                __import__("hashlib").sha256(ctx["patch_text"].encode()).hexdigest(),
                ctx["proposal_id"],
            ),
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(VerifyError) as refused:
        verify_patch(
            name=ctx["name"],
            patch_path=Path(ctx["patch_path"]),
            proposal_id=ctx["proposal_id"],
            db=ctx["db"],
        )

    assert "proposal_digest_legacy" in str(refused.value)


def test_an_approval_under_another_algorithm_does_not_cover_this_patch(
    tmp_path: Path, monkeypatch
) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    from blackbox import governance

    conn = storage.open_db(ctx["db"])
    try:
        conn.execute("DELETE FROM approvals")
        conn.commit()
        import subprocess

        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ctx["src"], capture_output=True, text=True, check=True
        ).stdout.strip()
        governance.record(
            conn,
            project_id=ctx["project_id"],
            action="apply",
            target_type="proposal",
            target_id=ctx["proposal_id"],
            patch_sha256=linkdigest.digest(ctx["patch_text"].encode(), alg=linkdigest.LEGACY_ALG),
            base_sha=head,
            approved_by="Nour Omar",
            requested_by="blackbox",
            digest_alg=linkdigest.LEGACY_ALG,
        )
    finally:
        conn.close()

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])

    message = str(refused.value)
    assert "approval_digest_alg_mismatch" in message or "approval_patch_mismatch" in message


def test_the_algorithm_has_no_default_that_looks_like_a_legacy_row() -> None:
    """A call site that forgets the argument must fail, not write a legacy-shaped row."""

    from blackbox import governance

    with pytest.raises(TypeError):
        governance.record(  # type: ignore[call-arg]
            None,
            project_id=1,
            action="apply",
            target_type="proposal",
            target_id=1,
            patch_sha256="a" * 64,
            base_sha="b" * 40,
            approved_by="Nour Omar",
        )
