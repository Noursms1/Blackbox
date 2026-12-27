from __future__ import annotations

import sqlite3
from typing import Any

from blackbox.ledger.state import UpdateStatus, validate_manual_transition, TransitionError
from blackbox.ledger.engine import resolve_actor, default_actor


def get_project_by_name(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM projects WHERE name = ?", (name,)).fetchone()


def get_item(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT ui.*, f.path AS path, p.name AS project_name
        FROM update_items ui
        JOIN files f ON f.id = ui.file_id
        JOIN projects p ON p.id = ui.project_id
        WHERE ui.id = ?
        """,
        (item_id,),
    ).fetchone()


def list_items(
    conn: sqlite3.Connection,
    *,
    project_name: str,
    statuses: list[str] | None = None,
    reasons: list[str] | None = None,
    min_priority: float | None = None,
    owner: str | None = None,
) -> list[dict[str, Any]]:
    project = get_project_by_name(conn, project_name)
    if not project:
        raise KeyError(project_name)
    # The scan row that last saw the item carries the tree commit, the engine
    # commit, the dirty state and the tree manifest. An item is a fact about a
    # scan, so the export reads them from the scan rather than claiming nothing
    # is recorded; a scan row from before migration 15 leaves them NULL and the
    # item says so.
    sql = """
        SELECT ui.*, f.path AS path,
               s.id AS scan_id,
               s.commit_sha AS scan_commit_sha,
               s.engine_version AS scan_engine_version,
               s.engine_commit AS scan_engine_commit,
               s.tree_dirty AS scan_tree_dirty,
               s.tree_manifest_sha256 AS scan_tree_manifest_sha256
        FROM update_items ui
        JOIN files f ON f.id = ui.file_id
        LEFT JOIN scans s ON s.id = ui.last_seen_scan
        WHERE ui.project_id = ?
    """
    params: list[Any] = [int(project["id"])]
    if statuses:
        sql += f" AND ui.status IN ({','.join('?' for _ in statuses)})"
        params.extend(statuses)
    if reasons:
        sql += f" AND ui.reason_code IN ({','.join('?' for _ in reasons)})"
        params.extend(reasons)
    if min_priority is not None:
        sql += " AND ui.priority_score >= ?"
        params.append(float(min_priority))
    if owner is not None:
        sql += " AND ui.owner = ?"
        params.append(owner)
    sql += " ORDER BY ui.priority_score DESC, f.path ASC, ui.reason_code ASC, ui.id ASC"
    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def set_item_status(
    conn: sqlite3.Connection,
    *,
    item_id: int,
    to_status: str,
    owner: str | None,
    note: str | None,
    actor_explicit: str | None,
    now: str,
) -> dict[str, Any]:
    row = get_item(conn, item_id)
    if not row:
        raise KeyError(item_id)
    from_status = str(row["status"])
    # validate (may raise TransitionError with code 4)
    validate_manual_transition(
        from_status,
        to_status,
        note=note,
        actor_explicit=bool(actor_explicit and actor_explicit.strip()),
    )

    actor = resolve_actor(actor_explicit)
    new_owner = owner if owner is not None else row["owner"]
    decision_note = note if (note is not None and note.strip()) else row["decision_note"]

    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            """
            UPDATE update_items
            SET status = ?, owner = ?, decision_note = ?, updated_at = ?
            WHERE id = ?
            """,
            (to_status, new_owner, decision_note, now, item_id),
        )
        conn.execute(
            """
            INSERT INTO audit_log(at, actor, action, target_type, target_id, from_value, to_value, detail, scan_id)
            VALUES (?, ?, 'transition', 'update_item', ?, ?, ?, ?, NULL)
            """,
            (now, actor, item_id, from_status, to_status, note),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {
        "id": item_id,
        "from_status": from_status,
        "to_status": to_status,
        "actor": actor,
        "owner": new_owner,
    }


def get_scan_by_id(conn: sqlite3.Connection, scan_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()


def drift_items(
    conn: sqlite3.Connection,
    *,
    project_name: str,
    since_scan: int,
    until_scan: int | None,
) -> dict[str, Any]:
    project = get_project_by_name(conn, project_name)
    if not project:
        raise KeyError(project_name)
    project_id = int(project["id"])

    since = get_scan_by_id(conn, since_scan)
    if not since or int(since["project_id"]) != project_id or since["status"] != "completed":
        raise LookupError(f"scan_not_found:{since_scan}")

    if until_scan is None:
        until = conn.execute(
            "SELECT * FROM scans WHERE project_id = ? AND status='completed' ORDER BY id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
    else:
        until = get_scan_by_id(conn, until_scan)
    if not until or int(until["project_id"]) != project_id or until["status"] != "completed":
        raise LookupError(f"scan_not_found:{until_scan}")

    # Drift is based on item states relative to scan window.
    rows = conn.execute(
        """
        SELECT ui.*, f.path AS path
        FROM update_items ui JOIN files f ON f.id = ui.file_id
        WHERE ui.project_id = ?
        ORDER BY ui.priority_score DESC, f.path ASC, ui.reason_code ASC, ui.id ASC
        """,
        (project_id,),
    ).fetchall()

    new, reopened, recheck, resolved, removed, unchanged = [], [], [], [], [], []
    for r in rows:
        item = dict(r)
        first = int(item["first_seen_scan"])
        last = int(item["last_seen_scan"])
        status = str(item["status"])
        until_id = int(until["id"])
        since_id = int(since["id"])

        # Determine presence in until scan window.
        in_until = (first <= until_id and last >= until_id) or (last == until_id) or (first <= until_id and status not in {"CLOSED","FILE_REMOVED","RESOLVED_EXTERNALLY"})
        # Better: use audit_log for precise before/after; fallback to status.
        before = _status_at_scan(conn, int(item["id"]), since_id)
        after = _status_at_scan(conn, int(item["id"]), until_id)

        entry = {
            "id": item["id"],
            "reason_code": item["reason_code"],
            "path": item["path"],
            "status_before": before,
            "status_after": after,
            "priority": item["priority_score"],
            "status": status,
        }

        if before is None and after is not None:
            new.append(entry)
        elif before in {UpdateStatus.CLOSED.value, UpdateStatus.FILE_REMOVED.value} and after == UpdateStatus.DETECTED.value:
            reopened.append(entry)
        elif after == UpdateStatus.NEEDS_RECHECK.value and before != UpdateStatus.NEEDS_RECHECK.value:
            recheck.append(entry)
        elif after == UpdateStatus.FILE_REMOVED.value and before != UpdateStatus.FILE_REMOVED.value:
            removed.append(entry)
        elif after in {UpdateStatus.RESOLVED_EXTERNALLY.value, UpdateStatus.CLOSED.value} and before not in {UpdateStatus.RESOLVED_EXTERNALLY.value, UpdateStatus.CLOSED.value, None}:
            resolved.append(entry)
        else:
            unchanged.append(entry)

    return {
        "project": project_name,
        "since_scan": int(since["id"]),
        "until_scan": int(until["id"]),
        "new": new,
        "reopened": reopened,
        "recheck": recheck,
        "resolved": resolved,
        "removed": removed,
        "unchanged_count": len(unchanged),
    }


def _status_at_scan(conn: sqlite3.Connection, item_id: int, scan_id: int) -> str | None:
    # If item didn't exist at scan time.
    row = conn.execute("SELECT first_seen_scan, status FROM update_items WHERE id = ?", (item_id,)).fetchone()
    if not row:
        return None
    if scan_id < int(row["first_seen_scan"]):
        return None
    # Find last audit transition at or before this scan, else infer.
    audit = conn.execute(
        """
        SELECT to_value FROM audit_log
        WHERE target_type='update_item' AND target_id = ? AND scan_id IS NOT NULL AND scan_id <= ?
        ORDER BY id DESC LIMIT 1
        """,
        (item_id, scan_id),
    ).fetchone()
    if audit and audit["to_value"]:
        return str(audit["to_value"])
    # Fallback: if created at or before scan, assume DETECTED unless current status is terminal and last_seen_scan < scan.
    item = conn.execute("SELECT status, last_seen_scan, first_seen_scan FROM update_items WHERE id=?", (item_id,)).fetchone()
    if not item:
        return None
    if scan_id < int(item["first_seen_scan"]):
        return None
    # If no audit row tied to scan, best-effort.
    if scan_id >= int(item["last_seen_scan"]):
        # may have been resolved after last seen; use current when last_seen matches
        if scan_id == int(item["last_seen_scan"]):
            return str(item["status"]) if item["status"] else "DETECTED"
    return "DETECTED"
