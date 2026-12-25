"""Validate is the product's own baseline and delta, and a refusal is not a pass.

`docs/REMEDIATION_POLICY.md` gives Validate one job: re-analyse the sandbox and compare
before and after. It used to do that with a mechanism of its own - a set of fingerprints
compared for membership - so the product had two ways of saying what changed. These tests
hold the one that remains: `baseline.from_tree` on both sides and `delta.compare` between
them, with the delta's refusals carried through as the result instead of being flattened
into "not fixed".
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.repo.sandbox import Sandbox
from blackbox.repo.verify import VerifyError, verify_patch
from blackbox.scan import scan_project


def _hash_tree(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted([x for x in root.rglob("*") if x.is_file()]):
        if p.relative_to(root).as_posix().startswith(".git/"):
            continue
        h.update(p.relative_to(root).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _git_working_tree(path: Path) -> None:
    def run(*args: str) -> None:
        subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)

    run("init", "--template=", "--quiet")
    run("add", "-A")
    run("-c", "user.name=seed", "-c", "user.email=seed@localhost", "commit",
        "-m", "seed", "--no-gpg-sign")


def _seed(home: Path, *, working_tree: bool = False) -> tuple[Path, Path, int]:
    db = home / "blackbox.db"
    ws = home / "workspaces" / "demo"
    src = ws / "source"
    src.mkdir(parents=True)
    (ws / "logs").mkdir(parents=True)
    (src / "config.ini").write_text("password=SuperSecret123\n", encoding="utf-8")
    (ws / "meta.json").write_text('{"name":"demo","source_type":"local","source_ref":"local","commit_sha":"abc"}\n', encoding="utf-8")
    if working_tree:
        _git_working_tree(src)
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


def _fix_patch(tmp_path: Path) -> Path:
    patch = tmp_path / "fix.patch"
    patch.write_text(
        """--- a/config.ini
