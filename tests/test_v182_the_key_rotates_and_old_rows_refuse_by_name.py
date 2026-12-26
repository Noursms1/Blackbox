"""Rotating the link key invalidates what was recorded under the old one, by name.

Three properties, each asserted rather than asserted-about:

- generation never writes over a key: the key is created once, and a rotation retires the old
  file under its own name instead of replacing it;
- a rotation is visible in the rows it invalidates: every digest records the generation that
  made it, so an old verification refuses with `digest_key_rotated` and not with a patch that
  looks changed;
- a platform that cannot express the key file's mode gets a named refusal, because a key whose
  permissions cannot be set is not a key with the property this build claims for it.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from blackbox import linkdigest, storage
from blackbox.repo.apply import ApplyError, apply_proposal
from tests.test_v08_helpers import seed_ready_apply


def test_the_key_is_created_once_and_never_written_over(tmp_path: Path) -> None:
    os.environ["BLACKBOX_HOME"] = str(tmp_path / "home")
    first = linkdigest.load_key()
    second = linkdigest.load_key()
    assert first == second, "a second load must read the key, not replace it"
    path = linkdigest.key_path()
    planted = b"x" * linkdigest.KEY_BYTES
    path.write_bytes(planted)
    assert linkdigest.load_key() == planted, "an existing key is never overwritten"


def test_the_key_file_is_0600(tmp_path: Path) -> None:
    os.environ["BLACKBOX_HOME"] = str(tmp_path / "home")
    linkdigest.load_key()
    mode = linkdigest.key_path().stat().st_mode & 0o777
    assert mode == 0o600, f"the key is {oct(mode)}, not 0o600"


def test_rotation_retires_the_old_key_and_creates_the_next(tmp_path: Path) -> None:
    os.environ["BLACKBOX_HOME"] = str(tmp_path / "home")
    old = linkdigest.load_key()
    res = linkdigest.rotate()
    assert res["retired"] == linkdigest.key_id(old)
    assert res["current"] != res["retired"]
    assert Path(res["retired_path"]).read_bytes() == old, "the old key is kept, not destroyed"
    assert linkdigest.load_key() != old
    assert linkdigest.current_alg() == res["algorithm"]


def test_rotation_never_writes_over_a_retired_key(tmp_path: Path) -> None:
    os.environ["BLACKBOX_HOME"] = str(tmp_path / "home")
    key = linkdigest.load_key()
    retired = linkdigest.key_path().with_name(f"{linkdigest.KEY_NAME}.retired-{linkdigest.key_id(key)}")
    retired.write_bytes(b"y" * linkdigest.KEY_BYTES)
    with pytest.raises(linkdigest.LinkDigestError) as refused:
        linkdigest.rotate()
    assert "never writes over a key" in str(refused.value)
    assert linkdigest.load_key() == key, "a refused rotation leaves the live key alone"


def test_rotation_without_a_key_is_a_refusal(tmp_path: Path) -> None:
    os.environ["BLACKBOX_HOME"] = str(tmp_path / "home")
    with pytest.raises(linkdigest.LinkKeyMissing):
        linkdigest.rotate()


def test_a_platform_that_cannot_set_the_mode_is_a_named_refusal(tmp_path: Path) -> None:
    os.environ["BLACKBOX_HOME"] = str(tmp_path / "home")
    assert linkdigest.permission_refusal("posix") is None
    with pytest.raises(linkdigest.LinkKeyPermissionUnsupported) as refused:
        linkdigest.load_key(platform="nt")
    assert "link_key_permission_unsupported" in str(refused.value)
    with pytest.raises(linkdigest.LinkKeyPermissionUnsupported):
        linkdigest.rotate(platform="nt")
    with pytest.raises(linkdigest.LinkKeyPermissionUnsupported):
        linkdigest.digest(b"material", platform="nt")


def test_a_rotation_makes_an_old_verification_refuse_by_name(tmp_path: Path) -> None:
    """The real path: propose (as this build writes one), verify, rotate, apply."""

    ctx = seed_ready_apply(tmp_path)
    os.environ["BLACKBOX_HOME"] = str(ctx["home"])
    conn = storage.open_db(ctx["db"])
    try:
        proposal = conn.execute(
            "SELECT digest_alg FROM proposals WHERE id = ?", (ctx["proposal_id"],)
        ).fetchone()
        verification = conn.execute(
            "SELECT digest_alg FROM verifications WHERE proposal_id = ?", (ctx["proposal_id"],)
        ).fetchone()
    finally:
        conn.close()
    assert proposal["digest_alg"].startswith(linkdigest.ALG + ":"), (
        "the proposal records the key generation that made its digest"
    )
    assert verification["digest_alg"] == proposal["digest_alg"]

    rotation = linkdigest.rotate()

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    message = str(refused.value)
    assert "digest_key_rotated" in message, message
    assert rotation["retired"] in message and rotation["current"] in message
    assert "Patch SHA-256 mismatch" not in message, (
        "a rotated key must not read as a patch that changed"
    )
