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
# A tag is a name and a name can move. This is the commit `v0.8.5` pointed at when
# the check was written, so a retagged or moved release fails here instead of
# silently comparing against a different tree.
BASE_TAG_COMMIT = "a2ab54153409772b277f6be826bed9be7b8be421"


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

    # A change is covered when the changelog names its commit, or when the commit
    # itself adds the entry. The second form is what a patch that has not landed
    # yet carries: its commit id does not exist until it is applied, so an entry
    # that depends on that id would make the check a condition for applying the
    # patch rather than a record of what landed. What the check asserts is that
    # the entry exists, not who made the commit or when.
    def covered(commit: str) -> bool:
        if commit in changelog:
            return True
        touched = _git("show", "--name-only", "--format=", commit)
        return "CHANGELOG.md" in touched.split()

    missing = [commit for commit in commits if not covered(commit)]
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


def test_the_suite_job_checks_out_the_history_the_changelog_check_needs():
    """The job itself, parsed, not a string that a comment could satisfy."""

    import yaml

    assert WORKFLOW.exists(), f"{WORKFLOW} is missing"
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    jobs = workflow.get("jobs") or {}
    assert "suite" in jobs, "the workflow has no suite job: " + ", ".join(sorted(jobs))
    steps = jobs["suite"].get("steps") or []
    checkouts = [
        step for step in steps if str(step.get("uses", "")).startswith("actions/checkout")
    ]
    assert checkouts, "the suite job does not check out the repository"
    depth = (checkouts[0].get("with") or {}).get("fetch-depth")
    assert depth in (0, "0"), (
        "the suite job's checkout must use fetch-depth: 0: a shallow clone carries no "
        f"tags, so the tag the changelog check compares against is missing (got {depth!r})"
    )


def test_the_release_tag_still_points_at_the_commit_it_named():
    """The tag is how the check finds the baseline; the commit is the fact."""

    try:
        found = _git("rev-parse", f"{BASE_TAG}^{{commit}}").strip()
    except (subprocess.CalledProcessError, FileNotFoundError) as error:
        pytest.fail(f"cannot resolve {BASE_TAG}: {error}")

    assert found == BASE_TAG_COMMIT, (
        f"{BASE_TAG} now points at {found}, not at the {BASE_TAG_COMMIT} the check was "
        "written against: a moved tag would compare the tree against a different "
        "baseline and report nothing about it"
    )
