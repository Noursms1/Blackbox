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
        raise ApprovalRefused("unknown_action", action)
    if decision not in DECISIONS:
        raise ApprovalRefused("unknown_decision", decision)
    problem = _identity_problem(approved_by)
    if problem:
        raise ApprovalRefused(NOT_AN_IDENTITY, problem)
    if not patch_sha256:
        raise ApprovalRefused(PATCH_MISMATCH, "the approval must name the patch digest")
    if not base_sha:
        raise ApprovalRefused(BASE_MISMATCH, "the approval must name the base revision")

    created = now or utc_now()
    expires_at = ""
    if decision == APPROVED and expires_in_days is not None:
        stamp = datetime.fromisoformat(created)
        expires_at = (stamp + timedelta(days=expires_in_days)).isoformat(timespec="seconds")

    cur = conn.execute(
        "INSERT INTO approvals(created_at, project_id, action, target_type, target_id,"
        " patch_sha256, base_sha, scope_json, requested_by, approved_by, decision,"
        " decided_at, expires_at, note, supersedes_id, digest_alg)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
) -> dict[str, Any]:
    """The approval this apply may proceed on, or a refusal naming what is missing.

    The order is the document's: presence first, then the patch, then the base, then
    the decision and the expiry. Each failure is its own reason, because a refusal a
    reader cannot act on is not a control.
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
    return row
