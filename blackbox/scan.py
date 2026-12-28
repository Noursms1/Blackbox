from __future__ import annotations

from pathlib import Path
from typing import Any

from blackbox.adapters import default_registry
from blackbox.compatibility import analyse_compatibility
from blackbox.detector import detect_file
from blackbox.models import serialise
from blackbox.reader import read_text
from blackbox.scanner import IGNORED_DIRECTORIES, sha256_file
from blackbox import storage
from blackbox import provenance as _provenance
from blackbox.ledger.engine import reconcile_scan_ledger
from blackbox.paths import collect_source_files


def _collect_paths(project_path: Path) -> tuple[list[Path], list[str]]:
    return collect_source_files(project_path)


def _dependency_to_row(dep: Any) -> dict[str, Any]:
    return serialise(dep)


def _evidence_items_for_dependencies(dependencies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Stable per-file evidence keys derived from dependency identity.
    items: list[dict[str, Any]] = []
    for index, dep in enumerate(dependencies, start=1):
        evidence = dep.get("evidence") or {}
        items.append(
            {
                "kind": "dependency",
                "evidence_key": (
                    f"{dep['source']}|{dep['target']}|{dep['dependency_type']}|"
                    f"{evidence.get('line')}|{index}"
                ),
                "source_file": dep.get("source"),
                "line": evidence.get("line"),
                "excerpt": evidence.get("excerpt"),
                "method": evidence.get("method"),
                "dependency_type": dep.get("dependency_type"),
                "target": dep.get("target"),
                "language": dep.get("language"),
                "confidence": dep.get("confidence"),
            }
        )
    return items


def scan_project(
    project_path: Path,
    *,
    project_name: str,
    db: str | Path | None = None,
    resume: bool = False,
    checkpoint_every: int = 100,
    commit_sha: str | None = None,
) -> dict[str, Any]:
    if checkpoint_every < 1:
        raise ValueError("checkpoint_every must be >= 1")

    project_path = project_path.resolve()
    if not project_path.exists():
        raise FileNotFoundError(f"Project path does not exist: {project_path}")
    if not project_path.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project_path}")

    conn = storage.open_db(db)
    try:
        project_id = storage.get_or_create_project(conn, project_name, str(project_path))
        last_completed = storage.get_latest_completed_scan(conn, project_id)
        previous_hashes = storage.get_active_file_hashes(conn, project_id)

        if resume:
            scan_row = storage.get_incomplete_scan(conn, project_id)
            if not scan_row:
                # v0.4: allow safe retry of ledger reconciliation after ledger failure.
                last = storage.get_latest_completed_scan(conn, project_id)
                if last and str(last["ledger_status"] or "pending") == "failed":
                    ledger = reconcile_scan_ledger(
                        conn,
                        project_id=project_id,
                        project_path=project_path,
                        scan_id=int(last["id"]),
                        actor="scan",
                    )
                    # Refresh counts from stored scan row.
                    row = storage.show_scan(conn, int(last["id"]))
                    result = {
                        "project": project_name,
                        "project_id": project_id,
                        "scan_id": int(last["id"]),
                        "total_files": int(row["total_files"] or 0),
                        "analysed_files": int(row["analysed_files"] or 0),
                        "skipped_files": int(row["skipped_files"] or 0),
                        "removed_files": int(row["removed_files"] or 0),
                        "dependencies": int(row["dependencies_count"] or 0),
                        "evidence_items": int(row["evidence_count"] or 0),
                        "status": "completed",
                        "ledger_status": "completed",
                        "ledger_error": None,
                        "commit_sha": row["commit_sha"] if "commit_sha" in row.keys() else None,
                        "skipped_outside_root": 0,
                        "db": str(storage.resolve_db_path(db)),
                    }
                    result.update(ledger)
                    return result
                raise RuntimeError(
                    f"No incomplete scan to resume for project '{project_name}'."
                )
            scan_id = int(scan_row["id"])
            # A resumed scan reports the provenance the row already carries rather
            # than re-reading the tree, which may have moved since.
            tree_commit = scan_row["commit_sha"] if "commit_sha" in scan_row.keys() else None
            engine_version = scan_row["engine_version"] if "engine_version" in scan_row.keys() else None
            engine_commit = scan_row["engine_commit"] if "engine_commit" in scan_row.keys() else None
            dirty = scan_row["tree_dirty"] if "tree_dirty" in scan_row.keys() else None
            tree_dirty = None if dirty is None else bool(dirty)
            checkpoint = storage.get_checkpoint(conn, scan_id)
            next_index = int(checkpoint["next_index"]) if checkpoint else 0
            analysed_files = int(checkpoint["analysed_files"]) if checkpoint else 0
            skipped_files = int(checkpoint["skipped_files"]) if checkpoint else 0
        else:
            incomplete = storage.get_incomplete_scan(conn, project_id)
            if incomplete:
                # Mark abandoned running scan as failed before starting a fresh one.
                storage.fail_scan(conn, int(incomplete["id"]))
            # A scan record names the tree it read and the engine that read it,
            # so the row is attributable without joining the analysis record
            # around it. The manifest is written when the scan finishes, from the
            # hashes it stored; the commit and the dirty state are read here.
            tree_commit = commit_sha or _provenance._git(project_path, ["rev-parse", "HEAD"]) or None
            tree_status = _provenance._git(project_path, ["status", "--porcelain"])
            tree_dirty = None if tree_status is None else bool(tree_status.strip())
            engine_version, engine_commit = _provenance.engine_identity()
            scan_id = storage.create_scan(
                conn,
                project_id,
                str(project_path),
                checkpoint_every,
                commit_sha=tree_commit,
                engine_version=engine_version,
                engine_commit=engine_commit or None,
                tree_dirty=tree_dirty,
            )
            next_index = 0
            analysed_files = 0
            skipped_files = 0

        paths, skipped_outside_root = _collect_paths(project_path)
        total_files = len(paths)
        storage.update_scan_counts(conn, scan_id, total_files=total_files)
        seen_paths: set[str] = set()
        registry = default_registry()

        # Mark files before next_index as seen for resume safety.
        for path in paths[:next_index]:
            seen_paths.add(path.relative_to(project_path).as_posix())

        for index in range(next_index, total_files):
            path = paths[index]
            relative = path.relative_to(project_path).as_posix()
            seen_paths.add(relative)

            detection = detect_file(path)
            file_hash = sha256_file(path)
            size_bytes = path.stat().st_size

            previous_hash = previous_hashes.get(relative)
            existing = storage.get_file_record(conn, project_id, relative)
            unchanged = (
                previous_hash is not None
                and previous_hash == file_hash
                and existing is not None
                and existing["status"] == "active"
            )

            if unchanged:
                file_id = int(existing["id"])
                storage.mark_seen_unchanged(conn, file_id, scan_id)
                skipped_files += 1
            else:
                # Analyze (or record metadata-only for binary/unknown).
                dependencies: list[dict[str, Any]] = []
                evidence_items: list[dict[str, Any]] = []
                is_binary = bool(detection["binary"])
                is_unknown = detection["language"] == "Unknown"
                if not is_binary and not is_unknown:
                    text, error = read_text(path)
                    if error is None:
                        adapter = registry.resolve(str(detection["language"]))
                        deps = adapter.extract_dependencies(
                            relative, str(detection["language"]), text
                        )
                        # Keep compatibility extraction side-effect free; not stored as deps.
                        _ = analyse_compatibility(relative, str(detection["language"]), text)
                        dependencies = [_dependency_to_row(dep) for dep in deps]
                        evidence_items = _evidence_items_for_dependencies(dependencies)
                    # unreadable files are still recorded; no deps/evidence.

                file_id = storage.upsert_file(
                    conn,
                    project_id=project_id,
                    path=relative,
                    sha256=file_hash,
                    size_bytes=size_bytes,
                    extension=str(detection["extension"]),
                    language=str(detection["language"]),
                    category=str(detection["category"]),
                    legacy=bool(detection["legacy"]),
                    binary=is_binary,
                    maturity=str(detection["maturity"]),
                    scan_id=scan_id,
                    analyzed=True,
                )
                storage.replace_file_dependencies(
                    conn,
                    project_id=project_id,
                    file_id=file_id,
                    scan_id=scan_id,
                    dependencies=dependencies,
                )
                storage.replace_file_evidence(
                    conn,
                    project_id=project_id,
                    file_id=file_id,
                    scan_id=scan_id,
                    evidence_items=evidence_items,
                )
                analysed_files += 1

            processed = index + 1
            if processed % checkpoint_every == 0 or processed == total_files:
                storage.save_checkpoint(
                    conn,
                    scan_id,
                    next_index=processed,
                    analysed_files=analysed_files,
                    skipped_files=skipped_files,
                )

        removed_files = storage.mark_removed_files(
            conn,
            project_id=project_id,
            scan_id=scan_id,
            seen_paths=seen_paths,
        )
        dependencies_count = storage.count_project_dependencies(conn, project_id)
        evidence_count = storage.count_project_evidence(conn, project_id)

        storage.complete_scan(
            conn,
            scan_id,
            total_files=total_files,
            analysed_files=analysed_files,
            skipped_files=skipped_files,
            removed_files=removed_files,
            dependencies_count=dependencies_count,
            evidence_count=evidence_count,
        )

        # The manifest of the files this scan listed, from the hashes it stored.
        storage.record_scan_provenance(
            conn,
            scan_id,
            tree_manifest_sha256=_provenance.manifest(
                [{"path": path, "sha256": value} for path, value in storage.get_active_file_hashes(conn, project_id).items()]
            ),
        )

        # Ledger reconciliation (atomic, separate transaction) — option 2.
        ledger = {
            "ledger_new": 0,
            "ledger_reopened": 0,
            "ledger_recheck": 0,
            "ledger_resolved": 0,
            "ledger_removed": 0,
            "ledger_rekeyed": 0,
            "identity_ambiguous": 0,
            "unmapped_findings": 0,
        }
        ledger_status = "pending"
        ledger_error = None
        try:
            ledger = reconcile_scan_ledger(
                conn,
                project_id=project_id,
                project_path=project_path,
                scan_id=scan_id,
                actor="scan",
            )
            ledger_status = "completed"
        except Exception as exc:
            ledger_status = "failed"
            ledger_error = f"ledger reconciliation failed: {type(exc).__name__}"[:200]

        return {
            "project": project_name,
            "project_id": project_id,
            "scan_id": scan_id,
            "total_files": total_files,
            "analysed_files": analysed_files,
            "skipped_files": skipped_files,
            "removed_files": removed_files,
            "dependencies": dependencies_count,
            "evidence_items": evidence_count,
            "status": "completed",
            "ledger_status": ledger_status,
            "ledger_error": ledger_error,
            "commit_sha": tree_commit,
            "engine_version": engine_version,
            "engine_commit": engine_commit or None,
            "tree_dirty": tree_dirty,
            "skipped_outside_root": len(skipped_outside_root),
            "db": str(storage.resolve_db_path(db)),
            **ledger,
        }
    except Exception:
        # Best effort: mark running scan as failed if it exists.
        # (Do not mask original exception.)
        try:
            if 'scan_id' in locals():
                storage.fail_scan(conn, scan_id)  # type: ignore[name-defined]
        except Exception:
            pass
        raise
    finally:
        conn.close()
