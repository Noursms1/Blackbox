"""The workspace layer, and the evidence it must not move.

The item's question is not "does a workspace have a name" but "what happens to
the baselines a customer already has". So the tests here are mostly one
comparison: build the state the engine produces today, adopt it, and show that
every row, every baseline id and every delta is what it was before the adoption.

The four assertions the series owes are the four tests named after them, and each
one would fail if adoption rewrote a single field.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from blackbox import storage, workspaces
from blackbox.baseline import Baseline, BaselineItem, _coverage_of, _tree_digest
from blackbox.delta import compare
from blackbox.fileoutcome import ANALYSED, FileOutcome
from blackbox.input_manifest import SCHEMA_VERSION

#: Every table the layer sits above. The dump below reads all of them, so a row
#: written anywhere in the engine's own schema shows up as a difference.
LEGACY_TABLES = (
    "projects",
    "scans",
    "files",
    "dependencies",
    "evidence",
    "scan_checkpoints",
    "update_items",
    "audit_log",
    "repo_snapshots",
    "precheck_findings",
    "proposals",
    "verifications",
    "applied_proposals",
)


def file_outcome(path: str, *, sha: str = "", outcome: str = ANALYSED) -> FileOutcome:
    return FileOutcome(
        path=path,
        sha256=sha or f"sha-of-{path}",
        language="Python",
        maturity="heuristic",
        outcome=outcome,
        reason="",
        partial=False,
        truncated=False,
    )


def item(shape: str, *, file: str = "app.py", line: int = 10, excerpt: str = "x = 1") -> BaselineItem:
    return BaselineItem(
        shape=shape,
        identifier=shape,
        reason_code="SEC-SECRET",
        title="Hardcoded value",
        severity="3",
        file=file,
        line=line,
        method="main",
        excerpt=excerpt,
    )


def snapshot(*, items: tuple[BaselineItem, ...], name: str, project: str = "legacy-proj") -> Baseline:
    outcomes = {entry.file: file_outcome(entry.file) for entry in items}
    if not outcomes:
        outcomes["app.py"] = file_outcome("app.py")
    return Baseline(
        project=project,
        source="tree",
        tree_digest=_tree_digest(outcomes),
        analyser={"digest": "analyser-A", "product": "0.8.7"},
        files=outcomes,
        items=list(items),
        coverage=_coverage_of(outcomes, items),
        limits={"run_complete": True, "excerpts": True, "severity_kind": "index"},
        source_kind="working_tree",
        # A record this code would write carries the contract version it was written
        # under; a helper that left it empty would build a shape the product never
        # produces and would be refused as `schema_version_missing`.
        schema_version=SCHEMA_VERSION,
        name=name,
    )


def write_baseline(path: Path, baseline: Baseline) -> Path:
    path.write_text(json.dumps(baseline.document(), indent=2), encoding="utf-8")
    return path


def legacy_engine_state(tmp_path: Path) -> tuple[sqlite3.Connection, dict[str, int]]:
    """A database with the rows a real install has, written by the engine's own API."""

    conn = storage.open_db(tmp_path / "blackbox.db")
    project_id = storage.get_or_create_project(conn, "legacy-proj", "/srv/legacy")
    scan_id = storage.create_scan(conn, project_id, "/srv/legacy", 100, commit_sha="abc1234")
    conn.execute(
        "INSERT INTO files(project_id, path, sha256, size_bytes, extension, language, category,"
        " legacy, binary, maturity, status, first_seen_scan_id, last_seen_scan_id, last_analyzed_scan_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)",
        (project_id, "app.py", "sha-of-app.py", 42, ".py", "Python", "code", 0, 0, "heuristic",
         scan_id, scan_id, scan_id),
    )
    file_id = int(conn.execute("SELECT id FROM files WHERE project_id = ? AND path = 'app.py'",
                               (project_id,)).fetchone()["id"])
    conn.execute(
        "INSERT INTO dependencies(project_id, file_id, scan_id, source, target, dependency_type,"
        " language, confidence, evidence_file, evidence_line, evidence_excerpt, evidence_method)"
        " VALUES (?, ?, ?, 'app.py', 'os', 'import', 'Python', 1.0, 'app.py', 1, 'import os', 'ast')",
        (project_id, file_id, scan_id),
    )
    conn.execute(
        "INSERT INTO evidence(project_id, file_id, scan_id, kind, evidence_key, source_file, line,"
        " excerpt, method, payload_json) VALUES (?, ?, ?, 'dependency', 'k1', 'app.py', 1,"
        " 'import os', 'ast', '{}')",
        (project_id, file_id, scan_id),
    )
    conn.execute(
        "INSERT INTO repo_snapshots(project_id, commit_sha, ref, fetched_at, origin_url_redacted,"
        " depth, submodules_skipped, lfs_pointers, scan_id) VALUES (?, 'abc1234', 'main',"
        " '2026-12-25T00:00:00+00:00', 'https://example.invalid/repo', 1, 0, 0, ?)",
        (project_id, scan_id),
    )
    conn.execute(
        "INSERT INTO audit_log(at, actor, action, target_type, target_id, from_value, to_value,"
        " detail, scan_id) VALUES ('2026-12-25T00:00:00+00:00', 'scan', 'scan.completed', 'scan',"
        " ?, NULL, NULL, '{}', ?)",
        (scan_id, scan_id),
    )
    conn.commit()
    return conn, {"project_id": project_id, "scan_id": scan_id, "file_id": file_id}


