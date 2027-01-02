"""The number a client report prints where a secret was, and the register behind it.

The ruling this module implements (2 Jan 2027): the mark a client sees must not be derived
from the secret. A short hex taken from a hash of the value - keyed or not - puts the
report into a conversation about the key ("what key, can I have it, what does it hash"),
invites a comparison against a guessed value, and buys the client nothing. So the report
carries an ordinal instead:

- the first distinct value seen in an engagement is `[REDACTED-1]`, the second
  `[REDACTED-2]`, and a value that appears again carries the number it already has;
- what the client learns is real and is the point: *this* value is in four places;
- the same number in two reports is the same value only when both reports belong to the
  same engagement, and numbers are never comparable across engagements or clients.

Inside the tool the value is identified by a keyed fingerprint:

- the key is per engagement, 32 bytes, mode 0600, stored beside the database and never in
  it, and never in a report. The discipline is `blackbox/linkdigest.py`'s: the algorithm
  is recorded beside what it made, the key id names the generation, and a comparison that
  cannot be made fails closed instead of passing;
- the fingerprint is HMAC-SHA-256 over a domain separator, the value definition's name and
  the value itself, so a fingerprint can never collide with a link digest of the same
  bytes;
- the fingerprint and the number are rows in the evidence register (`redaction_marks`),
  not fields in the report.

The value definition is pinned and named: `secret-value/1` is the text the detector
identified as the value, unquoted and stripped, encoded as UTF-8, with no case folding and
no whitespace collapsing. The same secret written quoted and unquoted is therefore one
value, and two different values stay two. Changing the definition is a new name, because
rows written under one definition cannot be matched under another.

What this cannot do, stated rather than hidden: losing or rotating an engagement's key
means every value is seen as new, so numbers keep climbing and an old number stops naming
the same value. That is why a register that already holds marks refuses to run without its
key instead of quietly making a second one, and why the report says which scheme it was
written under.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from blackbox import linkdigest, storage
from blackbox.redact import marks_active

#: The scheme a report declares. A report written under another scheme is not comparable
#: with one written under this, and says so.
SCHEME = "ordinal-per-engagement/1"
#: The mark's shape. `n` is an ordinal within one engagement, never a function of a value.
MARK = "[REDACTED-n]"
MARK_PREFIX = "REDACTED"
#: The name of the definition of "the value that gets fingerprinted". See the module docstring.
MARK_DEFINITION = "secret-value/1"
KEY_DIRECTORY = "redaction-keys"
KEY_BYTES = linkdigest.KEY_BYTES
_SEPARATOR = b"\x1f"


class MarksError(RuntimeError):
    """The register cannot do what the run needs, with the reason a caller can print."""


class MarksRequired(MarksError):
    """A client report was written with no engagement and no explicit unlabeled choice.

    A report that silently carries no number looks complete and is not: the numbers of a
    report written before its values had fingerprints cannot be recovered later, so the
    writer refuses instead of producing one.
    """


class MarksEngagementUnknown(MarksError):
    """The report named an engagement the register does not have.

    Creating one here would turn a typo in a name into a second sequence for the same
    client, so the report path refuses and creating an engagement stays its own step.
    """


class MarksEngagementNameRefused(MarksError):
    """The engagement name is not one this build will turn into a file name."""


class MarksKeyRotated(MarksError):
    """The key file is not the generation the register's rows were written under.

    A rotation does not split an engagement's history: it refuses, before a mark or a
    report, because every number after it would name a different value than the same
    number before it.
    """


class MarksKeyMissing(MarksError):
    """A register holds marks and its key is gone.

    A new key here would report every value as new: the numbers would keep climbing and
    an old number would stop naming the value it named. Refusing is the honest answer.
    """


class MarksKeyPermissionUnsupported(MarksError):
    """The platform cannot express the key file's mode, so this build will not hold the key."""


