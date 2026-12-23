"""Which routes start a tool with the scope they authorised.

The fixture holds the three cases the question turns on: a route that passes a
scope, a route that starts the same tool without one, and a route whose start
site is a call the layer can read while its chain has no scope at all.
"""

from __future__ import annotations

import json
from pathlib import Path

from blackbox.callgraph import build_call_graph
from blackbox.routes import analyse_route_scope

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "routes"


def _texts() -> tuple[dict[str, str], dict[str, str]]:
    texts: dict[str, str] = {}
    languages: dict[str, str] = {}
    for path in sorted(FIXTURE.rglob("*.py")):
        relative = path.relative_to(FIXTURE).as_posix()
        texts[relative] = path.read_text(encoding="utf-8")
        languages[relative] = "Python"
    return texts, languages


def _section() -> dict:
    texts, languages = _texts()
    graph = build_call_graph(texts, languages)
    return analyse_route_scope(texts, languages, graph, None)


def test_a_route_that_passes_the_scope_is_covered():
    section = _section()
    covered = [row for row in section["start_sites"] if row["verdict"] == "covered"]
    assert covered, section["start_sites"]
    assert any(row["site"] == "app.py:9" for row in covered), [r["site"] for r in covered]


def test_a_route_that_starts_the_tool_without_the_scope_is_reported_unscoped():
    section = _section()
    unscoped = [row for row in section["start_sites"] if row["verdict"] == "unscoped"]
    assert unscoped, section["start_sites"]
    assert any(row["site"] == "app.py:28" for row in unscoped), [r["site"] for r in unscoped]


def test_the_routes_that_reach_a_start_are_named():
    section = _section()
    names = {path[0] for row in section["start_sites"] for path in row["routes"]}
    assert "app.api_run_tool" in names, names
    assert section["stats"]["routes_reaching_a_start"] >= 2


def test_a_start_site_the_layer_cannot_see_is_unknown_and_not_unscoped():
    texts, languages = _texts()
    graph = build_call_graph(texts, languages)
    section = analyse_route_scope(
        texts, languages, graph, [{"function": "engine.runner.never_called"}]
    )
    unknown = [
        row
        for row in section["start_sites"]
        if row["starts"] == "engine.runner.never_called"
    ]
    assert unknown, section["start_sites"]
    assert all(row["verdict"] == "unknown" for row in unknown)
    assert "no call to this function was found" in unknown[0]["reason"]


def test_the_section_states_what_it_does_not_establish():
    limits = " ".join(_section()["limits"])
    assert "separate questions" in limits
    assert "not a call in the tree" in limits


def test_the_answer_is_deterministic():
    first = _section()
    second = _section()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
