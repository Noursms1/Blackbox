"""The governance engine: who may apply what, and the record that says so.

`docs/REMEDIATION_POLICY.md` splits the product into three engines that may not do
each other's work: analysis may never write, remediation may never decide, and
governance may never analyse. This module is the third one. It reads and writes one
table, `approvals`, and it answers a single question - may this exact patch be applied
to this exact base, for this project, now - from that table alone.

The rules are the document's, in its order:

1. no approved row, no apply: a missing approval is a refusal, not a prompt;
2. the row must match the patch digest **and** the base revision, so a changed byte or
   a moved base voids it;
3. an expired approval is a refusal;
4. ``approved_by`` is an identity from a governed source - an explicit name that came
   from a person, not an environment variable and not the OS user of the process;
5. approvals are append-only: a decision is never edited, a new row supersedes it;
6. every decision writes an ``audit_log`` row carrying the actor, the action, the
   approval id, and what changed.

It never looks at the source, never runs a rule and never applies anything. A refusal
from here is a reason code, so the caller can print it and a test can assert it.
"""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

APPROVED = "approved"
REJECTED = "rejected"
EXPIRED = "expired"
DECISIONS = (APPROVED, REJECTED, EXPIRED)

ACTION_APPLY = "apply"
ACTION_ROLLBACK = "rollback"
ACTIONS = (ACTION_APPLY, ACTION_ROLLBACK)

#: Refusal reasons. Each is a fact about the record, never a judgement about the patch.
MISSING = "approval_missing"
PATCH_MISMATCH = "approval_patch_mismatch"
BASE_MISMATCH = "approval_base_mismatch"
EXPIRED_APPROVAL = "approval_expired"
REJECTED_APPROVAL = "approval_rejected"
NOT_AN_IDENTITY = "approval_not_an_identity"
#: Separation of duties. An approval that cannot show three distinct identities is not a
#: decision this build will act on, and each failure is named so a caller can act on it.
REQUESTED_BY_NOT_AN_IDENTITY = "approval_requested_by_not_an_identity"
NOT_SEPARATED = "approval_not_separated"
APPLIER_NOT_AN_IDENTITY = "approval_applier_not_an_identity"
APPLIER_IS_THE_PROPOSER = "approval_applier_is_the_proposer"
SEPARATION_UNPROVABLE = "approval_separation_unprovable"

#: Receipt states. A receipt is reserved before anything runs, so a crash leaves a state
#: that says what happened rather than a silence that could be read as either outcome.
RESERVED = "reserved"
APPLIED = "applied"
FAILED = "failed"
INTERRUPTED = "interrupted"
STATES = (RESERVED, APPLIED, FAILED, INTERRUPTED)

ALREADY_APPLIED = "ALREADY_APPLIED"
NONCE_REUSE = "nonce_reuse"

#: Codes for a caller that asked this module to do something it has no rule for. They are
#: named rather than asserted because a refusal a caller cannot act on is not a control.
UNKNOWN_ACTION = "unknown_action"
UNKNOWN_DECISION = "unknown_decision"
UNKNOWN_RECEIPT_STATE = "unknown_receipt_state"

#: Every result code this module can emit, in one place. The guard in
#: `tests/test_v185_every_result_code_is_reached_through_the_door.py` binds each one to a
#: test that reaches it through a door - `apply_proposal`, `record`, `settle` - rather than
#: through the function beside it. A code that is missing here is a code nobody registered;
#: a code here with no row is a promise rather than a protection.
RESULT_CODES = (
    MISSING,
    PATCH_MISMATCH,
    BASE_MISMATCH,
    EXPIRED_APPROVAL,
    REJECTED_APPROVAL,
    NOT_AN_IDENTITY,
    REQUESTED_BY_NOT_AN_IDENTITY,
    NOT_SEPARATED,
    APPLIER_NOT_AN_IDENTITY,
    APPLIER_IS_THE_PROPOSER,
    SEPARATION_UNPROVABLE,
    ALREADY_APPLIED,
    NONCE_REUSE,
    UNKNOWN_ACTION,
    UNKNOWN_DECISION,
    UNKNOWN_RECEIPT_STATE,
)

