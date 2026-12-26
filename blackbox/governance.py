"""The governance engine: who may apply what, and the record that says so.

`docs/REMEDIATION_POLICY.md` splits the product into three engines that may not do
each other's work: analysis may never write, remediation may never decide, and
governance may never analyse. This module is the third one. It reads and writes the
record of who proposed a change and who decided it - `proposal_proposers` and
`approvals` - and it answers a single question - may this exact patch be applied to this
exact base, for this project, now - from those tables alone.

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

import hashlib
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

#: The proposer record. The identity is written where the proposal is made and read where
#: the apply is, so the separation is between two acts in two processes and not between two
#: strings one of them supplied. Every way the record can fail to say who proposed is named.
PROPOSER_NOT_AN_IDENTITY = "proposal_proposer_not_an_identity"
PROPOSER_ALREADY_RECORDED = "proposal_proposer_already_recorded"
PROPOSER_NOT_RECORDED = "proposer_not_recorded"
PROPOSER_BINDING_MISMATCH = "proposal_proposer_binding_mismatch"
PROPOSER_BINDING_UNPROVABLE = "proposal_proposer_binding_unprovable"
APPROVAL_PROPOSER_MISMATCH = "approval_proposer_mismatch"

#: The rollback's own binding. A rollback approval covers one applied commit on one branch,
#: and an approver who executes it has approved their own act.
ROLLBACK_COMMIT_MISMATCH = "approval_rollback_commit_mismatch"
ROLLBACK_BRANCH_MISMATCH = "approval_rollback_branch_mismatch"
APPROVER_IS_THE_EXECUTOR = "approval_approver_is_the_executor"


#: Receipt states. A receipt is reserved before anything runs, so a crash leaves a state
#: that says what happened rather than a silence that could be read as either outcome.
RESERVED = "reserved"
APPLIED = "applied"
FAILED = "failed"
INTERRUPTED = "interrupted"
STATES = (RESERVED, APPLIED, FAILED, INTERRUPTED)

ALREADY_APPLIED = "ALREADY_APPLIED"
NONCE_REUSE = "nonce_reuse"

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


def proposer_problem(proposer: str) -> str:
    """Why this string is not a proposer, or the empty string when it is one.

    The same rule the approver is held to, because it is the same failure: a value the
    environment supplies, the account the process runs as, or a placeholder like
    ``local-user`` is not the thing that made this change, and a separation between an
    identity and a placeholder separates nothing. The proposer is refused here, where the
    proposal is written, so the empty default of a column can never stand in for it.
    """

    name = (proposer or "").strip()
    if not name:
        return "a proposal must name what proposed it"
    if name.lower() in {"local-user", "user", "agent", "instinct", "system", "unknown"}:
        return f"{name!r} is a role or a placeholder, not the thing that proposed this change"
    if name.startswith(("env:", "os:")) or name == os.environ.get("USER"):
        return f"{name!r} is the environment or the process user, not a governed identity"
    return ""


def _binding_sha256(fields: dict[str, Any]) -> str:
    """The digest over the fields a proposer record is bound to.

    Plain SHA-256 and no key, on purpose: nothing here is secret - a proposal id, a patch
    digest, a base revision and a name - so there is nothing to guess, and a rotated link key
    must not make the record of who proposed a change unreadable.
    """

    return hashlib.sha256(
        json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def proposer_binding_fields(
    *, project_id: int, proposal_id: int, patch_sha256: str, base_sha: str, proposer: str
) -> dict[str, Any]:
    """What a proposer record is bound to, in one place so a reader can recompute it."""

    return {
        "project_id": int(project_id),
        "proposal_id": int(proposal_id),
        "patch_sha256": str(patch_sha256),
        "base_sha": str(base_sha),
        "proposer": str(proposer).strip(),
    }


def record_proposer(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    proposal_id: int,
    patch_sha256: str,
    base_sha: str,
    proposer: str,
    now: str | None = None,
) -> dict[str, Any]:
    """Write who proposed this change, bound to the proposal, the patch and the base.

    Called by the propose path in the transaction that writes the proposal row, so the two
    land together or not at all. One binding per proposal: a second one is refused rather
    than superseding, because a record that can be rewritten says nothing about who made the
    change. An empty or placeholder identity is refused here, where the proposal is written -
    never defaulted in by a column and checked later.
    """

    problem = proposer_problem(proposer)
    if problem:
        raise ApprovalRefused(PROPOSER_NOT_AN_IDENTITY, problem)
    if not str(patch_sha256 or ""):
        raise ApprovalRefused(
            PROPOSER_BINDING_UNPROVABLE,
            "a proposer record is bound to the patch it proposed, and this one names no"
            " patch digest",
        )
    existing = conn.execute(
        "SELECT * FROM proposal_proposers WHERE proposal_id = ?", (int(proposal_id),)
    ).fetchone()
    if existing is not None:
        raise ApprovalRefused(
            PROPOSER_ALREADY_RECORDED,
            f"proposal {proposal_id} already records {existing['proposer']!r} as its proposer:"
            " one proposal has one proposer, and a second binding would be a rewrite",
        )

    fields = proposer_binding_fields(
        project_id=project_id,
        proposal_id=proposal_id,
        patch_sha256=patch_sha256,
        base_sha=base_sha,
        proposer=proposer,
    )
    stamp = now or utc_now()
    conn.execute(
        "INSERT INTO proposal_proposers(proposal_id, project_id, patch_sha256, base_sha,"
        " proposer, binding_sha256, recorded_at) VALUES (?,?,?,?,?,?,?)",
        (
            fields["proposal_id"],
            fields["project_id"],
            fields["patch_sha256"],
            fields["base_sha"],
            fields["proposer"],
            _binding_sha256(fields),
            stamp,
        ),
    )
    # Committed here, so a caller that has already written the proposal row on this
    # connection commits the proposal and its binding together.
    conn.commit()
    row = conn.execute(
        "SELECT * FROM proposal_proposers WHERE proposal_id = ?", (int(proposal_id),)
    ).fetchone()
    return {key: row[key] for key in row.keys()}


def _proposer_row(
    conn: sqlite3.Connection, *, project_id: int, proposal_id: int
) -> dict[str, Any] | None:
    """The row as written, with no judgement. `proposer_of` is the judging read."""

    row = conn.execute(
        "SELECT * FROM proposal_proposers WHERE proposal_id = ? AND project_id = ?",
        (int(proposal_id), int(project_id)),
    ).fetchone()
    return {key: row[key] for key in row.keys()} if row is not None else None


def proposer_of(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    target_type: str,
    target_id: int,
    patch_sha256: str,
    base_sha: str,
) -> dict[str, Any]:
    """The record of who proposed this exact change against this exact base, or a refusal.

    Read from storage, never from a parameter: the applier's process passes nothing here, so
    there is no value it could supply to say it did not propose what it is applying. The
    binding is matched the way an approval is - project, target, patch digest and base - and
    the digest over those fields is recomputed, so a row edited in place is refused rather
    than read.
    """

    if target_type != "proposal":
        raise ApprovalRefused(
            PROPOSER_NOT_RECORDED,
            f"a {target_type} records no proposer: this build binds one where a proposal is"
            " made, and reading a separation it cannot show is how the check was lost before",
        )
    record = _proposer_row(conn, project_id=project_id, proposal_id=target_id)
    if record is None:
        raise ApprovalRefused(
            PROPOSER_NOT_RECORDED,
            f"proposal {target_id} records no proposer, so the separation of duties cannot"
            " be shown for it. A proposal written before the record existed is in this"
            " state; propose the item again",
        )
    problem = proposer_problem(str(record["proposer"]))
    if problem:
        raise ApprovalRefused(
            PROPOSER_NOT_AN_IDENTITY,
            f"proposal {target_id} records {record['proposer']!r} as its proposer: {problem}",
        )
    fields = proposer_binding_fields(
        project_id=record["project_id"],
        proposal_id=record["proposal_id"],
        patch_sha256=record["patch_sha256"],
        base_sha=record["base_sha"],
        proposer=record["proposer"],
    )
    if _binding_sha256(fields) != str(record["binding_sha256"]):
        raise ApprovalRefused(
            PROPOSER_BINDING_UNPROVABLE,
            f"the proposer record of proposal {target_id} does not hash to what it was bound"
            " to, so it was edited after it was written and cannot say who proposed this"
            " change. Propose the item again",
        )
    if not str(record["base_sha"]):
        raise ApprovalRefused(
            PROPOSER_BINDING_UNPROVABLE,
            f"the proposer record of proposal {target_id} names no base: it was written"
            " where there was no base to bind to, so it cannot show who proposed this"
            " change against the base being applied. Propose the item again",
        )
    if str(record["patch_sha256"]) != str(patch_sha256) or str(record["base_sha"]) != str(base_sha):
        raise ApprovalRefused(
            PROPOSER_BINDING_MISMATCH,
            f"proposal {target_id} records its proposer against patch"
            f" {str(record['patch_sha256'])[:12]} and base {str(record['base_sha'])[:12]},"
            f" and this is patch {str(patch_sha256)[:12]} against base {str(base_sha)[:12]}."
            " A changed byte or a moved base voids the record of who proposed it; propose"
            " the item again",
        )
    return record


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
    target_commit_sha: str = "",
    target_branch: str = "",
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
    # The claim above is checked against the record, not trusted. A proposal records who
    # proposed it when it is written; an approval that names somebody else is refused here
    # rather than written and refused later, because a row that disagrees with the record
    # should never exist. A proposal with no record is refused by name, not read as if the
    # approver's word were the record.
    if target_type == "proposal":
        record = _proposer_row(conn, project_id=project_id, proposal_id=target_id)
        if record is not None:
            recorded = str(record["proposer"]).strip()
            # The claim is checked where the record answers it - the same patch digest and
            # the same base. An approval for a different patch or a base the proposal was not
            # made against is not refused here: it is a decision about a change this record
            # does not describe, and the apply refuses it by name because the record cannot
            # show who proposed that change. What is refused here is the one case this act
            # can settle: an approval naming a proposer the proposal's own record contradicts.
            covers_this_change = (
                str(record["patch_sha256"]) == str(patch_sha256)
                and str(record["base_sha"]) == str(base_sha)
            )
            if covers_this_change and recorded != proposer:
                raise ApprovalRefused(
                    APPROVAL_PROPOSER_MISMATCH,
                    f"approval names {proposer!r} as the proposer of proposal {target_id}"
                    f" and the proposal records {recorded!r}. The record is what the apply"
                    " will read, so an approval that disagrees with it is not a decision"
                    " about this change",
                )
    if not patch_sha256:
        raise ApprovalRefused(PATCH_MISMATCH, "the approval must name the patch digest")
    if not base_sha:
        raise ApprovalRefused(BASE_MISMATCH, "the approval must name the base revision")
    if action == ACTION_ROLLBACK:
        # A rollback is about one applied commit on one branch. An approval that names
        # neither is not an approval of an act, it is an approval of an idea.
        if target_type != "applied_proposal":
            raise ApprovalRefused(
                "unknown_target_type",
                "a rollback approval covers an applied proposal, and this names"
                f" {target_type!r}",
            )
        if not target_commit_sha:
            raise ApprovalRefused(
                ROLLBACK_COMMIT_MISMATCH, "the rollback approval must name the applied commit"
            )
        if not target_branch:
            raise ApprovalRefused(
                ROLLBACK_BRANCH_MISMATCH, "the rollback approval must name the branch"
            )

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
        " decided_at, expires_at, note, supersedes_id, digest_alg, separation_version, nonce,"
        " target_commit_sha, target_branch)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
            target_commit_sha,
            target_branch,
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
    target_commit_sha: str = "",
    target_branch: str = "",
) -> dict[str, Any]:
    """The approval this apply may proceed on, or a refusal naming what is missing.

    The order is the document's: presence first, then the patch, then the base, then
    the decision and the expiry, then the separation of duties. Each failure is its own
    reason, because a refusal a reader cannot act on is not a control.

    `applied_by` has no default on purpose. An apply names the identity that is applying,
    and the rule that it is not the proposer cannot be checked against a value the caller
    never had to supply.

    The proposer is not a parameter at all: it is read from the proposal's own record, bound
    to this patch digest and this base. A caller therefore cannot hand this function a
    proposer that suits it, which is what a value passed through one process was.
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
    # Who proposed comes from the proposal's own record, matched to this patch and this
    # base - not from `applied_by`, not from this process, and not from the approval's
    # requested_by, which is a claim made by whoever recorded the decision. The claim is
    # checked against the record here as well as where it was written, because a row can be
    # older than the rule or edited after it.
    # A rollback is about one applied commit on one branch, so the approval and the row it
    # covers have to agree on both before anything about who is asking is considered.
    if action == ACTION_ROLLBACK:
        applied_row = conn.execute(
            "SELECT * FROM applied_proposals WHERE id = ? AND project_id = ?",
            (int(target_id), int(project_id)),
        ).fetchone()
        if applied_row is None:
            raise ApprovalRefused(
                MISSING, f"no applied record {target_id} in project {project_id}"
            )
        applied_row = {key: applied_row[key] for key in applied_row.keys()}
        recorded_commit = str(applied_row["apply_commit_sha"] or "")
        recorded_branch = str(applied_row["branch_name"] or "")
        if str(row.get("target_commit_sha") or "") != recorded_commit:
            raise ApprovalRefused(
                ROLLBACK_COMMIT_MISMATCH,
                f"approval {row['id']} names commit"
                f" {str(row.get('target_commit_sha') or '')[:12]} and applied record"
                f" {target_id} is commit {recorded_commit[:12]}: a rollback of another"
                " commit is not a rollback of this one",
            )
        if str(row.get("target_branch") or "") != recorded_branch:
            raise ApprovalRefused(
                ROLLBACK_BRANCH_MISMATCH,
                f"approval {row['id']} names branch {row.get('target_branch')!r} and applied"
                f" record {target_id} is on {recorded_branch!r}",
            )
        if str(target_commit_sha or "") and str(target_commit_sha) != recorded_commit:
            raise ApprovalRefused(
                ROLLBACK_COMMIT_MISMATCH,
                f"this rollback names commit {str(target_commit_sha)[:12]} and applied record"
                f" {target_id} is commit {recorded_commit[:12]}",
            )
        if str(target_branch or "") and str(target_branch) != recorded_branch:
            raise ApprovalRefused(
                ROLLBACK_BRANCH_MISMATCH,
                f"this rollback names branch {target_branch!r} and applied record {target_id}"
                f" is on {recorded_branch!r}",
            )
        proposal_id = int(applied_row["proposal_id"])
        proposal_patch = str(applied_row["patch_sha256"] or "")
        proposal_base = str(applied_row["base_sha"] or "")
    else:
        proposal_id = int(target_id)
        proposal_patch = str(patch_sha256)
        proposal_base = str(base_sha)

    binding = proposer_of(
        conn,
        project_id=project_id,
        target_type="proposal",
        target_id=proposal_id,
        patch_sha256=proposal_patch,
        base_sha=proposal_base,
    )
    proposer = str(binding["proposer"]).strip()
    claimed = str(row.get("requested_by") or "").strip()
    if claimed != proposer:
        raise ApprovalRefused(
            APPROVAL_PROPOSER_MISMATCH,
            f"approval {row['id']} names {claimed!r} as the proposer of this change and"
            f" proposal {target_id} records {proposer!r}. The record is what decides who"
            " proposed; an approval that disagrees with it is not a decision about this"
            " change, and the separation cannot be shown from either",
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
    if action == ACTION_ROLLBACK:
        # The three the ruling names for a rollback, and no fourth: the executor may be the one
        # who applied the change, because they are repairing their own work; the approver is
        # neither the executor (here) nor the proposer (above). Nothing is checked between the
        # executor and the applier, and nothing is checked between the executor and the
        # proposer - a fourth condition was proposed and struck by his word, because a test
        # that asserts more separation than exists is worse than one that asserts less.
        if applier == str(row["approved_by"]).strip():
            raise ApprovalRefused(
                APPROVER_IS_THE_EXECUTOR,
                f"{applier!r} approved this rollback and is executing it: the person who"
                " accepts the act is not the person who performs it, and approving for"
                " yourself is the one separation a rollback cannot do without",
            )
    elif applier == proposer:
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
    target_commit_sha: str = "",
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
        # Named by a rollback and empty for an apply: the commit is what a rollback undoes,
        # so it is part of the request's identity there and not here.
        "target_commit_sha": str(target_commit_sha),
    }


