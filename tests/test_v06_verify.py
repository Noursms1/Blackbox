from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.repo.verify import VerifyError, verify_patch
from blackbox.scan import scan_project


def _hash_tree(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted([x for x in root.rglob("*") if x.is_file()]):
        h.update(p.relative_to(root).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _seed(home: Path) -> tuple[Path, Path, int]:
    db = home / "blackbox.db"
    ws = home / "workspaces" / "demo"
    src = ws / "source"
    src.mkdir(parents=True)
    (ws / "logs").mkdir(parents=True)
    (src / "config.ini").write_text("password=SuperSecret123\n", encoding="utf-8")
    (ws / "meta.json").write_text('{"name":"demo","source_type":"local","source_ref":"local","commit_sha":"abc"}\n', encoding="utf-8")
    scan_project(src, project_name="demo", db=db)
    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT id FROM projects WHERE name='demo'").fetchone()
        conn.execute("UPDATE projects SET workspace_path=?, source_ref='local', source_type='local' WHERE id=?", (str(ws), row["id"]))
        conn.commit()
        item = conn.execute("SELECT id, reason_code FROM update_items WHERE project_id=? AND reason_code='SEC-SECRET' LIMIT 1", (row["id"],)).fetchone()
        item_id = int(item["id"])
    finally:
        conn.close()
    return ws, db, item_id


def test_verify_fixed_on_temp_copy_source_unchanged(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    source = ws / "source"
    before = _hash_tree(source)

    patch = tmp_path / "fix.patch"
    patch.write_text(
        """--- a/config.ini
+++ b/config.ini
@@ -1 +1 @@
-password=SuperSecret123
+password=${DB_PASSWORD}
""",
        encoding="utf-8",
    )

    res = verify_patch(name="demo", patch_path=patch, against_item_id=item_id, db=db)
    assert res["result"] in {"fixed", "not_fixed", "regressed"}
    assert _hash_tree(source) == before
    assert res["result"] == "fixed"


def test_verify_not_fixed_returns_not_fixed(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    patch = tmp_path / "noop.patch"
    patch.write_text(
        """--- a/config.ini
+++ b/config.ini
@@ -1 +1,2 @@
 password=SuperSecret123
+# comment
""",
        encoding="utf-8",
    )
    res = verify_patch(name="demo", patch_path=patch, against_item_id=item_id, db=db)
    assert res["result"] == "not_fixed"


def test_verify_reports_regressed_when_new_issue_introduced(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    patch = tmp_path / "bad.patch"
    patch.write_text(
        """--- a/config.ini
+++ b/config.ini
@@ -1 +1,2 @@
 password=SuperSecret123
+api_key=AnotherSecret999
""",
        encoding="utf-8",
    )
    res = verify_patch(name="demo", patch_path=patch, against_item_id=item_id, db=db)
    assert res["result"] == "regressed"


def test_verify_timeout_exit_5_and_temp_cleaned(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    patch = tmp_path / "fix.patch"
    patch.write_text(
        """--- a/config.ini
+++ b/config.ini
@@ -1 +1 @@
-password=SuperSecret123
+password=${DB_PASSWORD}
""",
        encoding="utf-8",
    )

    import blackbox.repo.verify as verify_mod

    def boom(*a, **k):
        raise TimeoutError("simulated timeout")

    # hook point (implementation should translate timeout to exit 5 and clean temp)
    monkeypatch.setattr(verify_mod, "_run_verify_scan", boom, raising=False)

    with pytest.raises(VerifyError) as e:
        verify_patch(name="demo", patch_path=patch, against_item_id=item_id, db=db)
    assert e.value.exit_code == 5
    leftovers = list(home.rglob("sandbox-*"))
    assert leftovers == []
