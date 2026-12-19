"""No change exists unless the changelog names it.

The rule from the owner: every user-visible change lands as a commit with the
changelog updated to match. This test holds the mechanical half of it - a commit
that touches the product must be named in CHANGELOG.md.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "CHANGELOG.md"
BASE_TAG = "v0.8.5"


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout


@pytest.fixture(scope="module")
def changelog() -> str:
    if not CHANGELOG.exists():
        pytest.fail("CHANGELOG.md is missing from the repository root")
    return CHANGELOG.read_text(encoding="utf-8")


def test_every_product_commit_since_the_last_tag_is_in_the_changelog(changelog: str):
    try:
        _git("rev-parse", "--verify", BASE_TAG)
    except (subprocess.CalledProcessError, FileNotFoundError):
        pytest.skip(f"tag {BASE_TAG} is not available in this checkout")

    log = _git("log", "--no-merges", "--format=%h", f"{BASE_TAG}..HEAD", "--", "blackbox")
    commits = [line.strip() for line in log.splitlines() if line.strip()]
    assert commits, "no product commit since the last tag; the check would prove nothing"

    missing = [commit for commit in commits if commit not in changelog]
    assert not missing, (
        "these commits changed the product without a changelog entry: "
        + ", ".join(missing)
    )


def test_the_changelog_says_where_the_release_table_lives(changelog: str):
    assert "docs/CHANGELOG.md" in changelog
    assert "0.8.5" in changelog


def test_every_entry_names_a_commit(changelog: str):
    entries = [
        line
        for line in changelog.splitlines()
        if line.startswith("- ") and not line.startswith("- `")
    ]
    assert entries
    without = [
        line
        for line in entries
        if "`" not in line.rsplit(" ", 1)[-1] and "`" not in line
    ]
    assert not without, "entries without a commit id: " + "; ".join(without)
