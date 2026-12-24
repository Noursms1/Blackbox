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
    except (subprocess.CalledProcessError, FileNotFoundError) as error:
        # This used to skip, and a skip reads as a pass in a CI summary. It
        # skipped in CI for as long as the job checked out a shallow clone,
        # which has no tags, so the check was decorative in the one environment
        # it existed for. A check that cannot run is a failure with a reason.
        pytest.fail(
            f"tag {BASE_TAG} is not in this checkout, so the changelog check cannot "
            f"run and cannot pass. Fetch it with `git fetch --tags origin`; the CI "
            f"job checks out with fetch-depth: 0 for exactly this reason. ({error})"
        )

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


WORKFLOW = ROOT / ".github/workflows/tests.yml"


def test_the_ci_job_checks_out_the_history_the_changelog_check_needs():
    """A shallow clone has no tags, and the check above skipped there for months."""

    assert WORKFLOW.exists(), f"{WORKFLOW} is missing"
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "fetch-depth: 0" in text, (
        "the suite job must check out the full history: a shallow clone carries no "
        "tags, so the tag the changelog check compares against is missing and the "
        "check cannot run"
    )
