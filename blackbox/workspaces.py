"""Workspaces and systems: the container above the engine, and nothing below it.

What this module is:

* a workspace: a tenancy and lifecycle boundary, with a label that keeps its
  history, its members, and the systems it contains;
* a system: the subject. One boundary, one owner, one or more sources, and an
  identity that is assigned once and never derived from a name or a path;
* the three permissions a member can hold, and the one invariant that makes
  them enough: a system belongs to exactly one workspace.

What it is not: an analyser. Nothing here reads a tree, runs a scan, scores a
finding or changes one. It writes no row of the engine's own tables, and it
never edits a baseline: evidence is adopted by a binding row that names it, so
the id of a frozen baseline is the id it had before this layer existed.

Two rules the code holds:

* **A name is a label.** ``projects.name`` is what the engine keys a project by,
  and ``Baseline.body()`` hashes that name into the baseline's id, so a rename
  upstream changes the identity of the evidence. Here a rename writes an alias
  row and touches nothing else, and the system id does not move.
* **Adoption is an act, not a default.** Nothing is adopted into a workspace by
  a migration. A project nobody adopts stays ``unadopted`` and is reported as
  unadopted, because an attribution nobody made is worse than a gap.

The audit log is written through one insert-only path and no row of it is ever
updated or deleted here. What makes it tamper-evident is item 3 of section two
and is not decided in this module.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from blackbox.baseline import Baseline

PERMISSIONS: tuple[str, ...] = ("read", "run", "administer")

#: Roles are the named bundles of permissions. There are three, and the mapping
#: is the whole of the role model: a fourth bundle is a decision, not a default.
ROLES: dict[str, tuple[str, ...]] = {
    "viewer": ("read",),
    "runner": ("read", "run"),
    "admin": ("read", "run", "administer"),
}

#: The engine's own vocabulary for what a source is, used unchanged so a system's
#: source and a manifest's ``source_kind`` cannot drift apart.
SOURCE_KINDS: tuple[str, ...] = ("working_tree", "directory")

#: The four things this layer can bind to a system.
EVIDENCE_KINDS: tuple[str, ...] = ("project", "baseline", "report", "export", "sbom")

PRINCIPAL_KINDS: tuple[str, ...] = ("user", "service")


class WorkspaceRefused(ValueError):
    """A refusal with a name, so a caller can branch on the reason and not the text."""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_id(prefix: str) -> str:
    """An assigned identity: opaque, and derived from nothing that can change."""

    return f"{prefix}_{uuid.uuid4().hex}"


def _record(
    conn: sqlite3.Connection,
    *,
    actor: str,
    action: str,
    target_type: str,
    detail: dict[str, Any],
) -> None:
    """The one write path into the audit log.

    ``target_id`` is an integer column and a system's id is not one, so the
    target travels in ``detail``. The log's own shape is item 3's to change; what
    this module guarantees is that every row carries a principal as its actor and
    that no row here is updated or deleted afterwards.
    """

    conn.execute(
        "INSERT INTO audit_log(at, actor, action, target_type, target_id, detail, scan_id)"
        " VALUES (?, ?, ?, ?, NULL, ?, NULL)",
        (utc_now(), actor, action, target_type, json.dumps(detail, sort_keys=True)),
    )


def _one(conn: sqlite3.Connection, sql: str, params: tuple) -> sqlite3.Row | None:
    return conn.execute(sql, params).fetchone()


# --------------------------------------------------------------------------- #
# principals, workspaces and the three permissions
# --------------------------------------------------------------------------- #

def create_principal(
    conn: sqlite3.Connection,
    *,
    kind: str,
    display_name: str,
    external_ref: str | None = None,
) -> str:
    """A person or a service, as an id. Nothing acts without one."""

    if kind not in PRINCIPAL_KINDS:
        raise WorkspaceRefused("unknown_principal_kind", kind)
    if not (display_name or "").strip():
        raise WorkspaceRefused("principal_needs_a_name", "a principal without a name is not an actor")
    principal_id = _new_id("pr")
    conn.execute(
        "INSERT INTO principals(id, kind, display_name, external_ref, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (principal_id, kind, display_name.strip(), external_ref, utc_now()),
    )
    conn.commit()
    return principal_id


def get_principal(conn: sqlite3.Connection, principal_id: str) -> sqlite3.Row:
    row = _one(conn, "SELECT * FROM principals WHERE id = ?", (principal_id,))
    if row is None:
        raise WorkspaceRefused("unknown_principal", principal_id)
    return row


def create_workspace(
    conn: sqlite3.Connection,
    *,
    label: str,
    actor: str,
    edition: str = "enterprise",
) -> str:
    """A workspace, and its creator as its first admin.

    The creator's admin grant is written here rather than left to the caller: a
    workspace with no admin cannot be administered, and a bootstrap that depends
    on a second call is a bootstrap that can be skipped.
    """

    get_principal(conn, actor)
    if not (label or "").strip():
        raise WorkspaceRefused("workspace_needs_a_label", "an unlabelled workspace is unreadable")
    workspace_id = _new_id("ws")
    now = utc_now()
    conn.execute(
        "INSERT INTO workspaces(id, label, edition, created_at, created_by)"
        " VALUES (?, ?, ?, ?, ?)",
        (workspace_id, label.strip(), edition, now, actor),
    )
    for permission in ROLES["admin"]:
        conn.execute(
            "INSERT INTO memberships(workspace_id, principal_id, permission, granted_at, granted_by)"
            " VALUES (?, ?, ?, ?, ?)",
            (workspace_id, actor, permission, now, actor),
        )
    _record(
        conn,
        actor=actor,
        action="workspace.created",
        target_type="workspace",
        detail={"workspace_id": workspace_id, "label": label.strip(), "edition": edition},
    )
    conn.commit()
    return workspace_id


def get_workspace(conn: sqlite3.Connection, workspace_id: str) -> sqlite3.Row:
    row = _one(conn, "SELECT * FROM workspaces WHERE id = ?", (workspace_id,))
    if row is None:
        raise WorkspaceRefused("unknown_workspace", workspace_id)
    return row


def grant_role(
    conn: sqlite3.Connection,
    *,
    workspace_id: str,
    principal_id: str,
    role: str,
    actor: str,
) -> dict[str, Any]:
    """Grant one of the three roles, as its permissions. Administering needs administer."""

    if role not in ROLES:
        raise WorkspaceRefused("unknown_role", role)
    get_principal(conn, principal_id)
    require(conn, workspace_id, actor, "administer")
    now = utc_now()
    granted = []
    for permission in ROLES[role]:
        existing = _one(
            conn,
            "SELECT revoked_at FROM memberships WHERE workspace_id = ? AND principal_id = ?"
            " AND permission = ?",
            (workspace_id, principal_id, permission),
        )
        if existing is not None and existing["revoked_at"] is None:
            continue
        if existing is not None:
            conn.execute(
                "UPDATE memberships SET revoked_at = NULL, granted_at = ?, granted_by = ?"
                " WHERE workspace_id = ? AND principal_id = ? AND permission = ?",
                (now, actor, workspace_id, principal_id, permission),
            )
        else:
            conn.execute(
                "INSERT INTO memberships(workspace_id, principal_id, permission, granted_at, granted_by)"
                " VALUES (?, ?, ?, ?, ?)",
                (workspace_id, principal_id, permission, now, actor),
            )
        granted.append(permission)
    _record(
        conn,
        actor=actor,
        action="membership.granted",
        target_type="workspace",
        detail={
            "workspace_id": workspace_id,
            "principal_id": principal_id,
            "role": role,
            "granted": granted,
        },
    )
    conn.commit()
    return {"workspace_id": workspace_id, "principal_id": principal_id, "role": role, "granted": granted}


def permissions_of(conn: sqlite3.Connection, workspace_id: str, principal_id: str) -> set[str]:
    rows = conn.execute(
        "SELECT permission FROM memberships WHERE workspace_id = ? AND principal_id = ?"
        " AND revoked_at IS NULL",
        (workspace_id, principal_id),
    ).fetchall()
    return {str(row["permission"]) for row in rows}


def require(
    conn: sqlite3.Connection,
    workspace_id: str,
    principal_id: str,
    permission: str,
) -> None:
    """Refuse by name. An action with no identity is not an action by the default user."""

    if permission not in PERMISSIONS:
        raise WorkspaceRefused("unknown_permission", permission)
    if not (principal_id or "").strip():
        raise WorkspaceRefused("no_identity", "this action needs a principal, and none was given")
    get_workspace(conn, workspace_id)
    if permission not in permissions_of(conn, workspace_id, principal_id):
        raise WorkspaceRefused(
            "permission_denied",
            f"{principal_id} holds no {permission} on {workspace_id}",
        )


# --------------------------------------------------------------------------- #
# systems, their labels and their sources
# --------------------------------------------------------------------------- #

def create_system(
    conn: sqlite3.Connection,
    *,
    workspace_id: str,
    label: str,
    actor: str,
    owner: str | None = None,
) -> str:
    """A system in one workspace. The column is the invariant: one workspace, one row."""

    require(conn, workspace_id, actor, "administer")
    if not (label or "").strip():
        raise WorkspaceRefused("system_needs_a_label", "an unlabelled system is unreadable")
    if owner is not None:
        get_principal(conn, owner)
    system_id = _new_id("sys")
    conn.execute(
        "INSERT INTO systems(id, workspace_id, label, owner_principal_id, created_at, created_by)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (system_id, workspace_id, label.strip(), owner, utc_now(), actor),
    )
    _record(
        conn,
        actor=actor,
        action="system.created",
        target_type="system",
        detail={"system_id": system_id, "workspace_id": workspace_id, "label": label.strip()},
    )
    conn.commit()
    return system_id


def get_system(conn: sqlite3.Connection, system_id: str) -> sqlite3.Row:
    row = _one(conn, "SELECT * FROM systems WHERE id = ?", (system_id,))
    if row is None:
        raise WorkspaceRefused("unknown_system", system_id)
    return row


def rename_system(
    conn: sqlite3.Connection,
    *,
    system_id: str,
    label: str,
    actor: str,
) -> dict[str, Any]:
    """A new label, the old one kept, and no evidence touched.

    This is the whole of what survives a rename here: the system id does not
    move, so nothing bound to it moves. Whether a *delta* survives a rename is a
    different question and is not answered in this module: the engine refuses a
    comparison whose two sides carry different project names (``different_project``),
    and narrowing that rule is the owner's decision, still open.
    """

    system = get_system(conn, system_id)
    require(conn, str(system["workspace_id"]), actor, "administer")
    new_label = (label or "").strip()
    if not new_label:
        raise WorkspaceRefused("system_needs_a_label", "an unlabelled system is unreadable")
    previous = str(system["label"])
    if previous == new_label:
        return {"system_id": system_id, "label": new_label, "previous": previous, "changed": False}
    conn.execute(
        "INSERT INTO system_aliases(system_id, label, recorded_at, recorded_by) VALUES (?, ?, ?, ?)",
        (system_id, previous, utc_now(), actor),
    )
    conn.execute("UPDATE systems SET label = ? WHERE id = ?", (new_label, system_id))
    _record(
        conn,
        actor=actor,
        action="system.renamed",
        target_type="system",
        detail={"system_id": system_id, "from": previous, "to": new_label},
    )
    conn.commit()
    return {"system_id": system_id, "label": new_label, "previous": previous, "changed": True}


def system_labels(conn: sqlite3.Connection, system_id: str) -> list[str]:
    """Every label this system has held, oldest first, ending at the current one."""

    system = get_system(conn, system_id)
    rows = conn.execute(
        "SELECT label FROM system_aliases WHERE system_id = ? ORDER BY id", (system_id,)
    ).fetchall()
    return [str(row["label"]) for row in rows] + [str(system["label"])]


def add_source(
    conn: sqlite3.Connection,
    *,
    system_id: str,
    source_kind: str,
    location: str,
    actor: str,
) -> int:
    """Where a system is read from, as an attribute rather than an identity."""

    system = get_system(conn, system_id)
    require(conn, str(system["workspace_id"]), actor, "administer")
    if source_kind not in SOURCE_KINDS:
        raise WorkspaceRefused("unknown_source_kind", source_kind)
    if not (location or "").strip():
        raise WorkspaceRefused("source_needs_a_location", "a source with no location is not a source")
    active = _one(
        conn,
        "SELECT id FROM system_sources WHERE system_id = ? AND location = ? AND active_to IS NULL",
        (system_id, location.strip()),
    )
    if active is not None:
        raise WorkspaceRefused("source_already_active", location.strip())
    cur = conn.execute(
        "INSERT INTO system_sources(system_id, source_kind, location, active_from, recorded_by)"
        " VALUES (?, ?, ?, ?, ?)",
        (system_id, source_kind, location.strip(), utc_now(), actor),
    )
    _record(
        conn,
        actor=actor,
        action="source.added",
        target_type="system",
        detail={"system_id": system_id, "source_kind": source_kind, "location": location.strip()},
    )
    conn.commit()
    return int(cur.lastrowid)


def move_source(
    conn: sqlite3.Connection,
    *,
    system_id: str,
    location: str,
    new_location: str,
    actor: str,
) -> int:
    """The same source at a new place: the old row closes, a new one opens, both stay."""

    system = get_system(conn, system_id)
    require(conn, str(system["workspace_id"]), actor, "administer")
    row = _one(
        conn,
        "SELECT * FROM system_sources WHERE system_id = ? AND location = ? AND active_to IS NULL",
        (system_id, location.strip()),
    )
    if row is None:
        raise WorkspaceRefused("unknown_source", location.strip())
    now = utc_now()
    conn.execute("UPDATE system_sources SET active_to = ? WHERE id = ?", (now, int(row["id"])))
    cur = conn.execute(
        "INSERT INTO system_sources(system_id, source_kind, location, active_from, recorded_by)"
        " VALUES (?, ?, ?, ?, ?)",
        (system_id, str(row["source_kind"]), new_location.strip(), now, actor),
    )
    _record(
        conn,
        actor=actor,
        action="source.moved",
        target_type="system",
        detail={
            "system_id": system_id,
            "from": location.strip(),
            "to": new_location.strip(),
            "source_kind": str(row["source_kind"]),
        },
    )
    conn.commit()
    return int(cur.lastrowid)


# --------------------------------------------------------------------------- #
# adoption: binding evidence that already exists
# --------------------------------------------------------------------------- #

def _bind(
    conn: sqlite3.Connection,
    *,
    system_id: str,
    kind: str,
    evidence_id: str,
    evidence_sha256: str | None,
    location: str | None,
    actor: str,
) -> dict[str, Any]:
    """One evidence id belongs to one system, and the second attempt is a refusal."""

    if kind not in EVIDENCE_KINDS:
        raise WorkspaceRefused("unknown_evidence_kind", kind)
    system = get_system(conn, system_id)
    require(conn, str(system["workspace_id"]), actor, "administer")
    existing = _one(
        conn,
        "SELECT system_id FROM evidence_bindings WHERE kind = ? AND evidence_id = ?",
        (kind, evidence_id),
    )
    if existing is not None:
        if str(existing["system_id"]) == system_id:
            # The same act, asked for twice. It is already true, so nothing is
            # written and the answer says which of the two happened.
            return {"adopted": False, "already_adopted": True, "kind": kind, "evidence_id": evidence_id}
        raise WorkspaceRefused(
            "evidence_already_bound",
            f"{kind} {evidence_id} is already bound to {existing['system_id']}",
        )
    conn.execute(
        "INSERT INTO evidence_bindings(system_id, kind, evidence_id, evidence_sha256, location,"
        " bound_at, bound_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (system_id, kind, evidence_id, evidence_sha256, location, utc_now(), actor),
    )
    _record(
        conn,
        actor=actor,
        action="evidence.adopted",
        target_type="system",
        detail={
            "system_id": system_id,
            "kind": kind,
            "evidence_id": evidence_id,
            "evidence_sha256": evidence_sha256,
        },
    )
    conn.commit()
    return {"adopted": True, "already_adopted": False, "kind": kind, "evidence_id": evidence_id}


def adopt_project(
    conn: sqlite3.Connection,
    *,
    system_id: str,
    project_id: int,
    actor: str,
) -> dict[str, Any]:
    """Bind one of the engine's project rows to a system, without changing the row."""

    system = get_system(conn, system_id)
    require(conn, str(system["workspace_id"]), actor, "administer")
    project = _one(conn, "SELECT * FROM projects WHERE id = ?", (int(project_id),))
    if project is None:
        raise WorkspaceRefused("unknown_project", str(project_id))
    holder = _one(conn, "SELECT id FROM systems WHERE legacy_project_id = ?", (int(project_id),))
    if holder is not None:
        if str(holder["id"]) == system_id:
            return {"adopted": False, "already_adopted": True, "kind": "project", "evidence_id": str(project_id)}
        raise WorkspaceRefused(
            "evidence_already_bound",
            f"project {project_id} is already the legacy row of {holder['id']}",
        )
    if system["legacy_project_id"] is not None:
        raise WorkspaceRefused(
            "system_already_has_a_project",
            f"{system_id} is already the system of project {system['legacy_project_id']}",
        )
    conn.execute("UPDATE systems SET legacy_project_id = ? WHERE id = ?", (int(project_id), system_id))
    result = _bind(
        conn,
        system_id=system_id,
        kind="project",
        evidence_id=str(int(project_id)),
        evidence_sha256=None,
        location=str(project["root_path"]),
        actor=actor,
    )
    return {**result, "project": str(project["name"])}


