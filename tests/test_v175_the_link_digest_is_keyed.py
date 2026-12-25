"""The digest that links a verification to a proposal is keyed, and the key is not in the database.

A plain SHA-256 over a patch that carries a real secret is an offline guessing oracle for a
weak secret: everything else in the patch is known. These tests hold the replacement and its
two proofs.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from blackbox import linkdigest, storage


def test_the_digest_is_keyed_and_stable(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BLACKBOX_HOME", str(tmp_path / "home"))
    material = b"--- a/config.ini\n+++ b/config.ini\n"

    first = linkdigest.digest(material)
    second = linkdigest.digest(material)

    assert first == second
    assert first != hashlib.sha256(material).hexdigest()
    assert linkdigest.matches(first, material)
    assert not linkdigest.matches(first, material + b" ")


def test_two_keys_give_two_digests(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    material = b"the same bytes"
    with_key_one = linkdigest.digest(material)

    linkdigest.key_path().unlink()
    with_key_two = linkdigest.digest(material)

    assert with_key_one != with_key_two
    assert not linkdigest.matches(with_key_one, material)


def test_the_key_is_not_in_the_database(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    conn = storage.open_db()
    conn.close()

    key = linkdigest.load_key()
    db_path = storage.resolve_db_path()
    assert db_path.exists()
    assert linkdigest.key_is_outside(db_path, key), (
        "the key's bytes appear in the database file, which leaves the oracle intact"
    )
    assert linkdigest.key_path().parent == db_path.parent
    assert linkdigest.key_path() != db_path
    # And the key file is not readable by anyone else.
    assert oct(linkdigest.key_path().stat().st_mode & 0o777) == oct(0o600)


def test_without_the_key_a_comparison_fails_closed(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BLACKBOX_HOME", str(tmp_path / "home"))
    material = b"material"
    recorded = linkdigest.digest(material)

    linkdigest.key_path().unlink()

    with pytest.raises(linkdigest.LinkKeyMissing):
        linkdigest.matches(recorded, material)


def test_a_legacy_row_keeps_the_algorithm_it_was_written_with(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BLACKBOX_HOME", str(tmp_path / "home"))
    material = b"legacy material"

    assert linkdigest.digest(material, alg=linkdigest.LEGACY_ALG) == hashlib.sha256(material).hexdigest()
    with pytest.raises(linkdigest.LinkDigestError):
        linkdigest.digest(material, alg="md5")
