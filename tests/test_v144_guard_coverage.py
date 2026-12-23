"""Which paths a guard covers, held to the shape that made it necessary.

The fixture has one install function, one bootstrap written into a child's
startup path, one route that starts its tool through that bootstrap, one route
that starts a tool without it, and one spawn that no route reaches. Each test
names one of those, so a failure says which verdict broke.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from blackbox.callgraph import build_call_graph
from blackbox.guardcoverage import analyse_guard_coverage

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "guard"
INSTALL = "engine.guard.install"


def _texts() -> tuple[dict[str, str], dict[str, str]]:
    texts: dict[str, str] = {}
    languages: dict[str, str] = {}
    for path in sorted(FIXTURE.rglob("*.py")):
        relative = path.relative_to(FIXTURE).as_posix()
        texts[relative] = path.read_text(encoding="utf-8")
        languages[relative] = "Python"
    return texts, languages


@pytest.fixture(scope="module")
def section() -> dict:
    texts, languages = _texts()
    graph = build_call_graph(texts)
    return analyse_guard_coverage(texts, languages, graph, install=INSTALL)


def test_the_install_function_is_the_one_named(section):
    assert [row["install"] for row in section["installs"]] == [INSTALL]


def test_the_bootstrap_is_found_and_its_writer_named(section):
    bootstraps = section["installs"][0]["bootstraps"]
    assert bootstraps, "the bootstrap string was not read"
    assert bootstraps[0]["source_file"] == "engine/bootstrap.py"
    assert bootstraps[0]["installs"] == INSTALL
    writers = {(item["function"], item["file"]) for item in bootstraps[0]["written_by"]}
    assert ("engine.bootstrap.prepare", "engine/bootstrap.py") in writers


def test_the_child_started_through_the_bootstrap_is_covered(section):
    covered = [row for row in section["rows"] if row["verdict"] == "covered"]
    sites = {row["site"] for row in covered}
    assert "engine/runner.py:8" in sites, sites
    row = next(item for item in covered if item["site"] == "engine/runner.py:8")
    assert "bootstrap" in row["reason"]
    assert row["crosses_a_process_boundary"] is True


def test_a_route_that_starts_a_tool_with_no_install_is_not_covered(section):
    uncovered = [row for row in section["rows"] if row["verdict"] == "not covered"]
    assert uncovered, "a spawn reached from a route with no bootstrap must not be covered"
    row = uncovered[0]
    assert row["site"] == "engine/runner.py:12"
    assert row["entry_points"], "the route that reaches it must be named"
    assert row["entry_points"][0][0] == "app.api_raw_run"


def test_a_spawn_no_route_reaches_is_unknown_not_uncovered(section):
    texts, languages = _texts()
    texts["engine/detached.py"] = (
        "import subprocess\n\n\ndef spawn():\n    return subprocess.run(['tool'])\n"
    )
    languages["engine/detached.py"] = "Python"
    graph = build_call_graph(texts)
    local = analyse_guard_coverage(texts, languages, graph, install=INSTALL)
    rows = [row for row in local["rows"] if row["site"] == "engine/detached.py:5"]
    assert rows and rows[0]["verdict"] == "unknown"
    assert "not established here" in rows[0]["reason"]


def test_the_answer_is_deterministic(section):
    texts, languages = _texts()
    graph = build_call_graph(texts)
    again = analyse_guard_coverage(texts, languages, graph, install=INSTALL)
    assert again["stats"] == section["stats"]
    assert [row["site"] for row in again["rows"]] == [row["site"] for row in section["rows"]]


def test_the_section_states_what_it_cannot_see(section):
    limits = " ".join(section["limits"])
    assert "string constants" in limits
    assert "subprocess" in limits
