"""One content, one baseline item.

A symlink and a byte-identical copy are the same content at a second path. The
report marks the finding at the second path with ``occurrence_of`` and states
``findings_distinct`` beside the row count; a baseline that kept a row per path
would hold two items for one content, and the next delta would compare that
content with itself and report the copy as an addition.

These tests hold the baseline's side of it, on a tree with a source, a
byte-identical copy of it and a link to it:

1. the baseline holds one item, and its limits say how many rows sat at a second
   location;
2. a delta from the tree with the source alone to the tree with all three does
   not report the copy as an addition;
3. a baseline taken from a report follows the report's own ``occurrence_of``
   rather than a second rule of its own.

    pytest tests/test_v162_baseline_occurrences.py -q
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from blackbox.baseline import from_report, from_tree
from blackbox.delta import APPEARED, compare

CREDENTIAL = 'PASSWORD = "hunter2"\n\n\ndef f():\n    return 1\n'


def git(repo: Path, *args: str) -> str:
    env = dict(os.environ)
    env.update({
        "GIT_AUTHOR_NAME": "fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "HOME": str(repo.parent),
    })
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                          text=True, env=env, check=True).stdout


def repo_with_source(tmp_path: Path, name: str) -> Path:
    repo = tmp_path / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "fixture")
    git(repo, "config", "user.email", "fixture@example.invalid")
    (repo / "src").mkdir()
    (repo / "src" / "app.py").write_text(CREDENTIAL, encoding="utf-8")
    return repo


def add_a_copy_and_a_link(repo: Path) -> None:
    (repo / "copy_app.py").write_text(CREDENTIAL, encoding="utf-8")
    (repo / "linked_app.py").symlink_to("src/app.py")


# --- 1. one item per content -----------------------------------------------

def test_a_copy_is_not_a_second_baseline_item(tmp_path: Path):
    repo = repo_with_source(tmp_path, "with-copies")
    add_a_copy_and_a_link(repo)

    baseline = from_tree(repo)

    assert len(baseline.items) == 1, (
        "one content at three paths is one item: the source, the copy and the "
        "link are not three findings"
    )
    assert baseline.items[0].file == "copy_app.py", (
        "the item sits at the first location in sorted order, the same rule the "
        "report uses"
    )
    assert baseline.limits["items_at_a_second_location"] == 2, (
        "the baseline says how many rows it left at a second location rather than "
        "dropping them silently"
    )


def test_a_tree_without_copies_is_unchanged(tmp_path: Path):
    repo = repo_with_source(tmp_path, "plain")
    baseline = from_tree(repo)

    assert len(baseline.items) == 1
    assert baseline.items[0].file == "src/app.py"
    assert baseline.limits["items_at_a_second_location"] == 0


# --- 2. the delta does not call the copy an addition -----------------------

def test_a_delta_does_not_report_a_copy_as_an_addition(tmp_path: Path):
    # one project, two states of it: the delta refuses two project names, and it
    # is right to
    before_tree = repo_with_source(tmp_path, "before")
    before = from_tree(before_tree, project="fixture")

    after_tree = repo_with_source(tmp_path, "after")
    add_a_copy_and_a_link(after_tree)
    after = from_tree(after_tree, project="fixture")

    delta = compare(before, after)

    appeared = [entry for entry in delta.entries if entry.label == APPEARED]
    assert appeared == [], (
        "the copy and the link are the same content as the source, so the delta "
        "has nothing new to report: " + json.dumps([entry.as_dict() for entry in appeared])
    )
    assert delta.headline["labels"][APPEARED] == 0


# --- 3. a report baseline follows the report's own marker -------------------

def test_a_baseline_from_a_report_follows_its_occurrence_marker(tmp_path: Path):
    document = {
        "product": {"version": ""},
        "analysis": {"project_path": str(tmp_path)},
        "files": [
            {"path": "src/app.py", "language": "Python", "maturity": "heuristic",
             "binary": False, "sha256": "a" * 64},
            {"path": "copy_app.py", "language": "Python", "maturity": "heuristic",
             "binary": False, "sha256": "a" * 64},
        ],
        "findings": [
            {"id": "F-0001", "file": "src/app.py", "line": 1, "fingerprint": "fp1",
             "stable_id": "fp1-1", "title": "Hardcoded credential in source",
             "severity": "high", "occurrence_of": None},
            {"id": "F-0002", "file": "copy_app.py", "line": 1, "fingerprint": "fp1",
             "stable_id": "fp1-2", "title": "Hardcoded credential in source",
             "severity": "high", "occurrence_of": "src/app.py"},
        ],
    }

    baseline = from_report(document)

    assert [item.file for item in baseline.items] == ["src/app.py"], (
        "the report said the copy is a second location, and the baseline reads "
        "that rather than deciding again"
    )
    assert baseline.limits["items_at_a_second_location"] == 1


def test_the_summary_prints_the_count_it_folded_in_beside_it(tmp_path):
    """The number that got smaller is printed next to the number that explains it."""
    root = tmp_path / "tree"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_text("password = 'hunter2'\n")
    (root / "copy_app.py").write_text("password = 'hunter2'\n")
    (root / "linked_app.py").symlink_to(root / "src" / "app.py")

    baseline = from_tree(root)
    summary = baseline.summary()
    assert summary["items"] == 1
    assert summary["items_at_a_second_location"] == 2
    assert summary["items"] + summary["items_at_a_second_location"] == 3, (
        "the baseline holds one item per content, and the three locations it folded "
        "in have to add back up to what the old baseline held"
    )
