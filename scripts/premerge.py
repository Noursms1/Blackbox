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
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(argv: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, **kwargs)


def _defined_test_functions() -> int:
    """The number a reader can count with the same grep: `def test_` under tests/."""
    return sum(
        1
        for path in (ROOT / "tests").rglob("*.py")
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
        if re.match(r"^\s*def test_", line)
    )


def _suite() -> tuple[bool, str]:
    """The suite, with the number a reader can count beside the number it collected.

    "1,051 collected" is not reproducible from the tree by counting `def test_`,
    because a parameterised test contributes one case per parameter set. So the run
    reports both: the cases it collected, and the test functions defined under
    `tests/`. The difference is the parameterisation, named rather than left for a
    reader to wonder about.
    """
    report = Path(tempfile.mkdtemp()) / "junit.xml"
    completed = _run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                      "--tb=no", "--junitxml=%s" % report, "tests/"])
    cases = None
    try:
        root = ET.parse(str(report)).getroot()
        suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
        cases = sum(int(s.get("tests", 0)) for s in suites)
    except (OSError, ET.ParseError):
        pass
    defined = _defined_test_functions()
    counted = ""
    if cases is not None:
        counted = (" (%d cases collected over %d test functions defined under tests/; "
                   "the difference is parameterised cases)" % (cases, defined))
    if completed.returncode == 0:
        return True, "suite passed" + counted
    failures = [line for line in (completed.stdout or "").splitlines() if line.startswith("FAILED")]
    return False, "suite failed: " + "; ".join(failures[:8]) + counted


def _changelog() -> tuple[bool, str]:
    completed = _run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                      "--tb=line", "tests/test_v110_changelog.py"])
    if completed.returncode == 0:
        return True, "changelog: every product commit is named"
    text = (completed.stdout or "") + (completed.stderr or "")
    named = re.search(r"without a changelog entry: ([0-9a-f, ]+)", text)
    return False, "changelog: unnamed product commits: " + (named.group(1) if named else "see the test")


#: The parts `scripts/readme_line.py` writes into one entry: the date, the step, the
#: sha in backticks, what it proves, and the "Leaves open:" paragraph. A line that
#: names a commit without them was written by hand, which is the door the wrong sha
#: came in through.
DATE = re.compile(r"^- (\d{4}-\d{2}-\d{2})\b")
SHA_IN_LINE = re.compile(r"`([0-9a-f]{7,40})`")


def _entries(readme: str) -> list[tuple[str, str]]:
    """The Progress section split into (sha, entry) pairs, one per bullet."""
    if "## Progress" not in readme:
        return []
    section = readme.split("## Progress", 1)[1]
    section = section.split("\n## ", 1)[0]
    entries, current = [], []
    for line in section.splitlines():
        if line.startswith("- ") and current:
            entries.append("\n".join(current))
            current = [line]
        elif current or line.startswith("- "):
            current.append(line)
    if current:
        entries.append("\n".join(current))
    pairs = []
    for entry in entries:
        found = SHA_IN_LINE.search(entry)
        if found:
            pairs.append((found.group(1), entry))
    return pairs


def _readme_line(base: str) -> tuple[bool, str]:
    """A progress line with all four parts, naming a commit in this series.

    Asking only that some line names a commit lets a hand-written line pass, and a
    hand-written line is where a wrong sha got in - the changelog error came through
    exactly that door. This requires the parts: a date, a step, the sha, what it
    proves and what it leaves open.
    """
    commits = _run(["git", "log", "--no-merges", "--format=%h", "%s..HEAD" % base]).stdout.split()
    if not commits:
        return False, "readme: no commits between %s and HEAD" % base
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    shaped, unshaped = [], []
    for sha, entry in _entries(readme):
        if sha not in commits:
            continue
        has_date = bool(DATE.match(entry))
        has_open = "Leaves open:" in entry
        after_sha = entry.split("`%s`" % sha, 1)[1].strip() if "`%s`" % sha in entry else ""
        if has_date and has_open and after_sha:
            shaped.append(sha)
        else:
            missing = [name for name, ok in (("a date", has_date), ("what it proves", bool(after_sha)),
                                             ("what it leaves open", has_open)) if not ok]
            unshaped.append("%s (missing %s)" % (sha, ", ".join(missing)))
    if unshaped:
        return False, ("readme: a line names a commit in this series without all four "
                       "parts - " + "; ".join(unshaped[:4]))
    if shaped:
        return True, "readme: %s with all four parts" % ", ".join(shaped[:8])
    return False, ("readme: no progress line names any commit in %s..HEAD (%s)"
                   % (base, ", ".join(commits[:8])))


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
