#!/usr/bin/env python3
"""Rewrite the report goldens from the fixtures, in the format they are committed in.

The goldens are compared byte-for-byte after `stable()`, so how they are written matters as
much as what is in them. `json.dumps` escapes every non-ASCII character unless it is told not
to, and the committed goldens carry UTF-8 - so a regeneration that forgets `ensure_ascii=False`
rewrites thousands of lines to `\\uXXXX` and buries the one field that was meant to change.
That happened once, on 26 December 2026, and the escaped file was reverted rather than kept.
The flag lives here, in the path a regeneration actually takes, so it cannot be forgotten the
next time it is done by hand.

    python scripts/regenerate_goldens.py            # write
    python scripts/regenerate_goldens.py --dry-run  # say what would change, write nothing
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from blackbox.scanner import analyse_project  # noqa: E402
from tests.golden_support import stable  # noqa: E402

PAIRS = (
    ("oldsupply", ROOT / "tests/fixtures/oldsupply", ROOT / "tests/golden/report_oldsupply.json"),
    ("legacy_sample", ROOT / "tests/fixtures/legacy_sample", ROOT / "tests/golden/report_legacy_sample.json"),
)


def changed_fields(old, new, path: str = "") -> list[str]:
    """The dotted paths of every field that differs, so a regeneration is reviewable."""

    out: list[str] = []
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(set(old) | set(new)):
            out += changed_fields(old.get(key), new.get(key), f"{path}.{key}" if path else key)
    elif isinstance(old, list) and isinstance(new, list):
        if len(old) != len(new):
            out.append(f"{path} (list length {len(old)} -> {len(new)})")
        else:
            for index, (a, b) in enumerate(zip(old, new)):
                out += changed_fields(a, b, f"{path}[{index}]")
    elif old != new:
        out.append(path)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="report the diff, write nothing")
    args = parser.parse_args()

    failures = 0
    for name, fixture, golden_path in PAIRS:
        produced = stable(analyse_project(fixture), fixture)
        golden = json.loads(golden_path.read_text(encoding="utf-8"))
        changes = changed_fields(golden, produced)
        print(f"{name}: {len(changes)} changed field(s)")
        for field in changes:
            print(f"  {field}")
        if args.dry_run:
            continue
        golden_path.write_text(
            json.dumps(produced, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
