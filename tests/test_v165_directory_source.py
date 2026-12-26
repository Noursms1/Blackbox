"""A plain directory is a source under its own contract, not a refused one.

The owner's ruling: a source that is not the root of a working tree is read under a
second contract, because refusing it removes the engine's basic use. The contract:

- ``source_kind=directory`` is recorded beside the subject hash, not inside it, so one
  material read two ways is one subject with one hash and the provenance is what differs;
- there is no tracked, ignored or deleted classification for a plain directory;
- exclusions are declared rules only - a ``.gitignore`` in the tree is not read;
- its denominators are its own and are never mixed with a working tree's.

Each test here failed on the commit before this one, where every plain directory was
refused with ``unsupported_source_kind``.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from blackbox.baseline import from_tree
from blackbox.delta import DeltaRefused, compare
from blackbox.input_manifest import build_manifest


def _plain_tree(root: Path) -> Path:
    (root / "src").mkdir(parents=True)
    (root / "vendored" / "lib").mkdir(parents=True)
    (root / "src" / "app.py").write_text("value = 1\n", encoding="utf-8")
    (root / "README.md").write_text("# sample\n", encoding="utf-8")
    (root / "vendored" / "lib" / "v.py").write_text("other = 2\n", encoding="utf-8")
    return root


SCOPE = {"rules": {"vendored": ["vendored/"], "generated": []}}


def test_a_plain_directory_is_read_under_its_own_contract(tmp_path: Path):
    root = _plain_tree(tmp_path / "plain")
    manifest = build_manifest(root, scope=SCOPE)
    assert manifest.source_kind == "directory"
    assert manifest.head == "no_git"
    assert manifest.counts["source_kind"] == "directory"
    # Its own denominator: the files it holds, with no git-shaped sets at all.
    assert manifest.counts["subject"]["denominator"] == 3
    assert manifest.counts["snapshot"]["deleted_tracked"] == 0
    assert manifest.counts["snapshot"]["ignored"] == 0
    assert manifest.counts["commit"]["files"] == 0
    assert all(not entry.tracked for entry in manifest.entries)


def test_a_directory_source_does_not_read_a_gitignore(tmp_path: Path):
    root = _plain_tree(tmp_path / "plain")
    (root / ".gitignore").write_text("src/\nvendored/\n", encoding="utf-8")
    manifest = build_manifest(root, scope={"rules": {"generated": [], "vendored": []}})
    # The rule that would have hidden it in a working tree does not act here.
    assert manifest.final_states["src/app.py"] == "eligible"
    assert manifest.counts["snapshot"]["ignored"] == 0
    assert manifest.external_sources["gitignore"]["consulted"] is False
    assert any("no .gitignore is read" in warning for warning in manifest.warnings)


def test_declared_exclusions_are_the_only_exclusions(tmp_path: Path):
    root = _plain_tree(tmp_path / "plain")
    manifest = build_manifest(root, scope=SCOPE)
    assert manifest.final_states["vendored/lib/v.py"] == "rule_excluded"
    assert manifest.provenance["exclusions"] == [
        {
            "path": "vendored/lib/v.py",
            "label": "vendored",
            "pattern": "vendored/",
            "matched_on": "path",
        }
    ]
    assert manifest.counts["rule_excluded"]["count"] == 1
    assert manifest.external_sources["declared_scope_rules"]["consulted"] is True


def test_what_could_not_be_read_is_named(tmp_path: Path):
    root = _plain_tree(tmp_path / "plain")
    locked = root / "src" / "locked.py"
    locked.write_text("x = 3\n", encoding="utf-8")
    locked.chmod(0o000)
    try:
        manifest = build_manifest(root, scope=SCOPE)
    finally:
        locked.chmod(0o644)
    assert manifest.final_states["src/locked.py"] == "ingestion_refused"
    assert manifest.refusal_reasons["src/locked.py"] == "unreadable"
    assert [row["path"] for row in manifest.provenance["could_not_read"]] == ["src/locked.py"]


def test_the_two_kinds_share_a_subject_hash_when_the_material_agrees(tmp_path: Path):
    """One material, two routes: the hash agrees and the provenance does not.

    This replaces `test_the_two_kinds_never_share_a_subject_hash`, and it is a guarantee being
    retired rather than a test being fixed. The old rule - that a plain directory and a working
    tree can never share a subject hash - was what `source_kind` was the first field of the
    preimage to provide. The owner retired it on 26 December 2026: the hash defines the
    **material**, and `source_kind` and `mode_source` carry the **provenance**. A comparison
    across the two kinds is still refused, by name, in the delta test below.

    Equality is not a law for any two trees: a recorded mode is part of the material, so a
    working tree whose files are executable hashes differently from a plain copy that records no
    mode at all. This test therefore builds the case where the material **is** equal - no file
    executable on either side - and proves it entry by entry before it looks at the hash.
    """

    plain = _plain_tree(tmp_path / "plain")
    tree = _plain_tree(tmp_path / "tree")
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    subprocess.run(["git", "-C", str(tree), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "commit", "-qm", "init"],
        check=True,
    )
    directory_manifest = build_manifest(plain, scope=SCOPE)
    tree_manifest = build_manifest(tree, scope=SCOPE)

    assert directory_manifest.source_kind == "directory"
    assert tree_manifest.source_kind == "working_tree"
    assert directory_manifest.mode_source == "none"
    assert tree_manifest.mode_source == "git-tree"

    def material(manifest):
        return [
            (entry.kind, entry.path, entry.content_sha, entry.executable)
            for entry in sorted(manifest.entries, key=lambda e: e.path)
        ]

    assert material(directory_manifest) == material(tree_manifest), (
        "this case is only about equal material, so the material has to be equal"
    )
    assert not any(entry.executable for entry in directory_manifest.entries)
    assert directory_manifest.subject_hash == tree_manifest.subject_hash, (
        "one material read two ways is one subject; the source kind is provenance"
    )


def test_a_comparison_with_no_source_kind_on_one_side_is_refused(tmp_path: Path):
    """An unrecorded provenance is not the same provenance."""

    plain = _plain_tree(tmp_path / "plain")
    tree = _plain_tree(tmp_path / "tree")
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    subprocess.run(["git", "-C", str(tree), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "commit", "-qm", "init"],
        check=True,
    )
    directory = from_tree(plain, project="same", name="directory")
    working_tree = from_tree(tree, project="same", name="tree")
    working_tree.source_kind = ""
    with pytest.raises(DeltaRefused) as caught:
        compare(working_tree, directory)
    assert caught.value.reason == "source_kind_missing"


def test_a_delta_refuses_a_comparison_across_source_kinds(tmp_path: Path):
    plain = _plain_tree(tmp_path / "plain")
    tree = _plain_tree(tmp_path / "tree")
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    subprocess.run(["git", "-C", str(tree), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "commit", "-qm", "init"],
        check=True,
    )
    directory = from_tree(plain, project="same", name="directory")
    working_tree = from_tree(tree, project="same", name="tree")
    assert (directory.source_kind, working_tree.source_kind) == ("directory", "working_tree")
    with pytest.raises(DeltaRefused) as caught:
        compare(working_tree, directory)
    assert caught.value.reason == "different_source_kind"


def test_a_subdirectory_of_a_working_tree_reads_under_the_directory_contract(tmp_path: Path):
    """The owner's wording is a source that is not the root of a working tree.

    A subdirectory is exactly that. Read as a plain directory it reads everything on
    disk beneath it - more than a working-tree scan of the same subtree, never less -
    so the ignored build directory inside it is read in full, counted in the
    denominator, and named in the warning.
    """
    tree = tmp_path / "tree"
    (tree / "app" / "build").mkdir(parents=True)
    (tree / ".gitignore").write_text("app/build/\n", encoding="utf-8")
    (tree / "app" / "main.py").write_text("value = 1\n", encoding="utf-8")
    (tree / "app" / "build" / "artifact.py").write_text("generated = 2\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    subprocess.run(["git", "-C", str(tree), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "commit", "-qm", "init"],
        check=True,
    )

    manifest = build_manifest(tree / "app", scope={"rules": {"generated": [], "vendored": []}})

    assert manifest.source_kind == "directory"
    assert manifest.counts["subject"]["denominator"] == 2, (
        "the ignored build directory is read in full and counted, which is the cost "
        "the contract states rather than hides"
    )
    assert manifest.final_states["build/artifact.py"] == "eligible"
    assert any(
        "inside the working tree at" in warning for warning in manifest.warnings
    ), manifest.warnings