def adopt_baseline(
    conn: sqlite3.Connection,
    *,
    system_id: str,
    path: str | Path,
    actor: str,
) -> dict[str, Any]:
    """Bind a frozen baseline by its own id and its file's digest.

    The document is read, not rewritten: ``Baseline.load`` already refuses a body
    that does not match the id it carries, and that refusal is what makes this a
    check rather than a copy.
    """

    source = Path(path)
    raw = source.read_bytes()
    try:
        document = json.loads(raw.decode("utf-8"))
        baseline = Baseline.load(document)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        raise WorkspaceRefused("baseline_unreadable", f"{source}: {error}") from error
    result = _bind(
        conn,
        system_id=system_id,
        kind="baseline",
        evidence_id=baseline.id,
        evidence_sha256=hashlib.sha256(raw).hexdigest(),
        location=str(source),
        actor=actor,
    )
    return {**result, "baseline_id": baseline.id, "baseline_project": baseline.project}


def adopt_artefact(
    conn: sqlite3.Connection,
    *,
    system_id: str,
    kind: str,
    path: str | Path,
    actor: str,
) -> dict[str, Any]:
    """A report, export or SBOM, bound by its bytes.

    Never by the path a report prints: ``analysis.project_path`` is where a tree
    happened to be on the machine that read it, and two machines give two paths
    for one system.
    """

    if kind not in ("report", "export", "sbom"):
        raise WorkspaceRefused("unknown_artefact_kind", kind)
    source = Path(path)
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    result = _bind(
        conn,
        system_id=system_id,
        kind=kind,
        evidence_id=f"sha256:{digest}",
        evidence_sha256=digest,
        location=str(source),
        actor=actor,
    )
    return {**result, "sha256": digest}