#: The separation this build records. A row below it was written before the rule existed and
#: cannot prove the separation, so it is refused by name - the same shape as the legacy digest.
SEPARATION_VERSION = 1


class ApprovalRefused(Exception):
    """An apply the record does not allow, with the reason a caller can print."""

    def __init__(self, reason: str, detail: str = ""):
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}" if detail else reason)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _identity_problem(approved_by: str) -> str:
    """Why this string is not an approver, or the empty string when it is one.

    The rule exists because the alternative is a tool that approves itself: a flag read
    from the environment, the account the process happens to run as, or a placeholder
    like ``local-user`` is not a person who accepted anything.
    """

    name = (approved_by or "").strip()
    if not name:
        return "an approval must name the person who gave it"
    if name.lower() in {"local-user", "user", "agent", "instinct", "system", "unknown"}:
        return f"{name!r} is a role or a placeholder, not a person"
    if name.startswith(("env:", "os:")) or name == os.environ.get("USER"):
        return f"{name!r} is the environment or the process user, not a governed identity"
    return ""


def record(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    action: str,
    target_type: str,
    target_id: int,
    patch_sha256: str,
    base_sha: str,
    approved_by: str,
    decision: str = APPROVED,
    scope: dict[str, Any] | None = None,
    requested_by: str = "",
    expires_in_days: int | None = 30,
    note: str = "",
    supersedes_id: int | None = None,
    now: str | None = None,
    digest_alg: str,
) -> dict[str, Any]:
    """Write one decision. The row is the record; nothing here updates an old one.

    `digest_alg` has no default on purpose. This module computes no digest: the caller does,
    once, and passes both the value and the function that made it. A default would let a new
    call site forget the argument and write a row that is indistinguishable from one written
    before the key existed, which is the shape that keeps the oracle alive.
    """

    if action not in ACTIONS:
        raise ApprovalRefused(UNKNOWN_ACTION, action)
    if decision not in DECISIONS:
        raise ApprovalRefused(UNKNOWN_DECISION, decision)
    problem = _identity_problem(approved_by)
    if problem:
        raise ApprovalRefused(NOT_AN_IDENTITY, problem)
    # The proposer is an identity too, and the person who approves may not be it. Both are
    # refusals at the moment the decision is recorded, not at the moment it is used: a row
    # that cannot show the separation should never exist, and one written before this rule
    # is refused by name when it is read.
    proposer = (requested_by or "").strip()
    if not proposer:
        raise ApprovalRefused(
            REQUESTED_BY_NOT_AN_IDENTITY,
            "the approval must name what proposed the change: an empty requested_by cannot"
            " be separated from anything",
        )
    if proposer.lower() in {"local-user", "user", "agent", "instinct", "system", "unknown"}:
        raise ApprovalRefused(
            REQUESTED_BY_NOT_AN_IDENTITY,
            f"{proposer!r} is a placeholder, not the thing that proposed the change",
        )
    if proposer == approved_by.strip():
        raise ApprovalRefused(
            NOT_SEPARATED,
            f"approval {approved_by.strip()!r} names the proposer as its own approver: the"
            " person who accepts a change is not the thing that proposed it",
        )
    if not patch_sha256:
        raise ApprovalRefused(PATCH_MISMATCH, "the approval must name the patch digest")
    if not base_sha:
        raise ApprovalRefused(BASE_MISMATCH, "the approval must name the base revision")

    created = now or utc_now()
    expires_at = ""
    if decision == APPROVED and expires_in_days is not None:
        stamp = datetime.fromisoformat(created)
        expires_at = (stamp + timedelta(days=expires_in_days)).isoformat(timespec="seconds")

    # The nonce comes from the act of approval, not from the caller: nothing outside this
    # function chooses it, so a caller cannot reserve a receipt for a decision that has not
    # been made, and two approvals never share one.
    nonce = secrets.token_hex(16)
    cur = conn.execute(
        "INSERT INTO approvals(created_at, project_id, action, target_type, target_id,"
        " patch_sha256, base_sha, scope_json, requested_by, approved_by, decision,"
        " decided_at, expires_at, note, supersedes_id, digest_alg, separation_version, nonce)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            created,
            int(project_id),
            action,
            target_type,
            int(target_id),
            patch_sha256,
            base_sha,
            json.dumps(scope or {}, sort_keys=True),
            requested_by,
            approved_by.strip(),
            decision,
            created,
            expires_at,
            note,
            supersedes_id,
            digest_alg,
            SEPARATION_VERSION,
            nonce,
        ),
    )
    approval_id = int(cur.lastrowid)
    conn.execute(
        "INSERT INTO audit_log(at, actor, action, target_type, target_id, from_value,"
        " to_value, detail, scan_id)"
        " VALUES (?, ?, ?, 'approval', ?, NULL, ?, ?, NULL)",
        (
            created,
            approved_by.strip(),
            f"approval.{decision}",
            str(approval_id),
            decision,
            json.dumps(
                {"approval_id": approval_id, "patch_sha256": patch_sha256, "base_sha": base_sha},
                sort_keys=True,
            ),
        ),
    )
    conn.commit()
    return get(conn, approval_id)


