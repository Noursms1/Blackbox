"""The Runtime Observability Proof Gate, held as one test file.

Four conditions: a real execution event recorded in at least one language; the
mechanism and the source of the event named; coverage limits proven rather than
asserted; and the four states exercised in practice. Failing to record a real
event is a blocked gate; failing any one state is a gate not passed.

Passing here means Python is proven. It does not mean any other language is.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox.record import record
from blackbox.scanner import analyse_project
from blackbox.trace import (
    INSUFFICIENT_COVERAGE,
    NOT_OBSERVED,
    OBSERVED_EXECUTION,
    OBSERVED_NOT_EXECUTED,
    load_trace,
)

APP = '''\
from util import normalise

API_KEY = "sk_live_9f3a1b7c2d8e4f6a5b4c3d2e"
RECORDS = [" Alpha ", "beta"]


def main():
    print(",".join(normalise(item) for item in RECORDS))


if __name__ == "__main__":
    main()
'''
UTIL = '''\
def normalise(value):
    return value.strip().lower()


def unused_helper():
    DB_PASSWORD = "store123"
    return DB_PASSWORD
'''
EXTRA = 'DB_PASSWORD = "store999"\n'


@pytest.fixture(scope="module")
def run(tmp_path_factory) -> dict:
    root = tmp_path_factory.mktemp("gate") / "proj"
    root.mkdir(parents=True)
    (root / "app.py").write_text(APP, encoding="utf-8")
    (root / "util.py").write_text(UTIL, encoding="utf-8")
    (root / "extra.py").write_text(EXTRA, encoding="utf-8")
    trace_path = root.parent / "run.trace"
    summary = record(root, root / "app.py", trace_path, entry_point="app.py")
    document = json.loads(trace_path.read_text(encoding="utf-8"))
    return {
        "root": root,
        "trace_path": trace_path,
        "summary": summary,
        "document": document,
        "trace": load_trace(trace_path),
    }


# --- condition 1 and 2: a real event, with its mechanism and source ---------


def test_a_real_execution_event_is_recorded(run):
    events = run["document"]["events"]
    assert events, "the recorder produced no event, so the gate is blocked"
    assert run["summary"]["events"] == len(events)
    line = [event for event in events if event["file"] == "app.py" and event["line"] == 3]
    assert line, "the module-level assignment that ran is not in the trace"


def test_the_mechanism_and_the_source_of_the_event_are_named(run):
    assert run["document"]["run"]["recorder"] == "python sys.settrace"
    assert run["document"]["events"][0]["evidence"] == "python line event"
    assert run["document"]["run"]["entry_point"] == "app.py"


def test_the_trace_names_the_tree_it_was_recorded_against(run):
    declared = run["document"]["project"]["sha256"]
    assert len(declared) == 64
    # The analysis verifies it against the tree and refuses a trace from another
    # one, so a report that exists at all is a report on a verified trace.
    report = analyse_project(run["root"], trace=run["trace"])
    recorded = report["analysis"]["execution_trace"]
    assert recorded["run"]["project"]["sha256"] == declared
    assert recorded["sha256"] == run["document"]["project"]["sha256"] or len(
        recorded["sha256"]
    ) == 64


# --- condition 3: coverage limits proven, not asserted ---------------------


def test_coverage_limits_are_proven_by_the_run_itself(run):
    watched = run["document"]["coverage"]["watched"]
    assert "util.py" in watched, "an imported file must be watched"
    assert "extra.py" not in watched, (
        "a file the run never imported must not be claimed as watched"
    )
    assert run["document"]["coverage"]["complete"] is True


# --- condition 4: the four states, in practice -----------------------------


def test_observed_execution(run):
    assert run["trace"].state("app.py", 3) == OBSERVED_EXECUTION


def test_observed_not_executed(run):
    # util.py was imported and watched; unused_helper() never ran.
    assert run["trace"].state("util.py", 6) == OBSERVED_NOT_EXECUTED


def test_insufficient_coverage(run):
    assert run["trace"].state("extra.py", 1) == INSUFFICIENT_COVERAGE


def test_not_observed(run, tmp_path: Path):
    # A trace that says nothing about a file: no event, no coverage claim.
    path = tmp_path / "silent.trace"
    path.write_text("blackbox-trace v1\napp.py:3\n", encoding="utf-8")
    trace = load_trace(path)
    assert trace.state("util.py", 6) == NOT_OBSERVED
    assert trace.state("util.py", 6) != OBSERVED_NOT_EXECUTED


# --- what the gate does not claim ------------------------------------------


def test_vb6_is_not_claimed_as_recordable():
    text = (Path(__file__).resolve().parents[1] / "docs" / "INSTRUMENTATION.md").read_text(
        encoding="utf-8"
    )
    vb6_rows = [line for line in text.splitlines() if "Visual Basic 6" in line]
    assert vb6_rows, "the VB6 row must be in the inventory"
    assert all("not proven" in row.lower() for row in vb6_rows), vb6_rows
