"""Validate: the product's own baseline and delta, on both sides of the sandbox.

`docs/REMEDIATION_POLICY.md` puts Validate after Isolate: the sandbox is re-analysed and
the before and after are compared. This module used to make that comparison with a
mechanism of its own - a set of fingerprints, compared for membership - so the product
had two ways of saying what changed and only one of them was the one a reader could
point at. Both sides are now `baseline.from_tree`, and the difference between them is
`delta.compare`, which is the same baseline and the same delta that produce every other
comparison in the product.

A comparison the delta refuses - a different source kind, an analyser that changed, a run
that did not complete - is the result. It is recorded as `refused` with the reason, and it
is never `fixed`: a comparison that could not be made is not a change that was verified,
and `repo/apply.py` refuses to apply on anything that is not `fixed`.

What this does not do, and the policy says so: it does not run the project's tests. A
green suite is evidence for an approver and never authority for the tool, and the same
sentence applies to this result - it says what the analyser found afterwards, and nothing
about whether the change is correct.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from blackbox import baseline as baseline_mod
from blackbox import linkdigest
from blackbox import delta as delta_mod
from blackbox import storage
from blackbox.delta import (
    APPEARED,
    CAUSE_FILE_REMOVED,
    CAUSE_SOURCE_EDITED,
    CHANGED,
    GONE,
    UNCHANGED,
    DeltaRefused,
)
from blackbox.redact import redact_text
from blackbox.repo import intent as intent_mod
from blackbox.repo.sandbox import Sandbox, SandboxError
from blackbox.repo.workspace import resolve_home, validate_name, workspace_dir

#: The causes a disappeared shape may carry and still be called a fix. Both mean the
#: tree changed under the shape; anything else means the comparison declined to say.
FIX_CAUSES = (CAUSE_SOURCE_EDITED, CAUSE_FILE_REMOVED)

#: A refusal is the delta's own exit code, so a caller can tell "the comparison could
#: not be made" from "the comparison was made and the item is still there".
REFUSAL_EXIT_CODE = 4


class VerifyError(RuntimeError):
    def __init__(self, message: str, *, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def _hash_tree(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted([x for x in root.rglob("*") if x.is_file()]):
        rel = p.relative_to(root).as_posix()
        # ignore .git in hash? source shouldn't have it; sandbox does.
        if rel == ".git" or rel.startswith(".git/"):
            continue
        h.update(rel.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _run_verify_scan(path: Path, *, project_name: str = "sandbox") -> baseline_mod.Baseline:
    """Analyse one side of the comparison, with the product's own baseline.

    One function for both sides, so the before and the after cannot be produced by
    different code. Tests replace it to simulate a timeout.
    """

    return baseline_mod.from_tree(Path(path), project=project_name, name=project_name)


def _row_id(row: Any) -> str:
    return str((row or {}).get("id") or "") if isinstance(row, dict) else ""


def _is_item_row(row: Any) -> bool:
    """An item row from the delta, as against the row it writes for a bare file."""

    return isinstance(row, dict) and "id" in row


def _decide(
    delta: delta_mod.Delta, target_id: str | None
) -> tuple[str, dict[str, Any] | None, list[dict[str, Any]], list[dict[str, Any]]]:
    """What this comparison says about the item the patch was proposed for.

    The labels are the delta's, not a second vocabulary: `appeared` and `gone` are the
    only two that are claims about the code, and a shape the comparison declined to
    classify is a refusal here too.
    """

    new_rows = [
        entry.after
        for entry in delta.entries
        if entry.label == APPEARED and _is_item_row(entry.after)
    ]
    gone_rows = [
        entry.before
        for entry in delta.entries
        if entry.label == GONE and entry.cause in FIX_CAUSES and _is_item_row(entry.before)
    ]
    if new_rows:
        return "regressed", None, new_rows, gone_rows
    if target_id:
        entry = next((e for e in delta.entries if _row_id(e.before) == target_id), None)
        if entry is None:
            return (
                "refused",
                {
                    "reason": "item_not_in_the_comparison",
                    "message": (
                        f"ledger item {target_id} has no row in this comparison: the "
                        "identifier the ledger holds for it is not the identifier the "
                        "analysis gave any item on either side, so this comparison cannot "
                        "say whether it was fixed"
                    ),
                    "code": REFUSAL_EXIT_CODE,
                },
                new_rows,
                gone_rows,
            )
        if entry.label == GONE and entry.cause in FIX_CAUSES:
            return "fixed", None, new_rows, gone_rows
        if entry.label in {UNCHANGED, CHANGED}:
            return "not_fixed", None, new_rows, gone_rows
        return (
            "refused",
            {
                "reason": f"item_{entry.cause}",
                "message": entry.basis,
                "code": REFUSAL_EXIT_CODE,
            },
            new_rows,
            gone_rows,
        )
    if gone_rows:
        return "fixed", None, new_rows, gone_rows
    return "not_fixed", None, new_rows, gone_rows


def _record(
    conn: Any,
    *,
    project_id: int,
    item_id: int | None,
    proposal_id: int | None,
    patch_sha256: str,
    digest_alg: str,
    result: str,
    exit_code: int,
    summary: str,
    details: dict[str, Any],
) -> int:
    conn.execute(
        """
        INSERT INTO verifications(project_id, item_id, proposal_id, patch_sha256, digest_alg, scan_id_before, scan_id_after, created_at, result, exit_code, summary, details_json, actor)
        VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?)
        """,
        (
            int(project_id),
            int(item_id) if item_id is not None else None,
            int(proposal_id) if proposal_id is not None else None,
            patch_sha256,
            digest_alg,
            None,
            storage.utc_now(),
            result,
            int(exit_code),
            summary,
            redact_text(json.dumps(details, ensure_ascii=False)),
            "local-user",
        ),
    )
    conn.commit()
    return int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])


def _intent_for(conn: Any, *, proposal: Any, source_root: Path) -> "intent_mod.Intent":
    """Build this proposal's patch from the live file, or refuse with the reason named.

    One function for verify and apply, and it is the same function propose used to write
    the digest: a second implementation would be a second answer to what the intent is.
    """

    try:
        return intent_mod.from_proposal(conn, proposal=proposal, source_root=source_root)
    except intent_mod.IntentError as refused:
        raise VerifyError(str(refused), exit_code=refused.exit_code) from refused


def verify_patch(
    *,
    name: str,
    patch_path: Path | None = None,
    against_item_id: int | None = None,
    proposal_id: int | None = None,
    db: str | Path | None = None,
) -> dict[str, Any]:
    name = validate_name(name)
    home = resolve_home()
    ws = workspace_dir(home, name)
    source_root = ws / "source"
    if not source_root.exists():
        raise VerifyError(f"Workspace source not found: {source_root}", exit_code=2)

    if patch_path is None and proposal_id is None:
        raise VerifyError(
            "a verification needs a patch or a proposal: pass --patch <file>, or"
            " --proposal <id> and this build materialises the patch from the file",
            exit_code=2,
        )
    if patch_path is not None:
        patch_path = Path(patch_path)

    conn = storage.open_db(db)
    try:
        project = storage.get_project(conn, name)
        if project is None:
            raise VerifyError(f"Project not found in DB: {name}", exit_code=2)

        digest_alg = linkdigest.LEGACY_ALG
        intent: "intent_mod.Intent | None" = None
        patch_sha256 = ""

        if proposal_id is not None:
            # The verification is of one proposal's patch. Without this link the row it
            # writes cannot be found by the apply that depends on it, and a verification
            # of a different patch would count as evidence for this one.
            proposal = conn.execute(
                "SELECT * FROM proposals WHERE id = ?", (int(proposal_id),)
            ).fetchone()
            if proposal is None:
                raise VerifyError(f"Proposal not found: {proposal_id}", exit_code=2)
            if int(proposal["project_id"]) != int(project["id"]):
                raise VerifyError("Proposal does not belong to this project", exit_code=2)
            digest_alg = str(proposal["digest_alg"] or linkdigest.LEGACY_ALG)
            item_row = conn.execute(
                "SELECT reason_code FROM update_items WHERE id = ?", (int(proposal["item_id"]),)
            ).fetchone()
            if (
                digest_alg == linkdigest.LEGACY_ALG
                and item_row is not None
                and str(item_row["reason_code"]) == "SEC-SECRET"
            ):
                raise VerifyError(
                    f"proposal_digest_legacy: proposal {proposal_id} records a plain sha256"
                    " digest, and a digest over a patch that carries a secret is a guessing"
                    " oracle for it. Propose the item again so the link is keyed",
                    exit_code=2,
                )
            stored_patch = str(proposal["patch_path"] or "").strip()
            if not stored_patch:
                # An intent: there is no patch to read, so it is built from the file the
                # proposal named, and the identity it recorded is checked first.
                intent = _intent_for(conn, proposal=proposal, source_root=source_root)
                patch_sha256 = intent.digest
                if patch_path is not None:
                    raise VerifyError(
                        f"proposal_is_an_intent: proposal {proposal_id} stores no patch and"
                        " materialises one from the file; a patch file is not evidence about"
                        " it",
                        exit_code=2,
                    )
            else:
                if patch_path is None:
                    patch_path = Path(stored_patch)
                if not patch_path.exists() or not patch_path.is_file():
                    raise VerifyError(f"Patch not found: {patch_path}", exit_code=2)
                try:
                    patch_sha256 = linkdigest.digest(patch_path.read_bytes(), alg=digest_alg)
                except linkdigest.LinkKeyRotated as rotated:
                    # Named, because the alternative reads as a patch that changed when the
                    # key did: the row records which generation made its digest.
                    raise VerifyError(str(rotated), exit_code=2) from rotated
                if str(proposal["patch_sha256"] or "") != patch_sha256:
                    raise VerifyError(
                        f"Proposal {proposal_id} names patch "
                        f"{str(proposal['patch_sha256'] or '')[:12]}"
                        f" and this file is {patch_sha256[:12]}: a verification of one patch"
                        " is not evidence about another",
                        exit_code=2,
                    )
            if against_item_id is None:
                against_item_id = int(proposal["item_id"])
        else:
            if not patch_path.exists() or not patch_path.is_file():  # type: ignore[union-attr]
                raise VerifyError(f"Patch not found: {patch_path}", exit_code=2)
            try:
                patch_sha256 = linkdigest.digest(  # type: ignore[union-attr]
                    patch_path.read_bytes(), alg=digest_alg
                )
            except linkdigest.LinkKeyRotated as rotated:
                raise VerifyError(str(rotated), exit_code=2) from rotated

        target_id = None
        if against_item_id is not None:
            item = conn.execute("SELECT * FROM update_items WHERE id = ?", (int(against_item_id),)).fetchone()
            if item is None:
                raise VerifyError(f"Ledger item not found: {against_item_id}", exit_code=2)
            if int(item["project_id"]) != int(project["id"]):
                raise VerifyError("Ledger item does not belong to this project", exit_code=2)
            target_id = str(item["fingerprint"] or "")

        before_hash = _hash_tree(source_root)
        try:
            before = _run_verify_scan(source_root, project_name=name)
        except TimeoutError as exc:
            raise VerifyError("Verification timed out", exit_code=5) from exc

        refusal: dict[str, Any] | None = None
        after: baseline_mod.Baseline | None = None
        try:
            with Sandbox(source_root, home=home) as sb:
                if sb.source_kind != before.source_kind:
                    # The sandbox is the isolation step. If it does not present the same
                    # input contract as the source, the two sides are not two moments of
                    # one tree and no comparison of them means anything.
                    refusal = {
                        "reason": "isolation_changed_the_contract",
                        "message": (
                            f"the source is read under the {before.source_kind!r} contract "
                            f"and the sandbox under {sb.source_kind!r}: the isolated copy "
                            "is not the same kind of tree, so a difference between them "
                            "would be the isolation, not the patch"
                        ),
                        "code": REFUSAL_EXIT_CODE,
                    }
                else:
                    if intent is not None:
                        sb.apply_patch_text(intent.patch_text)
                    else:
                        sb.apply_patch(patch_path)
                    try:
                        after = _run_verify_scan(sb.path, project_name=name)  # type: ignore[arg-type]
                    except TimeoutError as exc:
                        raise VerifyError("Verification timed out", exit_code=5) from exc
        except SandboxError as exc:
            raise VerifyError(str(exc), exit_code=exc.exit_code) from exc

        after_hash = _hash_tree(source_root)
        if after_hash != before_hash:
            raise VerifyError("Source changed during verify (forbidden)", exit_code=1)

        delta: delta_mod.Delta | None = None
        if refusal is None and after is not None:
            try:
                delta = delta_mod.compare(before, after)
            except DeltaRefused as refused:
                refusal = {
                    "reason": refused.reason,
                    "message": str(refused),
                    "code": int(refused.code),
                }

        if refusal is not None:
            result = "refused"
            exit_code = int(refusal["code"])
            summary = f"verify refused: {refusal['reason']}"
            details: dict[str, Any] = {
                "refusal": refusal,
                "baseline_before": before.id,
                "baseline_after": after.id if after is not None else "",
                "source_kind_before": before.source_kind,
                "source_kind_after": after.source_kind if after is not None else "",
            }
            verification_id = _record(
                conn,
                project_id=int(project["id"]),
                item_id=against_item_id,
                proposal_id=proposal_id,
                patch_sha256=patch_sha256,
                digest_alg=digest_alg,
                result=result,
                exit_code=exit_code,
                summary=summary,
                details=details,
            )
            return {
                "result": result,
                "refusal": refusal,
                "exit_code": exit_code,
                "verification_id": verification_id,
                "new_findings": [],
                "removed_findings": [],
                "baseline_before": before.id,
                "baseline_after": after.id if after is not None else "",
                "summary": summary,
            }

        assert delta is not None and after is not None
        result, target_refusal, new_findings, removed_findings = _decide(delta, target_id)
        if target_refusal is not None:
            result = "refused"
            refusal = target_refusal
            exit_code = int(refusal["code"])
            summary = f"verify refused: {refusal['reason']}"
        else:
            exit_code = 0
            counts = delta.counts["labels"]
            summary = (
                f"verify {result}: appeared={counts.get(APPEARED, 0)} "
                f"gone={counts.get(GONE, 0)} unchanged={counts.get(UNCHANGED, 0)} "
                f"(delta {delta.id})"
            )

        details = {
            "materialised": intent is not None,
            "source_sha256": intent.source_sha256 if intent is not None else "",
            "baseline_before": before.id,
            "baseline_after": after.id,
            "delta_id": delta.id,
            "delta": delta.document(),
            "target": target_id or "",
        }
        if refusal is not None:
            details["refusal"] = refusal
        verification_id = _record(
            conn,
            project_id=int(project["id"]),
            item_id=against_item_id,
            proposal_id=proposal_id,
            patch_sha256=patch_sha256,
            digest_alg=digest_alg,
            result=result,
            exit_code=exit_code,
            summary=summary,
            details=details,
        )

        return {
            "result": result,
            "refusal": refusal,
            "exit_code": exit_code,
            "proposal_id": proposal_id,
            "patch_sha256": patch_sha256,
            "digest_alg": digest_alg,
            "verification_id": verification_id,
            "new_findings": new_findings,
            "removed_findings": removed_findings,
            "baseline_before": before.id,
            "baseline_after": after.id,
            "delta_id": delta.id,
            "counts": delta.counts,
            "summary": summary,
        }
    finally:
        conn.close()
