"""A bounded walk says where it stopped, and the bound is named in one place.

The pattern is archify's: a named block of limits, and an exhausted budget
recorded as an explicit unknown rather than as a short answer that reads like a
whole one. These tests hold the registry, the record it produces, and the two
walks that used to carry their bound as a literal.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox import datafiles, guardcoverage, limits  # noqa: E402


def test_every_bound_is_named_and_states_what_reaching_it_costs():
    for name, bound in limits.BOUNDS.items():
        assert bound.name == name
        assert bound.value > 0
        assert bound.unit
        assert bound.kind in {"walk", "run"}
        assert bound.consequence


def test_an_observation_under_the_bound_is_not_reported_as_reached():
    registry = limits.Limits()
    assert registry.observe("chain_depth", 3) is False
    section = registry.section()
    assert section["reached"] == []
    row = next(item for item in section["budgets"] if item["limit"] == "chain_depth")
    assert row["observed"] == 3
    assert row["reached"] is False
    assert row["consequence"] == ""


def test_reaching_the_bound_names_the_consequence():
    registry = limits.Limits()
    assert registry.observe("chain_depth", limits.value_of("chain_depth")) is True
    section = registry.section()
    assert section["reached"] == ["chain_depth"]
    row = next(item for item in section["budgets"] if item["limit"] == "chain_depth")
    assert row["consequence"] == limits.BOUNDS["chain_depth"].consequence


def test_the_largest_observation_is_the_one_kept():
    registry = limits.Limits()
    registry.observe("entry_points_per_read", 2)
    registry.observe("entry_points_per_read", 5)
    registry.observe("entry_points_per_read", 1)
    row = next(
        item for item in registry.section()["budgets"] if item["limit"] == "entry_points_per_read"
    )
    assert row["observed"] == 5
    assert row["reached"] is True


def test_a_walk_that_stopped_is_recorded_without_a_measurement():
    registry = limits.Limits()
    registry.touch("entry_paths_per_install")
    section = registry.section()
    assert section["reached"] == ["entry_paths_per_install"]
    row = next(item for item in section["budgets"] if item["limit"] == "entry_paths_per_install")
    assert row["observed"] == limits.value_of("entry_paths_per_install")


def test_an_unmeasured_bound_is_absent_rather_than_reported_as_far_away():
    section = limits.Limits().section()
    assert section["budgets"] == []
    assert "not the same as being far from it" in section["note"]


def test_the_two_walks_read_their_bound_from_the_registry():
    """No literal survives where a named bound exists."""

    assert datafiles.MAX_CHAIN_DEPTH == limits.value_of("chain_depth")

    source = Path(guardcoverage.__file__).read_text(encoding="utf-8")
    assert 'limit: int = limits.value_of("entry_paths_per_install")' in source
    assert "limit: int = 4" not in source


def test_a_truncated_walk_is_marked_on_the_row(monkeypatch):
    """A row whose entry-point walk stopped at the bound says so."""

    texts = {
        "pkg/guard.py": "def install():\n    return 1\n",
        "pkg/a.py": "from pkg import guard\n\n\ndef a():\n    return guard.install()\n",
    }
    languages = {path: "Python" for path in texts}
    graph = {
        "nodes": [
            {"id": "pkg.guard.install", "label": "install", "path": "pkg/guard.py", "kind": "function", "line": 1, "language": "Python"},
            {"id": "pkg.a.a", "label": "a", "path": "pkg/a.py", "kind": "function", "line": 4, "language": "Python"},
        ],
        "edges": [{"source": "pkg.a.a", "target": "pkg.guard.install", "file": "pkg/a.py", "line": 5}],
        "unresolved": {"count": 0, "by_reason": {}, "items": []},
        "stats": {},
    }
    result = guardcoverage.analyse_guard_coverage(texts, languages, graph)
    rows = [row for row in result["rows"] if row["path"] == "call"]
    assert rows and all("entry_points_truncated" in row for row in rows)
