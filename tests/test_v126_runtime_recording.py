"""Recording a real run, and never turning silence into evidence.

The recorder runs a Python script under the interpreter's line tracer and writes
a v2 trace. These tests hold what that can and cannot prove: a line that ran is
OBSERVED_EXECUTION, a line in a watched file that did not run is
OBSERVED_NOT_EXECUTED, a file the run never imported is INSUFFICIENT_COVERAGE,
and nothing ever upgrades silence to a negative observation.
"""

from __future__ import annotations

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


def _project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text(APP, encoding="utf-8")
    (root / "util.py").write_text(UTIL, encoding="utf-8")
    (root / "extra.py").write_text(EXTRA, encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def recorded(tmp_path_factory) -> tuple[Path, Path]:
    root = _project(tmp_path_factory.mktemp("recorded") / "proj")
    trace_path = root.parent / "run.trace"
    record(root, root / "app.py", trace_path, entry_point="app.py")
    return root, trace_path


def test_the_recorder_writes_a_trace_with_the_project_it_was_recorded_against(recorded):
    root, trace_path = recorded
    document = __import__("json").loads(trace_path.read_text(encoding="utf-8"))
    assert document["format"] == "blackbox-trace/v2"
    assert len(document["project"]["sha256"]) == 64
    assert document["coverage"]["watched"]
    assert document["events"]
    assert all("file" in event and "line" in event for event in document["events"])


def test_a_line_that_ran_is_an_observed_execution(recorded):
    root, trace_path = recorded
    trace = load_trace(trace_path)
    assert trace.state("app.py", 3) == OBSERVED_EXECUTION


def test_a_line_in_a_watched_file_that_did_not_run_is_an_observed_non_execution(recorded):
    root, trace_path = recorded
    trace = load_trace(trace_path)
    # util.py was imported and normalise() ran; unused_helper() never did.
    assert trace.state("util.py", 6) == OBSERVED_NOT_EXECUTED


def test_a_file_the_run_never_imported_is_insufficient_coverage(recorded):
    root, trace_path = recorded
    trace = load_trace(trace_path)
    assert trace.state("extra.py", 1) == INSUFFICIENT_COVERAGE


def test_the_report_carries_the_state_for_every_finding(recorded):
    root, trace_path = recorded
    report = analyse_project(root, trace=load_trace(trace_path))
    states = {item["file"]: item["observation"]["state"] for item in report["probability"]["items"]}
    assert states["app.py"] == OBSERVED_EXECUTION
    assert states["util.py"] == OBSERVED_NOT_EXECUTED
    assert states["extra.py"] == INSUFFICIENT_COVERAGE


def test_a_line_format_trace_never_claims_a_non_execution(tmp_path: Path):
    """Silence is not a negative observation, whatever the file format."""

    root = _project(tmp_path / "proj")
    trace_path = tmp_path / "old.trace"
    trace_path.write_text("blackbox-trace v1\napp.py:3\n", encoding="utf-8")
    trace = load_trace(trace_path)
    assert trace.state("app.py", 3) == OBSERVED_EXECUTION
    assert trace.state("util.py", 6) == NOT_OBSERVED
    assert trace.state("util.py", 6) != OBSERVED_NOT_EXECUTED


def test_incomplete_coverage_never_claims_a_non_execution(tmp_path: Path):
    import json

    root = _project(tmp_path / "proj")
    trace_path = tmp_path / "partial.trace"
    trace_path.write_text(
        json.dumps(
            {
                "format": "blackbox-trace/v2",
                "project": {"id": "proj", "sha256": "", "commit": ""},
                "run": {"id": "r1", "timestamp": "", "entry_point": "app.py", "command": ""},
                "coverage": {"watched": ["util.py"], "complete": False, "limits": "sampled"},
                "events": [{"file": "app.py", "line": 3, "outcome": "executed"}],
            }
        ),
        encoding="utf-8",
    )
    trace = load_trace(trace_path)
    assert trace.state("util.py", 6) == NOT_OBSERVED
    assert trace.state("util.py", 6) != OBSERVED_NOT_EXECUTED


def test_the_recorder_refuses_a_script_outside_the_project(tmp_path: Path):
    root = _project(tmp_path / "proj")
    outsider = tmp_path / "outside.py"
    outsider.write_text("print('x')\n", encoding="utf-8")
    with pytest.raises(ValueError):
        record(root, outsider, tmp_path / "t.trace")
