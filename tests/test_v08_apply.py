from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.cli import main
from blackbox.repo.apply import ApplyError, apply_proposal
from tests.test_v08_helpers import (
    fixed_patch,
    git,
    init_git_repo,
    insert_proposal,
    seed_verification_state,
    patch_touching_dotgit,
    patch_touching_gitattributes,
    patch_touching_gitignore,
    patch_touching_gitmodules,
    seed_project_and_item,
    seed_ready_apply,
    seed_workspace,
    sha256_text,
)


def _head(src: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True).stdout.strip()


def _branch(src: Path) -> str:
    return subprocess.run(["git", "branch", "--show-current"], cwd=src, capture_output=True, text=True, check=True).stdout.strip()


def test_apply_happy_path(tmp_path: Path, monkeypatch, capsys) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    base_sha = _head(ctx["src"])
    base_branch = _branch(ctx["src"])

    res = main(
        [
            "repo",
            "apply",
            ctx["name"],
            "--proposal",
            str(ctx["proposal_id"]),
            "--yes",
            "--applied-by",
            "test-applier",
            "--db",
            str(ctx["db"]),
        ]
    )

    assert res == 0
    captured = capsys.readouterr()
    assert "applied_id:" in captured.out
    m = re.search(r"applied_id:\s*(\d+)", captured.out)
    assert m is not None
    applied_id = int(m.group(1))

    assert _branch(ctx["src"]).startswith("blackbox/apply/")
    assert _head(ctx["src"]) != base_sha
    # base branch unchanged
    assert (
        subprocess.run(
            ["git", "rev-parse", base_branch],
            cwd=ctx["src"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        == base_sha
    )

    conn = storage.open_db(ctx["db"])
    try:
        row = conn.execute("SELECT * FROM applied_proposals WHERE id=?", (applied_id,)).fetchone()
        assert row is not None
        assert row["status"] == "applied"
        assert row["apply_commit_sha"] == _head(ctx["src"])
        assert row["base_sha"] == base_sha
    finally:
        conn.close()


def test_apply_refuses_without_yes_non_interactive(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=False, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_missing_proposal(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=999999, yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_foreign_proposal(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    # create another project
    home2 = ctx["home"]
    src2 = tmp_path / "src2"
    init_git_repo(src2)
    (src2 / "config.ini").write_text("password=SuperSecret123\n", encoding="utf-8")
    from blackbox.scan import scan_project
    scan_project(src2, project_name="other", db=ctx["db"])
    with pytest.raises(ApplyError) as e:
        # proposal belongs to demo, but we pass name=other
        apply_proposal(actor="test-applier", name="other", proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_patch_sha_mismatch(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    # tamper patch on disk
    ctx["patch_path"].write_text(ctx["patch_text"] + "\n# tampered\n", encoding="utf-8")
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_no_verification(tmp_path: Path, monkeypatch) -> None:
    home, db, src = seed_workspace(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    project_id, item_id = seed_project_and_item(home, db, "demo", src)
    patch = fixed_patch()
    p = tmp_path / "fix.patch"
    p.write_text(patch, encoding="utf-8")
    conn = storage.open_db(db)
    try:
        proposal_id = insert_proposal(conn, project_id=project_id, item_id=item_id, patch_path=p, patch_text=patch)
    finally:
        conn.close()
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name="demo", proposal_id=proposal_id, yes=True, db=db)
    assert e.value.exit_code == 2


def test_apply_refuses_not_fixed_verification(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    conn = storage.open_db(ctx["db"])
    try:
        seed_verification_state(conn, project_id=ctx["project_id"], proposal_id=ctx["proposal_id"], item_id=ctx["item_id"], result="not_fixed")
    finally:
        conn.close()
    # latest is not_fixed
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_regressed_verification(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    conn = storage.open_db(ctx["db"])
    try:
        # mark latest as regressed
        seed_verification_state(conn, project_id=ctx["project_id"], proposal_id=ctx["proposal_id"], item_id=ctx["item_id"], result="regressed")
    finally:
        conn.close()
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_dirty_tree(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    (ctx["src"] / "dirty.txt").write_text("dirty\n", encoding="utf-8")
    subprocess.run(["git", "add", "dirty.txt"], cwd=ctx["src"], check=True, capture_output=True)
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_non_git_workspace(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    db = home / "blackbox.db"
    ws = home / "workspaces" / "demo"
    src = ws / "source"
    src.mkdir(parents=True)
    (src / "config.ini").write_text("password=SuperSecret123\n", encoding="utf-8")
    (ws / "logs").mkdir(parents=True)
    (ws / "meta.json").write_text('{"name":"demo","source_type":"archive","source_ref":"local","commit_sha":null}\n', encoding="utf-8")
    # seed db manually
    conn = storage.open_db(db)
    try:
        conn.execute("INSERT INTO projects(name, root_path, created_at, source_type, workspace_path) VALUES (?,?,?,?,?)",
                     ("demo", str(src), "2026-01-01T00:00:00Z", "archive", str(ws)))
        conn.commit()
        project_id = int(conn.execute("SELECT id FROM projects WHERE name='demo'").fetchone()["id"])
        conn.execute("INSERT INTO files(project_id,path,language,category,status,first_seen_scan_id,last_seen_scan_id) VALUES (?,?,?,?,?,?,?)",
                     (project_id, "config.ini", "text", "source", "active", None, None))
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setenv("BLACKBOX_HOME", str(home))
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name="demo", proposal_id=1, yes=True, db=db)
    assert e.value.exit_code == 2


def test_apply_refuses_branch_collision(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    # pre-create a branch with the deterministic name pattern by running a dry-ish? easier: create any blackbox/apply/* collision
    # compute expected branch name is internal; create a branch that would collide by making apply once in a copied context? 
    # Instead: create the branch after computing via a known pattern.
    # The branch name carries the digest the proposal records, which is keyed now.
    from blackbox import linkdigest

    patch_sha8 = linkdigest.digest(ctx["patch_text"].encode("utf-8"))[:8]
    branch = f"blackbox/apply/p{ctx['proposal_id']}-i{ctx['item_id']}-{patch_sha8}"
    subprocess.run(["git", "branch", branch], cwd=ctx["src"], check=True, capture_output=True)
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_double_apply(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    res = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert res["status"] == "applied"
    # go back to base branch so not dirty/HEAD mismatch confusion? rollback not used; but double apply should be refused regardless
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_drift(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    # mutate source after seeding verification (drift) in a committed way
    (ctx["src"] / "config.ini").write_text("password=SuperSecret123\n# drift\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=ctx["src"], check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "drift", "--no-gpg-sign"], cwd=ctx["src"], check=True, capture_output=True)
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def _seed_with_patch(tmp_path: Path, patch_text: str) -> dict:
    home, db, src = seed_workspace(tmp_path)
    monkeypatch_env = {"home": home, "db": db, "src": src}
    project_id, item_id = seed_project_and_item(home, db, "demo", src)
    patch_path = tmp_path / "p.patch"
    patch_path.write_text(patch_text, encoding="utf-8")
    conn = storage.open_db(db)
    try:
        proposal_id = insert_proposal(conn, project_id=project_id, item_id=item_id, patch_path=patch_path, patch_text=patch_text)
        # No verification row: `_validate_patch_for_apply` runs before the approval and
        # verification gates, which is the guard these tests are about.
    finally:
        conn.close()
    return {"home": home, "db": db, "src": src, "name": "demo", "proposal_id": proposal_id}


def test_apply_refuses_dotgit_path(tmp_path: Path, monkeypatch) -> None:
    ctx = _seed_with_patch(tmp_path, patch_touching_dotgit())
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_dotgitignore_path(tmp_path: Path, monkeypatch) -> None:
    ctx = _seed_with_patch(tmp_path, patch_touching_gitignore())
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_dotgitattributes_path(tmp_path: Path, monkeypatch) -> None:
    ctx = _seed_with_patch(tmp_path, patch_touching_gitattributes())
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_dotgitmodules_path(tmp_path: Path, monkeypatch) -> None:
    ctx = _seed_with_patch(tmp_path, patch_touching_gitmodules())
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_refuses_path_traversal(tmp_path: Path, monkeypatch) -> None:
    traversal = "--- a/../evil.txt\n+++ b/../evil.txt\n@@ -0,0 +1 @@\n+pwned\n"
    ctx = _seed_with_patch(tmp_path, traversal)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2


def test_apply_on_readonly_source_succeeds(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    # make source read-only (including .git) to simulate v0.5 workspace
    for p in ctx["src"].rglob("*"):
        try:
            mode = p.stat().st_mode
            if p.is_file():
                p.chmod(mode & ~stat.S_IWUSR & ~stat.S_IWGRP & ~stat.S_IWOTH)
            else:
                p.chmod(mode & ~stat.S_IWUSR & ~stat.S_IWGRP & ~stat.S_IWOTH | stat.S_IXUSR)
        except Exception:
            pass
    try:
        mode = ctx["src"].stat().st_mode
        ctx["src"].chmod(mode & ~stat.S_IWUSR & ~stat.S_IWGRP & ~stat.S_IWOTH | stat.S_IXUSR)
    except Exception:
        pass

    res = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert res["status"] == "applied"
    assert _head(ctx["src"]) == res["apply_commit_sha"]


def test_apply_user_lands_on_apply_branch_base_unchanged(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    base_sha = _head(ctx["src"])
    base_branch = _branch(ctx["src"])
    res = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert _branch(ctx["src"]).startswith("blackbox/apply/")
    assert subprocess.run(["git", "rev-parse", base_branch], cwd=ctx["src"], capture_output=True, text=True, check=True).stdout.strip() == base_sha
