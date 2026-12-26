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
#: How much of the key's fingerprint names its generation in a recorded algorithm. A row
#: records `hmac-sha256:<this>`, so a rotation is visible in the row itself.
KEY_ID_LEN = 8


class LinkKeyMissing(RuntimeError):
    """The key this comparison needs is not there. A refusal, never a pass."""


class LinkDigestError(RuntimeError):
    """A digest cannot be made or compared, with the reason a caller can print."""


class LinkKeyRotated(RuntimeError):
    """A digest names a key generation that is no longer the current one.

    A rotation invalidates the verifications made under the old key **by name**: the row
    says which key made its digest, so reading it against a new key refuses and says so
    rather than looking like a patch that changed.
    """


class LinkKeyPermissionUnsupported(RuntimeError):
    """The platform cannot express the key file's mode, so this build will not hold the key.

    A key whose permissions cannot be set is not a key with the property this module
    claims for it. The alternative the ruling allows - an equivalent ACL proven by a test
    on that platform - is not written, so the platform gets a named refusal instead of a
    silent weakening.
    """


def key_id(key: bytes) -> str:
    """The name of a key generation: a fingerprint, not the key."""

    return hashlib.sha256(key).hexdigest()[:KEY_ID_LEN]


def permission_refusal(platform: str | None = None) -> str | None:
    """The refusal this platform earns, or None when the key file's mode can be set."""

    platform = os.name if platform is None else platform
    if platform == "posix":
        return None
    return (
        f"link_key_permission_unsupported: this platform ({platform}) cannot express the"
        f" {0o600:o} mode this build gives the link key, so the key is refused rather than"
        " held with permissions nobody can name. An equivalent ACL proven by a test on this"
        " platform would lift this; it is not written"
    )


def key_path() -> Path:
    """The key lives beside the database, not in it."""

    from blackbox import storage

    return storage.resolve_db_path().parent / KEY_NAME


def load_key(*, create: bool = True, platform: str | None = None) -> bytes:
    refusal = permission_refusal(platform)
    if refusal is not None:
        raise LinkKeyPermissionUnsupported(refusal)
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


def current_alg(*, create: bool = True) -> str:
    """The algorithm a new row records: the family and the generation that made the digest."""

    return f"{ALG}:{key_id(load_key(create=create))}"


def digest(
    material: bytes, *, alg: str = ALG, create: bool = True, platform: str | None = None
) -> str:
    """The digest of this material under this algorithm.

    `alg` is either the bare family, for a row written before the generation was recorded,
    or `family:key id`. A row naming another generation raises `LinkKeyRotated` instead of
    computing a digest that would simply not match.
    """

    if alg == LEGACY_ALG:
        return hashlib.sha256(material).hexdigest()
    if alg != ALG and not alg.startswith(ALG + ":"):
        raise LinkDigestError(f"unknown digest algorithm: {alg!r}")
    key = load_key(create=create, platform=platform)
    if alg != ALG:
        named = alg.split(":", 1)[1]
        current = key_id(key)
        if named != current:
            raise LinkKeyRotated(
                f"digest_key_rotated: this digest was made under link key {named} and the"
                f" current key is {current}. A rotation invalidates the rows made under the"
                " old key by name, and an old verification is not evidence about the current"
                " key: verify this patch against this proposal again"
            )
    return hmac.new(key, material, hashlib.sha256).hexdigest()


def rotate(*, platform: str | None = None) -> dict[str, str]:
    """Retire the current key and create the next one, atomically and without overwriting.

    The old key is kept under its own name, `link.key.retired-<id>`, because a rotation
    that destroys the old key destroys the only way to read what was recorded under it.
    Nothing is written over anything: an existing retired file and an existing live key are
    both refusals.
    """

    refusal = permission_refusal(platform)
    if refusal is not None:
        raise LinkKeyPermissionUnsupported(refusal)
    path = key_path()
    if not path.exists():
        raise LinkKeyMissing(
            f"no link key at {path} to rotate: a rotation replaces a key that exists, and"
            " creating one here would report a rotation that did not happen"
        )
    old = path.read_bytes()
    if len(old) < KEY_BYTES:
        raise LinkDigestError(
            f"the link key at {path} is {len(old)} bytes, shorter than the {KEY_BYTES} this"
            " build writes: it is not the key it claims to be"
        )
    retired = path.with_name(f"{KEY_NAME}.retired-{key_id(old)}")
    if retired.exists():
        raise LinkDigestError(
            f"a retired key already exists at {retired}: rotation never writes over a key,"
            " and a second retirement of the same generation would lose the first"
        )
    os.replace(path, retired)
    data = secrets.token_bytes(KEY_BYTES)
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(handle, data)
    finally:
        os.close(handle)
    return {
        "retired": key_id(old),
        "current": key_id(data),
        "retired_path": str(retired),
        "algorithm": f"{ALG}:{key_id(data)}",
    }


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