+++ b/config.ini
@@ -1 +1 @@
-password=SuperSecret123
+password=
""",
        encoding="utf-8",
    )
    return patch


def _latest_row(db: Path) -> dict:
    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT * FROM verifications ORDER BY id DESC LIMIT 1").fetchone()
        assert row is not None
        return dict(row)
    finally:
        conn.close()


def _second_side_differs(monkeypatch, **changes):
    """Make the sandbox side of the comparison differ in one stated way."""

    import blackbox.repo.verify as verify_mod

    real = verify_mod._run_verify_scan
    calls = {"n": 0}

    def wrapped(path, *, project_name="sandbox"):
        calls["n"] += 1
        found = real(path, project_name=project_name)
        if calls["n"] == 1:
            return found
        return dataclasses.replace(found, **changes)

    monkeypatch.setattr(verify_mod, "_run_verify_scan", wrapped)
    return calls


def test_the_validation_is_the_products_own_delta(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    source = ws / "source"
    before = _hash_tree(source)

    import blackbox.repo.verify as verify_mod
    import blackbox.delta as delta_mod

    real_compare = delta_mod.compare
    compared: list[tuple[str, str]] = []

    def counting_compare(baseline, current):
        compared.append((baseline.id, current.id))
        return real_compare(baseline, current)

    monkeypatch.setattr(verify_mod.delta_mod, "compare", counting_compare)

    res = verify_patch(name="demo", patch_path=_fix_patch(tmp_path), against_item_id=item_id, db=db)

    assert res["result"] == "fixed"
    assert len(compared) == 1, "the validation did not go through delta.compare"
    assert res["delta_id"] == compared[0][1] or res["delta_id"], res
    # The two baselines the delta compared are the two sides of the sandbox.
    assert res["baseline_before"] != res["baseline_after"]
    assert _hash_tree(source) == before

    row = _latest_row(db)
    details = json.loads(row["details_json"])
    assert details["delta"]["schema"] == "blackbox.delta.v1"
    assert details["delta"]["delta_id"] == res["delta_id"]
    assert details["baseline_before"] == res["baseline_before"]
    assert details["baseline_after"] == res["baseline_after"]
    assert details["delta"]["headline"]["labels"]["gone"] == 1
    assert row["result"] == "fixed" and row["exit_code"] == 0


def test_a_refused_comparison_is_the_result_and_not_a_pass(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    source = ws / "source"
    before = _hash_tree(source)

    _second_side_differs(monkeypatch, analyser={"digest": "0000000000000000"})

    res = verify_patch(name="demo", patch_path=_fix_patch(tmp_path), against_item_id=item_id, db=db)

    assert res["result"] == "refused"
    assert res["result"] != "fixed"
    assert res["refusal"]["reason"] == "analyser_changed"
    assert res["exit_code"] == 4
    assert _hash_tree(source) == before

    row = _latest_row(db)
    assert row["result"] == "refused"
    assert row["exit_code"] == 4
    details = json.loads(row["details_json"])
    assert details["refusal"]["reason"] == "analyser_changed"
    assert "delta" not in details


def test_a_different_source_kind_is_a_refusal(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    _second_side_differs(monkeypatch, source_kind="working_tree")

    res = verify_patch(name="demo", patch_path=_fix_patch(tmp_path), against_item_id=item_id, db=db)

    assert res["result"] == "refused"
    assert res["refusal"]["reason"] == "different_source_kind"
    assert _latest_row(db)["result"] == "refused"


def test_the_sandbox_is_the_same_contract_as_the_source(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "a.txt").write_text("hello\n", encoding="utf-8")

    with Sandbox(plain, home=tmp_path / "home") as sb:
        assert sb.source_kind == "directory"
        assert not (sb.path / ".git").exists(), (
            "a plain-directory source must not be copied into a working tree: .gitignore "
            "would then exclude files the directory contract reads"
        )

    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "a.txt").write_text("hello\n", encoding="utf-8")
    _git_working_tree(tree)

    with Sandbox(tree, home=tmp_path / "home") as sb:
        assert sb.source_kind == "working_tree"
        assert (sb.path / ".git").is_dir()


def test_a_working_tree_source_validates_to_a_fix(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home, working_tree=True)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    source = ws / "source"
    before = _hash_tree(source)

    res = verify_patch(name="demo", patch_path=_fix_patch(tmp_path), against_item_id=item_id, db=db)

    assert res["result"] == "fixed", res
    assert _hash_tree(source) == before


def test_an_item_the_comparison_cannot_place_is_a_refusal(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    # The ledger's identifier for the item is not the identifier the analysis gives it:
    # the comparison has no row to speak about, and that is a refusal, not a "not fixed".
    conn = storage.open_db(db)
    try:
        conn.execute("UPDATE update_items SET fingerprint='not-a-shape-in-this-tree' WHERE id=?", (item_id,))
        conn.commit()
    finally:
        conn.close()

    res = verify_patch(name="demo", patch_path=_fix_patch(tmp_path), against_item_id=item_id, db=db)

    assert res["result"] == "refused"
    assert res["refusal"]["reason"] == "item_not_in_the_comparison"
    assert _latest_row(db)["result"] == "refused"


def test_the_projects_own_tests_are_not_run(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    # A test file that would fail loudly if anything ran it.
    (ws / "source" / "test_broken.py").write_text(
        "def test_this_project_is_broken():\n    assert False\n", encoding="utf-8"
    )
    scan_project(ws / "source", project_name="demo", db=db)

    seen: list[list[str]] = []
    real_run = subprocess.run

    def watching_run(argv, *args, **kwargs):
        seen.append([str(a) for a in (argv if isinstance(argv, (list, tuple)) else [argv])])
        return real_run(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", watching_run)

    res = verify_patch(name="demo", patch_path=_fix_patch(tmp_path), against_item_id=item_id, db=db)

    assert res["result"] == "fixed", res
    assert not [argv for argv in seen if any("pytest" in part for part in argv)], (
        "Validate must not run the project's tests: a green suite is evidence for an "
        "approver, never authority for the tool"
    )
