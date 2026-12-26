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

from blackbox.input_manifest import HASH_ALGORITHM, SCHEMA_VERSION, _digest, build_manifest


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _fields(manifest) -> list[str]:
    fields: list[str] = []
    for entry in sorted(manifest.entries, key=lambda e: e.path.encode("utf-8", "surrogateescape")):
        identity = entry.content_sha or entry.target or entry.gitlink_sha or "absent"
        fields += [entry.kind, entry.path, identity, "x" if entry.executable else "-"]
    return fields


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


def test_mode_source_says_which_rule_produced_the_hash(tmp_path: Path) -> None:
    """Beside the hash and outside its preimage, so a reader can tell the two cases apart."""

    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "app.py").write_text("print('hello')\n", encoding="utf-8")
    assert build_manifest(str(plain)).mode_source == "none"

    root = _repo(tmp_path)
    assert build_manifest(str(root)).mode_source == "git-tree"


def test_a_directory_of_tracked_and_untracked_files_says_mixed(tmp_path: Path) -> None:
    """Half the modes come from the commit and half from nowhere; the hash alone cannot say so."""

    root = _repo(tmp_path)
    (root / "scratch.py").write_text("print('new')\n", encoding="utf-8")

    manifest = build_manifest(str(root))

    assert manifest.mode_source == "mixed"
    committed = {entry.path for entry in manifest.entries if entry.path in {"app.py", "README.md"}}
    assert committed == {"app.py", "README.md"}, "both tracked files are still in the subject"


def test_one_material_read_two_ways_is_one_subject(tmp_path: Path) -> None:
    """The same material through the working-tree path and through the directory path.

    The subject is the material and the source is the route to it, so the hash must agree when
    the files agree: same paths, same bytes, same committed modes. What differs is provenance,
    and it travels in the metadata - `source_kind` reads `git` on one side and `directory` on
    the other - rather than in the value. This is the assertion that would have failed while
    `source_kind` was the first field of the preimage, which is why it was moved out.
    """

    subject = tmp_path / "subject"
    subject.mkdir()
    (subject / "app.py").write_text("print('hello')\n", encoding="utf-8")
    (subject / "docs.md").write_text("# docs\n", encoding="utf-8")
    _git(subject, "init", "-q")
    _git(subject, "add", "-A")
    _git(subject, "commit", "-q", "-m", "the subject")
    through_the_tree = build_manifest(str(subject))

    enclosing = tmp_path / "enclosing"
    (enclosing / "subject").mkdir(parents=True)
    (enclosing / "subject" / "app.py").write_text("print('hello')\n", encoding="utf-8")
    (enclosing / "subject" / "docs.md").write_text("# docs\n", encoding="utf-8")
    _git(enclosing, "init", "-q")
    _git(enclosing, "add", "-A")
    _git(enclosing, "commit", "-q", "-m", "the subject under a prefix")
    through_the_directory = build_manifest(str(enclosing / "subject"))

    assert through_the_tree.mode_source == "git-tree"
    assert through_the_directory.mode_source == "git-tree"
    assert through_the_tree.source_kind != through_the_directory.source_kind, (
        "the provenance must differ, or this test proves nothing about provenance"
    )
    assert through_the_tree.subject_hash == through_the_directory.subject_hash, (
        "one material read two ways must be one subject"
    )


def test_the_hash_is_the_digest_of_the_material_and_nothing_else(tmp_path: Path) -> None:
    """The preimage is the schema, the algorithm and the files - no route, no mode source."""

    root = _repo(tmp_path)
    manifest = build_manifest(str(root))
    assert _digest([SCHEMA_VERSION, HASH_ALGORITHM] + _fields(manifest)) == manifest.subject_hash
    assert manifest.source_kind not in _fields(manifest)
