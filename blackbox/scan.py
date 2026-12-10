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


def _collect_paths(project_path: Path) -> list[Path]:
    return sorted(
        (
            path
            for path in project_path.rglob("*")
            if path.is_file()
            and not any(part in IGNORED_DIRECTORIES for part in path.parts)
        ),
        key=lambda value: str(value).lower(),
    )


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
                raise RuntimeError(
                    f"No incomplete scan to resume for project '{project_name}'."
                )
            scan_id = int(scan_row["id"])
            checkpoint = storage.get_checkpoint(conn, scan_id)
            next_index = int(checkpoint["next_index"]) if checkpoint else 0
            analysed_files = int(checkpoint["analysed_files"]) if checkpoint else 0
            skipped_files = int(checkpoint["skipped_files"]) if checkpoint else 0
        else:
            incomplete = storage.get_incomplete_scan(conn, project_id)
            if incomplete:
                # Mark abandoned running scan as failed before starting a fresh one.
                storage.fail_scan(conn, int(incomplete["id"]))
            scan_id = storage.create_scan(
                conn,
                project_id,
                str(project_path),
                checkpoint_every,
            )
            next_index = 0
            analysed_files = 0
            skipped_files = 0

        paths = _collect_paths(project_path)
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
            "db": str(storage.resolve_db_path(db)),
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
