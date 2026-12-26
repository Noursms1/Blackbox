from __future__ import annotations

import hashlib
import json
import stat
import sys
from pathlib import Path
from typing import Any

from blackbox import governance, storage
from blackbox.redact import redact_text
from blackbox.repo.gitrunner import GitError
from blackbox.repo import gitrunner as _gitrunner
from blackbox.repo import intent as intent_mod
from blackbox.repo import render as render_mod
from blackbox.repo.sandbox import SandboxError, _parse_patch_paths, _validate_patch_paths
from blackbox import linkdigest
from blackbox.repo.render import RENDERER_VERSION
from blackbox.repo.verify import verify_patch
from blackbox.repo.workspace import make_readonly_best_effort, make_writable_best_effort, read_meta, resolve_home, validate_name, workspace_dir


class ApplyError(RuntimeError):
    def __init__(self, message: str, *, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_git(
    args: list[str], *, home: Path, cwd: Path, input_text: str | None = None
) -> str:
    # prefer wrapper if available (Step 5)
    run_for_apply = getattr(_gitrunner, "run_git_for_apply", None)
    if callable(run_for_apply):
        r = run_for_apply(args, home=home, cwd=cwd, input_text=input_text)
    else:
        r = _gitrunner.run_git(args, home=home, cwd=cwd, input_text=input_text)
    return (r.stdout or "").strip()


def _is_interactive() -> bool:
    try:
        return sys.stdin.isatty()
    except Exception:
        return False


def _require_confirmation(*, yes: bool, action: str) -> None:
    if yes:
        return
    if not _is_interactive():
        raise ApplyError(f"Refusing to {action} without --yes in non-interactive mode", exit_code=2)
    ans = input(f"Confirm {action}? [y/N]: ").strip().lower()
    if ans not in {"y", "yes"}:
        raise ApplyError(f"{action} not confirmed", exit_code=2)


def _hash_tree(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted([x for x in root.rglob("*") if x.is_file()]):
        rel = p.relative_to(root).as_posix()
        if rel == ".git" or rel.startswith(".git/"):
            continue
        h.update(rel.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _undo(
    *,
    source_root: Path,
    branch: str | None,
    base_sha: str | None,
    originals: dict[str, bytes | None],
    expected_hash: str,
    home: Path,
) -> bool:
    """Put the source back the way it was, and say whether it is back.

    `git reset --hard` restores tracked files, and the bytes are written back as well: a
    reset that half-succeeds is exactly the failure that leaves a tree nobody can name.
    The hash is the answer - the tree is restored when it hashes to what it hashed to
    before the mutation started - and a caller that gets False must say so rather than
    report a clean failure.
    """

    try:
        make_writable_best_effort(source_root)
        if branch and base_sha:
            current = _current_branch(source_root, home=home)
            if current == branch:
                _run_git(["-C", str(source_root), "reset", "--hard", base_sha],
                         home=home, cwd=source_root)
                for candidate in ("master", "main"):
                    try:
                        _run_git(["-C", str(source_root), "checkout", candidate],
                                 home=home, cwd=source_root)
                        break
                    except Exception:
                        continue
                try:
                    _run_git(["-C", str(source_root), "branch", "-D", branch],
                             home=home, cwd=source_root)
                except Exception:
                    pass
    except Exception:
        pass

    for rel, blob in originals.items():
        target = source_root / rel
        try:
            if blob is None:
                if target.exists():
                    target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(blob)
        except OSError:
            return False
    try:
        return _hash_tree(source_root) == expected_hash
    except Exception:
        return False


def _load_workspace(name: str, *, home: Path) -> tuple[Path, Path, dict[str, Any]]:
    name = validate_name(name)
    ws = workspace_dir(home, name)
    meta = read_meta(ws)
    source_root = ws / "source"
    if not source_root.exists():
        raise ApplyError(f"Workspace source not found: {source_root}", exit_code=2)
    return ws, source_root, meta


def _ensure_git_repo(source_root: Path) -> None:
    if not (source_root / ".git").exists():
        # also allow gitdir file
        if not (source_root / ".git").is_file():
            raise ApplyError("Workspace source is not a git repository (required for v0.8 apply)", exit_code=2)


def _ensure_clean(source_root: Path, *, home: Path) -> None:
    out = _run_git(["-C", str(source_root), "status", "--porcelain"], home=home, cwd=source_root)
    if out.strip():
        raise ApplyError("Workspace source has uncommitted changes (dirty tree); refusing to apply", exit_code=2)


def _current_head(source_root: Path, *, home: Path) -> str:
    return _run_git(["-C", str(source_root), "rev-parse", "HEAD"], home=home, cwd=source_root).strip()


def _current_branch(source_root: Path, *, home: Path) -> str:
    return _run_git(["-C", str(source_root), "branch", "--show-current"], home=home, cwd=source_root).strip()


def _validate_patch_for_apply_text(text: str, source_root: Path) -> str:
    paths = _parse_patch_paths(text)
    if not paths:
        raise ApplyError("Patch contains no file paths", exit_code=2)
    _validate_patch_paths(paths, source_root)
    # T17: refuse git control/config files
    forbidden = {".gitignore", ".gitattributes", ".gitmodules"}
    for p in paths:
        norm = p.replace("\\", "/")
        base = norm.rsplit("/", 1)[-1]
        if norm in forbidden or base in forbidden:
            raise ApplyError(f"Patch touches forbidden git control file: {norm}", exit_code=2)
        if norm == ".git" or norm.startswith(".git/") or "/.git/" in f"/{norm}/":
            raise ApplyError(f"Patch touches forbidden .git path: {norm}", exit_code=2)
    return text


def _renderer_version() -> str:
    return RENDERER_VERSION


def _verifications_for(conn, *, project_id: int, proposal_id: int) -> list[dict[str, Any]]:
    """Every verification that names this proposal. Identity, not recency."""

    rows = conn.execute(
        "SELECT * FROM verifications WHERE project_id = ? AND proposal_id = ? ORDER BY id",
        (project_id, int(proposal_id)),
    ).fetchall()
    return [dict(row) for row in rows]


def _proposal_row(conn, name: str, proposal_id: int):
    project = storage.get_project(conn, name)
    if project is None:
        raise ApplyError(f"Project not found in DB: {name}", exit_code=2)
    proposal = conn.execute("SELECT * FROM proposals WHERE id = ?", (int(proposal_id),)).fetchone()
    if proposal is None:
        raise ApplyError(f"Proposal not found: {proposal_id}", exit_code=2)
    if int(proposal["project_id"]) != int(project["id"]):
        raise ApplyError("Proposal does not belong to this project", exit_code=2)
    return project, proposal


def _reconcile_probe(receipt: dict[str, Any], source_root: Path, home: Path) -> tuple[str, dict[str, Any]]:
    """Ask the repository whether the apply this receipt reserved actually happened.

    The receipt is the record of the attempt; the commit is the evidence of the outcome, and
    only git has it. The branch is the one the apply would have made - named from the
    proposal, the item and the first eight characters of the patch digest - and the commit
    on it has the base as its parent, so the pair (branch, base) identifies one commit.

    Three answers, and the third is not a guess:

    - no branch: the attempt never reached its commit, so nothing was applied;
    - a branch whose head is still the base: the attempt stopped between the branch and the
      commit. Whether it was killed or is still running cannot be told from here, so the
      answer is `interrupted`, which asks a person to look rather than retrying over it;
    - a branch with a commit whose parent is the base: the apply happened, and the commit
      is named in the answer.
    """

    branch = str(receipt.get("branch_name") or "")
    base_sha = str(receipt.get("base_sha") or "")
    if not branch:
        return (
            governance.INTERRUPTED,
            {
                "reason": "the receipt records no branch, so the repository cannot say which"
                " commit this attempt would have made"
            },
        )
    try:
        head = _run_git(
            ["-C", str(source_root), "rev-parse", "--verify", f"refs/heads/{branch}"],
            home=home,
            cwd=source_root,
        )
    except Exception:
        return (
            governance.FAILED,
            {"reason": f"no branch {branch} exists, so this attempt made no commit"},
        )
    head = head.strip()
    if not head:
        return (
            governance.FAILED,
            {"reason": f"no branch {branch} exists, so this attempt made no commit"},
        )
    if head == base_sha:
        return (
            governance.INTERRUPTED,
            {
                "reason": f"branch {branch} exists at the base and holds no commit: the"
                " attempt stopped between the branch and its commit"
            },
        )
    try:
        parent = _run_git(
            ["-C", str(source_root), "rev-parse", f"{head}^"], home=home, cwd=source_root
        ).strip()
    except Exception:
        return (
            governance.INTERRUPTED,
            {"reason": f"branch {branch} holds a commit whose parent cannot be read"},
        )
    if parent != base_sha:
        return (
            governance.INTERRUPTED,
            {
                "reason": f"branch {branch} holds a commit whose parent {parent[:12]} is not"
                f" the base {base_sha[:12]} this receipt recorded"
            },
        )
    return (
        governance.APPLIED,
        {
            "status": governance.ALREADY_APPLIED,
            "branch": branch,
            "base_sha": base_sha,
            "apply_commit_sha": head,
            "patch_sha256": str(receipt.get("patch_sha256") or ""),
            "proposal_id": int(receipt["target_id"]),
            "reconciled": True,
        },
    )


def _settle_abandoned_attempts(
    conn, *, project: Any, proposal: Any, source_root: Path, home: Path
) -> dict[str, Any] | None:
    """Settle receipts this proposal left reserved, from the commits that exist.

    Runs before the base is read and before the patch is materialised. A process killed
    after its commit leaves HEAD at that commit and the source file already carrying the
    fix, so the base check and the intent would both refuse the state reconciliation exists
    to explain. The receipt answers "did this run" and never "may this run": a replay still
    goes through the full gate afterwards.
    """

    for receipt in governance.unsettled_receipts(
        conn,
        project_id=int(project["id"]),
        action=governance.ACTION_APPLY,
        target_type="proposal",
        target_id=int(proposal["id"]),
    ):
        try:
            settled = governance.reconcile(
                conn,
                str(receipt["nonce"]),
                probe=lambda row: _reconcile_probe(row, source_root, home),
            )
        except governance.ApprovalRefused as refused:
            raise ApplyError(
                f"Apply refused: {refused.reason} - {refused.detail}", exit_code=2
            ) from refused
        if settled["state"] != governance.APPLIED:
            continue
        result = json.loads(settled["result_json"] or "{}")
        # The row that said `applying` is settled from the commit the probe observed, so the
        # two records of one act do not disagree after a crash. Every such row is read: two
        # of them for one proposal is a contradiction, and picking one by recency is the rule
        # this file does not break even when the answer looks obvious.
        rows = conn.execute(
            "SELECT id, item_id FROM applied_proposals WHERE proposal_id = ? AND status ="
            " 'applying'",
            (int(proposal["id"]),),
        ).fetchall()
        if len(rows) > 1:
            raise ApplyError(
                f"applied_record_conflict: proposal {int(proposal['id'])} has"
                f" {len(rows)} applied records still marked applying, and this build will"
                " not choose between them by recency. Inspect the workspace and the records"
                " before applying again",
                exit_code=2,
            )
        row = rows[0] if rows else None
        if row is not None:
            conn.execute(
                "UPDATE applied_proposals SET status='applied', apply_commit_sha=?,"
                " finished_at=? WHERE id=?",
                (
                    result.get("apply_commit_sha") or "",
                    storage.utc_now(),
                    int(row["id"]),
                ),
            )
            conn.commit()
            result["applied_id"] = int(row["id"])
            result["item_id"] = int(row["item_id"])
        result.setdefault("applied_id", 0)
        result.setdefault("item_id", int(proposal["item_id"]))
        result.setdefault("project", project["name"])
        result["status"] = governance.ALREADY_APPLIED
        result["receipt_state"] = governance.APPLIED
        return result
    return None


def apply_proposal(
    *,
    name: str,
    proposal_id: int,
    item_id: int | None = None,
    yes: bool = False,
    db: str | Path | None = None,
    verify_timeout: int = 600,
    actor: str,
) -> dict[str, Any]:
    home = resolve_home()
    ws, source_root, _meta = _load_workspace(name, home=home)
    source_root = source_root.resolve()
    _require_confirmation(yes=yes, action="apply proposal")

    conn = storage.open_db(db)
    applying_id: int | None = None
    base_sha = None
    branch = None
    originals: dict[str, bytes | None] = {}
    source_hash_before = ""
    try:
        project, proposal = _proposal_row(conn, name, proposal_id)
        if item_id is not None and int(item_id) != int(proposal["item_id"]):
            raise ApplyError("Proposal item_id does not match", exit_code=2)

        # Before the base is read and before the patch is materialised: an earlier attempt
        # under one of this proposal's approvals may have committed and died before recording
        # it. HEAD is then the apply commit and the file already carries the fix, so both the
        # base check and the intent would refuse the very state this settles.
        reconciled = _settle_abandoned_attempts(
            conn, project=project, proposal=proposal, source_root=source_root, home=home
        )
        if reconciled is not None:
            return reconciled

        # The digest is computed under the algorithm the proposal recorded, and a
        # comparison between digests made by different functions is refused rather than
        # made: that is why the algorithm travels with the digest.
        proposal_alg = str(proposal["digest_alg"] or linkdigest.LEGACY_ALG) if "digest_alg" in proposal.keys() else linkdigest.LEGACY_ALG
        stored_patch = str(proposal["patch_path"] or "").strip()
        intent: "intent_mod.Intent | None" = None
        patch_path: Path | None = None
        if not stored_patch:
            # An intent: no patch was stored, so it is built from the file the proposal
            # named. The source identity and the keyed digest are checked there, the
            # detector runs again on the span, and a file that changed refuses
            # `stale_source` rather than searching for a nearby line. A rotated key
            # refuses there too, as `digest_key_rotated`, for the source identity and the
            # patch alike: the identity shares the patch's generation on purpose, because
            # the approval is bound to a patch digest made under the old key.
            try:
                intent = intent_mod.from_proposal(conn, proposal=proposal, source_root=source_root)
            except intent_mod.IntentError as refused:
                raise ApplyError(str(refused), exit_code=refused.exit_code) from refused
            patch_text = intent.patch_text
            actual_sha = intent.digest
        else:
            patch_path = Path(stored_patch)
            if not patch_path.exists() or not patch_path.is_file():
                raise ApplyError(f"Patch not found: {patch_path}", exit_code=2)
            patch_text = patch_path.read_text(encoding="utf-8", errors="replace")
            try:
                actual_sha = linkdigest.digest(patch_text.encode("utf-8"), alg=proposal_alg)
            except linkdigest.LinkKeyRotated as rotated:
                # The proposal records the key generation that made its digest. When that
                # is no longer the current key the refusal says rotation, not a patch that
                # changed.
                raise ApplyError(str(rotated), exit_code=2) from rotated
            expected_sha = str(proposal["patch_sha256"] or "")
            if actual_sha != expected_sha:
                raise ApplyError("Patch SHA-256 mismatch (patch file changed)", exit_code=2)

        # A rendering is part of a proposal's identity. A proposal written before the
        # renderer was versioned may carry a replacement that breaks the file, so it is not
        # applicable - not silently, and not "after the fix it is fine".
        item_for_kind = conn.execute(
            "SELECT reason_code FROM update_items WHERE id = ?", (int(proposal["item_id"]),)
        ).fetchone()
        is_secret = item_for_kind is not None and str(item_for_kind["reason_code"]) == "SEC-SECRET"
        if is_secret:
            kind = str(proposal["replacement_kind"] or "") if "replacement_kind" in proposal.keys() else ""
            if not kind:
                raise ApplyError(
                    f"proposal_kind_missing: proposal {int(proposal['id'])} records no"
                    " replacement kind, so it is not an intent this build can read. A row"
                    " without a kind is refused rather than defaulted to one: propose the"
                    " item again",
                    exit_code=2,
                )
            if kind not in render_mod.KINDS:
                raise ApplyError(
                    f"proposal_kind_unknown: proposal {int(proposal['id'])} records kind"
                    f" {kind!r}, which is not one of {', '.join(render_mod.KINDS)}",
                    exit_code=2,
                )
            if proposal_alg == linkdigest.LEGACY_ALG:
                raise ApplyError(
                    f"proposal_digest_legacy: proposal {int(proposal['id'])} records a plain"
                    " sha256 digest, and a digest over a patch that carries a secret is a"
                    " guessing oracle for it. Propose the item again so the link is keyed",
                    exit_code=2,
                )
        written_by = str(proposal["renderer_version"] or "") if "renderer_version" in proposal.keys() else ""
        if not written_by or written_by != _renderer_version():
            item_row = conn.execute(
                "SELECT reason_code FROM update_items WHERE id = ?", (int(proposal["item_id"]),)
            ).fetchone()
            if item_row is not None and str(item_row["reason_code"]) == "SEC-SECRET":
                raise ApplyError(
                    f"proposal_predates_the_renderer: proposal {int(proposal['id'])} was"
                    f" written by renderer {written_by or 'unrecorded'} and this build writes"
                    f" {_renderer_version()}. A secret proposal from an older renderer may"
                    " carry a replacement that breaks the file, so it is not applicable:"
                    " propose it again",
                    exit_code=2,
                )

        _validate_patch_for_apply_text(patch_text, source_root)
        _ensure_git_repo(source_root)
        _ensure_clean(source_root, home=home)
        base_sha = _current_head(source_root, home=home)

        # The governance gate, before anything is written. A green verification is
        # evidence for the person who approves, never authority for this function:
        # `docs/REMEDIATION_POLICY.md` makes an approval row mandatory, and the row has
        # to match this patch digest and this base revision or it does not cover what is
        # about to be applied. The refusal names what is missing so a caller can act.
        try:
            approval = governance.require(
                conn,
                project_id=int(project["id"]),
                target_type="proposal",
                target_id=int(proposal["id"]),
                patch_sha256=actual_sha,
                base_sha=base_sha,
                action=governance.ACTION_APPLY,
                applied_by=actor,
            )
        except governance.ApprovalRefused as refused:
            raise ApplyError(
                f"Apply refused: {refused.reason} - {refused.detail}", exit_code=2
            ) from refused

        # The receipt, reserved before anything is written. An apply is a git commit and a
        # row, and those are not one transaction: reserving first means a crash leaves a
        # state that says so, and a retry with the same nonce and the same request is the
        # same apply rather than a second one. The digest is computed here, once, because
        # governance stores what it is given and computes nothing.
        request_digest = linkdigest.digest(
            json.dumps(
                governance.receipt_fields(
                    project_id=int(project["id"]),
                    action=governance.ACTION_APPLY,
                    target_type="proposal",
                    target_id=int(proposal["id"]),
                    patch_sha256=actual_sha,
                    base_sha=base_sha,
                    approved_by=str(approval["approved_by"]),
                ),
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8"),
            alg=str(approval["digest_alg"]),
        )
        # The branch is named before the receipt is reserved, because the receipt carries it:
        # it is half of what lets a process that dies later be answered from the commit.
        patch_sha8 = actual_sha[:8]
        branch = f"blackbox/apply/p{int(proposal['id'])}-i{int(proposal['item_id'])}-{patch_sha8}"
        try:
            reserved = governance.reserve(
                conn,
                approval=approval,
                applied_by=actor,
                request_digest=request_digest,
                digest_alg=str(approval["digest_alg"]),
                patch_sha256=actual_sha,
                branch_name=branch,
            )
        except governance.ApprovalRefused as refused:
            raise ApplyError(
                f"Apply refused: {refused.reason} - {refused.detail}", exit_code=2
            ) from refused
        nonce = str(approval["nonce"])
        if reserved["state"] == "existing":
            existing = reserved["receipt"]
            if existing["state"] == governance.APPLIED:
                stored = json.loads(existing["result_json"] or "{}")
                stored["status"] = governance.ALREADY_APPLIED
                stored["receipt_state"] = governance.APPLIED
                return stored
            if existing["state"] == governance.FAILED:
                stored = json.loads(existing["result_json"] or "{}")
                raise ApplyError(
                    f"{governance.ALREADY_APPLIED}: nonce {nonce[:12]} was already attempted"
                    f" and failed ({stored.get('error') or 'no detail recorded'}); a retry"
                    " needs a new decision, not the same nonce",
                    exit_code=2,
                )
            # reserved or interrupted: settle it by asking git what actually happened.
            existing = governance.reconcile(
                conn, nonce, probe=lambda receipt: _reconcile_probe(receipt, source_root, home)
            )
            if existing["state"] == governance.APPLIED:
                stored = json.loads(existing["result_json"] or "{}")
                stored["status"] = governance.ALREADY_APPLIED
                stored["receipt_state"] = governance.APPLIED
                return stored
            raise ApplyError(
                f"Apply refused: receipt {nonce[:12]} is {existing['state']} and could not be"
                " settled from the repository; inspect the workspace before applying again",
                exit_code=2,
            )

        if str(approval.get("digest_alg") or linkdigest.LEGACY_ALG) != proposal_alg:
            raise ApplyError(
                f"approval_digest_alg_mismatch: approval {int(approval['id'])} was recorded"
                f" under {approval.get('digest_alg') or linkdigest.LEGACY_ALG} and this"
                f" proposal's patch digest is {proposal_alg}. Two digests made by different"
                " functions are not the same value, so the approval does not cover this patch",
                exit_code=2,
            )

        # branch collision
        existing = _run_git(["-C", str(source_root), "branch", "--list", branch], home=home, cwd=source_root)
        if existing.strip():
            raise ApplyError(f"Apply branch already exists: {branch}", exit_code=2)

        # existing applied row
        already = conn.execute(
            "SELECT id FROM applied_proposals WHERE proposal_id=? AND status='applied' LIMIT 1",
            (int(proposal["id"]),),
        ).fetchone()
        if already:
            raise ApplyError("Proposal is already applied", exit_code=2)

        # verification gate: must have existing fixed verification matching proposal/patch
        # Selection is by identity - this proposal and this patch digest - and never by
        # recency. "The latest row" is not authority: a later row about a different patch
        # says nothing about this one, and two rows about the same patch that disagree are
        # a contradiction, not a race to be won by whichever was written last.
        proposal_rows = _verifications_for(
            conn, project_id=int(project["id"]), proposal_id=int(proposal["id"])
        )
        if not proposal_rows:
            unlinked = conn.execute(
                "SELECT id, result, proposal_id FROM verifications"
                " WHERE project_id = ? AND item_id = ?"
                " AND (proposal_id IS NULL OR proposal_id != ?)"
                # Any such row will do: it is named in a refusal, it does not decide
                # anything. The oldest is taken so the answer does not move when a newer
                # unrelated row appears - recency is not authority, not even for a message.
                " ORDER BY id LIMIT 1",
                (int(project["id"]), int(proposal["item_id"]), int(proposal["id"])),
            ).fetchone()
            if unlinked is not None:
                owner = (
                    "no proposal"
                    if unlinked["proposal_id"] is None
                    else f"proposal {int(unlinked['proposal_id'])}"
                )
                raise ApplyError(
                    f"verification_unlinked: a verification of this item exists"
                    f" (verification {int(unlinked['id'])}, result {unlinked['result']!r}) but"
                    f" it names {owner}, so it cannot be attributed to proposal"
                    f" {int(proposal['id'])}. A verification of one proposal is not evidence"
                    " about another; record one that names this proposal with"
                    f" `blackbox repo verify --name {name} --proposal {int(proposal['id'])}"
                    " --patch <the proposal's patch>`",
                    exit_code=2,
                )
            raise ApplyError(
                f"verification_missing: proposal {int(proposal['id'])} has no verification at"
                f" all. An apply needs a verification row naming this proposal and patch"
                f" {actual_sha[:12]}, and the table holds none for it."
                f" `blackbox repo verify --name {name} --proposal {int(proposal['id'])}"
                " --patch <the proposal's patch>` writes one",
                exit_code=2,
            )

        for_this_patch = [
            row
            for row in proposal_rows
            if str(row["patch_sha256"] or "") in {"", actual_sha}
        ]
        if not for_this_patch:
            recorded = ", ".join(
                sorted({str(row["patch_sha256"] or "unrecorded")[:12] for row in proposal_rows})
            )
            raise ApplyError(
                f"verification_patch_mismatch: every verification of proposal"
                f" {int(proposal['id'])} records a different patch ({recorded}) than the one"
                f" being applied ({actual_sha[:12]}). A verification of one patch is not"
                " evidence about another; verify this patch against this proposal again",
                exit_code=2,
            )

        results = sorted({str(row["result"]) for row in for_this_patch})
        if results != ["fixed"]:
            if "fixed" in results:
                ids = ", ".join(
                    f"{int(row['id'])}={row['result']}" for row in for_this_patch
                )
                raise ApplyError(
                    f"verification_conflict: the verifications of proposal"
                    f" {int(proposal['id'])} for patch {actual_sha[:12]} disagree ({ids}),"
                    " and an apply needs one answer. Which is right is not something an"
                    " apply may decide by recency",
                    exit_code=2,
                )
            detail = ""
            refused_reasons = []
            for row in for_this_patch:
                if str(row["result"]) != "refused":
                    continue
                try:
                    recorded = json.loads(row["details_json"] or "{}").get("refusal") or {}
                except ValueError:
                    recorded = {}
                if recorded.get("reason"):
                    refused_reasons.append(str(recorded["reason"]))
            if refused_reasons:
                detail = f" - refused: {', '.join(sorted(set(refused_reasons)))}"
            raise ApplyError(
                f"the verifications of proposal {int(proposal['id'])} for patch"
                f" {actual_sha[:12]} say {', '.join(results)}{detail}, and an apply needs"
                " fixed",
                exit_code=2,
            )

        # Option B: re-run sandbox verification before mutating source
        try:
            vres = verify_patch(
                name=name,
                patch_path=patch_path,
                against_item_id=int(proposal["item_id"]),
                proposal_id=int(proposal["id"]),
                db=db,
            )
        except Exception as exc:
            if isinstance(exc, ApplyError):
                raise
            # verify_patch uses VerifyError with exit_code; map runtime/timeout to 5
            code = getattr(exc, "exit_code", 5)
            if code == 2:
                raise ApplyError(f"Pre-apply verification refused: {exc}", exit_code=2) from exc
            raise ApplyError(f"Pre-apply verification failed: {exc}", exit_code=5) from exc
        if vres.get("result") != "fixed":
            raise ApplyError(f"Pre-apply verification not fixed (got {vres.get('result')})", exit_code=2)

        # The row the pre-apply verification just wrote, by the id it returned: not the
        # newest row for the proposal, which is a different question.
        verification_id = int(vres.get("verification_id") or 0)
        if not verification_id:
            raise ApplyError(
                "the pre-apply verification did not report the row it wrote, so the applied"
                " record cannot name the verification it used",
                exit_code=5,
            )

        source_hash_before = _hash_tree(source_root)
        conn.execute(
            """
            INSERT INTO applied_proposals(project_id, proposal_id, item_id, verification_id, created_at, status, branch_name, base_sha, patch_sha256, source_hash_before, summary, actor)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                int(project["id"]), int(proposal["id"]), int(proposal["item_id"]), verification_id,
                storage.utc_now(), "applying", branch, base_sha, actual_sha, source_hash_before,
                f"applying proposal {proposal['id']} item {proposal['item_id']}", actor,
            ),
        )
        conn.commit()
        applying_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        # The bytes of every file the patch touches, before the mutation window opens: the
        # restore path writes these back, and the hash it checks is the tree these made.
        touched = _parse_patch_paths(patch_text)
        touched = [p[2:] if p.startswith(("a/", "b/")) else p for p in touched]
        touched = [p for p in dict.fromkeys(touched) if p and p != "/dev/null"]
        originals: dict[str, bytes | None] = {}
        for rel in touched:
            candidate = source_root / rel
            originals[rel] = candidate.read_bytes() if candidate.is_file() else None

        # mutation window
        make_writable_best_effort(source_root)
        try:
            _run_git(["-C", str(source_root), "checkout", "-b", branch], home=home, cwd=source_root)
            if intent is not None:
                # Materialised from the file, applied through stdin: the patch is never
                # written down, because this one carries a value that must not be copied.
                for extra in (["--check"], []):
                    _run_git(
                        ["-C", str(source_root), "apply", *extra, "--whitespace=nowarn", "-"],
                        home=home,
                        cwd=source_root,
                        input_text=patch_text,
                    )
            else:
                _run_git(["-C", str(source_root), "apply", "--check", "--whitespace=nowarn", str(patch_path.resolve())], home=home, cwd=source_root)
                _run_git(["-C", str(source_root), "apply", "--whitespace=nowarn", str(patch_path.resolve())], home=home, cwd=source_root)
            if touched:
                _run_git(["-C", str(source_root), "add", "-A", "--", *touched], home=home, cwd=source_root)
            msg = f"blackbox apply: proposal {int(proposal['id'])} item {int(proposal['item_id'])}"
            _run_git(["-c", "user.name=blackbox", "-c", "user.email=blackbox@localhost", "-C", str(source_root), "commit", "-m", msg, "--no-gpg-sign"], home=home, cwd=source_root)
            apply_commit_sha = _current_head(source_root, home=home)
        finally:
            make_readonly_best_effort(source_root)

        source_hash_after = _hash_tree(source_root)
        conn.execute(
            "UPDATE applied_proposals SET status='applied', apply_commit_sha=?, source_hash_after=?, finished_at=?, summary=? WHERE id=?",
            (apply_commit_sha, source_hash_after, storage.utc_now(), f"applied proposal {proposal['id']} on {branch}", applying_id),
        )
        conn.execute(
            "INSERT INTO audit_log(at, actor, action, target_type, target_id, from_value, to_value, detail) VALUES (?,?,?,?,?,?,?,?)",
            (storage.utc_now(), actor, "repo.apply.applied", "proposal", int(proposal["id"]), "proposed", "applied", f"branch={branch} sha={apply_commit_sha}"),
        )
        conn.commit()

        outcome = {
            "status": "applied",
            "applied_id": applying_id,
            "project": name,
            "proposal_id": int(proposal["id"]),
            "item_id": int(proposal["item_id"]),
            "branch": branch,
            "base_sha": base_sha,
            "apply_commit_sha": apply_commit_sha,
            "patch_sha256": actual_sha,
        }
        # The receipt is settled after the commit exists, so a crash between the two leaves
        # `reserved` - a state `reconcile` can settle from git - rather than a claim.
        governance.settle(
            conn,
            nonce,
            state=governance.APPLIED,
            result=outcome,
            branch_name=branch,
            apply_commit_sha=apply_commit_sha,
        )
        return outcome


    except ApplyError as exc:
        try:
            if "nonce" in dir():
                governance.settle(
                    conn,
                    nonce,
                    state=governance.FAILED,
                    result={"error": redact_text(str(exc))[:500]},
                    branch_name=branch if "branch" in dir() else "",
                )
        except Exception:  # noqa: BLE001 - settling is bookkeeping; the failure is the news
            pass
        if applying_id is not None:
            restored = _undo(
                source_root=source_root,
                branch=branch,
                base_sha=base_sha,
                originals=originals,
                expected_hash=source_hash_before,
                home=home,
            )
            try:
                make_readonly_best_effort(source_root)
            except Exception:
                pass
            try:
                conn.execute("UPDATE applied_proposals SET status='failed', finished_at=?, error=? WHERE id=?",
                             (storage.utc_now(), redact_text(str(exc))[:500], applying_id))
                conn.commit()
            except Exception:
                pass
            if not restored:
                raise ApplyError(
                    "apply_failed_and_the_tree_was_not_restored: the apply failed and the"
                    " source does not hash to what it hashed to before the mutation, so the"
                    f" workspace needs a person to look at it. The original failure: {exc}",
                    exit_code=5,
                ) from exc
        raise
    except SandboxError as exc:
        raise ApplyError(str(exc), exit_code=exc.exit_code) from exc
    except GitError as exc:
        if applying_id is not None:
            restored = _undo(
                source_root=source_root,
                branch=branch,
                base_sha=base_sha,
                originals=originals,
                expected_hash=source_hash_before,
                home=home,
            )
            try:
                make_readonly_best_effort(source_root)
            except Exception:
                pass
            try:
                conn.execute("UPDATE applied_proposals SET status='failed', finished_at=?, error=? WHERE id=?",
                             (storage.utc_now(), redact_text(str(exc))[:500], applying_id))
                conn.commit()
            except Exception:
                pass
            if not restored:
                raise ApplyError(
                    "apply_failed_and_the_tree_was_not_restored: the apply failed and the"
                    " source does not hash to what it hashed to before the mutation, so the"
                    f" workspace needs a person to look at it. The original failure: {exc}",
                    exit_code=5,
                ) from exc
        raise ApplyError(str(exc), exit_code=exc.exit_code) from exc
    finally:
        conn.close()


def _pinned_ref(proposal_id: int, commit_sha: str) -> str:
    """Where a rolled-back apply commit is kept, permanently, and named in the receipt."""

    return f"refs/blackbox/rolled-back/{int(proposal_id)}/{commit_sha}"


def _rollback_reconcile_probe(
    receipt: dict[str, Any], source_root: Path, home: Path, conn
) -> tuple[str, dict[str, Any]]:
    """Ask the repository whether the reset this receipt reserved actually happened.

    The rollback's evidence is the apply branch: the reset moves it back to the base, so a
    branch still holding the applied commit is a rollback that never ran, and a branch at the
    base is one that did. The pin is checked too, because a branch at the base without the
    pinned ref is not this attempt's doing.
    """

    applied = conn.execute(
        "SELECT * FROM applied_proposals WHERE id = ?", (int(receipt["target_id"]),)
    ).fetchone()
    if applied is None:
        return governance.INTERRUPTED, {"reason": "the applied record this receipt names is gone"}
    applied = {key: applied[key] for key in applied.keys()}
    commit = str(applied["apply_commit_sha"] or receipt.get("target_commit_sha") or "")
    branch = str(receipt.get("branch_name") or "")
    base_sha = str(receipt.get("base_sha") or "")
    ref = str(receipt.get("pinned_ref") or "") or _pinned_ref(int(applied["proposal_id"]), commit)
    if not branch or not commit:
        return governance.INTERRUPTED, {
            "reason": "the receipt records no branch or no commit, so the repository cannot say"
            " what this attempt would have moved"
        }
    try:
        head = _run_git(
            ["-C", str(source_root), "rev-parse", "--verify", f"refs/heads/{branch}"],
            home=home, cwd=source_root,
        ).strip()
    except Exception:
        return governance.INTERRUPTED, {"reason": f"branch {branch} cannot be read"}
    if head == base_sha:
        # The branch is back at the base. That is the reset, if this attempt is the one that
        # moved it - and the pin is how the attempt is known to have got that far.
        try:
            pinned = _run_git(
                ["-C", str(source_root), "rev-parse", "--verify", ref], home=home, cwd=source_root
            ).strip()
        except Exception:
            return governance.INTERRUPTED, {
                "reason": f"branch {branch} is at the base but {ref} does not exist, so this"
                " attempt cannot be shown to have moved it"
            }
        if pinned != commit:
            return governance.INTERRUPTED, {"reason": f"{ref} does not hold {commit[:12]}"}
        return governance.APPLIED, {
            "status": "rolled_back",
            "applied_id": int(receipt["target_id"]),
            "proposal_id": int(applied["proposal_id"]),
            "branch": branch,
            "base_sha": base_sha,
            "apply_commit_sha": commit,
            "pinned_ref": ref,
            "reconciled": True,
        }
    if head == commit:
        return governance.FAILED, {
            "reason": f"branch {branch} still holds {commit[:12]}: the reset did not run"
        }
    return governance.INTERRUPTED, {
        "reason": f"branch {branch} holds {head[:12]}, which is neither the base"
        f" {base_sha[:12]} nor the applied commit {commit[:12]}"
    }


def _settle_abandoned_rollbacks(
    conn, *, project: Any, applied_id: int, source_root: Path, home: Path
) -> dict[str, Any] | None:
    """Settle rollback receipts left reserved, from the branch the reset would have moved."""

    for receipt in governance.unsettled_receipts(
        conn,
        project_id=int(project["id"]),
        action=governance.ACTION_ROLLBACK,
        target_type="applied_proposal",
        target_id=int(applied_id),
    ):
        settled = governance.reconcile(
            conn,
            str(receipt["nonce"]),
            probe=lambda row: _rollback_reconcile_probe(row, source_root, home, conn),
        )
        if settled["state"] != governance.APPLIED:
            continue
        result = json.loads(settled["result_json"] or "{}")
        conn.execute(
            "UPDATE applied_proposals SET status='rolled_back', finished_at=? WHERE id=?"
            " AND status IN ('applied', 'rolling_back')",
            (storage.utc_now(), int(applied_id)),
        )
        conn.commit()
        result["status"] = "rolled_back"
        result["receipt_state"] = governance.APPLIED
        return result
    return None


def rollback_proposal(
    *,
    name: str,
    applied_id: int,
    yes: bool = False,
    db: str | Path | None = None,
    actor: str,
) -> dict[str, Any]:
    """Undo an applied proposal, through the same gate the apply passed.

    `actor` has no default on purpose. A rollback returns the tree and a branch to the base,
    and the audit row used to name `local-user` because nobody had to supply anything: the
    same rule the apply path keeps - that the identity doing it cannot be a value nobody
    supplied - applies to the act that undoes one.
    """

    home = resolve_home()
    ws, source_root, _meta = _load_workspace(name, home=home)
    source_root = source_root.resolve()
    _require_confirmation(yes=yes, action="rollback applied proposal")

    conn = storage.open_db(db)
    try:
        project = storage.get_project(conn, name)
        if project is None:
            raise ApplyError(f"Project not found in DB: {name}", exit_code=2)

        # Before the status is read: a rollback killed between its reset and its status update
        # leaves the record saying `rolling_back` and the branch already at the base, so the
        # state check would refuse the very state this settles.
        reconciled = _settle_abandoned_rollbacks(
            conn, project=project, applied_id=int(applied_id), source_root=source_root, home=home
        )
        if reconciled is not None:
            return reconciled

        row = conn.execute("SELECT * FROM applied_proposals WHERE id=? AND project_id=?", (int(applied_id), int(project["id"]))).fetchone()
        if row is None:
            raise ApplyError(f"Applied proposal not found: {applied_id}", exit_code=2)
        row = dict(row)
        if row["status"] != "applied":
            raise ApplyError(f"Applied proposal is not in applied status (got {row['status']})", exit_code=2)

        _ensure_git_repo(source_root)
        _ensure_clean(source_root, home=home)
        cur_branch = _current_branch(source_root, home=home)
        if cur_branch != row["branch_name"]:
            raise ApplyError(f"Current branch is not the apply branch ({cur_branch} != {row['branch_name']})", exit_code=2)
        head = _current_head(source_root, home=home)
        if row.get("apply_commit_sha") and head != row["apply_commit_sha"]:
            raise ApplyError("HEAD does not match applied commit (refusing to rollback)", exit_code=2)

        # The gate the apply passes, passed by the act that undoes it. The proposer is the
        # proposal's own record, matched to the patch and base the apply used; the approval
        # names this applied commit on this branch; and the executor is a named identity that
        # is neither the approver nor the proposer, and may be the one who applied it.
        commit = str(row["apply_commit_sha"] or "")
        branch = str(row["branch_name"] or "")
        ref = _pinned_ref(int(row["proposal_id"]), commit)
        try:
            approval = governance.require(
                conn,
                project_id=int(project["id"]),
                target_type="applied_proposal",
                target_id=int(applied_id),
                patch_sha256=str(row["patch_sha256"] or ""),
                base_sha=str(row["base_sha"] or ""),
                action=governance.ACTION_ROLLBACK,
                applied_by=actor,
                target_commit_sha=commit,
                target_branch=branch,
            )
        except governance.ApprovalRefused as refused:
            raise ApplyError(
                f"Rollback refused: {refused.reason} - {refused.detail}", exit_code=2
            ) from refused

        request_digest = linkdigest.digest(
            json.dumps(
                governance.receipt_fields(
                    project_id=int(project["id"]),
                    action=governance.ACTION_ROLLBACK,
                    target_type="applied_proposal",
                    target_id=int(applied_id),
                    patch_sha256=str(row["patch_sha256"] or ""),
                    base_sha=str(row["base_sha"] or ""),
                    approved_by=str(approval["approved_by"]),
                    target_commit_sha=commit,
                ),
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8"),
            alg=str(approval["digest_alg"]),
        )
        try:
            reserved = governance.reserve(
                conn,
                approval=approval,
                applied_by=actor,
                request_digest=request_digest,
                digest_alg=str(approval["digest_alg"]),
                patch_sha256=str(row["patch_sha256"] or ""),
                branch_name=branch,
                target_commit_sha=commit,
                pinned_ref=ref,
            )
        except governance.ApprovalRefused as refused:
            raise ApplyError(
                f"Rollback refused: {refused.reason} - {refused.detail}", exit_code=2
            ) from refused
        nonce = str(approval["nonce"])
        if reserved["state"] == "existing":
            existing = reserved["receipt"]
            if existing["state"] == governance.APPLIED:
                stored = json.loads(existing["result_json"] or "{}")
                stored["status"] = "rolled_back"
                stored["receipt_state"] = governance.APPLIED
                return stored
            if existing["state"] == governance.FAILED:
                stored = json.loads(existing["result_json"] or "{}")
                raise ApplyError(
                    f"ALREADY_ATTEMPTED: nonce {nonce[:12]} was already attempted and failed"
                    f" ({stored.get('reason') or stored.get('error') or 'no detail recorded'});"
                    " a retry needs a new decision, not the same nonce",
                    exit_code=2,
                )
            existing = governance.reconcile(
                conn,
                nonce,
                probe=lambda row_: _rollback_reconcile_probe(row_, source_root, home, conn),
            )
            if existing["state"] == governance.APPLIED:
                stored = json.loads(existing["result_json"] or "{}")
                conn.execute(
                    "UPDATE applied_proposals SET status='rolled_back', finished_at=?"
                    " WHERE id=? AND status IN ('applied', 'rolling_back')",
                    (storage.utc_now(), int(applied_id)),
                )
                conn.commit()
                stored["status"] = "rolled_back"
                stored["receipt_state"] = governance.APPLIED
                return stored
            raise ApplyError(
                f"Rollback refused: receipt {nonce[:12]} is {existing['state']} and could not"
                " be settled from the repository; inspect the workspace before rolling back"
                " again",
                exit_code=2,
            )

        # The intent, recorded before anything moves: the row says a rollback is in progress,
        # and the commit is pinned first so the act cannot erase the evidence it undoes.
        conn.execute(
            "UPDATE applied_proposals SET status='rolling_back' WHERE id=?",
            (int(applied_id),),
        )
        conn.commit()

        reset_done = False
        try:
            # The apply left the workspace read-only, and a ref is a file under .git: the pin
            # and the reset are one writable window, and the tree is read-only again after it.
            make_writable_best_effort(source_root)
            try:
                _run_git(
                    ["-C", str(source_root), "update-ref", ref, commit],
                    home=home,
                    cwd=source_root,
                )
                _run_git(
                    ["-C", str(source_root), "reset", "--hard", str(row["base_sha"])],
                    home=home,
                    cwd=source_root,
                )
                reset_done = True
            finally:
                make_readonly_best_effort(source_root)

            conn.execute(
                "UPDATE applied_proposals SET status='rolled_back', finished_at=?, rollback_commit_sha=NULL, summary=? WHERE id=?",
                (storage.utc_now(), f"rolled back to {row['base_sha']}", int(applied_id)),
            )
            conn.execute(
                "INSERT INTO audit_log(at, actor, action, target_type, target_id, from_value, to_value, detail) VALUES (?,?,?,?,?,?,?,?)",
                (storage.utc_now(), actor, "repo.rollback.applied", "applied_proposal", int(applied_id), "applied", "rolled_back", f"base_sha={row['base_sha']} pinned={ref}"),
            )
            conn.commit()
        except Exception as exc:
            # The receipt says what actually happened, not what was attempted: a reset that
            # ran is a rollback even if the row that records it could not be written.
            governance.settle(
                conn,
                nonce,
                state=governance.APPLIED if reset_done else governance.FAILED,
                result={
                    "status": "rolled_back" if reset_done else "failed",
                    "applied_id": int(applied_id),
                    "proposal_id": int(row["proposal_id"]),
                    "branch": branch,
                    "base_sha": str(row["base_sha"] or ""),
                    "apply_commit_sha": commit,
                    "pinned_ref": ref,
                    "reason": redact_text(str(exc))[:300],
                },
                branch_name=branch,
                apply_commit_sha=commit,
            )
            raise

        outcome = {
            "status": "rolled_back",
            "applied_id": int(applied_id),
            "proposal_id": int(row["proposal_id"]),
            "branch": branch,
            "base_sha": str(row["base_sha"] or ""),
            "apply_commit_sha": commit,
            "pinned_ref": ref,
        }
        governance.settle(
            conn,
            nonce,
            state=governance.APPLIED,
            result=outcome,
            branch_name=branch,
            apply_commit_sha=commit,
        )
        return outcome
    except GitError as exc:
        raise ApplyError(str(exc), exit_code=exc.exit_code) from exc
    finally:
        conn.close()