def dump(conn: sqlite3.Connection) -> dict[str, list[dict]]:
    """Every row of every engine table, in a stable order, as plain values."""

    out: dict[str, list[dict]] = {}
    for table in LEGACY_TABLES:
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
        out[table] = [dict(row) for row in rows]
    return out


# --------------------------------------------------------------------------- #
# the migration sits above the engine
# --------------------------------------------------------------------------- #

def test_the_workspace_migration_alters_nothing_above_it():
    sql = dict(storage.MIGRATIONS)[7]
    statements = [
        line.strip().upper()
        for line in sql.splitlines()
        if line.strip() and not line.strip().startswith("--")
    ]
    assert not [s for s in statements if s.startswith(("ALTER", "DROP", "DELETE", "UPDATE"))]
    assert any(s.startswith("CREATE TABLE IF NOT EXISTS") for s in statements)


def test_the_new_tables_exist_and_a_system_has_one_workspace_column(tmp_path: Path):
    conn = storage.open_db(tmp_path / "bb.db")
    try:
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert {"principals", "workspaces", "workspace_aliases", "memberships", "systems",
                "system_aliases", "system_sources", "evidence_bindings"} <= tables
        columns = [row[1] for row in conn.execute("PRAGMA table_info(systems)").fetchall()]
        assert columns.count("workspace_id") == 1
        assert conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == 15
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# the four assertions the series owes
# --------------------------------------------------------------------------- #

def test_adoption_changes_no_pre_existing_row_and_adds_only_its_own_audit_rows(tmp_path: Path):
    conn, ids = legacy_engine_state(tmp_path)
    try:
        before = dump(conn)
        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        system_id = workspaces.create_system(conn, workspace_id=workspace_id, label="Legacy", actor=actor)
        workspaces.adopt_project(conn, system_id=system_id, project_id=ids["project_id"], actor=actor)
        after = dump(conn)

        for table, rows in before.items():
            # Every row that existed is still there, in its place, field for field.
            assert after[table][: len(rows)] == rows, table
            if table == "audit_log":
                # The act is recorded, and only the act: one row per action, each
                # carrying the principal that took it.
                added = after[table][len(rows):]
                assert [row["action"] for row in added] == [
                    "workspace.created", "system.created", "evidence.adopted"
                ]
                assert all(str(row["actor"]).startswith("pr_") for row in added)
            else:
                assert len(after[table]) == len(rows), table
    finally:
        conn.close()


