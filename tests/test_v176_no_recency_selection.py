"""No read on the apply path may pick a row by recency, and the guard trips without a name list.

Three times a recency read was reported removed while still being defined in the file, and a
name-by-name assertion cannot stop a fourth. So the guard reads the modules of the apply path
as text, finds every SQL statement that reads a verification or an approval, and fails on the
shapes that mean "the newest row": a descending order, `MAX(id)`, or an ordered read that
takes one row.

It is a source scan rather than a list of function names, so a new query trips it without
anyone remembering to add a name. And the scan is itself tested: a planted violation has to
make it fail, or the guard proves nothing.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: Every module a query that selects a verification or an approval could live in.
MODULES = (
    ROOT / "blackbox/repo/apply.py",
    ROOT / "blackbox/repo/verify.py",
    ROOT / "blackbox/governance.py",
    ROOT / "blackbox/repo/propose.py",
)

LINKAGE_TABLES = ("verifications", "approvals", "applied_proposals")

#: The shapes that select by recency rather than by identity.
RECENCY = (
    re.compile(r"\bORDER\s+BY\b[^;\"]*\bDESC\b", re.IGNORECASE),
    re.compile(r"\bMAX\s*\(\s*id\s*\)", re.IGNORECASE),
    re.compile(r"\bORDER\s+BY\b[^;\"]*\bLIMIT\s+1\b", re.IGNORECASE),
)

_STRING = re.compile(r'"""(?P<triple>.*?)"""|"(?P<single>(?:[^"\\]|\\.)*)"', re.DOTALL)


_ADJACENT = re.compile(
    r'(?:"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\')(?:\s*(?:"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'))+',
    re.DOTALL,
)


def _join_adjacent(text: str) -> str:
    """Turn `"a" "b"` into one literal before looking for queries.

    A query split across adjacent literals is one statement to Python and several to a naive
    scan: the fragment carrying `ORDER BY id DESC LIMIT 1` need not contain the word SELECT,
    which is exactly how the first version of this guard missed a live recency read.
    """

    def join(match: re.Match[str]) -> str:
        pieces = re.findall(r'"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'', match.group(0))
        body = "".join(a or b for a, b in pieces)
        return '"' + body + '"'

    return _ADJACENT.sub(join, text)


def statements(text: str) -> list[str]:
    """Every string literal in a module that looks like a query on a linkage table."""

    found = []
    for match in _STRING.finditer(_join_adjacent(text)):
        body = match.group("triple") or match.group("single") or ""
        if not re.search(r"\bSELECT\b", body, re.IGNORECASE):
            continue
        if not any(re.search(rf"\b{table}\b", body) for table in LINKAGE_TABLES):
            continue
        found.append(body)
    return found


def violations(text: str) -> list[str]:
    """The recency-shaped reads in one module's text."""

    bad = []
    for body in statements(text):
        for pattern in RECENCY:
            hit = pattern.search(body)
            if hit:
                bad.append(" ".join(body.split())[:160])
                break
    return bad


def test_no_read_on_the_apply_path_selects_by_recency() -> None:
    found: list[str] = []
    for module in MODULES:
        found.extend(f"{module.name}: {item}" for item in violations(module.read_text(encoding="utf-8")))
    assert not found, "a read on the apply path selects a row by recency:\n" + "\n".join(found)


def test_the_scan_actually_finds_the_queries_it_judges() -> None:
    """A scan that finds nothing passes every time, which is the false pass this guards."""

    apply_text = (ROOT / "blackbox/repo/apply.py").read_text(encoding="utf-8")
    found = statements(apply_text)
    assert len(found) >= 3, found
    assert any("FROM verifications" in body for body in found), found
    assert any("FROM applied_proposals" in body for body in found), found

    governance_text = (ROOT / "blackbox/governance.py").read_text(encoding="utf-8")
    assert any("FROM approvals" in body for body in statements(governance_text))


def test_the_guard_trips_on_a_planted_violation() -> None:
    """A guard that cannot fail is not a guard."""

    planted = (
        'row = conn.execute(\n'
        '    "SELECT * FROM verifications WHERE project_id = ? ORDER BY id DESC LIMIT 1",\n'
        '    (1,),\n'
        ').fetchone()\n'
    )
    assert violations(planted), "the scan did not notice a descending, single-row read"

    also = 'x = conn.execute("SELECT MAX(id) FROM approvals").fetchone()\n'
    assert violations(also), "the scan did not notice a MAX(id) read"

    allowed = (
        'rows = conn.execute(\n'
        '    "SELECT * FROM verifications WHERE project_id = ? AND proposal_id = ? ORDER BY id",\n'
        '    (1, 2),\n'
        ').fetchall()\n'
    )
    assert not violations(allowed), "the scan flagged a read that returns every row"
