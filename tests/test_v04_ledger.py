from __future__ import annotations

import csv
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.ledger.engine import reconcile_scan_ledger
from blackbox.ledger.fingerprint import compute_fingerprint
from blackbox.ledger.mapping import COMPATIBILITY_TITLE_MAP, SECRET_PATTERN
from blackbox.ledger.reasons import ReasonCode
from blackbox.ledger.state import ALLOWED, ALL_STATES, UpdateStatus, validate_manual_transition, TransitionError
from blackbox.ledger.store import list_items, set_item_status, drift_items
from blackbox.scan import scan_project

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "legacy_sample"


def run_bb(args, *, home: Path, cwd: Path | None = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["BLACKBOX_HOME"] = str(home)
    env.pop("BLACKBOX_ACTOR", None)
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing if existing else "")
    cmd = [sys.executable, "-m", "blackbox", *args]
    return subprocess.run(cmd, cwd=str(cwd or REPO_ROOT), env=env, capture_output=True, text=True)


def test_t1_migration_v1_to_v2_preserves_data(tmp_path: Path):
    db = tmp_path / "bb.db"
    conn = storage.open_db(db)
    # simulate v1-only db: create by manually inserting data after v1 schema exists
    project_id = storage.get_or_create_project(conn, "p", "/tmp/p")
    scan_id = storage.create_scan(conn, project_id, "/tmp/p", 100)
    storage.complete_scan(conn, scan_id, total_files=1, analysed_files=1, skipped_files=0,
                          removed_files=0, dependencies_count=1, evidence_count=1)
    conn.execute(
        """INSERT INTO files(project_id,path,sha256,size_bytes,extension,language,category,legacy,binary,maturity,status,first_seen_scan_id,last_seen_scan_id,last_analyzed_scan_id)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (project_id, "a.asp", "h", 1, ".asp", "Classic ASP", "source", 1, 0, "legacy", "active", scan_id, scan_id, scan_id),
    )
    conn.commit()
    conn.close()

    # reopen (should apply v2 idempotently)
    conn2 = storage.open_db(db)
    row = conn2.execute("SELECT * FROM scans WHERE id=?", (scan_id,)).fetchone()
    assert row["ledger_status"] == "pending"
    files = conn2.execute("SELECT * FROM files").fetchall()
    assert len(files) == 1
    # tables exist
    conn2.execute("SELECT COUNT(*) FROM update_items").fetchone()
    conn2.execute("SELECT COUNT(*) FROM audit_log").fetchone()
    # idempotent reopen
    conn2.close()
    conn3 = storage.open_db(db)
    conn3.execute("SELECT COUNT(*) FROM update_items").fetchone()
    conn3.close()


def test_t2_fingerprint_stability():
    fp1 = compute_fingerprint("COM-ACTIVEX", "Main.frm", 'Set Connection = CreateObject("ADODB.Connection")')
    fp2 = compute_fingerprint("COM-ACTIVEX", "Main.frm", 'Set Connection = CreateObject("ADODB.Connection")')
    assert fp1 == fp2
    # line change does not affect fingerprint (line not included)
    fp3 = compute_fingerprint("COM-ACTIVEX", "Main.frm", 'Set Connection = CreateObject("ADODB.Connection")')
    assert fp1 == fp3
    # different semantic excerpt => different fingerprint
    fp4 = compute_fingerprint("COM-ACTIVEX", "Main.frm", 'Set Other = CreateObject("Scripting.FileSystemObject")')
    assert fp1 != fp4
    # path normalization
    assert compute_fingerprint("X", "a\\b.frm", "x") == compute_fingerprint("X", "a/b.frm", "x")


def test_t3_mapping_table_covers_required_cases():
    required = {
        "Classic ADO database access",
        "COM or ActiveX dependency",
        "Visual Basic 6 runtime dependency",
        "Borland Database Engine dependency",
        "Explicit 32-bit assumption",
        "Legacy character encoding",
        "Older .NET Framework target",
    }
    assert required.issubset(set(COMPATIBILITY_TITLE_MAP.keys()))
    assert COMPATIBILITY_TITLE_MAP["Classic ADO database access"] == ReasonCode.COM_ACTIVEX
    assert COMPATIBILITY_TITLE_MAP["Visual Basic 6 runtime dependency"] == ReasonCode.RT_EOL
    assert COMPATIBILITY_TITLE_MAP["Older .NET Framework target"] == ReasonCode.RT_EOL
    assert COMPATIBILITY_TITLE_MAP["Borland Database Engine dependency"] == ReasonCode.DEP_OBSOLETE
    # secret regex
    assert SECRET_PATTERN.search('password = "abc"')
    assert SECRET_PATTERN.search('api_key=xyz')


def test_t4_first_scan_creates_detected_items(tmp_path: Path):
    db = tmp_path / "bb.db"
    res = scan_project(FIXTURE, project_name="legacy-sample", db=db)
    assert res["status"] == "completed"
    assert res["ledger_status"] == "completed"
    conn = storage.open_db(db)
    items = list_items(conn, project_name="legacy-sample")
    conn.close()
    assert len(items) >= 5
    assert all(i["status"] == "DETECTED" for i in items)
    assert all(i["first_seen_scan"] == res["scan_id"] for i in items)


def test_t5_second_scan_no_change_no_new_items(tmp_path: Path):
    db = tmp_path / "bb.db"
    r1 = scan_project(FIXTURE, project_name="legacy-sample", db=db)
    conn = storage.open_db(db)
    items1 = list_items(conn, project_name="legacy-sample")
    audits1 = conn.execute("SELECT COUNT(*) AS c FROM audit_log").fetchone()["c"]
    conn.close()

    r2 = scan_project(FIXTURE, project_name="legacy-sample", db=db)
    assert r2["analysed_files"] == 0
    assert r2["skipped_files"] == 7
    conn = storage.open_db(db)
    items2 = list_items(conn, project_name="legacy-sample")
    audits2 = conn.execute("SELECT COUNT(*) AS c FROM audit_log").fetchone()["c"]
    conn.close()
    assert len(items2) == len(items1)
    # No new ledger items and no unnecessary transitions; allow 0 audit events on no-change rescan.
    assert audits2 == audits1
    assert r2["ledger_new"] == 0
    assert r2["ledger_reopened"] == 0
    assert r2["ledger_recheck"] == 0


def test_t6_file_removed_marks_file_removed(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir()
    # minimal asp file with COM/ADO pattern
    (project / "app.asp").write_text(
        'Set cn = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")
    db = tmp_path / "bb.db"
    scan_project(project, project_name="p", db=db)
    # remove file
    (project / "app.asp").unlink()
    scan_project(project, project_name="p", db=db)
    conn = storage.open_db(db)
    items = list_items(conn, project_name="p")
    conn.close()
    assert items
    assert all(i["status"] == "FILE_REMOVED" for i in items)


def test_t7_removed_file_returns_reopened(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.asp").write_text(
        'Set cn = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")
    db = tmp_path / "bb.db"
    scan_project(project, project_name="p", db=db)
    (project / "app.asp").unlink()
    scan_project(project, project_name="p", db=db)
    # restore
    (project / "app.asp").write_text(
        'Set cn = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")
    scan_project(project, project_name="p", db=db)
    conn = storage.open_db(db)
    items = list_items(conn, project_name="p")
    audits = conn.execute("SELECT action, from_value, to_value FROM audit_log ORDER BY id").fetchall()
    conn.close()
    assert any(i["status"] == "DETECTED" for i in items)
    assert any(a["action"] == "reopened" for a in audits)


def test_t8_changed_sha_same_fingerprint_needs_recheck(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir()
    # file with 32-bit and encoding markers
    (project / "settings.ini").write_text("[app]\nPlatform=Win32\nEncoding=CP1256\n", encoding="utf-8")
    db = tmp_path / "bb.db"
    scan_project(project, project_name="p", db=db)
    # change sha but keep same finding lines
    (project / "settings.ini").write_text("[app]\n; changed comment\nPlatform=Win32\nEncoding=CP1256\n", encoding="utf-8")
    res = scan_project(project, project_name="p", db=db)
    conn = storage.open_db(db)
    items = list_items(conn, project_name="p")
    conn.close()
    # same fingerprints should become NEEDS_RECHECK
    assert len(items) >= 2
    assert all(i["status"] == "NEEDS_RECHECK" for i in items)
    assert res["ledger_recheck"] >= 1


def test_t9_pattern_disappears_resolved_externally(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.asp").write_text(
        'Set cn = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")
    db = tmp_path / "bb.db"
    scan_project(project, project_name="p", db=db)
    # remove pattern but keep file
    (project / "app.asp").write_text("Response.Write(\"ok\")\n", encoding="utf-8")
    scan_project(project, project_name="p", db=db)
    conn = storage.open_db(db)
    items = list_items(conn, project_name="p")
    conn.close()
    assert items
    assert all(i["status"] == "RESOLVED_EXTERNALLY" for i in items)


def test_t10_invalid_transition_rejected(tmp_path: Path):
    db = tmp_path / "bb.db"
    scan_project(FIXTURE, project_name="legacy-sample", db=db)
    conn = storage.open_db(db)
    items = list_items(conn, project_name="legacy-sample")
    item_id = items[0]["id"]
    conn.close()
    with pytest.raises(TransitionError) as e:
        conn2 = storage.open_db(db)
        try:
            set_item_status(conn2, item_id=item_id, to_status="APPROVED", owner=None, note=None,
                            actor_explicit="nour", now="2026-01-01T00:00:00Z")
        finally:
            conn2.close()
    assert e.value.code == 4


def test_t11_approved_requires_explicit_actor(tmp_path: Path):
    db = tmp_path / "bb.db"
    scan_project(FIXTURE, project_name="legacy-sample", db=db)
    conn = storage.open_db(db)
    items = list_items(conn, project_name="legacy-sample")
    item_id = items[0]["id"]
    # Move to a state where APPROVED is allowed by table? actually no state allows -> APPROVED except VERIFIED.
    # So test the guard directly.
    with pytest.raises(TransitionError) as e:
        validate_manual_transition("VERIFIED", "APPROVED", note=None, actor_explicit=False)
    assert e.value.code == 4
    assert "explicit --actor" in str(e.value)
    conn.close()


def test_t12_wont_change_requires_note(tmp_path: Path):
    db = tmp_path / "bb.db"
    scan_project(FIXTURE, project_name="legacy-sample", db=db)
    conn = storage.open_db(db)
    items = list_items(conn, project_name="legacy-sample")
    item_id = items[0]["id"]
    with pytest.raises(TransitionError) as e:
        set_item_status(conn, item_id=item_id, to_status="WONT_CHANGE", owner=None, note=None,
                        actor_explicit="nour", now="2026-01-01T00:00:00Z")
    assert e.value.code == 4
    conn.close()


def test_t13_drift_report_categories(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.asp").write_text('Set cn = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")
    db = tmp_path / "bb.db"
    r1 = scan_project(project, project_name="p", db=db)
    (project / "app.asp").write_text("Response.Write(\"ok\")\n", encoding="utf-8")
    r2 = scan_project(project, project_name="p", db=db)
    conn = storage.open_db(db)
    drift = drift_items(conn, project_name="p", since_scan=r1["scan_id"], until_scan=r2["scan_id"])
    conn.close()
    for key in ["new", "reopened", "recheck", "resolved", "removed", "unchanged_count"]:
        assert key in drift
    assert isinstance(drift["resolved"], list) or isinstance(drift["removed"], list)


def test_t14_csv_export_columns_and_redaction(tmp_path: Path):
    db = tmp_path / "bb.db"
    scan_project(FIXTURE, project_name="legacy-sample", db=db)
    # run export via CLI
    home = tmp_path / "home"
    home.mkdir()
    # copy db to home default
    env_db = home / "blackbox.db"
    import shutil
    shutil.copy(db, env_db)
    out = tmp_path / "ledger.csv"
    res = run_bb(["ledger", "export", "--project", "legacy-sample", "--format", "csv", "--out", str(out), "--db", str(db)], home=home)
    assert res.returncode == 0, res.stderr + res.stdout
    content = out.read_bytes()
    # utf-8-sig BOM
    assert content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(out.open("r", encoding="utf-8-sig")))
    assert rows
    # The last three columns are the provenance contract's carriers: the id of the
    # measurement the row rests on, the state it resolves to, and - because a
    # ledger scan records neither the engine commit nor the tree manifest - the
    # reason the row is unverified rather than measured.
    expected = ["id","project","file_path","reason_code","title","severity","exposure","centrality","confidence","priority_score","status","owner","first_seen_scan","last_seen_scan","last_line","last_excerpt","identity_scheme","identity_shape","identity_status","identity_occurrences","provenance_id","provenance_state","provenance_reason","provenance_tree_commit","provenance_tree_dirty","provenance_engine_version","provenance_engine_commit","provenance_tree_manifest_sha256"]
    assert list(rows[0].keys()) == expected
    # no raw secrets
    text = out.read_text(encoding="utf-8-sig")
    assert "P@ssw0rd" not in text
    assert "abc123" not in text


def test_t15_sarif_structure(tmp_path: Path):
    db = tmp_path / "bb.db"
    scan_project(FIXTURE, project_name="legacy-sample", db=db)
    out = tmp_path / "ledger.sarif"
    home = tmp_path / "home"
    home.mkdir()
    res = run_bb(["ledger", "export", "--project", "legacy-sample", "--format", "sarif", "--out", str(out), "--db", str(db)], home=home)
    assert res.returncode == 0, res.stderr + res.stdout
    sarif = json.loads(out.read_text())
    assert sarif["version"] == "2.1.0"
    assert sarif["$schema"] == "https://json.schemastore.org/sarif-2.1.0.json"
    run = sarif["runs"][0]
    assert run["tool"]["driver"]["name"] == "BLACKBOX"
    assert isinstance(run["results"], list)
    # excludes CLOSED/FILE_REMOVED by default (none here, but structure ok)
    for r in run["results"]:
        assert r["partialFingerprints"]["blackboxFingerprint/v1"]
        assert r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        assert r["level"] in {"error", "warning", "note"}


def test_t16_legacy_command_does_not_write_db(tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    out = tmp_path / "out"
    res = run_bb([str(FIXTURE), "--out", str(out), "--unlabeled"], home=home)
    assert res.returncode == 0, res.stderr + res.stdout
    assert not (home / "blackbox.db").exists()


def test_rollback_keeps_core_scan_and_no_partial_ledger(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.asp").write_text('Set cn = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")
    db = tmp_path / "bb.db"

    # Successful core+ledger scan
    r1 = scan_project(project, project_name="p", db=db)
    assert r1["ledger_status"] == "completed"

    # Add new file to force new ledger writes on next scan
    (project / "a_new.asp").write_text('Set cn2 = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")

    # Inject failure during scan_project by monkeypatching reconcile_scan_ledger
    import blackbox.scan as scan_mod
    real = scan_mod.reconcile_scan_ledger

    def boom(*args, **kwargs):
        kwargs["fail_after_first_write"] = True
        return real(*args, **kwargs)

    scan_mod.reconcile_scan_ledger = boom
    try:
        r2 = scan_project(project, project_name="p", db=db)
    finally:
        scan_mod.reconcile_scan_ledger = real

    # Core scan completed, ledger failed
    assert r2["status"] == "completed"
    assert r2["ledger_status"] == "failed"

    conn = storage.open_db(db)
    # Core scan data exists
    scan2 = conn.execute("SELECT * FROM scans WHERE id=?", (r2["scan_id"],)).fetchone()
    assert scan2["status"] == "completed"
    assert scan2["ledger_status"] == "failed"
    assert scan2["ledger_error"]
    files = conn.execute("SELECT * FROM files WHERE project_id=? AND status='active'", (r2["project_id"],)).fetchall()
    assert len(files) == 2
    deps = storage.count_project_dependencies(conn, r2["project_id"])
    ev = storage.count_project_evidence(conn, r2["project_id"])
    # core scan counts are intact (match stored scan record)
    assert deps == int(scan2["dependencies_count"])
    assert ev == int(scan2["evidence_count"])
    # checkpoint is cleaned on completed scans by v0.3 design; core data remains intact.
    # No partial ledger/audit from failed attempt for scan2
    items_scan2 = conn.execute("SELECT COUNT(*) AS c FROM update_items WHERE last_seen_scan=? AND first_seen_scan=?", (r2["scan_id"], r2["scan_id"])).fetchone()["c"]
    # items created in scan1 still exist; scan2 should not have created partial new ones
    # (all existing were from scan1)
    items_from_scan2 = conn.execute("SELECT COUNT(*) AS c FROM update_items WHERE first_seen_scan=?", (r2["scan_id"],)).fetchone()["c"]
    assert items_from_scan2 == 0
    audits_scan2 = conn.execute("SELECT COUNT(*) AS c FROM audit_log WHERE scan_id=?", (r2["scan_id"],)).fetchone()["c"]
    assert audits_scan2 == 0
    conn.close()

    # Rerun reconciliation without injection (normal scan)
    r3 = scan_project(project, project_name="p", db=db)
    assert r3["ledger_status"] == "completed"
    conn = storage.open_db(db)
    items = list_items(conn, project_name="p")
    # no duplicates (fingerprint unique)
    fps = [i["fingerprint"] for i in items]
    assert len(fps) == len(set(fps))
    # scan2 ledger status should remain failed (it was that scan's attempt) - scan3 is new scan
    scan2b = conn.execute("SELECT ledger_status FROM scans WHERE id=?", (r2["scan_id"],)).fetchone()
    assert scan2b["ledger_status"] == "failed"
    scan3 = conn.execute("SELECT ledger_status, ledger_error FROM scans WHERE id=?", (r3["scan_id"],)).fetchone()
    assert scan3["ledger_status"] == "completed"
    assert scan3["ledger_error"] is None
    conn.close()


def test_resume_after_ledger_failure_retries(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.asp").write_text('Set cn = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")
    db = tmp_path / "bb.db"
    scan_project(project, project_name="p", db=db)

    # Add a new file so next reconciliation has a new item+audit to write.
    (project / "a_new.asp").write_text('Set cn2 = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")

    # force ledger failure on next scan
    import blackbox.scan as scan_mod
    real = scan_mod.reconcile_scan_ledger
    def boom(*args, **kwargs):
        kwargs["fail_after_first_write"] = True
        return real(*args, **kwargs)
    scan_mod.reconcile_scan_ledger = boom
    try:
        r2 = scan_project(project, project_name="p", db=db)
    finally:
        scan_mod.reconcile_scan_ledger = real
    assert r2["ledger_status"] == "failed"

    # resume should retry reconciliation safely (no incomplete core scan)
    r3 = scan_project(project, project_name="p", db=db, resume=True)
    assert r3["ledger_status"] == "completed"
    conn = storage.open_db(db)
    items = list_items(conn, project_name="p")
    fps = [i["fingerprint"] for i in items]
    assert len(fps) == len(set(fps))
    conn.close()


def test_golden_ledger_json(tmp_path: Path, monkeypatch):
    # A fixed engine commit keeps the golden from pinning whatever commit the
    # checkout happens to sit on, while still exercising the recorded path.
    monkeypatch.setenv("BLACKBOX_ENGINE_COMMIT", "0123456789abcdef0123456789abcdef01234567")
    db = tmp_path / "bb.db"
    scan_project(FIXTURE, project_name="legacy-sample", db=db)
    out = tmp_path / "ledger_list.json"
    # export via library with injected clock
    conn = storage.open_db(db)
    items = list_items(conn, project_name="legacy-sample")
    conn.close()
    from blackbox.ledger.export import export_json
    export_json(items, project="legacy-sample", out=out, exported_at="2026-01-01T00:00:00Z", filters={"project": "legacy-sample"})
    got = json.loads(out.read_text())
    expected = json.loads((REPO_ROOT / "tests/golden/ledger_list.json").read_text())
    # The build version is a property of the release, not of the ledger: pinning
    # it here made the golden fail on every version bump while proving nothing.
    assert got.get("blackbox_version") and expected.get("blackbox_version")
    got.pop("blackbox_version")
    expected.pop("blackbox_version")
    # The fixture's tree commit and dirty state are properties of the checkout the
    # test runs in, not of the ledger: a golden that pinned them would fail on
    # every commit and for anyone with an edit in progress. The engine version and
    # commit (pinned above) and the tree manifest stay in the comparison.
    for document in (got, expected):
        for item in document["items"]:
            item.pop("provenance_tree_dirty", None)
            item.pop("provenance_tree_commit", None)
    assert got == expected


def test_golden_ledger_sarif(tmp_path: Path, monkeypatch):
    # A fixed engine commit keeps the golden from pinning whatever commit the
    # checkout happens to sit on, while still exercising the recorded path.
    monkeypatch.setenv("BLACKBOX_ENGINE_COMMIT", "0123456789abcdef0123456789abcdef01234567")
    db = tmp_path / "bb.db"
    scan_project(FIXTURE, project_name="legacy-sample", db=db)
    out = tmp_path / "ledger.sarif"
    conn = storage.open_db(db)
    items = list_items(conn, project_name="legacy-sample")
    conn.close()
    from blackbox.ledger.export import export_sarif
    export_sarif(items, project="legacy-sample", out=out)
    got = json.loads(out.read_text())
    expected = json.loads((REPO_ROOT / "tests/golden/ledger.sarif").read_text())
    assert got == expected


def test_ledger_status_failed_then_completed(tmp_path: Path):
    """Failure before commit: ledger_status failed, then rerun completes."""
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.asp").write_text('Set cn = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")
    db = tmp_path / "bb.db"
    scan_project(project, project_name="p", db=db)

    # Add a new file so next reconciliation has a new item+audit to write.
    (project / "a_new.asp").write_text('Set cn2 = Server.CreateObject("ADODB.Connection")\n', encoding="utf-8")

    import blackbox.scan as scan_mod
    real = scan_mod.reconcile_scan_ledger
    def boom(*args, **kwargs):
        kwargs["fail_after_first_write"] = True
        return real(*args, **kwargs)
    scan_mod.reconcile_scan_ledger = boom
    try:
        r2 = scan_project(project, project_name="p", db=db)
    finally:
        scan_mod.reconcile_scan_ledger = real

    conn = storage.open_db(db)
    scan2 = conn.execute("SELECT ledger_status, ledger_error FROM scans WHERE id=?", (r2["scan_id"],)).fetchone()
    assert scan2["ledger_status"] == "failed"
    assert scan2["ledger_error"]
    assert "RuntimeError" in scan2["ledger_error"] or "failed" in scan2["ledger_error"].lower()
    # no raw traceback
    assert "Traceback" not in (scan2["ledger_error"] or "")
    conn.close()

    # rerun reconciliation (normal scan creates new scan) -> completed
    r3 = scan_project(project, project_name="p", db=db)
    assert r3["ledger_status"] == "completed"
    conn = storage.open_db(db)
    scan3 = conn.execute("SELECT ledger_status, ledger_error FROM scans WHERE id=?", (r3["scan_id"],)).fetchone()
    assert scan3["ledger_status"] == "completed"
    assert scan3["ledger_error"] is None
    conn.close()