def test_adoption_leaves_both_baseline_ids_exactly_as_they_were(tmp_path: Path):
    conn, ids = legacy_engine_state(tmp_path)
    try:
        first = snapshot(items=(item("shape-a"), item("shape-b", line=20)), name="jan")
        second = snapshot(items=(item("shape-a"),), name="feb")
        first_path = write_baseline(tmp_path / "jan.json", first)
        second_path = write_baseline(tmp_path / "feb.json", second)
        ids_before = (first.id, second.id)

        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        system_id = workspaces.create_system(conn, workspace_id=workspace_id, label="Legacy", actor=actor)
        workspaces.adopt_baseline(conn, system_id=system_id, path=first_path, actor=actor)
        workspaces.adopt_baseline(conn, system_id=system_id, path=second_path, actor=actor)

        reloaded = [Baseline.load(json.loads(path.read_text(encoding="utf-8")))
                    for path in (first_path, second_path)]
        assert (reloaded[0].id, reloaded[1].id) == ids_before
    finally:
        conn.close()


def test_the_delta_between_two_adopted_baselines_is_what_it_was(tmp_path: Path):
    conn, ids = legacy_engine_state(tmp_path)
    try:
        first = snapshot(items=(item("shape-a"), item("shape-b", line=20)), name="jan")
        second = snapshot(items=(item("shape-a"),), name="feb")
        first_path = write_baseline(tmp_path / "jan.json", first)
        second_path = write_baseline(tmp_path / "feb.json", second)

        before = compare(first, second).document()
        before.pop("created_at")

        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        system_id = workspaces.create_system(conn, workspace_id=workspace_id, label="Legacy", actor=actor)
        workspaces.adopt_baseline(conn, system_id=system_id, path=first_path, actor=actor)
        workspaces.adopt_baseline(conn, system_id=system_id, path=second_path, actor=actor)

        after = compare(
            Baseline.load(json.loads(first_path.read_text(encoding="utf-8"))),
            Baseline.load(json.loads(second_path.read_text(encoding="utf-8"))),
        ).document()
        after.pop("created_at")
        assert after == before
        assert before["entries"], "a delta with no entries would prove nothing"
    finally:
        conn.close()


def test_every_legacy_project_is_either_adopted_or_named_unadopted(tmp_path: Path):
    conn, ids = legacy_engine_state(tmp_path)
    try:
        second_project = storage.get_or_create_project(conn, "legacy-other", "/srv/other")
        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        system_id = workspaces.create_system(conn, workspace_id=workspace_id, label="Legacy", actor=actor)

        workspaces.adopt_project(conn, system_id=system_id, project_id=ids["project_id"], actor=actor)
        unadopted = workspaces.unadopted_projects(conn)
        assert [row["project_id"] for row in unadopted] == [second_project]
        assert unadopted[0]["name"] == "legacy-other"

        other_system = workspaces.create_system(
            conn, workspace_id=workspace_id, label="Other", actor=actor
        )
        workspaces.adopt_project(conn, system_id=other_system, project_id=second_project, actor=actor)
        assert workspaces.unadopted_projects(conn) == []
        total = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        adopted = conn.execute("SELECT COUNT(*) FROM systems WHERE legacy_project_id IS NOT NULL").fetchone()[0]
        assert adopted == total == 2
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# adoption is an act: idempotent, exclusive, and refused when it is wrong
# --------------------------------------------------------------------------- #

def test_adopting_the_same_baseline_twice_writes_one_binding(tmp_path: Path):
    conn, _ = legacy_engine_state(tmp_path)
    try:
        baseline = snapshot(items=(item("shape-a"),), name="jan")
        path = write_baseline(tmp_path / "jan.json", baseline)
        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        system_id = workspaces.create_system(conn, workspace_id=workspace_id, label="Legacy", actor=actor)

        first = workspaces.adopt_baseline(conn, system_id=system_id, path=path, actor=actor)
        second = workspaces.adopt_baseline(conn, system_id=system_id, path=path, actor=actor)
        assert first["adopted"] is True
        assert second["adopted"] is False and second["already_adopted"] is True
        rows = conn.execute("SELECT COUNT(*) FROM evidence_bindings").fetchone()[0]
        assert rows == 1
        audits = conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action = 'evidence.adopted'"
        ).fetchone()[0]
        assert audits == 1
    finally:
        conn.close()