class MarksConflict(MarksError):
    """Another writer kept taking the next number; the register will not guess one."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


#: The characters an engagement name may use, and nothing else. The name is a file name in
#: the key directory, so the set is closed and a name outside it is refused rather than
#: rewritten: a name this build silently rewrote would be a name whose report cannot be
#: found again, and rewriting is how `../` leaves a directory.
ENGAGEMENT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def validate_engagement(name: str) -> str:
    """The name, if this build will use it as a file name; a named refusal otherwise."""

    candidate = (name or "").strip()
    if not candidate:
        raise MarksEngagementNameRefused(
            "redaction_marks_engagement_missing: numbers are assigned per engagement, so"
            " a run that wants them has to name the engagement it belongs to"
        )
    if ".." in candidate or not ENGAGEMENT_NAME_RE.fullmatch(candidate):
        raise MarksEngagementNameRefused(
            f"redaction_marks_engagement_name_refused: {candidate!r} is not an engagement"
            " name this build will write. A name is 1 to 64 characters from"
            " [A-Za-z0-9._-], starts with a letter or a digit, and contains no '..': the"
            " name is a file name in the key directory, and a name that could leave it is"
            " refused rather than rewritten"
        )
    return candidate


def key_path(engagement: str, db: str | Path | None = None) -> Path:
    """The engagement's key lives beside the database, not in it."""

    name = validate_engagement(engagement)
    return storage.resolve_db_path(db).parent / KEY_DIRECTORY / f"{name}.key"


def algorithm(key: bytes) -> str:
    """The algorithm and generation a row records, as `linkdigest` records its own."""

    return f"{linkdigest.ALG}:{linkdigest.key_id(key)}"


