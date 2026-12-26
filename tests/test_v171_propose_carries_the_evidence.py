"""A proposal carries what an approver needs: the files, the dependents, the plan.

`docs/REMEDIATION_POLICY.md` gives Approve one job - a named person accepts this exact
patch against this exact base - and an approval row can name only the patch digest and the
base. Everything else an approver would want to know has to live with the proposal, or the
approver is being asked to accept a diff. These tests hold the three parts: which files the
patch touches, what the analysis says depends on them, and how the change would be
verified, including that the verification does not run the project's tests.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.repo.propose import ProposeError, evidence_for, propose_fix
from blackbox.scan import scan_project


def _seed(home: Path) -> tuple[Path, Path, int]:
    db = home / "blackbox.db"
    ws = home / "workspaces" / "demo"
    src = ws / "source"
    src.mkdir(parents=True)
    (ws / "logs").mkdir(parents=True)
    (src / "config.ini").write_text("password=SuperSecret123\n", encoding="utf-8")
    # A real dependent, and one import that names no file in this project.
    (src / "app.py").write_text("import config\nimport requests\n", encoding="utf-8")
    (ws / "meta.json").write_text(
        '{"name":"demo","source_type":"local","source_ref":"local","commit_sha":"abc1234"}\n',
        encoding="utf-8",
    )
    scan_project(src, project_name="demo", db=db)
    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT id FROM projects WHERE name='demo'").fetchone()
        conn.execute(
            "UPDATE projects SET workspace_path=?, source_ref='local', source_type='local' WHERE id=?",
            (str(ws), row["id"]),
        )
        conn.commit()
        item = conn.execute(
            "SELECT id FROM update_items WHERE project_id=? AND reason_code='SEC-SECRET' LIMIT 1",
            (row["id"],),
        ).fetchone()
        item_id = int(item["id"])
    finally:
        conn.close()
    return ws, db, item_id


def test_a_proposal_carries_the_files_it_touches(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    res = propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)

    files = res["evidence"]["files"]
    assert [f["path"] for f in files] == ["config.ini"], files
    assert files[0]["in_the_source"] is True
    assert res["evidence"]["patch"]["sha256"] == res["sha256"]
    assert res["evidence"]["base"]["commit"] == "abc1234"
    assert res["evidence"]["base"]["source_kind"] == "directory"


def test_a_proposal_carries_what_depends_on_the_file(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    res = propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)

    dependents = res["evidence"]["dependents"]
    assert dependents["count"] == 1, dependents
    assert dependents["rows"][0]["path"] == "app.py"
    assert dependents["rows"][0]["names"] == "config"
    assert dependents["rows"][0]["dependency_type"]
    # `import requests` names no file in this project: counted, not silently resolved.
    assert dependents["rows_naming_no_file_in_this_project"] == 1, dependents
    assert "names no file in this project" in dependents["note"]
    assert "suffix" in dependents["rule"]


def test_a_proposal_carries_the_verification_plan(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    res = propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)

    plan = res["evidence"]["verification"]
    # The command names the proposal, because there is no patch file to name: this
    # proposal is an intent and verify materialises the patch from the file.
    assert plan["command"] == (
        f"blackbox repo verify --name demo --proposal {res['proposal_id']}"
    )
    assert plan["expects"]["result"] == "fixed"
    assert plan["expects"]["item"] == res["evidence"]["item"]["shape"]
    assert "delta.compare" in plan["compares"]
    assert "the project's tests" in plan["does_not"]
    assert "never authority" in plan["does_not"]


def test_the_evidence_is_stored_with_the_proposal(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    res = propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)

    conn = storage.open_db(db)
    try:
        row = conn.execute(
            "SELECT * FROM proposals WHERE id = ?", (res["proposal_id"],)
        ).fetchone()
        assert row is not None
        stored = json.loads(row["evidence_json"])
        assert stored == res["evidence"]
        assert evidence_for(conn, res["proposal_id"]) == res["evidence"]
    finally:
        conn.close()

    # The digest the approval will name is the digest of the patch this intent
    # materialises to, computed again here from the file it was made against.
    from blackbox import linkdigest
    from blackbox.repo import intent as intent_mod

    assert res["patch_path"] == ""
    assert stored["patch"]["stored"] is False
    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT * FROM proposals WHERE id = ?", (res["proposal_id"],)).fetchone()
        again = intent_mod.from_proposal(
            conn, proposal=row, source_root=ws / "source"
        )
    finally:
        conn.close()
    assert again.digest == res["sha256"]
    assert linkdigest.digest(again.patch_text.encode("utf-8")) == res["sha256"]
    assert stored["patch"]["sha256"] == res["sha256"]


def test_the_evidence_holds_no_secret(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    res = propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)

    patch_text = res["masked_patch"]
    evidence_text = json.dumps(res["evidence"], sort_keys=True)
    assert "SuperSecret123" not in patch_text
    assert "SuperSecret123" not in evidence_text
    # The finding is kept with its file: hiding the fact to hide the value is a second
    # failure, so the item is named even though its value is not.
    assert res["evidence"]["item"]["file"] == "config.ini"
    assert res["evidence"]["item"]["reason_code"] == "SEC-SECRET"
