from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest

from blackbox.repo.sandbox import Sandbox, SandboxError


def _hash_tree(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted([x for x in root.rglob("*") if x.is_file()]):
        h.update(p.relative_to(root).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def test_sandbox_copies_source_and_does_not_touch_original(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("hello\n", encoding="utf-8")
    before = _hash_tree(src)

    with Sandbox(src, home=tmp_path / "home") as sb:
        assert sb.path is not None
        assert sb.path != src
        assert (sb.path / "a.txt").read_text(encoding="utf-8") == "hello\n"
        # mutate sandbox only
        (sb.path / "a.txt").write_text("changed\n", encoding="utf-8")
        assert (src / "a.txt").read_text(encoding="utf-8") == "hello\n"

    assert _hash_tree(src) == before
    # sandbox cleaned up
    # cleanup is required by API; no sandbox temp dirs left under home
    leftovers = list((tmp_path / "home").rglob("sandbox-*")) if (tmp_path / "home").exists() else []
    assert leftovers == []


def test_sandbox_cleanup_on_exception(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("hello\n", encoding="utf-8")
    sb = Sandbox(src, home=tmp_path / "home")
    sandbox_path: Path | None = None
    try:
        with sb:
            assert sb.path is not None
            sandbox_path = sb.path
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert sandbox_path is not None
    assert not sandbox_path.exists()


def test_sandbox_rejects_patch_path_traversal(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("hello\n", encoding="utf-8")
    patch = tmp_path / "evil.patch"
    patch.write_text(
        """--- a/../evil.txt
+++ b/../evil.txt
@@ -0,0 +1 @@
+pwned
""",
        encoding="utf-8",
    )
    with Sandbox(src, home=tmp_path / "home") as sb:
        with pytest.raises(SandboxError):
            sb.apply_patch(patch)
    assert not (tmp_path / "evil.txt").exists()
    assert (src / "a.txt").read_text(encoding="utf-8") == "hello\n"


def test_sandbox_rejects_patch_touching_git(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("hello\n", encoding="utf-8")
    patch = tmp_path / "git.patch"
    patch.write_text(
        """--- a/.git/config
+++ b/.git/config
@@ -1 +1 @@
+[evil]
""",
        encoding="utf-8",
    )
    with Sandbox(src, home=tmp_path / "home") as sb:
        with pytest.raises(SandboxError):
            sb.apply_patch(patch)


def _git_working_tree(path: Path) -> None:
    """Make the directory a working tree, so the sandbox has to reproduce one."""

    def run(*args: str) -> None:
        subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)

    run("init", "--template=", "--quiet")
    run("add", "-A")
    run("-c", "user.name=seed", "-c", "user.email=seed@localhost", "commit",
        "-m", "seed", "--no-gpg-sign")


def test_sandbox_git_init_has_no_template_and_fixed_identity(tmp_path: Path, monkeypatch) -> None:
    # A working-tree source is the case where the sandbox has to build a repository, so
    # it is the case this holds. A plain-directory source gets no repository at all -
    # `test_the_sandbox_is_the_same_contract_as_the_source` holds that side.
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("hello\n", encoding="utf-8")
    _git_working_tree(src)

    calls: list[list[str]] = []

    def fake_run_git(args, **kwargs):
        calls.append([str(a) for a in args])
        class R:
            stdout = ""
            stderr = ""
            returncode = 0
        return R()

    monkeypatch.setattr("blackbox.repo.sandbox.run_git", fake_run_git)
    sb = Sandbox(src, home=tmp_path / "home")
    sb.create()
    try:
        # flatten for assertions
        all_argv = [" ".join(c) for c in calls]
        joined = "\n".join(all_argv)
        assert any("init" in c and "--template=" in c for c in calls), all_argv
        assert any("--quiet" in c and "init" in c for c in calls), all_argv
        assert "user.email=blackbox@localhost" in joined, all_argv
        assert "user.name=blackbox" in joined, all_argv
        # confirm commit used the fixed identity
        commit_calls = [c for c in calls if "commit" in c]
        assert commit_calls, all_argv
        assert any("user.email=blackbox@localhost" in part for c in commit_calls for part in c), commit_calls
        assert any("user.name=blackbox" in part for c in commit_calls for part in c), commit_calls
    finally:
        sb.cleanup()