def test_one_baseline_cannot_be_bound_to_two_systems(tmp_path: Path):
    conn, _ = legacy_engine_state(tmp_path)
    try:
        baseline = snapshot(items=(item("shape-a"),), name="jan")
        path = write_baseline(tmp_path / "jan.json", baseline)
        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        first_system = workspaces.create_system(conn, workspace_id=workspace_id, label="One", actor=actor)
        second_system = workspaces.create_system(conn, workspace_id=workspace_id, label="Two", actor=actor)
        workspaces.adopt_baseline(conn, system_id=first_system, path=path, actor=actor)
        with pytest.raises(workspaces.WorkspaceRefused) as refused:
            workspaces.adopt_baseline(conn, system_id=second_system, path=path, actor=actor)
        assert refused.value.code == "evidence_already_bound"
        assert workspaces.system_evidence(conn, second_system)["total"] == 0
    finally:
        conn.close()


def test_a_baseline_edited_after_it_was_taken_is_not_adopted(tmp_path: Path):
    conn, _ = legacy_engine_state(tmp_path)
    try:
        document = snapshot(items=(item("shape-a"),), name="jan").document()
        document["items"][0]["line"] = 99
        path = tmp_path / "edited.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        system_id = workspaces.create_system(conn, workspace_id=workspace_id, label="Legacy", actor=actor)
        with pytest.raises(workspaces.WorkspaceRefused) as refused:
            workspaces.adopt_baseline(conn, system_id=system_id, path=path, actor=actor)
        assert refused.value.code == "baseline_unreadable"
        assert conn.execute("SELECT COUNT(*) FROM evidence_bindings").fetchone()[0] == 0
    finally:
        conn.close()


def test_a_report_is_bound_by_its_bytes_and_never_by_the_path_it_prints(tmp_path: Path):
    conn, _ = legacy_engine_state(tmp_path)
    try:
        report = tmp_path / "report.json"
        report.write_text(json.dumps({"analysis": {"project_path": "/srv/legacy"}}), encoding="utf-8")
        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        system_id = workspaces.create_system(conn, workspace_id=workspace_id, label="Legacy", actor=actor)
        bound = workspaces.adopt_artefact(conn, system_id=system_id, kind="report", path=report, actor=actor)
        row = conn.execute("SELECT evidence_id, location FROM evidence_bindings").fetchone()
        assert row["evidence_id"] == f"sha256:{bound['sha256']}"
        assert "/srv/legacy" not in row["evidence_id"]
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# identity survives a rename and a move
# --------------------------------------------------------------------------- #

def test_a_rename_keeps_the_system_id_and_the_old_label(tmp_path: Path):
    conn, _ = legacy_engine_state(tmp_path)
    try:
        baseline = snapshot(items=(item("shape-a"),), name="jan")
        path = write_baseline(tmp_path / "jan.json", baseline)
        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        system_id = workspaces.create_system(conn, workspace_id=workspace_id, label="Billing", actor=actor)
        workspaces.adopt_baseline(conn, system_id=system_id, path=path, actor=actor)

        renamed = workspaces.rename_system(conn, system_id=system_id, label="Billing (2019)", actor=actor)
        assert renamed["changed"] is True
        assert renamed["previous"] == "Billing"
        assert workspaces.get_system(conn, system_id)["id"] == system_id
        assert workspaces.system_labels(conn, system_id) == ["Billing", "Billing (2019)"]
        assert workspaces.system_evidence(conn, system_id)["total"] == 1
        assert Baseline.load(json.loads(path.read_text(encoding="utf-8"))).id == baseline.id
    finally:
        conn.close()


def test_a_move_keeps_the_source_history_and_opens_one_new_row(tmp_path: Path):
    conn, _ = legacy_engine_state(tmp_path)
    try:
        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        system_id = workspaces.create_system(conn, workspace_id=workspace_id, label="Billing", actor=actor)
        workspaces.add_source(conn, system_id=system_id, source_kind="working_tree",
                              location="/srv/billing", actor=actor)
        workspaces.move_source(conn, system_id=system_id, location="/srv/billing",
                               new_location="/srv/archive/billing", actor=actor)
        rows = workspaces.system_sources(conn, system_id)
        assert [row["location"] for row in rows] == ["/srv/billing", "/srv/archive/billing"]
        assert rows[0]["active_to"] is not None and rows[1]["active_to"] is None
        assert rows[1]["source_kind"] == "working_tree"
    finally:
        conn.close()


