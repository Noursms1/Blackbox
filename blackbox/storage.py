from __future__ import annotations

from blackbox.redact import redact_text

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_DIR = Path.home() / ".blackbox"
DEFAULT_DB_NAME = "blackbox.db"

MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS schema_version (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            root_path TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id),
            root_path TEXT NOT NULL,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            status TEXT NOT NULL,
            total_files INTEGER NOT NULL DEFAULT 0,
            analysed_files INTEGER NOT NULL DEFAULT 0,
            skipped_files INTEGER NOT NULL DEFAULT 0,
            removed_files INTEGER NOT NULL DEFAULT 0,
            dependencies_count INTEGER NOT NULL DEFAULT 0,
            evidence_count INTEGER NOT NULL DEFAULT 0,
            checkpoint_every INTEGER NOT NULL DEFAULT 100
        );

        CREATE TABLE IF NOT EXISTS files (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id),
            path TEXT NOT NULL,
            sha256 TEXT,
            size_bytes INTEGER,
            extension TEXT,
            language TEXT,
            category TEXT,
            legacy INTEGER,
            binary INTEGER,
            maturity TEXT,
            status TEXT NOT NULL DEFAULT 'active',
            first_seen_scan_id INTEGER REFERENCES scans(id),
            last_seen_scan_id INTEGER REFERENCES scans(id),
            last_analyzed_scan_id INTEGER REFERENCES scans(id),
            UNIQUE(project_id, path)
        );

        CREATE TABLE IF NOT EXISTS dependencies (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id),
            file_id INTEGER NOT NULL REFERENCES files(id),
            scan_id INTEGER NOT NULL REFERENCES scans(id),
            source TEXT NOT NULL,
            target TEXT NOT NULL,
            dependency_type TEXT NOT NULL,
            language TEXT NOT NULL,
            confidence REAL NOT NULL,
            evidence_file TEXT,
            evidence_line INTEGER,
            evidence_excerpt TEXT,
            evidence_method TEXT
        );

        CREATE TABLE IF NOT EXISTS evidence (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id),
            file_id INTEGER NOT NULL REFERENCES files(id),
            scan_id INTEGER NOT NULL REFERENCES scans(id),
            kind TEXT NOT NULL,
            evidence_key TEXT NOT NULL,
            source_file TEXT,
            line INTEGER,
            excerpt TEXT,
            method TEXT,
            payload_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS scan_checkpoints (
            scan_id INTEGER PRIMARY KEY REFERENCES scans(id),
            next_index INTEGER NOT NULL DEFAULT 0,
            analysed_files INTEGER NOT NULL DEFAULT 0,
            skipped_files INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_scans_project ON scans(project_id, id);
        CREATE INDEX IF NOT EXISTS idx_files_project_path ON files(project_id, path);
        CREATE INDEX IF NOT EXISTS idx_files_project_status ON files(project_id, status);
        CREATE INDEX IF NOT EXISTS idx_deps_file ON dependencies(file_id);
        CREATE INDEX IF NOT EXISTS idx_deps_project ON dependencies(project_id);
        CREATE INDEX IF NOT EXISTS idx_evidence_file ON evidence(file_id);
        CREATE INDEX IF NOT EXISTS idx_evidence_project ON evidence(project_id);
        """,
    ),
    (
        2,
        """
        ALTER TABLE scans ADD COLUMN ledger_status TEXT NOT NULL DEFAULT 'pending';
        ALTER TABLE scans ADD COLUMN ledger_error TEXT;

        CREATE TABLE IF NOT EXISTS update_items (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id),
            file_id INTEGER NOT NULL REFERENCES files(id),
            fingerprint TEXT NOT NULL,
            reason_code TEXT NOT NULL,
            title TEXT NOT NULL,
            severity INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 5),
            exposure INTEGER NOT NULL CHECK (exposure BETWEEN 1 AND 3),
            centrality INTEGER NOT NULL CHECK (centrality BETWEEN 1 AND 3),
            confidence REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
            priority_score REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'DETECTED',
            owner TEXT,
            decision_note TEXT,
            first_seen_scan INTEGER NOT NULL REFERENCES scans(id),
            last_seen_scan INTEGER NOT NULL REFERENCES scans(id),
            last_line INTEGER,
            last_excerpt TEXT,
            evidence_id TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(project_id, fingerprint)
        );
        CREATE INDEX IF NOT EXISTS idx_update_items_project_status ON update_items(project_id, status);
        CREATE INDEX IF NOT EXISTS idx_update_items_reason ON update_items(project_id, reason_code);

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY,
            at TEXT NOT NULL,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id INTEGER,
            from_value TEXT,
            to_value TEXT,
            detail TEXT,
            scan_id INTEGER REFERENCES scans(id)
        );
        """,
    ),
    (
        3,
        """
        ALTER TABLE projects ADD COLUMN source_type TEXT NOT NULL DEFAULT 'local';
        ALTER TABLE projects ADD COLUMN source_ref TEXT;
        ALTER TABLE projects ADD COLUMN authorized_by TEXT;
        ALTER TABLE projects ADD COLUMN authorized_at TEXT;
        ALTER TABLE projects ADD COLUMN license_detected TEXT;
        ALTER TABLE projects ADD COLUMN workspace_path TEXT;
        ALTER TABLE projects ADD COLUMN removed_at TEXT;
        ALTER TABLE scans ADD COLUMN commit_sha TEXT;

        CREATE TABLE IF NOT EXISTS repo_snapshots (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id),
            commit_sha TEXT NOT NULL,
            ref TEXT,
            fetched_at TEXT NOT NULL,
            origin_url_redacted TEXT NOT NULL,
            depth INTEGER,
            submodules_skipped INTEGER NOT NULL DEFAULT 0,
            lfs_pointers INTEGER NOT NULL DEFAULT 0,
            scan_id INTEGER REFERENCES scans(id),
            UNIQUE(project_id, commit_sha)
        );
        CREATE TABLE IF NOT EXISTS precheck_findings (
            id INTEGER PRIMARY KEY,
            snapshot_id INTEGER NOT NULL REFERENCES repo_snapshots(id),
            kind TEXT NOT NULL,
            path TEXT NOT NULL,
            detail TEXT NOT NULL,
            severity INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 5)
        );
        """,
    ),
    (
        4,
        """
        CREATE TABLE IF NOT EXISTS proposals (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id),
            item_id INTEGER NOT NULL REFERENCES update_items(id),
            scan_id INTEGER REFERENCES scans(id),
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'proposed',
            patch_path TEXT,
            patch_sha256 TEXT,
            summary TEXT NOT NULL,
            risk_note TEXT,
            actor TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_proposals_project_item ON proposals(project_id, item_id, id);

        CREATE TABLE IF NOT EXISTS verifications (
            id INTEGER PRIMARY KEY,
            proposal_id INTEGER REFERENCES proposals(id),
            project_id INTEGER NOT NULL REFERENCES projects(id),
            item_id INTEGER REFERENCES update_items(id),
            scan_id_before INTEGER REFERENCES scans(id),
            scan_id_after INTEGER,
            created_at TEXT NOT NULL,
            result TEXT NOT NULL,
            exit_code INTEGER NOT NULL,
            summary TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}',
            actor TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_verifications_project_item ON verifications(project_id, item_id, id);
        """,
    ),
    (
        5,
        """
        CREATE TABLE IF NOT EXISTS applied_proposals (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id),
            proposal_id INTEGER NOT NULL REFERENCES proposals(id),
            item_id INTEGER NOT NULL REFERENCES update_items(id),
            verification_id INTEGER REFERENCES verifications(id),
            created_at TEXT NOT NULL,
            finished_at TEXT,
            status TEXT NOT NULL,
            branch_name TEXT NOT NULL,
            base_sha TEXT NOT NULL,
            apply_commit_sha TEXT,
            rollback_commit_sha TEXT,
            patch_sha256 TEXT NOT NULL,
            source_hash_before TEXT,
            source_hash_after TEXT,
            summary TEXT NOT NULL,
            error TEXT,
            actor TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_applied_proposals_project ON applied_proposals(project_id, id);
        CREATE INDEX IF NOT EXISTS idx_applied_proposals_proposal ON applied_proposals(proposal_id, id);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_applied_proposals_one_applied
            ON applied_proposals(proposal_id) WHERE status = 'applied';
        """,
    ),
    (
        6,
        """
        -- A finding's identity no longer carries its file or its line, so the
        -- column that used to hold a path-based key now holds a shape-based one.
        -- `identity_scheme` says which rule wrote the row: a row that still says
        -- `legacy` was written before this change and is re-keyed once, in the
        -- scan that follows, so an upgrade does not read as every finding
        -- resolved and every finding new.
        ALTER TABLE update_items ADD COLUMN identity_scheme TEXT NOT NULL DEFAULT 'legacy';
        ALTER TABLE update_items ADD COLUMN identity_shape TEXT;
        ALTER TABLE update_items ADD COLUMN identity_status TEXT NOT NULL DEFAULT 'unique';
        ALTER TABLE update_items ADD COLUMN identity_occurrences INTEGER NOT NULL DEFAULT 1;
        """,
    ),
    (
        7,
        """
        -- The workspace layer, additive and above the engine: not one column of a
        -- table above is altered, and no existing row changes meaning. A project
        -- the layer has not adopted keeps its row exactly as it was.
        CREATE TABLE IF NOT EXISTS principals (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL CHECK (kind IN ('user', 'service')),
            display_name TEXT NOT NULL,
            -- The identity provider's own subject, when one exists. Null today:
            -- no provider is chosen, and an empty string would read as one.
            external_ref TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS workspaces (
            id TEXT PRIMARY KEY,
            label TEXT NOT NULL,
            edition TEXT NOT NULL DEFAULT 'enterprise',
            created_at TEXT NOT NULL,
            created_by TEXT NOT NULL REFERENCES principals(id),
            removed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS workspace_aliases (
            id INTEGER PRIMARY KEY,
            workspace_id TEXT NOT NULL REFERENCES workspaces(id),
            label TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            recorded_by TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS memberships (
            workspace_id TEXT NOT NULL REFERENCES workspaces(id),
            principal_id TEXT NOT NULL REFERENCES principals(id),
            permission TEXT NOT NULL CHECK (permission IN ('read', 'run', 'administer')),
            granted_at TEXT NOT NULL,
            granted_by TEXT NOT NULL,
            revoked_at TEXT,
            PRIMARY KEY (workspace_id, principal_id, permission)
        );

        -- A system belongs to exactly one workspace, and the column is the
        -- invariant: there is no second table that could put it in two.
        CREATE TABLE IF NOT EXISTS systems (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL REFERENCES workspaces(id),
            label TEXT NOT NULL,
            owner_principal_id TEXT REFERENCES principals(id),
            created_at TEXT NOT NULL,
            created_by TEXT NOT NULL REFERENCES principals(id),
            -- The engine's own project row this system was adopted from. One
            -- project, one system; a project with no row here is unadopted.
            legacy_project_id INTEGER UNIQUE REFERENCES projects(id)
        );

        CREATE TABLE IF NOT EXISTS system_aliases (
            id INTEGER PRIMARY KEY,
            system_id TEXT NOT NULL REFERENCES systems(id),
            label TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            recorded_by TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS system_sources (
            id INTEGER PRIMARY KEY,
            system_id TEXT NOT NULL REFERENCES systems(id),
            source_kind TEXT NOT NULL CHECK (source_kind IN ('working_tree', 'directory')),
            location TEXT NOT NULL,
            active_from TEXT NOT NULL,
            active_to TEXT,
            recorded_by TEXT NOT NULL
        );

        -- Evidence is bound, never rewritten: the id a baseline was frozen with
        -- is the id it keeps, and a second binding of one id is refused.
        CREATE TABLE IF NOT EXISTS evidence_bindings (
            id INTEGER PRIMARY KEY,
            system_id TEXT NOT NULL REFERENCES systems(id),
            kind TEXT NOT NULL CHECK (kind IN ('project', 'baseline', 'report', 'export', 'sbom')),
            evidence_id TEXT NOT NULL,
            evidence_sha256 TEXT,
            location TEXT,
            bound_at TEXT NOT NULL,
            bound_by TEXT NOT NULL REFERENCES principals(id)
        );

        CREATE INDEX IF NOT EXISTS idx_systems_workspace ON systems(workspace_id);
        CREATE INDEX IF NOT EXISTS idx_system_sources_system ON system_sources(system_id);
        CREATE INDEX IF NOT EXISTS idx_evidence_system ON evidence_bindings(system_id);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_evidence_one_system
            ON evidence_bindings(kind, evidence_id);
        """
    ),
    (
        8,
        """
        -- The approval record. An apply may not happen without a row here that
        -- matches the patch digest and the base revision being applied, and the
        -- rows are append-only: a decision is never edited, a new row supersedes.
        CREATE TABLE IF NOT EXISTS approvals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            project_id INTEGER NOT NULL,
            action TEXT NOT NULL CHECK (action IN ('apply', 'rollback')),
            target_type TEXT NOT NULL CHECK (target_type IN ('proposal', 'applied_proposal')),
            target_id INTEGER NOT NULL,
            patch_sha256 TEXT NOT NULL,
            base_sha TEXT NOT NULL,
            scope_json TEXT NOT NULL DEFAULT '{}',
            requested_by TEXT NOT NULL DEFAULT '',
            approved_by TEXT NOT NULL,
            decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected', 'expired')),
            decided_at TEXT NOT NULL,
            expires_at TEXT,
            note TEXT NOT NULL DEFAULT '',
            supersedes_id INTEGER REFERENCES approvals(id)
        );
        CREATE INDEX IF NOT EXISTS idx_approvals_target
            ON approvals(target_type, target_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_approvals_project
            ON approvals(project_id, action, created_at);
        """,
    ),
    (
        9,
        """
        -- The evidence a proposal carries, so an approval row has something to point at
        -- beyond the patch: the files the patch touches, what the analysis says depends
        -- on them, and how the change would be verified. Additive: a column with an empty
        -- default changes no existing row's meaning, and a proposal written before this
        -- migration reads as one whose evidence was never recorded rather than as one
        -- with nothing in it.
        ALTER TABLE proposals ADD COLUMN evidence_json TEXT NOT NULL DEFAULT '{}';
        """,
    ),
    (
        10,
        """
        -- Which patch a verification was of. A verification row named the project and the
        -- item but not the proposal, so `repo verify` wrote a row that `repo apply` could
        -- never find: apply looks verifications up by proposal_id, and the only rows that
        -- had one were the ones a test wrote by hand. The column is additive and its
        -- default is the empty string, which reads as "this row does not record its
        -- patch" - a row written before this migration, not a row that verified nothing.
        ALTER TABLE verifications ADD COLUMN patch_sha256 TEXT NOT NULL DEFAULT '';
        """,
    ),
    (
        11,
        """
        -- Which renderer wrote a proposal's replacement. A rendering is part of a
        -- proposal's identity: a proposal written by a renderer that put a bare token into
        -- a language where that is a syntax error is not applicable, and the empty default
        -- is how such a row is recognised - it was written before the version was
        -- recorded, so it was written by a renderer this build does not trust. Additive;
        -- no existing row changes meaning, and an apply reads the column rather than
        -- guessing from a date.
        ALTER TABLE proposals ADD COLUMN renderer_version TEXT NOT NULL DEFAULT '';
        """,
    ),
    (
        12,
        """
        -- What a proposal's replacement is, and which function made each digest.
        -- replacement_kind is a member of the closed enum in blackbox/repo/render.py and
        -- replacement_ref names the reference where the kind needs one; a row with no kind
        -- is not an intent and is refused rather than defaulted to one. digest_alg defaults
        -- to sha256 because that is what every row written before this migration actually
        -- used - the default records the truth rather than inventing a stronger claim - and
        -- a comparison between digests made by different functions is refused, not made.
        ALTER TABLE proposals ADD COLUMN replacement_kind TEXT NOT NULL DEFAULT '';
        ALTER TABLE proposals ADD COLUMN replacement_ref TEXT NOT NULL DEFAULT '';
        ALTER TABLE proposals ADD COLUMN digest_alg TEXT NOT NULL DEFAULT 'sha256';
        ALTER TABLE verifications ADD COLUMN digest_alg TEXT NOT NULL DEFAULT 'sha256';
        ALTER TABLE approvals ADD COLUMN digest_alg TEXT NOT NULL DEFAULT 'sha256';
        """,
    ),
    (
        13,
        """
        -- What a proposal's patch is made of, so it can be built again from the file.
        -- A proposal for a secret used to carry a patch file, and a patch file carries the
        -- secret's bytes. It now carries the intent instead: the kind and its reference,
        -- the path and line it was made against, and a keyed digest of the file's bytes at
        -- that moment. An empty patch_path is how such a row is recognised - there is no
        -- patch to read - and an apply materialises one from the live file and refuses
        -- `stale_source` when the file's digest no longer matches. The default is the
        -- empty string, which reads as "this row records no source identity", so a row
        -- written before this migration is not mistaken for one that was checked.
        ALTER TABLE proposals ADD COLUMN source_path TEXT NOT NULL DEFAULT '';
        ALTER TABLE proposals ADD COLUMN source_line INTEGER;
        ALTER TABLE proposals ADD COLUMN source_sha256 TEXT NOT NULL DEFAULT '';
        """,
    ),
    (
        14,
        """
        -- Separation of duties, and the receipt an apply leaves behind.
        -- A decision is only a decision when three identities are distinct: the thing that
        -- proposed, the person who approved, and the thing that applied. requested_by is
        -- free text that could be empty, and nothing compared it with approved_by, so an
        -- approval could name the proposer as its own approver. separation_version marks the
        -- rows written after this rule existed: a row with 0 was written before it, cannot
        -- prove the separation, and is refused by name rather than read as if it could.
        -- nonce is generated when the approval is recorded - from the act, not from the
        -- caller - and every apply reserves a receipt under it, so a retry with the same
        -- nonce and the same request is the same apply rather than a second one.
        ALTER TABLE approvals ADD COLUMN separation_version INTEGER NOT NULL DEFAULT 0;
        ALTER TABLE approvals ADD COLUMN nonce TEXT NOT NULL DEFAULT '';
        CREATE TABLE IF NOT EXISTS apply_receipts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nonce TEXT NOT NULL UNIQUE,
            project_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id INTEGER NOT NULL,
            request_digest TEXT NOT NULL,
            digest_alg TEXT NOT NULL,
            approved_by TEXT NOT NULL,
            applied_by TEXT NOT NULL,
            base_sha TEXT NOT NULL,
            state TEXT NOT NULL,
            result_json TEXT NOT NULL DEFAULT '',
            branch_name TEXT NOT NULL DEFAULT '',
            apply_commit_sha TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """,
    ),
    (
        15,
        """
        -- A scan record is attributable without joining anything else: the tree
        -- it read (its commit, whether it was dirty, and the manifest hash of the
        -- files it listed), and the engine that read it (version and commit).
        -- Before this, a scan row carried a commit and nothing else, so the only
        -- place both commits sat together was the analysis record around it.
        ALTER TABLE scans ADD COLUMN engine_version TEXT;
        ALTER TABLE scans ADD COLUMN engine_commit TEXT;
        ALTER TABLE scans ADD COLUMN tree_dirty INTEGER;
        ALTER TABLE scans ADD COLUMN tree_manifest_sha256 TEXT;
        """,
    ),
    (
        16,
        """
        -- The mark a client report carries where a secret was is an ordinal, and the
        -- register that assigns it belongs to the evidence, not to the report. A number
        -- is per engagement: the same value takes the same number wherever it appears in
        -- one engagement, and two engagements never share a sequence.
        -- fingerprint is keyed per engagement (the key lives beside this database, not in
        -- it), so a stolen database is not an offline guessing oracle for a weak value.
        -- value_definition names what was fingerprinted and alg names the key generation,
        -- so a row written under another definition or another key is read as what it is
        -- rather than matched as if it were the same.
        CREATE TABLE IF NOT EXISTS redaction_engagements (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS redaction_marks (
            id INTEGER PRIMARY KEY,
            engagement_id INTEGER NOT NULL REFERENCES redaction_engagements(id),
            ordinal INTEGER NOT NULL,
            fingerprint TEXT NOT NULL,
            alg TEXT NOT NULL,
            value_definition TEXT NOT NULL,
            first_seen_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            sightings INTEGER NOT NULL DEFAULT 1,
            UNIQUE(engagement_id, ordinal),
            UNIQUE(engagement_id, fingerprint)
        );

        CREATE INDEX IF NOT EXISTS idx_redaction_marks_engagement
            ON redaction_marks(engagement_id);
        """,
    ),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def resolve_db_path(db: str | Path | None = None) -> Path:
    if db:
        return Path(db).expanduser().resolve()
    env = os.environ.get("BLACKBOX_HOME")
    if env:
        return Path(env).expanduser().resolve() / DEFAULT_DB_NAME
    return (DEFAULT_DB_DIR / DEFAULT_DB_NAME).resolve()


def connect(db: str | Path | None = None) -> sqlite3.Connection:
    db_path = resolve_db_path(db)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _applied_versions(conn: sqlite3.Connection) -> set[int]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_version ("
        "version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    rows = conn.execute("SELECT version FROM schema_version").fetchall()
    return {int(row["version"]) for row in rows}


def migrate(conn: sqlite3.Connection) -> None:
    applied = _applied_versions(conn)
    for version, sql in MIGRATIONS:
        if version in applied:
            continue
        conn.executescript(sql)
        conn.execute(
            "INSERT INTO schema_version(version, applied_at) VALUES (?, ?)",
            (version, utc_now()),
        )
        conn.commit()


def open_db(db: str | Path | None = None) -> sqlite3.Connection:
    conn = connect(db)
    migrate(conn)
    return conn


def get_or_create_project(conn: sqlite3.Connection, name: str, root_path: str) -> int:
    row = conn.execute("SELECT id FROM projects WHERE name = ?", (name,)).fetchone()
    if row:
        conn.execute(
            "UPDATE projects SET root_path = ? WHERE id = ?",
            (root_path, int(row["id"])),
        )
        conn.commit()
        return int(row["id"])
    cur = conn.execute(
        "INSERT INTO projects(name, root_path, created_at) VALUES (?, ?, ?)",
        (name, root_path, utc_now()),
    )
    conn.commit()
    return int(cur.lastrowid)


def get_project(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM projects WHERE name = ?", (name,)).fetchone()


def get_latest_completed_scan(conn: sqlite3.Connection, project_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM scans WHERE project_id = ? AND status = 'completed' ORDER BY id DESC LIMIT 1",
        (project_id,),
    ).fetchone()


def get_incomplete_scan(conn: sqlite3.Connection, project_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM scans WHERE project_id = ? AND status = 'running' ORDER BY id DESC LIMIT 1",
        (project_id,),
    ).fetchone()


def create_scan(
    conn: sqlite3.Connection,
    project_id: int,
    root_path: str,
    checkpoint_every: int,
    *,
    commit_sha: str | None = None,
    engine_version: str | None = None,
    engine_commit: str | None = None,
    tree_dirty: bool | None = None,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO scans(
            project_id, root_path, started_at, status, checkpoint_every, commit_sha,
            engine_version, engine_commit, tree_dirty
        ) VALUES (?, ?, ?, 'running', ?, ?, ?, ?, ?)
        """,
        (
            project_id,
            root_path,
            utc_now(),
            checkpoint_every,
            commit_sha,
            engine_version,
            engine_commit,
            None if tree_dirty is None else int(bool(tree_dirty)),
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def record_scan_provenance(
    conn: sqlite3.Connection,
    scan_id: int,
    *,
    tree_manifest_sha256: str,
) -> None:
    """The manifest of the files the scan listed, recorded on the scan row.

    It is written at the end, from the hashes the scan stored, so it is the
    manifest of the tree this scan actually read rather than of the tree that was
    there when it started.
    """

    conn.execute(
        "UPDATE scans SET tree_manifest_sha256 = ? WHERE id = ?",
        (tree_manifest_sha256, scan_id),
    )
    conn.commit()


def update_scan_counts(
    conn: sqlite3.Connection,
    scan_id: int,
    *,
    total_files: int | None = None,
    analysed_files: int | None = None,
    skipped_files: int | None = None,
    removed_files: int | None = None,
    dependencies_count: int | None = None,
    evidence_count: int | None = None,
) -> None:
    fields: list[str] = []
    values: list[Any] = []
    mapping = {
        "total_files": total_files,
        "analysed_files": analysed_files,
        "skipped_files": skipped_files,
        "removed_files": removed_files,
        "dependencies_count": dependencies_count,
        "evidence_count": evidence_count,
    }
    for key, value in mapping.items():
        if value is not None:
            fields.append(f"{key} = ?")
            values.append(value)
    if not fields:
        return
    values.append(scan_id)
    conn.execute(f"UPDATE scans SET {', '.join(fields)} WHERE id = ?", values)
    conn.commit()


def complete_scan(
    conn: sqlite3.Connection,
    scan_id: int,
    *,
    total_files: int,
    analysed_files: int,
    skipped_files: int,
    removed_files: int,
    dependencies_count: int,
    evidence_count: int,
) -> None:
    conn.execute(
        """
        UPDATE scans
        SET status = 'completed', finished_at = ?,
            total_files = ?, analysed_files = ?, skipped_files = ?,
            removed_files = ?, dependencies_count = ?, evidence_count = ?
        WHERE id = ?
        """,
        (
            utc_now(),
            total_files,
            analysed_files,
            skipped_files,
            removed_files,
            dependencies_count,
            evidence_count,
            scan_id,
        ),
    )
    conn.execute("DELETE FROM scan_checkpoints WHERE scan_id = ?", (scan_id,))
    conn.commit()


def fail_scan(conn: sqlite3.Connection, scan_id: int) -> None:
    conn.execute(
        "UPDATE scans SET status = 'failed', finished_at = ? WHERE id = ? AND status = 'running'",
        (utc_now(), scan_id),
    )
    conn.commit()


def save_checkpoint(
    conn: sqlite3.Connection,
    scan_id: int,
    *,
    next_index: int,
    analysed_files: int,
    skipped_files: int,
) -> None:
    conn.execute(
        """
        INSERT INTO scan_checkpoints(scan_id, next_index, analysed_files, skipped_files, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(scan_id) DO UPDATE SET
            next_index = excluded.next_index,
            analysed_files = excluded.analysed_files,
            skipped_files = excluded.skipped_files,
            updated_at = excluded.updated_at
        """,
        (scan_id, next_index, analysed_files, skipped_files, utc_now()),
    )
    conn.commit()


def get_checkpoint(conn: sqlite3.Connection, scan_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM scan_checkpoints WHERE scan_id = ?",
        (scan_id,),
    ).fetchone()


def get_file_record(conn: sqlite3.Connection, project_id: int, path: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM files WHERE project_id = ? AND path = ?",
        (project_id, path),
    ).fetchone()


def get_active_file_hashes(conn: sqlite3.Connection, project_id: int) -> dict[str, str]:
    rows = conn.execute(
        "SELECT path, sha256 FROM files WHERE project_id = ? AND status = 'active'",
        (project_id,),
    ).fetchall()
    return {str(row["path"]): str(row["sha256"] or "") for row in rows}


def upsert_file(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    path: str,
    sha256: str,
    size_bytes: int,
    extension: str,
    language: str,
    category: str,
    legacy: bool,
    binary: bool,
    maturity: str,
    scan_id: int,
    analyzed: bool,
) -> int:
    existing = get_file_record(conn, project_id, path)
    if existing:
        conn.execute(
            """
            UPDATE files SET
                sha256 = ?, size_bytes = ?, extension = ?, language = ?,
                category = ?, legacy = ?, binary = ?, maturity = ?,
                status = 'active', last_seen_scan_id = ?,
                last_analyzed_scan_id = CASE WHEN ? THEN ? ELSE last_analyzed_scan_id END
            WHERE id = ?
            """,
            (
                sha256,
                size_bytes,
                extension,
                language,
                category,
                int(legacy),
                int(binary),
                maturity,
                scan_id,
                int(analyzed),
                scan_id,
                int(existing["id"]),
            ),
        )
        file_id = int(existing["id"])
    else:
        cur = conn.execute(
            """
            INSERT INTO files(
                project_id, path, sha256, size_bytes, extension, language, category,
                legacy, binary, maturity, status, first_seen_scan_id, last_seen_scan_id,
                last_analyzed_scan_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)
            """,
            (
                project_id,
                path,
                sha256,
                size_bytes,
                extension,
                language,
                category,
                int(legacy),
                int(binary),
                maturity,
                scan_id,
                scan_id,
                scan_id if analyzed else None,
            ),
        )
        file_id = int(cur.lastrowid)
    conn.commit()
    return file_id


def mark_seen_unchanged(conn: sqlite3.Connection, file_id: int, scan_id: int) -> None:
    conn.execute(
        "UPDATE files SET status = 'active', last_seen_scan_id = ? WHERE id = ?",
        (scan_id, file_id),
    )
    conn.commit()


def replace_file_dependencies(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    file_id: int,
    scan_id: int,
    dependencies: list[dict[str, Any]],
) -> None:
    conn.execute("DELETE FROM dependencies WHERE file_id = ?", (file_id,))
    for dep in dependencies:
        evidence = dep.get("evidence") or {}
        conn.execute(
            """
            INSERT INTO dependencies(
                project_id, file_id, scan_id, source, target, dependency_type,
                language, confidence, evidence_file, evidence_line, evidence_excerpt, evidence_method
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                file_id,
                scan_id,
                dep["source"],
                dep["target"],
                dep["dependency_type"],
                dep["language"],
                float(dep["confidence"]),
                evidence.get("file"),
                evidence.get("line"),
                evidence.get("excerpt"),
                evidence.get("method"),
            ),
        )
    conn.commit()


def replace_file_evidence(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    file_id: int,
    scan_id: int,
    evidence_items: list[dict[str, Any]],
) -> None:
    conn.execute("DELETE FROM evidence WHERE file_id = ?", (file_id,))
    for item in evidence_items:
        conn.execute(
            """
            INSERT INTO evidence(
                project_id, file_id, scan_id, kind, evidence_key,
                source_file, line, excerpt, method, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                file_id,
                scan_id,
                item.get("kind", "dependency"),
                item["evidence_key"],
                item.get("source_file"),
                item.get("line"),
                item.get("excerpt"),
                item.get("method"),
                json.dumps(item, ensure_ascii=False),
            ),
        )
    conn.commit()


def mark_removed_files(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    scan_id: int,
    seen_paths: set[str],
) -> int:
    rows = conn.execute(
        "SELECT id, path FROM files WHERE project_id = ? AND status = 'active'",
        (project_id,),
    ).fetchall()
    removed = 0
    for row in rows:
        if str(row["path"]) not in seen_paths:
            conn.execute(
                "UPDATE files SET status = 'removed', last_seen_scan_id = ? WHERE id = ?",
                (scan_id, int(row["id"])),
            )
            removed += 1
    conn.commit()
    return removed


def count_project_dependencies(conn: sqlite3.Connection, project_id: int) -> int:
    row = conn.execute(
        """
        SELECT COUNT(*) AS c
        FROM dependencies d
        JOIN files f ON f.id = d.file_id
        WHERE d.project_id = ? AND f.status = 'active'
        """,
        (project_id,),
    ).fetchone()
    return int(row["c"] if row else 0)


def count_project_evidence(conn: sqlite3.Connection, project_id: int) -> int:
    row = conn.execute(
        """
        SELECT COUNT(*) AS c
        FROM evidence e
        JOIN files f ON f.id = e.file_id
        WHERE e.project_id = ? AND f.status = 'active'
        """,
        (project_id,),
    ).fetchone()
    return int(row["c"] if row else 0)


def list_scans(conn: sqlite3.Connection, project_name: str) -> list[dict[str, Any]]:
    project = get_project(conn, project_name)
    if not project:
        return []
    rows = conn.execute(
        """
        SELECT id, status, started_at, finished_at, total_files, analysed_files,
               skipped_files, removed_files, dependencies_count, evidence_count
        FROM scans WHERE project_id = ? ORDER BY id DESC
        """,
        (int(project["id"]),),
    ).fetchall()
    return [dict(row) for row in rows]


def show_scan(conn: sqlite3.Connection, scan_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT s.*, p.name AS project_name
        FROM scans s JOIN projects p ON p.id = s.project_id
        WHERE s.id = ?
        """,
        (scan_id,),
    ).fetchone()
    if not row:
        return None
    data = dict(row)
    checkpoint = get_checkpoint(conn, scan_id)
    data["checkpoint"] = dict(checkpoint) if checkpoint else None
    return data


def set_scan_ledger_status(
    conn: sqlite3.Connection,
    scan_id: int,
    *,
    ledger_status: str,
    ledger_error: str | None = None,
) -> None:
    conn.execute(
        "UPDATE scans SET ledger_status = ?, ledger_error = ? WHERE id = ?",
        (
            ledger_status,
            redact_text(ledger_error) if ledger_error else ledger_error,
            scan_id,
        ),
    )
    conn.commit()


def get_scan(conn: sqlite3.Connection, scan_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()


def create_repo_project(
    conn: sqlite3.Connection,
    *,
    name: str,
    root_path: str,
    source_type: str,
    source_ref: str | None,
    authorized_by: str | None,
    authorized_at: str | None,
    license_detected: str | None,
    workspace_path: str | None,
) -> int:
    existing = get_project(conn, name)
    if existing:
        raise ValueError(f"Project already exists: {name}")
    cur = conn.execute(
        """
        INSERT INTO projects(
            name, root_path, created_at, source_type, source_ref,
            authorized_by, authorized_at, license_detected, workspace_path, removed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
        """,
        (
            name, root_path, utc_now(), source_type, source_ref,
            authorized_by, authorized_at, license_detected, workspace_path,
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def update_repo_project_metadata(
    conn: sqlite3.Connection,
    project_id: int,
    *,
    source_ref: str | None = None,
    license_detected: str | None = None,
    workspace_path: str | None = None,
    root_path: str | None = None,
    commit_sha: str | None = None,
) -> None:
    # Only update fields explicitly provided; never clobber others.
    fields = []
    values: list[Any] = []
    mapping = {
        "source_ref": source_ref,
        "license_detected": license_detected,
        "workspace_path": workspace_path,
        "root_path": root_path,
    }
    for k, v in mapping.items():
        if v is not None:
            fields.append(f"{k} = ?")
            values.append(v)
    if not fields:
        return
    values.append(project_id)
    conn.execute(f"UPDATE projects SET {', '.join(fields)} WHERE id = ?", values)
    conn.commit()


def mark_project_removed(conn: sqlite3.Connection, project_id: int) -> None:
    conn.execute(
        "UPDATE projects SET removed_at = ? WHERE id = ?",
        (utc_now(), project_id),
    )
    conn.commit()


def record_repo_snapshot(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    commit_sha: str,
    ref: str | None,
    origin_url_redacted: str,
    depth: int | None,
    submodules_skipped: int = 0,
    lfs_pointers: int = 0,
    scan_id: int | None = None,
) -> int:
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO repo_snapshots(
            project_id, commit_sha, ref, fetched_at, origin_url_redacted,
            depth, submodules_skipped, lfs_pointers, scan_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            project_id, commit_sha, ref, utc_now(), origin_url_redacted,
            depth, submodules_skipped, lfs_pointers, scan_id,
        ),
    )
    if cur.lastrowid:
        conn.commit()
        return int(cur.lastrowid)
    row = conn.execute(
        "SELECT id FROM repo_snapshots WHERE project_id = ? AND commit_sha = ?",
        (project_id, commit_sha),
    ).fetchone()
    conn.commit()
    return int(row["id"])


def link_snapshot_scan(conn: sqlite3.Connection, snapshot_id: int, scan_id: int) -> None:
    conn.execute("UPDATE repo_snapshots SET scan_id = ? WHERE id = ?", (scan_id, snapshot_id))
    conn.commit()


def get_latest_snapshot(conn: sqlite3.Connection, project_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM repo_snapshots WHERE project_id = ? ORDER BY id DESC LIMIT 1",
        (project_id,),
    ).fetchone()


def get_latest_scan(conn: sqlite3.Connection, project_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM scans WHERE project_id = ? ORDER BY id DESC LIMIT 1",
        (project_id,),
    ).fetchone()


def record_precheck_finding(
    conn: sqlite3.Connection,
    *,
    snapshot_id: int,
    kind: str,
    path: str,
    detail: str,
    severity: int,
) -> None:
    conn.execute(
        """
        INSERT INTO precheck_findings(snapshot_id, kind, path, detail, severity)
        VALUES (?, ?, ?, ?, ?)
        """,
        (snapshot_id, kind, path, detail, severity),
    )
    conn.commit()


def list_precheck_findings(conn: sqlite3.Connection, snapshot_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM precheck_findings WHERE snapshot_id = ? ORDER BY kind, path, id",
        (snapshot_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def list_repo_projects(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT p.*, 
               (SELECT commit_sha FROM repo_snapshots rs WHERE rs.project_id = p.id ORDER BY rs.id DESC LIMIT 1) AS last_commit,
               (SELECT MAX(id) FROM scans s WHERE s.project_id = p.id AND s.status='completed') AS last_scan_id
        FROM projects p
        WHERE p.source_type IN ('git','archive')
        ORDER BY p.name
        """
    ).fetchall()
    return [dict(r) for r in rows]
