"""Measure a baseline and the deltas after declared edits, and check the D1 case.

The measurement this keeps is the one that found D1: a file that carries a
finding was moved into an ignored directory, and the delta said the file had
been removed - the same rows, the same cause and the same id as a real deletion
of the same file. The corpus is the only place that failure shows up, because it
needs a walk that prunes a directory the tree actually has.

    python scripts/measure_baseline_delta.py --root /path/to/export --out /tmp/bd.json

The corpus is declared before it is measured and recorded in the output: the
root, the file count the baseline listed, the tree digest, the analyser digest
and the subject the two edits are made to. The subject is the first file the
baseline reports a finding in, because a move of a file with no finding changes
no entry and would prove nothing.

Two edits are applied to a fresh copy of the same export, one at a time:

- ``move-into-ignored-directory``: the subject is moved into ``bin/`` beside it,
  which the walk does not enter. Nothing is deleted.
- ``delete``: the subject is deleted. This one is a removal.

The run fails when the two produce the same entries, which is the regression:
a move reported as a removal is a confident false claim about the past.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

EDITS = ("move-into-ignored-directory", "delete")


def _subject(baseline) -> str:
    """The first file with a finding in it, in the order the baseline holds."""

    for item in sorted(baseline.items, key=lambda entry: entry.sort_key()):
        if item.file and item.file in baseline.files:
            return item.file
    return ""


def _apply(edit: str, tree: Path, subject: str) -> str:
    source = tree / subject
    if edit == "delete":
        source.unlink()
        return f"deleted {subject}"
    target = source.parent / "bin" / source.name
    target.parent.mkdir(parents=True, exist_ok=True)
    source.rename(target)
    return f"moved {subject} to {target.relative_to(tree).as_posix()}"


def _rows(delta) -> list[dict]:
    return [
        {
            "shape": entry.shape,
            "label": entry.label,
            "cause": entry.cause,
            "file": (entry.before or entry.after or {}).get("file", ""),
            "basis": entry.basis,
            "content_at": entry.evidence.get("content_at", []),
        }
        for entry in delta.entries
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="an exported tree to measure")
    parser.add_argument("--out", default="", help="where to write the JSON result")
    parser.add_argument("--project", default="corpus", help="the project name both sides carry")
    parser.add_argument(
        "--subject",
        default="",
        help="the file both edits are made to, instead of the first one with a finding",
    )
    args = parser.parse_args(argv)

    from blackbox.baseline import from_tree
    from blackbox.delta import compare

    root = Path(args.root).resolve()
    if not root.is_dir():
        parser.error(f"--root is not a directory: {root}")

    started = time.monotonic()
    baseline = from_tree(root, project=args.project, name="baseline")
    baseline_seconds = time.monotonic() - started
    subject = args.subject or _subject(baseline)
    if args.subject and subject not in baseline.files:
        print(f"--subject {subject} is not a file this baseline listed", file=sys.stderr)
        return 2
    if not subject:
        print(
            "no file in this tree carries a finding, so the move case would compare "
            "two empty deltas and prove nothing: choose another corpus",
            file=sys.stderr,
        )
        return 2

    result = {
        "corpus": {
            "root": str(root),
            "project": args.project,
            "files_listed": len(baseline.files),
            "items": len(baseline.items),
            "tree_digest": baseline.tree_digest,
            "analyser_digest": baseline.analyser_digest,
            "pruned_directories": baseline.pruned_directories(),
            "baseline_seconds": round(baseline_seconds, 1),
            "subject": subject,
        },
        "edits": [],
    }

    for edit in EDITS:
        work = Path(tempfile.mkdtemp(prefix=f"bd-{edit}-")) / root.name
        shutil.copytree(root, work)
        try:
            action = _apply(edit, work, subject)
            started = time.monotonic()
            current = from_tree(work, project=args.project, name=edit)
            delta = compare(baseline, current)
            seconds = time.monotonic() - started
            result["edits"].append(
                {
                    "edit": edit,
                    "action": action,
                    "seconds": round(seconds, 1),
                    "pruned_directories": current.pruned_directories(),
                    "delta_id": delta.id,
                    "counts": delta.counts,
                    "entries": _rows(delta),
                }
            )
        finally:
            shutil.rmtree(work.parent, ignore_errors=True)

    move, delete = result["edits"]
    result["verdict"] = {
        "entries_differ": move["entries"] != delete["entries"],
        "delta_ids_differ": move["delta_id"] != delete["delta_id"],
        "move_is_a_removal": any(row["cause"] == "file_removed" for row in move["entries"]),
    }
    result["verdict"]["passed"] = bool(
        result["verdict"]["entries_differ"]
        and result["verdict"]["delta_ids_differ"]
        and not result["verdict"]["move_is_a_removal"]
    )

    text = json.dumps(result, indent=1, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["verdict"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
