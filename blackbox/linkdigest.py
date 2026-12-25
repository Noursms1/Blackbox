"""The digest that links a verification to a proposal: keyed, with the key outside the database.

`patch_sha256` was a plain SHA-256 over the patch bytes. When the patch carries a real secret
the digest is an **offline guessing oracle** for a weak one: the rest of the patch is known,
so the only unknown is the value, and anyone holding the digest can try candidates against it
without touching the system. The same is true of a file hash when the file is small and the
secret is the only thing in it that varies.

So the link is an HMAC with a key that never enters the database, and every row records the
algorithm that produced its digest, because a comparison between two digests made by
different functions is not a comparison.

Two properties this module exists to hold, both tested:

- the key is not in the database file - the file is read as bytes and the key is asserted
  absent from it;
- a comparison with the key missing **fails closed**: it raises rather than returning true,
  because a link that silently stops being checked is worse than one that refuses.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from pathlib import Path

#: The algorithm a new row records. The name is stored beside the digest, never assumed.
ALG = "hmac-sha256"
#: The algorithm rows written before this module carry, and the only one they can be read
#: under. It is not upgraded: re-keying a stored digest would pretend it means something new.
LEGACY_ALG = "sha256"
ALGS = (ALG, LEGACY_ALG)

KEY_NAME = "link.key"
KEY_BYTES = 32


class LinkKeyMissing(RuntimeError):
    """The key this comparison needs is not there. A refusal, never a pass."""


class LinkDigestError(RuntimeError):
    """A digest cannot be made or compared, with the reason a caller can print."""


def key_path() -> Path:
    """The key lives beside the database, not in it."""

    from blackbox import storage

    return storage.resolve_db_path().parent / KEY_NAME


def load_key(*, create: bool = True) -> bytes:
    path = key_path()
    if path.exists():
        data = path.read_bytes()
        if len(data) < KEY_BYTES:
            raise LinkDigestError(
                f"the link key at {path} is {len(data)} bytes, shorter than the "
                f"{KEY_BYTES} this build writes: it is not the key it claims to be"
            )
        return data
    if not create:
        raise LinkKeyMissing(
            f"no link key at {path}: a keyed digest cannot be checked without it, and this "
            "refuses rather than comparing an unkeyed digest as if it were the same thing"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    data = secrets.token_bytes(KEY_BYTES)
    # Create with the mode set, not set afterwards: a window where the key is readable by
    # anything else is a window that exists for a reason nobody can name later.
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(handle, data)
    finally:
        os.close(handle)
    return data


def digest(material: bytes, *, alg: str = ALG, create: bool = True) -> str:
    """The digest of this material under this algorithm."""

    if alg == LEGACY_ALG:
        return hashlib.sha256(material).hexdigest()
    if alg != ALG:
        raise LinkDigestError(f"unknown digest algorithm: {alg!r}")
    key = load_key(create=create)
    return hmac.new(key, material, hashlib.sha256).hexdigest()


def matches(recorded: str, material: bytes, *, alg: str = ALG) -> bool:
    """Whether this material is what the recorded digest was made from.

    Raises `LinkKeyMissing` when the algorithm needs a key and there is none: a comparison
    that cannot be made is not a match.
    """

    if not recorded:
        return False
    return hmac.compare_digest(recorded, digest(material, alg=alg, create=False))


def key_is_outside(path: Path, key: bytes) -> bool:
    """Whether a file's bytes contain the key. The proof this module's first property rests on."""

    blob = Path(path).read_bytes()
    if key in blob:
        return False
    if key.hex().encode() in blob:
        return False
    return True
