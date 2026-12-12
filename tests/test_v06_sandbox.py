from __future__ import annotations

import hashlib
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
    except NotImplementedError:
        pytest.skip("v0.6 sandbox not implemented yet")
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