def receipt_for(conn: sqlite3.Connection, nonce: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM apply_receipts WHERE nonce = ?", (nonce,)).fetchone()
    return {key: row[key] for key in row.keys()} if row is not None else None


def unsettled_receipts(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    action: str,
    target_type: str,
    target_id: int,
) -> list[dict[str, Any]]:
    """Every receipt for this target that was reserved and never settled, oldest first.

    Asked before the base is read, not after: an attempt that died after its commit leaves
    HEAD at that commit, so a base check would refuse the state the receipt exists to
    explain. This returns what the record holds; it decides nothing, and the caller settles
    each one from the repository.
    """

    rows = conn.execute(
        "SELECT * FROM apply_receipts WHERE project_id = ? AND action = ? AND target_type = ?"
        " AND target_id = ? AND state IN (?, ?) ORDER BY id",
        (int(project_id), action, target_type, int(target_id), RESERVED, INTERRUPTED),
    ).fetchall()
    return [{key: row[key] for key in row.keys()} for row in rows]


def reserve(
    conn: sqlite3.Connection,
    *,
    approval: dict[str, Any],
    applied_by: str,
    request_digest: str,
    digest_alg: str,
    patch_sha256: str,
    branch_name: str,
    target_commit_sha: str = "",
    pinned_ref: str = "",
    now: str | None = None,
) -> dict[str, Any]:
    """Reserve this apply under the approval's nonce, or recognise the one already there.

    Same nonce and same digest is the same request: the caller gets the existing receipt and
    decides from its state. Same nonce and a different digest is a refusal - one nonce is one
    request, and a second request wearing the first one's name is how a record stops meaning
    anything.

    The receipt carries the patch digest and the branch before anything runs. Those are what
    let a process that dies mid-apply be answered afterwards: the branch is named from the
    proposal, the item and the first eight characters of the patch digest, and the commit
    that branch holds has the base as its parent - so the record names the commit to look
    for, and the repository says whether it exists. Without them the record could only say
    that an attempt was made.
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
        " request_digest, digest_alg, approved_by, applied_by, base_sha, patch_sha256,"
        " branch_name, target_commit_sha, pinned_ref, state, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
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
            str(patch_sha256),
            str(branch_name),
            str(target_commit_sha),
            str(pinned_ref),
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
        raise ApprovalRefused("unknown_receipt_state", state)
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
    # The commit the probe observed, when it observed one, is written on the receipt: the
    # state and the commit are the same observation, and a receipt that said "applied" with
    # no commit would be a claim again.
    observed = str((result or {}).get("apply_commit_sha") or receipt.get("apply_commit_sha") or "")
    return settle(
        conn,
        nonce,
        state=state,
        result=result,
        branch_name=receipt.get("branch_name") or "",
        apply_commit_sha=observed,
        now=now,
    )
