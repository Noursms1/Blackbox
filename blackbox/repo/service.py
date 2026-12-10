from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from blackbox import storage
from blackbox.repo.archive import import_zip_archive
from blackbox.repo.gitrunner import GitError, redact_text, redact_url, run_git
from blackbox.repo.precheck import run_prechecks
from blackbox.repo.workspace import (
    SourceSpec,
    WorkspaceError,
    classify_source,
    ensure_home_layout,
    is_git_repo,
    make_readonly_best_effort,
    make_writable_best_effort,
    read_meta,
    remove_workspace,
    resolve_home,
    validate_name,
    workspace_dir,
    write_meta,
)
from blackbox.scan import scan_project


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _actor() -> str:
    import getpass, os
    for v in (os.environ.get("BLACKBOX_ACTOR"),):
        if v and v.strip():
            return v.strip()
    try:
        return getpass.getuser() or "unknown"
    except Exception:
        return "unknown"


def _audit(conn, *, project_id: int | None, action: str, actor: str, from_status: str | None, to_status: str | None, reason: str | None, context: dict[str, Any] | None = None) -> None:
    conn.execute(
        """
        INSERT INTO audit_log(at, actor, action, target_type, target_id, from_value, to_value, detail, scan_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            _now(),
            actor,
            action,
            'project',
            project_id,
            from_status,
            to_status,
            json.dumps(context or {}, ensure_ascii=False) if (context or reason) else reason,
            None,
        ),
    )
    conn.commit()


def _origin_url_for_meta(spec: SourceSpec) -> str:
    return spec.redacted


def _detect_license_from_source(source_root: Path) -> str | None:
    res = run_prechecks(source_root)
    return res.get("license_detected")


def _record_snapshot_and_prechecks(conn, *, project_id: int, source_root: Path, spec: SourceSpec, ref: str | None, commit_sha: str | None, depth: int | None) -> dict[str, Any]:
    pre = run_prechecks(source_root)
    snapshot_id = storage.record_repo_snapshot(
        conn,
        project_id=project_id,
        commit_sha=commit_sha or "archive-import",
        ref=ref,
        origin_url_redacted=spec.redacted,
        depth=depth,
        submodules_skipped=int(pre.get("submodules_skipped", 0)),
        lfs_pointers=int(pre.get("lfs_pointers", 0)),
        scan_id=None,
    )
    for f in pre["findings"]:
        storage.record_precheck_finding(
            conn,
            snapshot_id=snapshot_id,
            kind=f.kind,
            path=f.path,
            detail=redact_text(f.detail),
            severity=int(f.severity),
        )
    return {"snapshot_id": snapshot_id, "precheck": pre}


def _ensure_not_removed(row) -> None:
    if row is not None and row["removed_at"]:
        raise WorkspaceError(f"Repository '{row['name']}' was removed. Choose a different name or restore manually.", exit_code=2)


def add_repo(
    *,
    name: str,
    source: str,
    allow_local: bool = False,
    authorized_by: str | None = None,
    ref: str | None = None,
    depth: int = 1,
    db: str | Path | None = None,
) -> dict[str, Any]:
    name = validate_name(name)
    home = resolve_home()
    ensure_home_layout(home)
    spec = classify_source(source, allow_local=allow_local)
    ws = workspace_dir(home, name)
    source_dir = ws / "source"
    logs_dir = ws / "logs"

    if ws.exists():
        raise WorkspaceError(f"Workspace already exists: {ws}", exit_code=2)

    conn = storage.open_db(db)
    try:
        existing = storage.get_project(conn, name)
        if existing:
            raise WorkspaceError(f"Project already exists in DB: {name}", exit_code=2)

        ws.mkdir(parents=True, exist_ok=False)
        logs_dir.mkdir(parents=True, exist_ok=True)
        commit_sha = None
        actual_ref = ref
        kind = spec.kind

        try:
            if kind == "archive":
                if spec.local_path is None:
                    raise WorkspaceError("Archive source must be a local file path", exit_code=2)
                import_zip_archive(spec.local_path, source_dir)
                # synthetic stable-ish id for archive snapshot (NOT NULL/UNIQUE)
                hh = hashlib.sha256()
                with spec.local_path.open('rb') as _af:
                    for _chunk in iter(lambda: _af.read(1024 * 1024), b''):
                        hh.update(_chunk)
                commit_sha = f"archive-{hh.hexdigest()[:16]}"
                actual_ref = None
            else:
                # git clone (remote or local git dir/file://)
                source_for_git = spec.original
                if spec.is_local and spec.local_path is not None and not spec.original.startswith('file://'):
                    source_for_git = spec.local_path.resolve().as_uri()
                clone_args = ["clone", "--no-tags", "--single-branch"]
                # --depth is ignored/problematic for local clones; use it for remotes only.
                if not spec.is_local:
                    clone_args += ["--depth", str(int(depth))]
                if ref:
                    clone_args += ["--branch", ref]
                clone_args += ["--", source_for_git, str(source_dir)]
                run_git(clone_args, home=home, cwd=ws, log_dir=logs_dir, allow_file_protocol=spec.is_local)
                sha = run_git(["-C", str(source_dir), "rev-parse", "HEAD"], home=home, log_dir=logs_dir, allow_file_protocol=spec.is_local)
                commit_sha = sha.stdout.strip()
                # detect default ref if not provided
                if not actual_ref:
                    try:
                        r = run_git(["-C", str(source_dir), "rev-parse", "--abbrev-ref", "HEAD"], home=home, log_dir=logs_dir, allow_file_protocol=spec.is_local)
                        actual_ref = r.stdout.strip() or None
                    except GitError:
                        actual_ref = None
        except Exception:
            # no partial workspace
            remove_workspace(ws)
            raise

        # prechecks + license
        pre = run_prechecks(source_dir)
        license_detected = pre.get("license_detected")
        source_type = "archive" if kind == "archive" else "git"
        project_id = storage.create_repo_project(
            conn,
            name=name,
            root_path=str(source_dir),
            source_type=source_type,
            source_ref=spec.redacted,
            authorized_by=authorized_by,
            authorized_at=_now() if authorized_by else None,
            license_detected=license_detected,
            workspace_path=str(ws),
        )

        snapshot_id = storage.record_repo_snapshot(
            conn,
            project_id=project_id,
            commit_sha=commit_sha or f"archive:{name}",
            ref=actual_ref,
            origin_url_redacted=spec.redacted,
            depth=int(depth) if kind != "archive" else None,
            submodules_skipped=int(pre.get("submodules_skipped", 0)),
            lfs_pointers=int(pre.get("lfs_pointers", 0)),
            scan_id=None,
        )
        for f in pre["findings"]:
            storage.record_precheck_finding(
                conn,
                snapshot_id=snapshot_id,
                kind=f.kind,
                path=f.path,
                detail=redact_text(f.detail),
                severity=int(f.severity),
            )

        ro_warning = make_readonly_best_effort(source_dir)
        meta = {
            "name": name,
            "source_type": source_type,
            "source_ref": spec.redacted,
            "origin_url_redacted": spec.redacted,
            "ref": actual_ref,
            "commit_sha": commit_sha,
            "depth": int(depth) if kind != "archive" else None,
            "authorized_by": authorized_by,
            "authorized_at": _now() if authorized_by else None,
            "license_detected": license_detected,
            "created_at": _now(),
            "updated_at": _now(),
            "last_scan_id": None,
        }
        write_meta(ws, meta)
        _audit(conn, project_id=project_id, action="repo_add", actor=_actor(), from_status=None, to_status="added", reason=None,
               context={"source_type": source_type, "source_ref": spec.redacted, "authorized_by": authorized_by, "commit_sha": commit_sha})
        return {
            "name": name,
            "project_id": project_id,
            "workspace": str(ws),
            "source_dir": str(source_dir),
            "source_type": source_type,
            "source_ref": spec.redacted,
            "commit_sha": commit_sha,
            "ref": actual_ref,
            "license_detected": license_detected,
            "precheck_counts": pre.get("counts", {}),
            "snapshot_id": snapshot_id,
            "read_only_warning": ro_warning,
        }
    finally:
        conn.close()


def list_repos(*, db: str | Path | None = None) -> list[dict[str, Any]]:
    conn = storage.open_db(db)
    try:
        rows = storage.list_repo_projects(conn)
        out = []
        for r in rows:
            out.append({
                "name": r["name"],
                "source_type": r["source_type"],
                "source_ref": r["source_ref"],
                "last_commit": r.get("last_commit"),
                "last_scan_id": r.get("last_scan_id"),
                "removed_at": r.get("removed_at"),
            })
        return out
    finally:
        conn.close()


def show_repo(name: str, *, db: str | Path | None = None) -> dict[str, Any]:
    name = validate_name(name)
    home = resolve_home()
    ws = workspace_dir(home, name)
    meta = read_meta(ws)
    conn = storage.open_db(db)
    try:
        row = storage.get_project(conn, name)
        snapshot = storage.get_latest_snapshot(conn, int(row["id"])) if row else None
        prechecks = storage.list_precheck_findings(conn, int(snapshot["id"])) if snapshot else []
        last_scan = storage.get_latest_scan(conn, int(row["id"])) if row else None
        return {
            "name": name,
            "workspace": str(ws),
            "meta": meta,
            "project": dict(row) if row else None,
            "last_snapshot": dict(snapshot) if snapshot else None,
            "last_scan": dict(last_scan) if last_scan else None,
            "precheck_findings": prechecks,
        }
    finally:
        conn.close()


def scan_repo(name: str, *, db: str | Path | None = None, resume: bool = False, checkpoint_every: int = 100) -> dict[str, Any]:
    name = validate_name(name)
    home = resolve_home()
    ws = workspace_dir(home, name)
    source_dir = ws / "source"
    meta = read_meta(ws)
    if not source_dir.exists():
        raise WorkspaceError(f"Workspace source not found: {source_dir}", exit_code=2)
    conn = storage.open_db(db)
    try:
        row = storage.get_project(conn, name)
        if row is None:
            raise WorkspaceError(f"Project not found in DB: {name}", exit_code=2)
        _ensure_not_removed(row)
        # determine commit sha
        commit_sha = meta.get("commit_sha")
        if meta.get("source_type") == "git" and is_git_repo(source_dir):
            try:
                sha = run_git(["-C", str(source_dir), "rev-parse", "HEAD"], home=home, log_dir=ws/"logs", allow_file_protocol=True)
                commit_sha = sha.stdout.strip() or commit_sha
            except GitError:
                pass
        result = scan_project(source_dir, project_name=name, db=db, resume=resume, checkpoint_every=checkpoint_every, commit_sha=commit_sha)
        # link latest snapshot to scan if commit matches
        snap = storage.get_latest_snapshot(conn, int(row["id"]))
        if snap and result.get("scan_id"):
            storage.link_snapshot_scan(conn, int(snap["id"]), int(result["scan_id"]))
        meta["last_scan_id"] = result.get("scan_id")
        meta["updated_at"] = _now()
        meta["commit_sha"] = commit_sha
        write_meta(ws, meta)
        result["commit_sha"] = commit_sha
        result["workspace"] = str(ws)
        return result
    finally:
        conn.close()


def sync_repo(name: str, *, db: str | Path | None = None, allow_local: bool = False) -> dict[str, Any]:
    name = validate_name(name)
    home = resolve_home()
    ws = workspace_dir(home, name)
    source_dir = ws / "source"
    logs_dir = ws / "logs"
    meta = read_meta(ws)
    if not source_dir.exists():
        raise WorkspaceError(f"Workspace source not found: {source_dir}", exit_code=2)
    conn = storage.open_db(db)
    try:
        row = storage.get_project(conn, name)
        if row is None:
            raise WorkspaceError(f"Project not found in DB: {name}", exit_code=2)
        _ensure_not_removed(row)
        source_type = meta.get("source_type") or row["source_type"]
        if source_type != "git":
            return {"name": name, "status": "unsupported", "message": "Sync is supported for git workspaces only."}

        make_writable_best_effort(source_dir)
        is_local = str(meta.get("source_ref", "")).startswith("/") or str(meta.get("origin_url_redacted", "")).startswith("/")
        # determine ref
        ref = meta.get("ref")
        if not ref:
            try:
                r = run_git(["-C", str(source_dir), "rev-parse", "--abbrev-ref", "HEAD"], home=home, log_dir=logs_dir, allow_file_protocol=True)
                ref = r.stdout.strip()
            except GitError:
                ref = "HEAD"
        if ref == "HEAD":
            # detached; just report
            sha = run_git(["-C", str(source_dir), "rev-parse", "HEAD"], home=home, log_dir=logs_dir, allow_file_protocol=True).stdout.strip()
            make_readonly_best_effort(source_dir)
            return {"name": name, "status": "up_to_date", "commit_sha": sha, "message": f"Up to date at {sha}"}

        # fetch
        run_git(["-C", str(source_dir), "fetch", "--depth", "1", "origin", ref], home=home, log_dir=logs_dir, allow_file_protocol=True)
        local_sha = run_git(["-C", str(source_dir), "rev-parse", "HEAD"], home=home, log_dir=logs_dir, allow_file_protocol=True).stdout.strip()
        try:
            remote_sha = run_git(["-C", str(source_dir), "rev-parse", "FETCH_HEAD"], home=home, log_dir=logs_dir, allow_file_protocol=True).stdout.strip()
        except GitError:
            remote_sha = local_sha

        if local_sha == remote_sha:
            make_readonly_best_effort(source_dir)
            return {"name": name, "status": "up_to_date", "commit_sha": local_sha, "message": f"Up to date at {local_sha}"}

        # update to fetched commit (safe, no merge)
        run_git(["-C", str(source_dir), "checkout", "--force", "FETCH_HEAD"], home=home, log_dir=logs_dir, allow_file_protocol=True)
        new_sha = run_git(["-C", str(source_dir), "rev-parse", "HEAD"], home=home, log_dir=logs_dir, allow_file_protocol=True).stdout.strip()

        # snapshot + prechecks
        spec = SourceSpec(kind="git", original=meta.get("source_ref",""), redacted=meta.get("origin_url_redacted", meta.get("source_ref","")), is_local=is_local)
        pre = run_prechecks(source_dir)
        snapshot_id = storage.record_repo_snapshot(
            conn,
            project_id=int(row["id"]),
            commit_sha=new_sha,
            ref=ref,
            origin_url_redacted=spec.redacted,
            depth=int(meta.get("depth") or 1),
            submodules_skipped=int(pre.get("submodules_skipped", 0)),
            lfs_pointers=int(pre.get("lfs_pointers", 0)),
            scan_id=None,
        )
        for f in pre["findings"]:
            storage.record_precheck_finding(conn, snapshot_id=snapshot_id, kind=f.kind, path=f.path, detail=redact_text(f.detail), severity=int(f.severity))

        # incremental scan
        result = scan_project(source_dir, project_name=name, db=db, resume=False, checkpoint_every=100, commit_sha=new_sha)
        storage.link_snapshot_scan(conn, snapshot_id, int(result["scan_id"]))

        make_readonly_best_effort(source_dir)
        meta["commit_sha"] = new_sha
        meta["updated_at"] = _now()
        meta["last_scan_id"] = result.get("scan_id")
        write_meta(ws, meta)

        _audit(conn, project_id=int(row["id"]), action="repo_sync", actor=_actor(), from_status=local_sha, to_status=new_sha, reason=None,
               context={"from": local_sha, "to": new_sha, "ref": ref})
        return {
            "name": name,
            "status": "synced",
            "from": local_sha,
            "to": new_sha,
            "scan_id": result.get("scan_id"),
            "ledger_new": result.get("ledger_new", 0),
            "ledger_reopened": result.get("ledger_reopened", 0),
            "ledger_recheck": result.get("ledger_recheck", 0),
            "ledger_resolved": result.get("ledger_resolved", 0),
            "ledger_removed": result.get("ledger_removed", 0),
            "precheck_counts": pre.get("counts", {}),
        }
    finally:
        conn.close()


def remove_repo(name: str, *, db: str | Path | None = None, purge: bool = False, yes: bool = False) -> dict[str, Any]:
    name = validate_name(name)
    home = resolve_home()
    ws = workspace_dir(home, name)
    conn = storage.open_db(db)
    try:
        row = storage.get_project(conn, name)
        if row is None:
            raise WorkspaceError(f"Project not found in DB: {name}", exit_code=2)
        storage.mark_project_removed(conn, int(row["id"]))
        _audit(conn, project_id=int(row["id"]), action="repo_remove", actor=_actor(), from_status="active", to_status="removed", reason=None,
               context={"purge": purge, "workspace": str(ws)})
        purged = False
        if purge:
            if not yes:
                # caller/CLI should have confirmed; enforce here too
                raise WorkspaceError("Refusing to purge workspace without --yes", exit_code=2)
            remove_workspace(ws)
            purged = True
        return {"name": name, "removed": True, "purged": purged, "workspace": str(ws)}
    finally:
        conn.close()
