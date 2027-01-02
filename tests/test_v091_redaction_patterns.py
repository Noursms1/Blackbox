from __future__ import annotations

import json
from pathlib import Path

import pytest

import blackbox.scanner as scanner
from blackbox.ledger.export import export_csv, export_json, export_sarif
from blackbox.redact import redact_text
from blackbox.reports import write_bundle
from blackbox.scanner import analyse_project

PATTERNS = [
    (
        "connection string password",
        'gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=fake-fixture-credential"',
        "fake-fixture-credential",
    ),
    ("env assignment", "API_KEY=abcd1234secretvalue", "abcd1234secretvalue"),
    ("prefixed env assignment", "DB_PASSWORD=hunter2pass", "hunter2pass"),
    ("json style", '{"client_secret": "s3cr3tvalue"}', "s3cr3tvalue"),
    (
        "bearer token",
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc123",
        "eyJhbGciOiJIUzI1NiJ9",
    ),
    ("aws key id", "AKIAIOSFODNN7EXAMPLE", "AKIAIOSFODNN7EXAMPLE"),
    (
        "private key block",
        "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----",
        "MIIEowIBAAKCAQEA",
    ),
    (
        "base64 credential",
        "dXNlcjpwYXNzd29yZD1odW50ZXIy",
        "dXNlcjpwYXNzd29yZD1odW50ZXIy",
    ),
]

SAFE_TEXT = [
    "Password policy: 90 days",
    "VGhpcyBpcyBhIHBsYWluIHNlbnRlbmNlLg==",
    "Set rs = RunQuery(\"SELECT * FROM Products\")",
]

BAS = '''Attribute VB_Name = "modSecrets"
Option Explicit
Public Sub Load()
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=fake-fixture-credential"
    apiKey = "API_KEY=abcd1234secretvalue"
    header = "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc123"
    blob = "dXNlcjpwYXNzd29yZD1odW50ZXIy"
End Sub
'''


@pytest.mark.parametrize("label,text,secret", PATTERNS)
def test_each_pattern_is_redacted(label: str, text: str, secret: str):
    redacted = redact_text(text)
    assert secret not in redacted, label
    assert "[REDACTED" in redacted, label


@pytest.mark.parametrize("text", SAFE_TEXT)
def test_ordinary_text_is_left_alone(text: str):
    assert redact_text(text) == text


def test_every_written_artefact_is_redacted(tmp_path: Path):
    project = tmp_path / "proj"
    (project / "Modules").mkdir(parents=True)
    (project / "Modules" / "modSecrets.bas").write_text(BAS, encoding="utf-8")
    (project / "Inventory.vbp").write_text("Type=Exe\n", encoding="utf-8")

    report = analyse_project(project)
    written = write_bundle(report, tmp_path / "out", unlabeled=True)

    names = {path.name for path in written}
    assert names == {
        "report.json",
        "report.html",
        "files.csv",
        "dependencies.csv",
        "risks.csv",
        "dependency_graph.json",
        "dependency_graph.mmd",
        "call_graph.json",
        "evidence_index.json",
        "capability_gaps.json",
        "capability_gaps.md",
    }

    secrets = [secret for _, _, secret in PATTERNS]
    for path in written:
        content = path.read_text(encoding="utf-8", errors="ignore")
        for secret in secrets:
            assert secret not in content, f"{path.name} leaks {secret}"


def test_ledger_exports_are_redacted(tmp_path: Path):
    items = [
        {
            "id": 1,
            "path": "Modules/modDatabase.bas",
            "reason_code": "SEC-SECRET",
            "title": "Hardcoded secret",
            "severity": 5,
            "exposure": 2,
            "centrality": 1,
            "confidence": 1.0,
            "priority_score": 10.0,
            "status": "DETECTED",
            "owner": "",
            "first_seen_scan": 1,
            "last_seen_scan": 1,
            "last_line": 12,
            "last_excerpt": 'gConn.ConnectionString = "Password=fake-fixture-credential"',
        }
    ]

    out_json = tmp_path / "ledger.json"
    out_csv = tmp_path / "ledger.csv"
    out_sarif = tmp_path / "ledger.sarif"
    export_json(
        items,
        project="p",
        out=out_json,
        exported_at="2026-01-01T00:00:00Z",
    )
    export_csv(items, project="p", out=out_csv)
    export_sarif(items, project="p", out=out_sarif)

    for path in (out_json, out_csv, out_sarif):
        assert "fake-fixture-credential" not in path.read_text(encoding="utf-8")


def test_analysis_errors_are_redacted(tmp_path: Path, monkeypatch):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "broken.bas").write_text("Attribute VB_Name = \"x\"\n", encoding="utf-8")

    from blackbox.reader import Text

    def failing_read_text(path, budget=None):
        # A read that fails carries the failure, and the report must not carry
        # the credential that was in the message.
        return Text(
            "",
            'cannot read: Password=fake-fixture-credential in "Password=fake-fixture-credential"',
            False,
            0,
            0,
            budget or 0,
        )

    monkeypatch.setattr(scanner, "read_text_budgeted", failing_read_text)

    report = analyse_project(project)
    payload = json.dumps(report["unreadable_files"] + report["analysis_errors"])

    assert "fake-fixture-credential" not in payload
    assert "[REDACTED" in payload


def test_stored_error_text_is_redacted(tmp_path: Path):
    from blackbox import storage

    db = tmp_path / "bb.db"
    conn = storage.open_db(db)
    project_id = storage.get_or_create_project(conn, "p", "/tmp/p")
    scan_id = storage.create_scan(conn, project_id, "/tmp/p", 100)
    storage.set_scan_ledger_status(
        conn,
        scan_id,
        ledger_status="failed",
        ledger_error="ledger failed reading Password=fake-fixture-credential",
    )
    row = conn.execute("SELECT ledger_error FROM scans WHERE id=?", (scan_id,)).fetchone()
    conn.close()

    assert "fake-fixture-credential" not in row["ledger_error"]
    assert "[REDACTED]" in row["ledger_error"]
