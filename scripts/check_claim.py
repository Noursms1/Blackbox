#!/usr/bin/env python3
"""Answer a claim about this tree: true, or not found.

Every claim this repository makes about itself has the same four shapes - a commit
exists, a path exists at a commit, a line says something, a count is what it says -
and checking them by hand is how three of them were wrong in one night. This script
takes one claim and answers it against the tree, so a reader can check a sentence
instead of trusting it.

    python scripts/check_claim.py --sha 8bca9d5
    python scripts/check_claim.py --sha 8bca9d5 --path docs/PROGRAMME.md
    python scripts/check_claim.py --path docs/PROGRAMME.md --line 124
    python scripts/check_claim.py --path LICENSE --grep "does not exist yet"
    python scripts/check_claim.py --path tests --count "def test_" --expect 998
    python scripts/check_claim.py --root /tmp/other-tree --path LICENSE --grep "notices"

`--grep` matches on whitespace-normalised text unless `--literal` is given, because
a sentence that wraps across a line break is exactly the claim a literal search
misses: `LICENSE` carried "the third-party notice, which does not / exist yet" and a
literal grep reported it corrected.

Exit status is 0 when every claim in the invocation is true and 1 when any is not
found, so it can gate a landing as well as answer a question.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: The tree a claim is checked against. Set by ``--root`` so a test can point the
#: checker at a tree it built, rather than at this repository.
_TREE = ROOT


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=_TREE, capture_output=True, text=True)


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def check_sha(sha: str) -> tuple[bool, str]:
    if _git("cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
        return False, f"sha {sha}: not a commit in this repository"
    subject = _git("log", "-1", "--format=%h %s", sha).stdout.strip()
    return True, f"sha {sha}: {subject}"


def check_path(path: str, sha: str) -> tuple[bool, str]:
    spec = f"{sha}:{path}" if sha else path
    if sha:
        result = _git("cat-file", "-e", spec)
        if result.returncode != 0:
            return False, f"path {path}: not in {sha}"
        return True, f"path {path}: present at {sha}"
    target = _TREE / path
    if not target.exists():
        return False, f"path {path}: not in the working tree"
    return True, f"path {path}: present in the working tree"


def _read(path: str, sha: str) -> tuple[bool, str]:
    if sha:
        result = _git("show", f"{sha}:{path}")
        if result.returncode != 0:
            return False, f"path {path}: not in {sha}"
        return True, result.stdout
    target = _TREE / path
    if not target.is_file():
        return False, f"path {path}: not a file in the working tree"
    return True, target.read_text(encoding="utf-8", errors="replace")


def _read_tree(path: str) -> tuple[bool, str]:
    """Every text file under a directory, so a count can be about a directory."""

    base = _TREE / path
    if not base.is_dir():
        return False, f"path {path}: not a directory in the working tree"
    parts = []
    for candidate in sorted(base.rglob("*")):
        if candidate.is_file() and "__pycache__" not in candidate.parts:
            parts.append(candidate.read_text(encoding="utf-8", errors="replace"))
    return True, "\n".join(parts)


def check_line(path: str, line: int, sha: str) -> tuple[bool, str]:
    ok, text = _read(path, sha)
    if not ok:
        return False, text
    lines = text.splitlines()
    if line < 1 or line > len(lines):
        return False, f"{path}:{line}: the file has {len(lines)} lines"
    return True, f"{path}:{line}: {lines[line - 1].strip()[:160]}"


def check_grep(path: str, needle: str, sha: str, literal: bool) -> tuple[bool, str]:
    ok, text = _read(path, sha)
    if not ok:
        return False, text
    haystack = text if literal else _flat(text)
    hay = needle if literal else _flat(needle)
    where = f"{path}" + (f" at {sha}" if sha else "")
    if hay in haystack:
        return True, f"{where}: contains {needle!r}"
    return False, f"{where}: does not contain {needle!r}"


def check_count(path: str, pattern: str, expect: int, sha: str) -> tuple[bool, str]:
    if not sha and (_TREE / path).is_dir():
        ok, text = _read_tree(path)
    else:
        ok, text = _read(path, sha)
    if not ok:
        return False, text
    found = len(re.findall(pattern, text, flags=re.MULTILINE))
    where = f"{path}" + (f" at {sha}" if sha else "")
    if found == expect:
        return True, f"{where}: {pattern!r} occurs {found} times, as claimed"
    return False, f"{where}: {pattern!r} occurs {found} times, the claim says {expect}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sha", default="", help="a commit the claim is about")
    parser.add_argument("--path", default="", help="a path the claim is about")
    parser.add_argument("--line", type=int, default=0, help="a line number in --path")
    parser.add_argument("--grep", default="", help="text --path must contain")
    parser.add_argument("--literal", action="store_true",
                        help="match --grep literally instead of on normalised whitespace")
    parser.add_argument("--count", default="", help="a regular expression to count in --path")
    parser.add_argument("--expect", type=int, default=None, help="the count the claim states")
    parser.add_argument("--root", default="", help="the tree to check against (default: this one)")
    args = parser.parse_args(argv)

    global _TREE
    if args.root:
        _TREE = Path(args.root).resolve()

    if not any([args.sha, args.path]):
        parser.error("a claim needs at least a --sha or a --path")

    results: list[tuple[bool, str]] = []
    if args.sha:
        results.append(check_sha(args.sha))
    if args.path and not (args.line or args.grep or args.count):
        results.append(check_path(args.path, args.sha))
    if args.path and args.line:
        results.append(check_line(args.path, args.line, args.sha))
    if args.path and args.grep:
        results.append(check_grep(args.path, args.grep, args.sha, args.literal))
    if args.path and args.count:
        if args.expect is None:
            parser.error("--count needs --expect: a count without the claimed number is not a claim")
        results.append(check_count(args.path, args.count, args.expect, args.sha))

    for ok, message in results:
        print(("true      " if ok else "not found ") + message)
    return 0 if all(ok for ok, _ in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
