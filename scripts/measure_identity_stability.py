"""How many finding identities move when the source moves, on a real tree.

Two questions, one tree:

- a file is reformatted (trailing space, blank lines, indentation): how many
  identities change?
- a file is genuinely edited (a statement's call changes): how many change, and
  are they the ones on the edited statement or is the change collateral?

The measurement is run twice on the same tree: once with the rule the ledger used
before this change (reason code + path + excerpt, so the path was the identity)
and once with the shape rule the ledger and the report share now. The numbers go
in docs/FINDING_IDENTITY.md; this script produces them, it does not state them.

    python3 scripts/measure_identity_stability.py --path <tree> [--path <tree>]

Nothing is written inside the tree: every mutation is applied to a copy.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox.ledger.engine import _collect_findings_for_project  # noqa: E402
from blackbox.ledger.fingerprint import compute_fingerprint  # noqa: E402
from blackbox.paths import collect_source_files  # noqa: E402

TEXT_SUFFIXES = {
    ".asp", ".bas", ".cls", ".frm", ".vbp", ".vb", ".py", ".js", ".ts", ".java",
    ".rb", ".go", ".sql", ".cbl", ".cob", ".ini", ".cfg", ".json", ".md", ".html",
    ".htm", ".xml", ".yml", ".yaml", ".sh", ".txt",
}


def identities(root: Path) -> tuple[dict[str, str], dict[str, str], int]:
    """Every finding's id under both rules, keyed so a finding pairs with itself.

    The key is the file's name and the finding's position within that file. It
    survives a rename (the name does not change), a move into another directory
    and a line shift, so the two rules are compared on the same findings. It is a
    pairing device for this measurement, never an identity.
    """

    findings, _file_meta, _in_degree, _unmapped = _collect_findings_for_project(root)
    out: dict[str, str] = {}
    legacy: dict[str, str] = {}
    seen: dict[str, int] = {}
    ambiguous = 0
    for finding in findings:
        name = Path(finding.file_path).name
        seen[name] = seen.get(name, 0) + 1
        key = f"{name}#{seen[name]}"
        out[key] = str(finding.fingerprint)
        legacy[key] = compute_fingerprint(
            finding.reason_code.value, finding.file_path, finding.excerpt
        )
        if finding.identity_status != "unique":
            ambiguous += 1
    return out, legacy, ambiguous


def _text_files(root: Path) -> list[Path]:
    paths, _skipped = collect_source_files(root)
    return [p for p in paths if p.suffix.lower() in TEXT_SUFFIXES]


def reformat(root: Path) -> None:
    """Whitespace only: no token of any language changes meaning."""

    for path in _text_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        lines = [line.rstrip() for line in text.splitlines()]
        text = "\n".join(lines)
        text = re.sub(r"\n{3,}", "\n\n", text)
        path.write_text(text + "\n", encoding="utf-8")


def move_files(root: Path) -> None:
    """Every source file into one subdirectory: same content, new path."""

    for index, path in enumerate(_text_files(root)):
        # The name is kept: a rename is a separate fact from a move, and this
        # mutation is a move.
        target = root / "moved" / f"{index:05d}"
        target.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(target / path.name))


def genuine_edit(root: Path) -> tuple[int, str]:
    """Change the call in the first finding's statement, and count what moves.

    One statement is edited: a second argument is added to its call. The text of
    that statement changes shape, so the finding on it is a different finding, and
    nothing else in the tree is touched.
    """

    findings, _file_meta, _in_degree, _unmapped = _collect_findings_for_project(root)
    target = next(
        (
            finding
            for finding in findings
            if finding.line and finding.file_path and finding.excerpt
        ),
        None,
    )
    if target is None:
        return 0, ""
    path = root / target.file_path
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    index = int(target.line) - 1
    if index < 0 or index >= len(lines):
        return 0, ""
    statement = lines[index]
    edited = statement.replace("(", '("edited", ', 1) if "(" in statement else statement + ' & "edited"'
    lines[index] = edited
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1, f"{target.file_path}:{target.line}"


def changed(before: dict[str, str], after: dict[str, str]) -> tuple[int, int]:
    """(identities that changed, findings that exist in both runs)."""

    shared = set(before) & set(after)
    moved = sum(1 for key in shared if before[key] != after[key])
    return moved, len(shared)


def measure(root: Path) -> None:
    baseline_new, baseline_legacy, ambiguous = identities(root)
    print(f"\n== {root}")
    print(f"   findings: {len(baseline_new)}   ids that carry a place: {ambiguous}")
    print(f"   {'mutation':<24}{'shape: changed':>16}{'legacy: changed':>18}{'of':>8}")

    for label, mutate in (
        ("reformatted", reformat),
        ("every file moved", move_files),
        ("one statement edited", genuine_edit),
    ):
        work = Path(tempfile.mkdtemp())
        try:
            tree = work / "tree"
            shutil.copytree(root, tree)
            mutate(tree)
            after_new, after_legacy, _ = identities(tree)
            new_moved, shared = changed(baseline_new, after_new)
            legacy_moved, _ = changed(baseline_legacy, after_legacy)
            print(f"   {label:<24}{new_moved:>16}{legacy_moved:>18}{shared:>8}")
        finally:
            shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--path",
        action="append",
        default=None,
        help="tree to measure; repeatable. Default: the archive tree in this repository.",
    )
    args = parser.parse_args()
    roots = [Path(p) for p in (args.path or ["archive/cipherlang-export-2026-11-15/blackbox-tree"])]
    for root in roots:
        if not root.is_dir():
            print(f"not a directory: {root}", file=sys.stderr)
            return 2
        measure(root.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
