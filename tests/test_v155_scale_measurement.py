"""The scale number must be reproducible from the tree.

The 2,000-file ladder in the changelog was measured by hand and only the results
were written down, so nobody could re-run it. `scripts/measure_scale.py` is the
generator that was missing: it writes the corpus, runs the engine on it and
records what it cost. These tests hold the generator to what it says it wrote,
and hold one real run end to end at a size small enough for a test.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "measure_scale.py"


def test_the_generator_writes_exactly_the_files_it_says_it_wrote(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    from measure_scale import generate

    root = tmp_path / "corpus"
    written = generate(root, 12, functions_per_file=5)

    files = sorted(root.glob("*.py"))
    assert len(files) == 12 == written["files_written"]
    assert written["functions_written"] == 12 * 6  # five step functions and one helper each
    assert written["bytes_written"] == sum(len(p.read_text(encoding="utf-8").encode("utf-8")) for p in files)

    text = files[0].read_text(encoding="utf-8")
    assert "def helper_0(value):" in text
    assert "def step_0_4(value):" in text
    # Each function calls the one before it, so the call layer has real work.
    assert "total = step_0_3(value)" in text


def test_a_measured_size_records_the_engine_exit_code_beside_the_report(tmp_path):
    """'It finished' and 'a file is there' are two facts, and both are recorded."""

    out = tmp_path / "one.json"
    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--size",
            "20",
            "--functions-per-file",
            "3",
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    assert completed.returncode == 0, completed.stderr[-2000:]
    point = json.loads(out.read_text(encoding="utf-8"))
    assert point["files"] == 20
    assert point["files_written"] == 20
    assert point["exit_code"] == 0
    assert point["report_written"] is True
    assert point["report_bytes"] > 0
    assert point["seconds"] > 0
    assert point["peak_rss_mb"] > 0


def test_the_document_states_its_unit_and_its_corpus(tmp_path):
    """A number without its unit and its corpus is the defect this script fixes."""

    out = tmp_path / "ladder.json"
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), "--ladder", "--sizes", "5", "10", "--functions-per-file", "2", "--out", str(out)],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    assert completed.returncode == 0, completed.stderr[-2000:]
    document = json.loads(out.read_text(encoding="utf-8"))
    assert document["unit"] == "files"
    assert "generated Python modules" in document["corpus"]
    assert [point["files"] for point in document["points"]] == [5, 10]
    assert all(point["exit_code"] == 0 for point in document["points"])
    # Each point is its own process, so each peak belongs to its own run.
    assert all(point["peak_rss_mb"] > 0 for point in document["points"])
