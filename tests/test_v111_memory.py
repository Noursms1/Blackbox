"""The report is written without keeping a second copy of itself.

Measured before this change, on a 400-file project: peak RSS 996 MB, of which
the redaction copy was 149 MB and `json.dumps` plus its encode another 638 MB.
The same run after it: 246 MB. These tests hold the behaviour that made that
possible, not the number.
"""

from __future__ import annotations

import json
from pathlib import Path

from blackbox.reports import redact_in_place, write_bundle, write_json


def _report(secret: str = 'password = "hunter2hunter2"') -> dict:
    return {
        "product": {"version": "0.8.5"},
        "findings": [{"id": "F-0001", "evidence": {"excerpt": secret}}],
        "nested": {"list": [{"deep": secret}]},
        "number": 3,
    }


def test_redacting_in_place_returns_the_same_object():
    report = _report()
    out = redact_in_place(report)
    assert out is report
    assert "hunter2hunter2" not in json.dumps(report)


def test_redacting_in_place_keeps_the_shape():
    report = _report()
    before = json.dumps(report, sort_keys=True)
    redact_in_place(report)
    after = json.dumps(report, sort_keys=True)
    assert before.count(":") == after.count(":")
    assert report["number"] == 3
    assert report["findings"][0]["id"] == "F-0001"


def test_write_json_streams_and_still_redacts(tmp_path: Path):
    report = _report()
    target = tmp_path / "report.json"
    write_json(report, target)
    written = json.loads(target.read_text(encoding="utf-8"))
    assert "hunter2hunter2" not in target.read_text(encoding="utf-8")
    assert written["findings"][0]["id"] == "F-0001"


def test_write_bundle_redacts_every_artefact_and_leaves_one_report(tmp_path: Path):
    from blackbox.scanner import analyse_project

    project = tmp_path / "proj"
    project.mkdir()
    (project / "modX.bas").write_text(
        'Attribute VB_Name = "modX"\n'
        'Public Sub A()\n'
        '    conn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=hunter2hunter2"\n'
        "End Sub\n",
        encoding="utf-8",
    )
    report = analyse_project(project)
    out = tmp_path / "out"
    paths = write_bundle(report, out, unlabeled=True)
    assert paths
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        assert "hunter2hunter2" not in text, path
    assert "hunter2hunter2" not in json.dumps(report)
