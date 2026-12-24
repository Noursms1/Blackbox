"""Every skip in the suite is named, classified, and not decorative by accident.

A skip whose condition is absent in the environment it runs in is a check that
exists in the name and not in the place that matters. This test reads the source
and the inventory together: a skip that is not listed fails, a listed row without
one of the three classifications fails, and a row for a skip that no longer
exists fails too, so the file cannot drift away from the code.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
INVENTORY = ROOT / "docs/SKIP_INVENTORY.md"
SELF = Path(__file__).name

CONSTRUCTS = {
    "pytest.skip": re.compile(r"pytest\.skip\("),
    "pytest.importorskip": re.compile(r"pytest\.importorskip\("),
    "pytest.mark.skipif": re.compile(r"pytest\.mark\.skipif\("),
    "pytest.mark.skip": re.compile(r"pytest\.mark\.skip\("),
}
CLASSIFICATIONS = ("legitimate", "decorative", "belongs in another job")

_DOUBLE = re.compile(r'reason\s*=\s*"([^"]*)"')
_SINGLE = re.compile(r"reason\s*=\s*'([^']*)'")
_ANY_STRING = re.compile(r'"([^"]*)"|\'([^\']*)\'')


def _reason(window: str) -> str:
    for pattern in (_DOUBLE, _SINGLE):
        found = pattern.search(window)
        if found is not None:
            return found.group(1)
    first = _ANY_STRING.search(window)
    if first is None:
        return ""
    return first.group(1) if first.group(1) is not None else first.group(2)


def _sites() -> list[tuple[str, int, str, str]]:
    """Every skip in tests/, as (path, line, construct, reason)."""

    sites: list[tuple[str, int, str, str]] = []
    for path in sorted(TESTS.rglob("*.py")):
        if path.name == SELF:
            continue
        text = path.read_text(encoding="utf-8")
        for construct, pattern in CONSTRUCTS.items():
            for match in pattern.finditer(text):
                window = text[match.start() : match.start() + 500]
                line = text.count("\n", 0, match.start()) + 1
                sites.append(
                    (path.relative_to(ROOT).as_posix(), line, construct, _reason(window))
                )
    return sites


def _rows() -> list[str]:
    return [
        line
        for line in INVENTORY.read_text(encoding="utf-8").splitlines()
        if line.startswith("| `tests/")
    ]


def test_the_inventory_exists_and_lists_skips():
    assert INVENTORY.exists(), f"{INVENTORY} is missing"
    assert _rows(), "the inventory lists no skip; it would prove nothing"


def test_every_skip_in_the_suite_is_named_in_the_inventory():
    rows = _rows()
    missing = []
    for path, line, construct, reason in _sites():
        named = [
            row
            for row in rows
            if path in row and (reason in row if reason else construct in row)
        ]
        if not named:
            missing.append(f"{path}:{line} {construct} ({reason or 'no reason given'})")
    assert not missing, "skips that are not in docs/SKIP_INVENTORY.md: " + "; ".join(missing)


def test_the_inventory_names_no_skip_the_suite_no_longer_has():
    sites = _sites()
    stale = []
    for row in _rows():
        path = row.split("`")[1] if "`" in row else ""
        reasons = [reason for p, _, _, reason in sites if p == path and reason and reason in row]
        if not reasons:
            stale.append(row[:120])
    assert not stale, "rows with no skip behind them: " + "; ".join(stale)


def test_every_row_is_classified_as_one_of_the_three_things():
    unclassified = [
        row[:120]
        for row in _rows()
        if not any(word in row for word in CLASSIFICATIONS)
    ]
    assert not unclassified, "rows without a classification: " + "; ".join(unclassified)