def test_a_source_that_is_already_active_is_refused(tmp_path: Path):
    conn, _ = legacy_engine_state(tmp_path)
    try:
        actor = workspaces.create_principal(conn, kind="user", display_name="operator")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=actor)
        system_id = workspaces.create_system(conn, workspace_id=workspace_id, label="Billing", actor=actor)
        workspaces.add_source(conn, system_id=system_id, source_kind="directory",
                              location="/srv/billing", actor=actor)
        with pytest.raises(workspaces.WorkspaceRefused) as refused:
            workspaces.add_source(conn, system_id=system_id, source_kind="directory",
                                  location="/srv/billing", actor=actor)
        assert refused.value.code == "source_already_active"
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# the three permissions, and the one invariant
# --------------------------------------------------------------------------- #

def test_a_viewer_cannot_run_or_administer_and_the_refusal_names_the_permission(tmp_path: Path):
    conn, _ = legacy_engine_state(tmp_path)
    try:
        admin = workspaces.create_principal(conn, kind="user", display_name="admin")
        viewer = workspaces.create_principal(conn, kind="user", display_name="reader")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=admin)
        workspaces.grant_role(conn, workspace_id=workspace_id, principal_id=viewer,
                              role="viewer", actor=admin)
        assert workspaces.permissions_of(conn, workspace_id, viewer) == {"read"}
        workspaces.require(conn, workspace_id, viewer, "read")
        for permission in ("run", "administer"):
            with pytest.raises(workspaces.WorkspaceRefused) as refused:
                workspaces.require(conn, workspace_id, viewer, permission)
            assert refused.value.code == "permission_denied"
        with pytest.raises(workspaces.WorkspaceRefused) as refused:
            workspaces.create_system(conn, workspace_id=workspace_id, label="X", actor=viewer)
        assert refused.value.code == "permission_denied"
    finally:
        conn.close()


def test_an_action_with_no_identity_is_refused_by_name(tmp_path: Path):
    conn, _ = legacy_engine_state(tmp_path)
    try:
        admin = workspaces.create_principal(conn, kind="user", display_name="admin")
        workspace_id = workspaces.create_workspace(conn, label="Client A", actor=admin)
        with pytest.raises(workspaces.WorkspaceRefused) as refused:
            workspaces.require(conn, workspace_id, "", "read")
        assert refused.value.code == "no_identity"
        with pytest.raises(workspaces.WorkspaceRefused) as refused:
            workspaces.create_system(conn, workspace_id=workspace_id, label="X", actor="")
        assert refused.value.code in ("no_identity", "unknown_principal")
    finally:
        conn.close()


def test_a_system_cannot_be_moved_between_workspaces(tmp_path: Path):
    conn, _ = legacy_engine_state(tmp_path)
    try:
        admin = workspaces.create_principal(conn, kind="user", display_name="admin")
        first = workspaces.create_workspace(conn, label="Client A", actor=admin)
        second = workspaces.create_workspace(conn, label="Client B", actor=admin)
        system_id = workspaces.create_system(conn, workspace_id=first, label="Billing", actor=admin)
        assert workspaces.workspace_systems(conn, second) == []
        assert [row["id"] for row in workspaces.workspace_systems(conn, first)] == [system_id]
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO systems(id, workspace_id, label, created_at, created_by)"
                         " VALUES ('sys_dup', ?, 'Billing', 'now', ?)", (first, admin))
            conn.execute("INSERT INTO systems(id, workspace_id, label, created_at, created_by)"
                         " VALUES ('sys_dup', ?, 'Billing', 'now', ?)", (second, admin))
    finally:
        conn.close()


def test_the_audit_log_is_written_through_one_insert_only_path():
    source = (Path(workspaces.__file__)).read_text(encoding="utf-8")
    assert source.count("INSERT INTO audit_log") == 1
    assert "UPDATE audit_log" not in source
    assert "DELETE FROM audit_log" not in source