# --------------------------------------------------------------------------- #
# reading the layer back
# --------------------------------------------------------------------------- #

def workspace_systems(conn: sqlite3.Connection, workspace_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM systems WHERE workspace_id = ? ORDER BY id", (workspace_id,)
    ).fetchall()


def system_sources(conn: sqlite3.Connection, system_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM system_sources WHERE system_id = ? ORDER BY id", (system_id,)
    ).fetchall()


def system_evidence(conn: sqlite3.Connection, system_id: str) -> dict[str, Any]:
    """What is bound to a system, counted by kind, and what kind has nothing."""

    get_system(conn, system_id)
    counts = {kind: 0 for kind in EVIDENCE_KINDS}
    for row in conn.execute(
        "SELECT kind, COUNT(*) AS n FROM evidence_bindings WHERE system_id = ? GROUP BY kind",
        (system_id,),
    ).fetchall():
        counts[str(row["kind"])] = int(row["n"])
    return {"system_id": system_id, "counts": counts, "total": sum(counts.values())}


def unadopted_projects(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The engine's projects no system has adopted. Named, never assigned a default."""

    rows = conn.execute(
        "SELECT p.id, p.name, p.root_path FROM projects p"
        " LEFT JOIN systems s ON s.legacy_project_id = p.id"
        " WHERE s.id IS NULL ORDER BY p.id"
    ).fetchall()
    return [{"project_id": int(row["id"]), "name": str(row["name"]), "root_path": str(row["root_path"])} for row in rows]
