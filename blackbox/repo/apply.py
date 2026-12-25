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
from blackbox.repo.sandbox import SandboxError, _parse_patch_paths, _validate_patch_paths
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


def _run_git(args: list[str], *, home: Path, cwd: Path) -> str:
    # prefer wrapper if available (Step 5)
    run_for_apply = getattr(_gitrunner, "run_git_for_apply", None)
    if callable(run_for_apply):
        r = run_for_apply(args, home=home, cwd=cwd)
    else:
        r = _gitrunner.run_git(args, home=home, cwd=cwd)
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


def _validate_patch_for_apply(patch_path: Path, source_root: Path) -> str:
    text = patch_path.read_text(encoding="utf-8", errors="replace")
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


def _get_latest_fixed_verification(conn, *, project_id: int, proposal_id: int, patch_sha256: str) -> dict[str, Any] | None:
    # The row must name the proposal and carry the patch digest. A row whose digest is
    # empty was written before migration 10, which added the column: it counts only while
    # the proposal it names still carries the patch being applied, which the join checks.
    row = conn.execute(
        """
        SELECT v.* FROM verifications v
        JOIN proposals p ON p.id = v.proposal_id
        WHERE v.project_id = ? AND v.proposal_id = ? AND p.patch_sha256 = ?
          AND v.result = 'fixed' AND (v.patch_sha256 = '' OR v.patch_sha256 = ?)
        ORDER BY v.id DESC LIMIT 1
        """,
        (project_id, proposal_id, patch_sha256, patch_sha256),
    ).fetchone()
    return dict(row) if row else None