def get(conn: sqlite3.Connection, approval_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM approvals WHERE id = ?", (int(approval_id),)).fetchone()
    if row is None:
        raise ApprovalRefused(MISSING, f"no approval {approval_id}")
    return {key: row[key] for key in row.keys()}


def rows_for(
    conn: sqlite3.Connection, *, target_type: str, target_id: int, action: str = ACTION_APPLY
) -> list[dict[str, Any]]:
    """Every decision recorded for this target, oldest first.

    Not a selection: the caller selects by identity. A list is returned rather than the
    newest row because recency is not authority - a later row about a different patch says
    nothing about this one.
    """

    rows = conn.execute(
        "SELECT * FROM approvals WHERE target_type = ? AND target_id = ? AND action = ?"
        " ORDER BY id",
        (target_type, int(target_id), action),
    ).fetchall()
    return [{key: row[key] for key in row.keys()} for row in rows]


def require(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    target_type: str,
    target_id: int,
    patch_sha256: str,
    base_sha: str,
    action: str = ACTION_APPLY,
    now: str | None = None,
    applied_by: str,
) -> dict[str, Any]:
    """The approval this apply may proceed on, or a refusal naming what is missing.

    The order is the document's: presence first, then the patch, then the base, then
    the decision and the expiry, then the separation of duties. Each failure is its own
    reason, because a refusal a reader cannot act on is not a control.

    `applied_by` has no default on purpose. An apply names the identity that is applying,
    and the rule that it is not the proposer cannot be checked against a value the caller
    never had to supply.
    """

    rows = rows_for(conn, target_type=target_type, target_id=target_id, action=action)
    if not rows:
        raise ApprovalRefused(
            MISSING,
            f"no approval row for {target_type} {target_id}: an apply needs a named "
            "person's decision on this exact patch and base",
        )

    # Selection is by identity: this project, this patch digest, this base revision. Among
    # the rows that match, the newest decision wins - that is supersession, which the
    # document requires, and it is not the same thing as letting a row about a different
    # patch decide what this one may do.
    matching = [
        row
        for row in rows
        if int(row["project_id"]) == int(project_id)
        and row["patch_sha256"] == patch_sha256
        and row["base_sha"] == base_sha
    ]
    if not matching:
        # The oldest decision, not the newest: this row is named in a refusal and decides
        # nothing, and a message that changes when an unrelated newer row appears is the
        # recency rule broken in the one place it looks harmless. `apply` takes the oldest
        # for the same job, so the two modules answer the same question the same way.
        row = rows[0]
        if int(row["project_id"]) != int(project_id):
            raise ApprovalRefused(
                MISSING,
                f"approval {row['id']} is for project {row['project_id']}, not {project_id}",
            )
        if row["patch_sha256"] != patch_sha256:
            raise ApprovalRefused(
                PATCH_MISMATCH,
                f"no approval covers patch {patch_sha256[:12]}: the decisions for this"
                f" target cover {row['patch_sha256'][:12]}, and a changed byte voids an"
                " approval",
            )
        raise ApprovalRefused(
            BASE_MISMATCH,
            f"no approval covers base {base_sha[:12]}: the decisions for this target cover"
            f" {row['base_sha'][:12]}, and a moved base voids an approval",
        )

    row = matching[-1]
    if row["decision"] == REJECTED:
        raise ApprovalRefused(REJECTED_APPROVAL, f"approval {row['id']} was rejected")
    if row["decision"] != APPROVED:
        raise ApprovalRefused(EXPIRED_APPROVAL, f"approval {row['id']} is {row['decision']}")
    stamp = now or utc_now()
    if row["expires_at"] and row["expires_at"] < stamp:
        raise ApprovalRefused(
            EXPIRED_APPROVAL, f"approval {row['id']} expired at {row['expires_at']}"
        )

    # Separation of duties, last because it is about who rather than what, and a refusal
    # about the patch is more useful to the caller than one about the roster.
    if int(row.get("separation_version") or 0) < SEPARATION_VERSION:
        raise ApprovalRefused(
            SEPARATION_UNPROVABLE,
            f"approval {row['id']} was recorded before separation of duties was checked, so"
            " it cannot show that the approver was not the proposer and that the applier is"
            " neither. It is refused by name rather than read as if it could: record the"
            " decision again",
        )
    proposer = str(row.get("requested_by") or "").strip()
    if not proposer:
        raise ApprovalRefused(
            REQUESTED_BY_NOT_AN_IDENTITY,
            f"approval {row['id']} records no proposer, so its separation cannot be shown",
        )
    if proposer.lower() in {"local-user", "user", "agent", "instinct", "system", "unknown"}:
        raise ApprovalRefused(
            REQUESTED_BY_NOT_AN_IDENTITY,
            f"approval {row['id']} records {proposer!r} as the proposer, which is a"
            " placeholder rather than the thing that proposed the change",
        )
    if str(row["approved_by"]).strip() == proposer:
        raise ApprovalRefused(
            NOT_SEPARATED,
            f"approval {row['id']} was given by {proposer!r}, which is also what proposed"
            " the change: the person who accepts a change is not the thing that made it",
        )
    applier = (applied_by or "").strip()
    if not applier or applier.lower() in {"local-user", "user", "agent", "instinct", "system", "unknown"}:
        raise ApprovalRefused(
            APPLIER_NOT_AN_IDENTITY,
            f"the apply names {applier!r} as the identity applying it, which is empty or a"
            " placeholder: an apply names the thing that is doing it",
        )
    if applier == proposer:
        raise ApprovalRefused(
            APPLIER_IS_THE_PROPOSER,
            f"{applier!r} both proposed this change and is applying it: an independent"
            " applier is the point of the separation, and the same identity cannot be both",
        )
    return row


# --- receipts ---------------------------------------------------------------------------
#
# An apply is a git commit and a database row, and those are not one transaction. So the
# record does not claim atomicity: it reserves a receipt under the approval's nonce before
# anything runs, writes a result after, and leaves `reserved` or `interrupted` as a state a
# reader can act on rather than a silence. `reconcile` settles those by asking git, because
# git is the only thing that knows whether the commit happened.


def receipt_fields(
    *,
    project_id: int,
    action: str,
    target_type: str,
    target_id: int,
    patch_sha256: str,
    base_sha: str,
    approved_by: str,
) -> dict[str, Any]:
    """The lawful fields a request digest is made over. This module does not digest them.

    One computation point stays the caller's - the rule this module already keeps for the
    patch digest - so this returns the canonical fields and the caller passes the digest in.
    """

    return {
        "project_id": int(project_id),
        "action": action,
        "target_type": target_type,
        "target_id": int(target_id),
        "patch_sha256": patch_sha256,
        "base_sha": base_sha,
        "approved_by": approved_by,
    }


def receipt_for(conn: sqlite3.Connection, nonce: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM apply_receipts WHERE nonce = ?", (nonce,)).fetchone()
    return {key: row[key] for key in row.keys()} if row is not None else None


def reserve(
    conn: sqlite3.Connection,
    *,
    approval: dict[str, Any],
    applied_by: str,
    request_digest: str,
    digest_alg: str,
    now: str | None = None,
) -> dict[str, Any]:
    """Reserve this apply under the approval's nonce, or recognise the one already there.

    Same nonce and same digest is the same request: the caller gets the existing receipt and
    decides from its state. Same nonce and a different digest is a refusal - one nonce is one
    request, and a second request wearing the first one's name is how a record stops meaning
    anything.
    """

    nonce = str(approval.get("nonce") or "")
    if not nonce:
        raise ApprovalRefused(
            SEPARATION_UNPROVABLE,
            f"approval {approval.get('id')} carries no nonce: it was recorded before receipts"
            " existed, so an apply under it cannot be told apart from a retry. Record the"
            " decision again",
        )
    existing = receipt_for(conn, nonce)
    if existing is not None:
        if existing["request_digest"] != request_digest:
            raise ApprovalRefused(
                NONCE_REUSE,
                f"nonce {nonce[:12]} was used for a different request (digest"
                f" {existing['request_digest'][:12]} against {request_digest[:12]}): one"
                " nonce is one request, and a second request is not this one",
            )
        return {"state": "existing", "receipt": existing}

    stamp = now or utc_now()
    conn.execute(
        "INSERT INTO apply_receipts(nonce, project_id, action, target_type, target_id,"
        " request_digest, digest_alg, approved_by, applied_by, base_sha, state, created_at,"
        " updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            nonce,
            int(approval["project_id"]),
            str(approval["action"]),
            str(approval["target_type"]),
            int(approval["target_id"]),
            request_digest,
            digest_alg,
            str(approval["approved_by"]),
            applied_by.strip(),
            str(approval["base_sha"]),
            RESERVED,
            stamp,
            stamp,
        ),
    )
    conn.commit()
    return {"state": "reserved", "receipt": receipt_for(conn, nonce)}


def settle(
    conn: sqlite3.Connection,
    nonce: str,
    *,
    state: str,
    result: dict[str, Any] | None = None,
    branch_name: str = "",
    apply_commit_sha: str = "",
    now: str | None = None,
) -> dict[str, Any]:
    """Write the outcome of a reserved apply. A settled receipt is never re-settled blindly."""

    if state not in STATES or state == RESERVED:
        raise ApprovalRefused(UNKNOWN_RECEIPT_STATE, state)
    stamp = now or utc_now()
    conn.execute(
        "UPDATE apply_receipts SET state=?, result_json=?, branch_name=?, apply_commit_sha=?,"
        " updated_at=? WHERE nonce=?",
        (
            state,
            json.dumps(result or {}, sort_keys=True),
            branch_name,
            apply_commit_sha,
            stamp,
            nonce,
        ),
    )
    conn.commit()
    receipt = receipt_for(conn, nonce)
    if receipt is None:
        raise ApprovalRefused(MISSING, f"no receipt for nonce {nonce[:12]}")
    return receipt


def reconcile(
    conn: sqlite3.Connection, nonce: str, *, probe, now: str | None = None
) -> dict[str, Any]:
    """Settle a receipt that was reserved and never finished, by asking git what happened.

    `probe` is the caller's read of the repository - it takes the receipt and returns
    `(state, result)` - because this module never looks at the source, and a receipt that
    claims an outcome it did not observe is the failure this exists to prevent.
    """

    receipt = receipt_for(conn, nonce)
    if receipt is None:
        raise ApprovalRefused(MISSING, f"no receipt for nonce {nonce[:12]}")
    if receipt["state"] in (APPLIED, FAILED):
        return receipt
    state, result = probe(receipt)
    if state not in (APPLIED, FAILED):
        # The probe could not tell. Saying "interrupted" is the honest answer, and it keeps
        # the receipt in the state that asks a human to look rather than guessing an outcome.
        state = INTERRUPTED
    return settle(
        conn,
        nonce,
        state=state,
        result=result,
        branch_name=receipt.get("branch_name") or "",
        apply_commit_sha=receipt.get("apply_commit_sha") or "",
        now=now,
    )
