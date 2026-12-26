"""Every result code governance can emit is reached through a door, not through its neighbour.

Three times on the night this was written, a refusal that existed and passed its own test did
nothing at all where it mattered, because nothing reached it from the path a caller takes:
a roster check that was never called, an `ALREADY_APPLIED` that an earlier check shadowed, a
receipt consulted after the gate it was meant to inform. Each one had a unit test and each
one was absent from the product.

So this file does one thing: it binds every code in `governance.RESULT_CODES` to a test that
reaches it through the door that emits it - `apply_proposal`, `governance.record`, or
`governance.settle` - and it refuses to pass when a code has no such test or a test names a
code that is not in the enum. Each row also says what it was reached on, because a refusal
reached against the wrong material looks like protection and is not.

The guard is proved in both directions, on the pure function it uses, so the proof does not
depend on editing the product to see it trip: remove a row and it names the code, add a code
and it names the code as unreached.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

from blackbox import governance, linkdigest, storage
from blackbox.repo import apply as apply_module
from blackbox.repo.apply import ApplyError, apply_proposal
from tests.test_v08_helpers import seed_ready_apply


# --- the door helpers ---------------------------------------------------------------


def _code_of(exc: ApplyError) -> str:
    """The result code an apply refused with, taken from the refusal it wrapped.

    The message is read as well, because a code that is only in the cause and not in what the
    caller prints is a code the caller never sees.
    """

    cause = exc.__cause__
    if isinstance(cause, governance.ApprovalRefused):
        assert cause.reason in str(exc), (
            f"the refusal carried {cause.reason!r} but the message does not print it: {exc}"
        )
        return cause.reason
    text = str(exc)
    if text.startswith("Apply refused: "):
        return text[len("Apply refused: ") :].split(" - ", 1)[0].strip()
    return text.split(":", 1)[0].strip()


def _apply(ctx, *, actor: str = "test-applier") -> str:
    try:
        result = apply_proposal(
            actor=actor,
            name=ctx["name"],
            proposal_id=ctx["proposal_id"],
            yes=True,
            db=ctx["db"],
        )
    except ApplyError as exc:
        return _code_of(exc)
    return str((result or {}).get("status") or "")


def _execute(db, sql: str, params: tuple = ()) -> None:
    conn = storage.open_db(db)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def _approval_row(db, approval_id: int) -> dict:
    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        return {key: row[key] for key in row.keys()}
    finally:
        conn.close()


def _request_digest(approval: dict) -> str:
    """The digest `apply_proposal` computes for this approval, made the same way.

    If the door ever digests different fields, this stops matching and the receipt drivers
    below refuse with `nonce_reuse` instead of the code they claim - which is the failure
    this file is for, arriving as a red test rather than as a silent pass.
    """

    fields = governance.receipt_fields(
        project_id=int(approval["project_id"]),
        action=governance.ACTION_APPLY,
        target_type="proposal",
        target_id=int(approval["target_id"]),
        patch_sha256=str(approval["patch_sha256"]),
        base_sha=str(approval["base_sha"]),
        approved_by=str(approval["approved_by"]),
    )
    return linkdigest.digest(
        json.dumps(fields, sort_keys=True, separators=(",", ":")).encode("utf-8"),
        alg=str(approval["digest_alg"]),
    )


def _record_kwargs(**overrides) -> dict:
    kwargs = dict(
        project_id=1,
        action=governance.ACTION_APPLY,
        target_type="proposal",
        target_id=7,
        patch_sha256="a" * 64,
        base_sha="b" * 40,
        approved_by="Nour Omar",
        requested_by="blackbox",
        digest_alg=linkdigest.ALG,
    )
    kwargs.update(overrides)
    return kwargs


def _record_refusal(tmp_path: Path, **overrides) -> str:
    conn = storage.open_db(tmp_path / "governance.db")
    try:
        with pytest.raises(governance.ApprovalRefused) as refused:
            governance.record(conn, **_record_kwargs(**overrides))
        return refused.value.reason
    finally:
        conn.close()


# --- the drivers: each reaches one code through the door that emits it ---------------


def _drive_approval_missing(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    _execute(ctx["db"], "DELETE FROM approvals")
    return _apply(ctx)


def _drive_approval_patch_mismatch(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    _execute(ctx["db"], "UPDATE approvals SET patch_sha256 = ?", ("0" * 64,))
    return _apply(ctx)


def _drive_approval_base_mismatch(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    _execute(ctx["db"], "UPDATE approvals SET base_sha = ?", ("0" * 40,))
    return _apply(ctx)


def _drive_approval_rejected(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    _execute(ctx["db"], "UPDATE approvals SET decision = 'rejected'")
    return _apply(ctx)


def _drive_approval_expired(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    _execute(ctx["db"], "UPDATE approvals SET expires_at = '2020-01-01T00:00:00+00:00'")
    return _apply(ctx)


def _drive_approval_not_an_identity(tmp_path: Path) -> str:
    return _record_refusal(tmp_path, approved_by="local-user")


def _drive_approval_requested_by_not_an_identity(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    _execute(ctx["db"], "UPDATE approvals SET requested_by = ''")
    return _apply(ctx)


def _drive_approval_not_separated(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    _execute(ctx["db"], "UPDATE approvals SET requested_by = approved_by")
    return _apply(ctx)


def _drive_approval_applier_not_an_identity(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    return _apply(ctx, actor="local-user")


def _drive_approval_applier_is_the_proposer(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    return _apply(ctx, actor="blackbox")


def _drive_approval_separation_unprovable(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    _execute(ctx["db"], "UPDATE approvals SET separation_version = 0")
    return _apply(ctx)


def _drive_already_applied(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    approval = _approval_row(ctx["db"], ctx["approval_id"])
    conn = storage.open_db(ctx["db"])
    try:
        governance.reserve(
            conn,
            approval=approval,
            applied_by="test-applier",
            request_digest=_request_digest(approval),
            digest_alg=str(approval["digest_alg"]),
        )
        governance.settle(conn, str(approval["nonce"]), state=governance.FAILED, result={"error": "seeded"})
    finally:
        conn.close()
    return _apply(ctx)


def _drive_nonce_reuse(tmp_path: Path) -> str:
    ctx = seed_ready_apply(tmp_path)
    approval = _approval_row(ctx["db"], ctx["approval_id"])
    conn = storage.open_db(ctx["db"])
    try:
        governance.reserve(
            conn,
            approval=approval,
            applied_by="test-applier",
            request_digest="0" * 64,
            digest_alg=str(approval["digest_alg"]),
        )
    finally:
        conn.close()
    return _apply(ctx)


def _drive_unknown_action(tmp_path: Path) -> str:
    return _record_refusal(tmp_path, action="deploy")


def _drive_unknown_decision(tmp_path: Path) -> str:
    return _record_refusal(tmp_path, decision="maybe")


def _drive_unknown_receipt_state(tmp_path: Path) -> str:
    conn = storage.open_db(tmp_path / "governance.db")
    try:
        with pytest.raises(governance.ApprovalRefused) as refused:
            governance.settle(conn, "0" * 32, state=governance.RESERVED)
        return refused.value.reason
    finally:
        conn.close()


# --- the table ---------------------------------------------------------------------


@dataclass(frozen=True)
class Row:
    code: str
    driver: object
    reached_on: str


ROWS: tuple[Row, ...] = (
    Row(
        governance.MISSING,
        _drive_approval_missing,
        "apply_proposal with the approval row deleted: no row, no apply",
    ),
    Row(
        governance.PATCH_MISMATCH,
        _drive_approval_patch_mismatch,
        "apply_proposal where the only decision covers a different patch digest",
    ),
    Row(
        governance.BASE_MISMATCH,
        _drive_approval_base_mismatch,
        "apply_proposal where the decision covers a base that is not this HEAD",
    ),
    Row(
        governance.REJECTED_APPROVAL,
        _drive_approval_rejected,
        "apply_proposal where the decision on this patch is a rejection",
    ),
    Row(
        governance.EXPIRED_APPROVAL,
        _drive_approval_expired,
        "apply_proposal where the approval's expiry is behind the clock",
    ),
    Row(
        governance.NOT_AN_IDENTITY,
        _drive_approval_not_an_identity,
        "governance.record with a placeholder as the approver: the only writer of approvals",
    ),
    Row(
        governance.REQUESTED_BY_NOT_AN_IDENTITY,
        _drive_approval_requested_by_not_an_identity,
        "apply_proposal where the row records no proposer, so separation cannot be shown",
    ),
    Row(
        governance.NOT_SEPARATED,
        _drive_approval_not_separated,
        "apply_proposal where the row names the approver as its own proposer",
    ),
    Row(
        governance.APPLIER_NOT_AN_IDENTITY,
        _drive_approval_applier_not_an_identity,
        "apply_proposal whose actor is a placeholder: the applier has no default",
    ),
    Row(
        governance.APPLIER_IS_THE_PROPOSER,
        _drive_approval_applier_is_the_proposer,
        "apply_proposal whose actor is the thing that proposed the change",
    ),
    Row(
        governance.SEPARATION_UNPROVABLE,
        _drive_approval_separation_unprovable,
        "apply_proposal where the row was written before the separation rule",
    ),
    Row(
        governance.ALREADY_APPLIED,
        _drive_already_applied,
        "apply_proposal after a receipt the product reserved and settled failed",
    ),
    Row(
        governance.NONCE_REUSE,
        _drive_nonce_reuse,
        "apply_proposal where the approval's nonce already carries another request's digest",
    ),
    Row(
        governance.UNKNOWN_ACTION,
        _drive_unknown_action,
        "governance.record with an action no rule covers",
    ),
    Row(
        governance.UNKNOWN_DECISION,
        _drive_unknown_decision,
        "governance.record with a decision no rule covers",
    ),
    Row(
        governance.UNKNOWN_RECEIPT_STATE,
        _drive_unknown_receipt_state,
        "governance.settle asked for a state that is not an outcome: guards a caller bug",
    ),
)


def uncovered(codes, rows) -> tuple[list[str], list[str]]:
    """The codes with no row, and the rows naming a code that is not a code.

    Pure on purpose: the proof that this guard finds what it judges is a call with a table
    that has been violated, not an edit to the product to watch it trip.
    """

    registered = {row.code for row in rows}
    return sorted(set(codes) - registered), sorted(registered - set(codes))


# --- the guard ---------------------------------------------------------------------


def test_every_code_in_the_enum_has_a_row() -> None:
    missing, extra = uncovered(governance.RESULT_CODES, ROWS)
    assert not missing, f"these result codes have no test that reaches them: {missing}"
    assert not extra, f"these rows name a code that is not in the enum: {extra}"


def test_the_guard_names_a_code_whose_row_was_removed() -> None:
    """The first planted violation: a row disappears and the guard says which code."""

    without = tuple(row for row in ROWS if row.code != governance.NONCE_REUSE)
    missing, extra = uncovered(governance.RESULT_CODES, without)
    assert missing == [governance.NONCE_REUSE], missing
    assert extra == []


def test_the_guard_names_a_code_added_with_no_row() -> None:
    """The second: a refusal is added at 3am and never reached, and the guard says so."""

    added = tuple(governance.RESULT_CODES) + ("approval_nobody_reaches",)
    missing, extra = uncovered(added, ROWS)
    assert missing == ["approval_nobody_reaches"], missing
    assert extra == []


def test_the_enum_lists_every_code_the_module_can_raise() -> None:
    """A code added to the module without being registered is caught before the table is.

    The scan reads the module's own source, so a code written in any formatting is seen; the
    comparison is against the registered tuple, so a code the scan cannot read as a constant
    fails loudly rather than passing unseen. One code in the enum is emitted by the apply door
    rather than here - `ALREADY_APPLIED` is this module's word for the state and `apply.py`
    prints it - so the scan counts a code as emitted when the module raises it or the door
    names it, and no further.
    """

    governance_source = Path(governance.__file__).read_text(encoding="utf-8")
    apply_source = Path(apply_module.__file__).read_text(encoding="utf-8")

    raised = set()
    for match in re.finditer(
        r"raise ApprovalRefused\(\s*([A-Za-z_][A-Za-z0-9_]*|[\"'][^\"']+[\"'])",
        governance_source,
    ):
        token = match.group(1)
        if token[0] in "\"'":
            raised.add(token[1:-1])
        else:
            assert hasattr(governance, token), (
                f"governance raises a code through {token!r}, which is not a module constant: "
                "register it in RESULT_CODES so the guard can bind it"
            )
            raised.add(getattr(governance, token))

    unregistered = sorted(raised - set(governance.RESULT_CODES))
    assert not unregistered, f"these codes are raised but not registered: {unregistered}"

    constant_of = {
        value: name
        for name, value in vars(governance).items()
        if name.isupper() and isinstance(value, str) and value in set(governance.RESULT_CODES)
    }
    named_by_the_door = {
        code
        for code, name in constant_of.items()
        if re.search(rf"\b{re.escape(name)}\b", apply_source)
    }
    unraised = sorted(set(governance.RESULT_CODES) - raised - named_by_the_door)
    assert not unraised, f"these registered codes are emitted nowhere: {unraised}"


@pytest.mark.parametrize("row", ROWS, ids=[row.code for row in ROWS])
def test_every_row_reaches_its_code_through_its_door(row: Row, tmp_path: Path) -> None:
    assert row.reached_on.strip(), f"{row.code} does not say what it was reached on"
    assert row.reached_on.split()[0] in {"apply_proposal", "governance.record", "governance.settle"}, (
        f"{row.code} does not name the door it is reached through: {row.reached_on!r}"
    )
    assert row.driver(tmp_path) == row.code