def load_key(
    engagement: str,
    *,
    create: bool = True,
    db: str | Path | None = None,
    platform: str | None = None,
) -> bytes:
    refusal = linkdigest.permission_refusal(platform)
    if refusal is not None:
        raise MarksKeyPermissionUnsupported(refusal)
    path = key_path(engagement, db)
    if path.exists():
        data = path.read_bytes()
        if len(data) < KEY_BYTES:
            raise MarksError(
                f"the redaction key at {path} is {len(data)} bytes, shorter than the"
                f" {KEY_BYTES} this build writes: it is not the key it claims to be"
            )
        return data
    if not create:
        raise MarksKeyMissing(
            f"no redaction key at {path} for engagement {engagement!r}: the register"
            " holds marks made with it, and a new key would report every value as new"
            " and give it a second number"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    data = os.urandom(KEY_BYTES)
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(handle, data)
    finally:
        os.close(handle)
    return data


def material(value: str) -> bytes:
    """The bytes that get fingerprinted, defined once and versioned.

    `secret-value/1`: the value as the detector found it, unquoted and stripped by the
    detector, in UTF-8. No case folding, no whitespace collapsing, no length cut.
    """

    return _SEPARATOR.join((MARK_DEFINITION.encode("utf-8"), value.encode("utf-8")))


def fingerprint(key: bytes, value: str) -> str:
    return hmac.new(key, material(value), hashlib.sha256).hexdigest()


class EngagementMarks:
    """The register for one engagement: a number per distinct value, stored, not printed."""

    def __init__(
        self,
        engagement: str,
        engagement_id: int,
        conn: sqlite3.Connection,
        key: bytes,
        *,
        owns_connection: bool = True,
    ) -> None:
        self.engagement = engagement
        self.alg = algorithm(key)
        self.key_id = linkdigest.key_id(key)
        self._conn = conn
        self._key = key
        self._owns_connection = owns_connection
        self._cache: dict[str, int] = {}
        self._pending: dict[str, int] = {}
        self._engagement_id = engagement_id
        self._load()

    def __len__(self) -> int:
        return len(self._cache)

    @property
    def engagement_id(self) -> int:
        return self._engagement_id

    def _load(self) -> None:
        rows = self._conn.execute(
            "SELECT fingerprint, ordinal FROM redaction_marks WHERE engagement_id = ?",
            (self._engagement_id,),
        ).fetchall()
        self._cache = {str(row["fingerprint"]): int(row["ordinal"]) for row in rows}
        self._next = max(self._cache.values(), default=0) + 1

    def label(self, value: str) -> str:
        """The mark this value carries in this engagement, allocating a number if new."""

        key = fingerprint(self._key, value)
        ordinal = self._cache.get(key)
        if ordinal is None:
            ordinal = self._allocate(key)
        else:
            self._pending[key] = self._pending.get(key, 0) + 1
        return f"[{MARK_PREFIX}-{ordinal}]"

    def _allocate(self, key: str) -> int:
        """Insert the row for a value seen for the first time, and take the next number.

        The number is taken from the register, never from the order of this run alone, so
        a value that was number 3 in the last report is number 3 in this one. A writer that
        takes the number between our read and our write makes the insert fail; the answer
        is to re-read and take the next number, never to reuse the one it took.
        """

        for _ in range(3):
            ordinal = self._next
            try:
                self._conn.execute(
                    "INSERT INTO redaction_marks("
                    "engagement_id, ordinal, fingerprint, alg, value_definition,"
                    " first_seen_at, last_seen_at, sightings"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
                    (
                        self._engagement_id,
                        ordinal,
                        key,
                        self.alg,
                        MARK_DEFINITION,
                        _now(),
                        _now(),
                    ),
                )
                self._conn.commit()
            except sqlite3.IntegrityError:
                self._load()
                continue
            self._cache[key] = ordinal
            self._next = ordinal + 1
            return ordinal
        raise MarksConflict(
            "redaction_marks_conflict: another writer kept taking the next number in"
            f" engagement {self.engagement!r}; nothing was written under a guessed one"
        )

    def flush(self) -> None:
        """Record the values seen again since the last flush, and how often."""

        if not self._pending:
            return
        stamp = _now()
        for key, count in self._pending.items():
            self._conn.execute(
                "UPDATE redaction_marks SET sightings = sightings + ?, last_seen_at = ?"
                " WHERE engagement_id = ? AND fingerprint = ?",
                (count, stamp, self._engagement_id, key),
            )
        self._pending.clear()
        self._conn.commit()

    def close(self) -> None:
        try:
            self.flush()
        finally:
            if self._owns_connection:
                self._conn.close()


def _refuse_another_generation(
    conn: sqlite3.Connection, engagement_id: int, name: str, key: bytes
) -> None:
    """Refuse a key that is not the generation this engagement's rows were written under."""

    current = algorithm(key)
    stale = sorted(
        {
            str(row[0])
            for row in conn.execute(
                "SELECT DISTINCT alg FROM redaction_marks WHERE engagement_id = ?",
                (engagement_id,),
            )
        }
        - {current}
    )
    if stale:
        raise MarksKeyRotated(
            "redaction_marks_key_rotated: the register for this engagement was written"
            f" under {', '.join(stale)} and the key at {name}.key is {current}. A rotation"
            " is not applied to an engagement that holds marks: every value would be seen"
            " as new and every number would name something else. Restore the key, or open"
            " a new engagement for the new key"
        )


def _open_register(
    name: str, db: str | Path | None, *, create_engagement: bool
) -> tuple[sqlite3.Connection, int, bool]:
    conn = storage.open_db(db)
    try:
        row = conn.execute(
            "SELECT id FROM redaction_engagements WHERE name = ?", (name,)
        ).fetchone()
        if row is not None:
            return conn, int(row["id"]), False
        if not create_engagement:
            raise MarksEngagementUnknown(
                f"redaction_marks_engagement_unknown: no engagement is named {name!r} in"
                " this register, and a report does not create one: creating it here would"
                " turn a mistyped name into a second sequence for the same client. Create"
                " it with `blackbox engagement create <name>`, then write the report"
            )
        cursor = conn.execute(
            "INSERT INTO redaction_engagements(name, created_at) VALUES (?, ?)",
            (name, _now()),
        )
        conn.commit()
        return conn, int(cursor.lastrowid), True
    except BaseException:
        conn.close()
        raise


def open_marks(
    engagement: str,
    *,
    db: str | Path | None = None,
    platform: str | None = None,
    create_engagement: bool = False,
) -> EngagementMarks:
    """Open the register for an engagement that exists, creating its key when it holds none."""

    name = validate_engagement(engagement)
    conn, engagement_id, _ = _open_register(name, db, create_engagement=create_engagement)
    try:
        recorded = conn.execute(
            "SELECT COUNT(*) FROM redaction_marks WHERE engagement_id = ?",
            (engagement_id,),
        ).fetchone()[0]
        key = load_key(name, create=int(recorded) == 0, db=db, platform=platform)
        _refuse_another_generation(conn, engagement_id, name, key)
        return EngagementMarks(name, engagement_id, conn, key)
    except BaseException:
        conn.close()
        raise


def create_engagement(
    engagement: str, *, db: str | Path | None = None, platform: str | None = None
) -> dict[str, Any]:
    """Open an engagement for a client: its own name, its own key, its own numbering.

    This is the one explicit step that creates one. A report never does it, so a typo in
    a name is refused by the report instead of opening a second sequence beside the real
    engagement. Running it for an engagement that already exists changes nothing and says
    so.
    """

    name = validate_engagement(engagement)
    conn, engagement_id, created = _open_register(name, db, create_engagement=True)
    try:
        recorded = conn.execute(
            "SELECT COUNT(*) FROM redaction_marks WHERE engagement_id = ?",
            (engagement_id,),
        ).fetchone()[0]
        key = load_key(name, create=int(recorded) == 0, db=db, platform=platform)
        _refuse_another_generation(conn, engagement_id, name, key)
        return {
            "engagement": name,
            "created": created,
            "marks": int(recorded),
            "algorithm": algorithm(key),
            "key_id": linkdigest.key_id(key),
            "key_path": str(key_path(name, db)),
        }
    finally:
        conn.close()


@contextlib.contextmanager
def engagement_marks(
    engagement: str | None, *, db: str | Path | None = None
) -> Iterator[EngagementMarks | None]:
    """The marks for this run, or None when the run asked for an unlabeled report.

    None is not a failure: `--unlabeled` is the explicit choice of a report that carries
    the plain marker and says so. What it never carries is a number invented from the
    value, or an engagement created by a typo.
    """

    if not engagement or not str(engagement).strip():
        yield None
        return
    marks = open_marks(str(engagement), db=db)
    try:
        with marks_active(marks):
            yield marks
    finally:
        marks.close()


def declaration(marks: EngagementMarks | None) -> dict[str, Any]:
    """What the report says about its own marks, so a reader is never guessing."""

    if marks is None:
        return {
            "scheme": "unlabeled/1",
            "mark": "[REDACTED]",
            "note": (
                "This run named no engagement, so no value carries a number. Numbers are"
                " assigned per engagement and are not invented here: a number in one"
                " report means nothing in another, and a mark without one says only that"
                " a value was there."
            ),
        }
    return {
        "scheme": SCHEME,
        "mark": MARK,
        "engagement": marks.engagement,
        "value_definition": MARK_DEFINITION,
        "fingerprint": (
            "keyed per engagement with HMAC-SHA-256; kept in the evidence register, never"
            " in this report"
        ),
        "note": (
            "The same number in two places is the same value in both. A number is not a"
            " hash, a prefix of one, or anything else derived from the value: it is the"
            " order in which the value was first seen in this engagement. Numbers are not"
            " comparable across engagements or clients, and reports written before this"
            " scheme carry [REDACTED] with no number, so a new number beside an old mark"
            " is not a changed value."
        ),
    }
