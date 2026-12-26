"""The subject hash takes a file's mode from the commit, never from the disk.

The defect this closes was found on CI rather than here: `input_contract.subject_hash` hashed
each entry's executable bit as the filesystem reported it, so a checkout that had been chmod-ed
- a restored sandbox, an extracted archive, anything but the tree the golden was made on -
produced a different hash for the same bytes and failed the report goldens. Two trees of one
commit are one subject and must hash alike; a commit that changes a mode is a different subject
and must hash differently. Those are the two assertions below, and the second one is what keeps
the first from being satisfied by simply deleting the bit from the hash.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from blackbox.input_manifest import build_manifest


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _repo(tmp_path: Path) -> Path:
    root = tmp_path / "subject"
    root.mkdir()
    _git(root, "init", "-q")
    (root / "app.py").write_text("print('hello')\n", encoding="utf-8")
    (root / "README.md").write_text("# subject\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "the subject")
    return root


def test_the_bit_on_disk_changes_nothing_in_a_plain_directory(tmp_path: Path) -> None:
    """A directory with no commit above it records no mode at all, so the disk cannot move it."""

    plain = tmp_path / "plain"
    plain.mkdir()
    target = plain / "app.py"
    target.write_text("print('hello')\n", encoding="utf-8")

    before = build_manifest(str(plain)).subject_hash
    os.chmod(target, 0o755)
    after = build_manifest(str(plain)).subject_hash

    assert before == after, "an executable bit on disk is not part of the subject"
    assert all(not entry.executable for entry in build_manifest(str(plain)).entries)


def test_a_bit_changed_on_disk_without_a_commit_changes_nothing(tmp_path: Path) -> None:
    """The defect itself: the checkout was chmod-ed, the commit was not, the hash moved."""

    root = _repo(tmp_path)
    head = _git(root, "rev-parse", "HEAD")
    before = build_manifest(str(root)).subject_hash

    os.chmod(root / "app.py", 0o755)
    after = build_manifest(str(root)).subject_hash

    assert before == after, (
        "chmod without a commit changed the subject hash, which is the provenance defect this"
        " file exists for"
    )
    assert _git(root, "rev-parse", "HEAD") == head, "no commit was made, as intended"


def test_a_mode_recorded_in_a_commit_changes_the_hash(tmp_path: Path) -> None:
    """And the other direction: a committed mode is part of the subject and must move it."""

    root = _repo(tmp_path)
    before = build_manifest(str(root)).subject_hash

    os.chmod(root / "app.py", 0o755)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "app.py is executable")
    after = build_manifest(str(root)).subject_hash

    assert before != after, "a mode recorded in a commit is part of the subject"
    manifest = build_manifest(str(root))
    executable = {entry.path for entry in manifest.entries if entry.executable}
    assert executable == {"app.py"}, executable
