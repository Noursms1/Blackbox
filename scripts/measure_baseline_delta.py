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

Four edits are applied to a fresh copy of the same export, one at a time:

- ``move-into-ignored-directory``: the subject is moved into ``bin/`` beside it,
  which the walk does not enter. Nothing is deleted.
- ``delete``: the subject is deleted. This one is a removal.
- ``add-text-file-nothing-reads``: a file is added in an ordinary directory. Its
  language is one no analyser knows, so the only thing that reads it is the text
  pass, and the delta has to say what happened to it rather than stay silent.
- ``add-file-in-ignored-directory``: the same file is added under ``bin/``, which
  the walk does not enter at all. The file is in neither side's file list and the
  tree digest does not move, so the only thing that can see it is the record of
  what the pruned directory held.

The run fails when the move and the deletion produce the same entries (a move
reported as a removal is a confident false claim about the past), and when either
addition produces no entry and no refusal (silence about a change is the other
false claim: that nothing happened).

The baseline also reports what it recorded about the files no analyser read, so the
two defects that were about the record rather than the comparison are visible in
the same output: every not-analysed file carries a reason, and a file the text pass
read says so.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

EDITS = (
    "move-into-ignored-directory",
    "delete",
    "add-text-file-nothing-reads",
    "add-file-in-ignored-directory",
)

#: A file whose extension no analyser knows, carrying a literal secret. The text pass
#: reads it; no language rule does.
ADDED_FILE = "Module1.vb"
ADDED_TEXT = 'password = "Sup3rS3cretValue!"\n'
IGNORED_ADDED_FILE = "bin/Module1.vb"


def _subject(baseline) -> str:
    """The first file with a finding in it, in the order the baseline holds."""

    for item in sorted(baseline.items, key=lambda entry: entry.sort_key()):
        if item.file and item.file in baseline.files:
            return item.file
    return ""


def _apply(edit: str, tree: Path, subject: str) -> str:
    source = tree / subject
    if edit == "add-text-file-nothing-reads":
        target = tree / ADDED_FILE
        target.write_text(ADDED_TEXT, encoding="utf-8")
        return f"added {ADDED_FILE}"
    if edit == "add-file-in-ignored-directory":
        target = tree / IGNORED_ADDED_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(ADDED_TEXT, encoding="utf-8")
        return f"added {IGNORED_ADDED_FILE}"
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
            "coverage": dict(baseline.coverage),
            "items_in_files_not_read_whole": sorted(
                {
                    entry.file
                    for entry in baseline.items
                    if not (baseline.files.get(entry.file) and baseline.files[entry.file].read_whole)
                }
            ),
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

    move, delete, added, added_ignored = result["edits"]
    verdict = {
        "entries_differ": move["entries"] != delete["entries"],
        "delta_ids_differ": move["delta_id"] != delete["delta_id"],
        "move_is_a_removal": any(row["cause"] == "file_removed" for row in move["entries"]),
        # An addition the analysis read: an entry naming the file.
        "added_file_has_an_entry": any(
            (row.get("file") or "") == ADDED_FILE for row in added["entries"]
        ),
        # An addition inside a directory the walk never enters: the file is in neither
        # file list, so only the pruned directory's recorded state can report it.
        "added_file_in_ignored_directory_has_an_entry": bool(added_ignored["entries"]),
        "baseline_reasons_cover_not_analysed": (
            sum((result["corpus"]["coverage"].get("reasons") or {}).values())
            == result["corpus"]["coverage"].get("not_analysed")
        ),
        "items_in_files_not_read_whole": result["corpus"]["items_in_files_not_read_whole"],
    }
    verdict["passed"] = bool(
        verdict["entries_differ"]
        and verdict["delta_ids_differ"]
        and not verdict["move_is_a_removal"]
        and verdict["added_file_has_an_entry"]
        and verdict["added_file_in_ignored_directory_has_an_entry"]
        and verdict["baseline_reasons_cover_not_analysed"]
        and not verdict["items_in_files_not_read_whole"]
    )
    result["verdict"] = verdict

    text = json.dumps(result, indent=1, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["verdict"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
