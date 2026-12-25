#!/usr/bin/env python3
"""Write one progress line into README.md's Progress section.

The owner's rule: every step lands a line in the README naming the commit that
carries it, what it proves and what it leaves open. A line is not a claim that the
step is finished; it says what became measured and what is still not measured.

This is the general form. The first version carried one step's sentence and refused
anything else, so the second step was written by hand - and a hand-written line is
where a wrong sha gets in. It now takes the four facts and writes the line in the
section's existing shape, refusing only when that exact line is already there.

    python scripts/readme_line.py --sha a8150b6 --step "C# call layer" \
        --proves "five call shapes answer, every other call counted by its reason" \
        --leaves-open "ownership, the running-program graph, BCL resolution"

The line is written directly after the last existing entry, so the log stays in the
order the work landed.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HEADING = "## Progress\n"
WRAP = 88


def _wrap(text: str, indent: str = "  ") -> str:
    words = text.split()
    lines, current = [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if len(indent) + len(candidate) > WRAP and current:
            lines.append(indent + current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(indent + current)
    return "\n".join(lines)


def progress_line(step: str, sha: str, proves: str, leaves_open: str) -> str:
    """The line, in the shape the section already uses."""
    head = "- %s - %s. `%s`. %s" % (_today(), step.strip().rstrip("."), sha.strip(), proves.strip())
    return head + "\n" + _wrap("Leaves open: " + leaves_open.strip().rstrip(".") + ".") + "\n"


def _today() -> str:
    import datetime
    return datetime.date.today().isoformat()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True, help="the commit that carries the step")
    parser.add_argument("--step", required=True, help="what landed, a few words")
    parser.add_argument("--proves", required=True, help="what it made measurable")
    parser.add_argument("--leaves-open", required=True, dest="leaves_open",
                        help="what it does not measure")
    parser.add_argument("--readme", default="README.md")
    parser.add_argument("--date", default=None, help="override the date, for a backfilled line")
    args = parser.parse_args()

    if len(args.sha.strip()) < 7:
        print("--sha must be at least seven characters of a real commit", file=sys.stderr)
        return 2

    path = Path(args.readme)
    text = path.read_text(encoding="utf-8")
    if HEADING not in text:
        print("README.md has no '## Progress' section to add to", file=sys.stderr)
        return 1

    line = progress_line(args.step, args.sha, args.proves, args.leaves_open)
    if args.date:
        line = line.replace(_today(), args.date, 1)
    if "`%s`" % args.sha.strip() in text:
        print("README.md already names %s; nothing written" % args.sha.strip(), file=sys.stderr)
        return 1

    start = text.index(HEADING) + len(HEADING)
    following = text.find("\n## ", start)
    if following == -1:
        print("cannot find the end of the '## Progress' section", file=sys.stderr)
        return 1
    section = text[start:following].rstrip("\n")
    path.write_text(text[:start] + section + "\n\n" + line + text[following:], encoding="utf-8")
    print("wrote the progress line naming %s into %s" % (args.sha.strip(), path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