def _get_latest_verification_any(conn, *, project_id: int, proposal_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT v.* FROM verifications v
        WHERE v.project_id = ? AND v.proposal_id = ?
        ORDER BY v.id DESC LIMIT 1
        """,
        (project_id, proposal_id),
    ).fetchone()
    return dict(row) if row else None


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


def apply_proposal(
    *,
    name: str,
    proposal_id: int,
    item_id: int | None = None,
    yes: bool = False,
    db: str | Path | None = None,
    verify_timeout: int = 600,
    actor: str = "local-user",
) -> dict[str, Any]:
    home = resolve_home()
    ws, source_root, _meta = _load_workspace(name, home=home)
    source_root = source_root.resolve()
    _require_confirmation(yes=yes, action="apply proposal")

    conn = storage.open_db(db)
    applying_id: int | None = None
    base_sha = None
    branch = None
    try:
        project, proposal = _proposal_row(conn, name, proposal_id)
        if item_id is not None and int(item_id) != int(proposal["item_id"]):
            raise ApplyError("Proposal item_id does not match", exit_code=2)

        patch_path = Path(str(proposal["patch_path"]))
        if not patch_path.exists() or not patch_path.is_file():
            raise ApplyError(f"Patch not found: {patch_path}", exit_code=2)
        patch_text = patch_path.read_text(encoding="utf-8", errors="replace")
        actual_sha = _sha256_text(patch_text)
        expected_sha = str(proposal["patch_sha256"] or "")
        if actual_sha != expected_sha:
            raise ApplyError("Patch SHA-256 mismatch (patch file changed)", exit_code=2)

        _validate_patch_for_apply(patch_path, source_root)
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
            )
        except governance.ApprovalRefused as refused:
            raise ApplyError(
                f"Apply refused: {refused.reason} - {refused.detail}", exit_code=2
            ) from refused

        # branch collision
        patch_sha8 = actual_sha[:8]
        branch = f"blackbox/apply/p{int(proposal['id'])}-i{int(proposal['item_id'])}-{patch_sha8}"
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
        latest_any = _get_latest_verification_any(conn, project_id=int(project["id"]), proposal_id=int(proposal["id"]))
        if latest_any is None:
            # Three facts, three refusals. "Nothing was verified", "something was verified
            # but cannot be attributed to this proposal" and "this proposal was verified,
            # but against a different patch" are not the same thing, and one sentence for
            # all of them is how a caller who had just run verify was told to run verify.
            unlinked = conn.execute(
                "SELECT id, result, proposal_id FROM verifications"
                " WHERE project_id = ? AND item_id = ?"
                " AND (proposal_id IS NULL OR proposal_id != ?)"
                " ORDER BY id DESC LIMIT 1",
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

        # A row names this proposal: does it name this patch?
        if str(latest_any["patch_sha256"] or "") not in {"", actual_sha}:
            raise ApplyError(
                f"verification_patch_mismatch: the verification recorded for proposal"
                f" {int(proposal['id'])} (verification {int(latest_any['id'])}) is of patch"
                f" {str(latest_any['patch_sha256'])[:12]}, and this apply is of patch"
                f" {actual_sha[:12]}. A verification of one patch is not evidence about"
                " another; verify this patch against this proposal again",
                exit_code=2,
            )

        latest_fixed = _get_latest_fixed_verification(conn, project_id=int(project["id"]), proposal_id=int(proposal["id"]), patch_sha256=actual_sha)
        if latest_fixed is None or str(latest_any["result"]) != "fixed":
            # refuse if latest is not fixed or no matching fixed
            got = str(latest_any["result"])
            detail = ""
            if got == "refused":
                try:
                    recorded = json.loads(latest_any["details_json"] or "{}").get("refusal") or {}
                except ValueError:
                    recorded = {}
                if recorded.get("reason"):
                    detail = f" - refused: {recorded['reason']}"
            raise ApplyError(
                f"the latest verification of proposal {int(proposal['id'])} says {got}"
                f"{detail}, and an apply needs a verification of patch {actual_sha[:12]}"
                " that says fixed",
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

        # find fresh verification row id for linkage
        fresh_v = conn.execute(
            "SELECT id FROM verifications WHERE project_id=? AND proposal_id=? ORDER BY id DESC LIMIT 1",
            (int(project["id"]), int(proposal["id"])),
        ).fetchone()
        verification_id = int(fresh_v["id"]) if fresh_v else int(latest_fixed["id"])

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

        # mutation window
        make_writable_best_effort(source_root)
        try:
            _run_git(["-C", str(source_root), "checkout", "-b", branch], home=home, cwd=source_root)
            _run_git(["-C", str(source_root), "apply", "--check", "--whitespace=nowarn", str(patch_path.resolve())], home=home, cwd=source_root)
            _run_git(["-C", str(source_root), "apply", "--whitespace=nowarn", str(patch_path.resolve())], home=home, cwd=source_root)
            touched = _parse_patch_paths(patch_text)
            touched = [p[2:] if p.startswith(("a/","b/")) else p for p in touched]
            touched = [p for p in dict.fromkeys(touched) if p and p != "/dev/null"]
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

        return {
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

    except ApplyError as exc:
        if applying_id is not None:
            try:
                # cleanup on apply branch only
                if branch and base_sha and source_root.exists():
                    make_writable_best_effort(source_root)
                    try:
                        cur = _current_branch(source_root, home=home)
                        if cur == branch:
                            _run_git(["-C", str(source_root), "reset", "--hard", base_sha], home=home, cwd=source_root)
                            # checkout base branch if known
                            # find a local base branch: prefer master/main/current default
                            for cand in ("master", "main"):
                                try:
                                    _run_git(["-C", str(source_root), "checkout", cand], home=home, cwd=source_root)
                                    break
                                except Exception:
                                    continue
                            try:
                                _run_git(["-C", str(source_root), "branch", "-D", branch], home=home, cwd=source_root)
                            except Exception:
                                pass
                    finally:
                        make_readonly_best_effort(source_root)
            except Exception:
                pass
            try:
                conn.execute("UPDATE applied_proposals SET status='failed', finished_at=?, error=? WHERE id=?",
                             (storage.utc_now(), redact_text(str(exc))[:500], applying_id))
                conn.commit()
            except Exception:
                pass
        raise
    except SandboxError as exc:
        raise ApplyError(str(exc), exit_code=exc.exit_code) from exc
    except GitError as exc:
        if applying_id is not None:
            try:
                conn.execute("UPDATE applied_proposals SET status='failed', finished_at=?, error=? WHERE id=?",
                             (storage.utc_now(), redact_text(str(exc))[:500], applying_id))
                conn.commit()
            except Exception:
                pass
        raise ApplyError(str(exc), exit_code=exc.exit_code) from exc
    finally:
        conn.close()


def rollback_proposal(
    *,
    name: str,
    applied_id: int,
    yes: bool = False,
    db: str | Path | None = None,
    actor: str = "local-user",
) -> dict[str, Any]:
    home = resolve_home()
    ws, source_root, _meta = _load_workspace(name, home=home)
    source_root = source_root.resolve()
    _require_confirmation(yes=yes, action="rollback applied proposal")

    conn = storage.open_db(db)
    try:
        project = storage.get_project(conn, name)
        if project is None:
            raise ApplyError(f"Project not found in DB: {name}", exit_code=2)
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

        make_writable_best_effort(source_root)
        try:
            _run_git(["-C", str(source_root), "reset", "--hard", str(row["base_sha"])], home=home, cwd=source_root)
        finally:
            make_readonly_best_effort(source_root)

        conn.execute(
            "UPDATE applied_proposals SET status='rolled_back', finished_at=?, rollback_commit_sha=NULL, summary=? WHERE id=?",
            (storage.utc_now(), f"rolled back to {row['base_sha']}", int(applied_id)),
        )
        conn.execute(
            "INSERT INTO audit_log(at, actor, action, target_type, target_id, from_value, to_value, detail) VALUES (?,?,?,?,?,?,?,?)",
            (storage.utc_now(), actor, "repo.rollback.applied", "applied_proposal", int(applied_id), "applied", "rolled_back", f"base_sha={row['base_sha']}"),
        )
        conn.commit()
        return {"status": "rolled_back", "applied_id": int(applied_id), "branch": row["branch_name"], "base_sha": row["base_sha"]}
    except GitError as exc:
        raise ApplyError(str(exc), exit_code=exc.exit_code) from exc
    finally:
        conn.close()
