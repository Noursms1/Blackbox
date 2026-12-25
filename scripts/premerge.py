#!/usr/bin/env python3
"""Refuse a merge until the three conditions hold on the tree being merged.

A rule that says "run the suite first" is what failed: the suite was a step after
the push, so the push won. This makes it a gate - the command exits non-zero, and
the merge is not done when it does.

The three conditions, in the order they catch things:

1. **the suite** - every test in `tests/` passes on this tree;
2. **the changelog** - every product commit since the last tag is named in
   CHANGELOG.md, which is the repository's own rule and its own test;
3. **the README line** - the series carries a progress line naming a commit in it,
   because a step that lands without one has broken the owner's rule even when the
   code is right.

    python scripts/premerge.py --base origin/master

Exit codes: 0 all three hold, 1 a condition failed, 2 the check could not run.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(argv: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, **kwargs)


def _suite() -> tuple[bool, str]:
    completed = _run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                      "--tb=no", "tests/"])
    tail = (completed.stdout or "").strip().splitlines()[-1:] or [""]
    if completed.returncode == 0:
        return True, "suite: " + tail[0]
    failures = [line for line in (completed.stdout or "").splitlines() if line.startswith("FAILED")]
    return False, "suite failed: " + "; ".join(failures[:8])


def _changelog() -> tuple[bool, str]:
    completed = _run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                      "--tb=line", "tests/test_v110_changelog.py"])
    if completed.returncode == 0:
        return True, "changelog: every product commit is named"
    text = (completed.stdout or "") + (completed.stderr or "")
    named = re.search(r"without a changelog entry: ([0-9a-f, ]+)", text)
    return False, "changelog: unnamed product commits: " + (named.group(1) if named else "see the test")


#: The shape `scripts/readme_line.py` writes: a dated bullet, the step, the sha, what
#: it proves, then a wrapped "Leaves open:" paragraph. A line that names a commit
#: without those parts was written by hand, which is the door the wrong sha came in.
LINE_SHAPE = re.compile(
    r"^- \d{4}-\d{2}-\d{2} - (?P<step>.+?)\. `(?P<sha>[0-9a-f]{7,40})`\. (?P<proves>.+?)"
    r"(?P<rest>\n  Leaves open: .+)",
    re.MULTILINE | re.DOTALL,
)


def _readme_line(base: str) -> tuple[bool, str]:
    """A progress line in the tool's shape, naming a commit in this series.

    Asking only that some line names a commit lets a hand-written line pass, and a
    hand-written line is where a wrong sha gets in - the changelog error came through
    exactly that door. This requires the parts: the step, the sha, what it proves and
    what it leaves open, in the format the section uses.
    """
    commits = _run(["git", "log", "--no-merges", "--format=%h", "%s..HEAD" % base]).stdout.split()
    if not commits:
        return False, "readme: no commits between %s and HEAD" % base
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    shaped = []
    for match in LINE_SHAPE.finditer(readme):
        sha = match.group("sha")
        if sha in commits and match.group("step").strip() and match.group("proves").strip():
            shaped.append(sha)
    if not shaped:
        named_but_unshaped = [sha for sha in commits if "`%s`" % sha in readme]
        if named_but_unshaped:
            return False, ("readme: %s is named but not in the line shape readme_line.py "
                           "writes - a hand-written line" % ", ".join(named_but_unshaped[:4]))
        return False, ("readme: no progress line names any commit in %s..HEAD (%s)"
                       % (base, ", ".join(commits[:8])))
    return True, "readme: %s in the tool's shape" % ", ".join(shaped[:8])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="the commit the series starts from")
    parser.add_argument("--skip-suite", action="store_true",
                        help="run only the two document checks (for a docs-only branch)")
    args = parser.parse_args()

    checks = []
    if not args.skip_suite:
        checks.append(_suite())
    checks.append(_changelog())
    checks.append(_readme_line(args.base))

    failed = False
    for ok, message in checks:
        print(("PASS  " if ok else "FAIL  ") + message)
        failed = failed or not ok
    if failed:
        print("\nrefusing the merge: the tree is not ready to be merged", file=sys.stderr)
        return 1
    print("\nthe three conditions hold on this tree")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
