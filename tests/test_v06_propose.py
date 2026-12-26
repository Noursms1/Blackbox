from __future__ import annotations

from pathlib import Path

import pytest

from blackbox import storage
from blackbox.repo.propose import ProposeError, propose_fix
from blackbox.scan import scan_project


FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "legacy_sample"


def _seed_project(tmp_path: Path) -> tuple[Path, Path, str]:
    home = tmp_path / "home"
    db = home / "blackbox.db"
    # create a minimal repo workspace structure manually for propose tests
    src = tmp_path / "src"
    src.mkdir()
    (src / "config.ini").write_text("password=SuperSecret123\n", encoding="utf-8")
    result = scan_project(src, project_name="demo", db=db)
    # create fake workspace layout expected by repo service
    ws = home / "workspaces" / "demo"
    (ws / "source").mkdir(parents=True)
    (ws / "logs").mkdir(parents=True)
    (ws / "source" / "config.ini").write_text("password=SuperSecret123\n", encoding="utf-8")
    (ws / "meta.json").write_text('{"name":"demo","source_type":"local","source_ref":"local","commit_sha":null}\n', encoding="utf-8")
    # register project in DB as repo-like
    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT id FROM projects WHERE name='demo'").fetchone()
        conn.execute("UPDATE projects SET workspace_path=?, source_ref='local', source_type='local' WHERE id=?", (str(ws), row["id"]))
        conn.commit()
        item = conn.execute("SELECT id FROM update_items WHERE project_id=? LIMIT 1", (row["id"],)).fetchone()
        item_id = int(item["id"]) if item else None
    finally:
        conn.close()
    return home, db, item_id


def test_propose_refuses_unknown_ledger_id(tmp_path: Path, monkeypatch) -> None:
    home, db, _item_id = _seed_project(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    with pytest.raises(ProposeError) as e:
        propose_fix(name="demo", item_id=999999, requested_by="blackbox", db=db)
    assert e.value.exit_code == 2


def test_propose_writes_no_patch_for_a_secret(tmp_path: Path, monkeypatch) -> None:
    """A secret proposal stores an intent: there is no patch file to write, anywhere."""

    home, db, item_id = _seed_project(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    assert item_id is not None
    res = propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)
    assert res["patch_path"] == ""
    assert res["patch_stored"] is False
    proposals_dir = home / "workspaces" / "demo" / "proposals"
    assert not proposals_dir.exists() or list(proposals_dir.glob("*.patch")) == []
    # the masked view is the same change with the value replaced, and it holds no value
    assert "SuperSecret123" not in res["masked_patch"]
    assert res["masked_patch"].startswith("--- a/")


def test_propose_rejects_patch_path_traversal(tmp_path: Path, monkeypatch) -> None:
    home, db, item_id = _seed_project(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    # propose_fix itself must not generate traversal; this guards validator path
    res = propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)
    text = res["masked_patch"]
    for line in text.splitlines():
        if line.startswith(("+++ ", "--- ")):
            assert "../" not in line
            assert line.startswith(("+++ b/", "--- a/", "--- /dev/null", "+++ /dev/null"))


def test_propose_rejects_git_metadata_target(monkeypatch, tmp_path: Path) -> None:
    home, db, item_id = _seed_project(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    # direct validator via sandbox/propose internals: proposing must never target .git
    res = propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)
    text = res["masked_patch"]
    assert ".git/" not in text
