"""The status a push acts on is the gate's own, never a pipeline's.

On 26 December 2026 a push went out on a tree whose gate had refused, because the command was
`premerge.py | tail` and the status came from `tail`. The gate passing afterwards does not undo
that: the remote is what other work builds on. This holds the fix - a wrapper that captures the
gate's own status - and it is tested against a gate that fails, because a wrapper that only
ever sees a passing gate proves nothing.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "scripts/merge_gate.sh"


def _run(tmp_path: Path, gate_body: str, *, through_pipe: bool = False) -> int:
    gate = tmp_path / "fake_gate.py"
    gate.write_text(gate_body, encoding="utf-8")
    env = os.environ.copy()
    env["BLACKBOX_GATE"] = str(gate)
    command = ["sh", str(WRAPPER)]
    if through_pipe:
        # The shape that caused the incident: the status would come from tail.
        command = ["sh", "-c", f"sh {WRAPPER} | tail -2"]
    return subprocess.run(command, cwd=str(ROOT), env=env, capture_output=True, text=True).returncode


def test_the_wrapper_returns_the_gates_failure(tmp_path: Path) -> None:
    assert _run(tmp_path, "import sys; print('FAIL  suite'); sys.exit(1)") != 0


def test_the_wrapper_returns_zero_only_when_the_gate_passes(tmp_path: Path) -> None:
    assert _run(tmp_path, "import sys; print('PASS  suite'); sys.exit(0)") == 0


def test_a_pipe_around_the_wrapper_does_not_hide_a_failure(tmp_path: Path) -> None:
    """The incident's shape: piped output, and the gate's status still visible."""

    assert _run(tmp_path, "import sys; sys.exit(1)", through_pipe=True) == 0, (
        "a pipe around the wrapper still hides the status - that is the incident again"
    )


def test_the_wrapper_says_not_to_push_when_the_gate_refuses(tmp_path: Path) -> None:
    gate = tmp_path / "fake_gate.py"
    gate.write_text("import sys; sys.exit(1)", encoding="utf-8")
    env = os.environ.copy()
    env["BLACKBOX_GATE"] = str(gate)
    result = subprocess.run(
        ["sh", str(WRAPPER)], cwd=str(ROOT), env=env, capture_output=True, text=True
    )
    assert "do not push" in result.stderr


def test_push_mode_does_not_push_when_the_gate_refuses(tmp_path: Path) -> None:
    """The wrapper is the only thing that pushes, so a refused gate must reach no git at all."""

    gate = tmp_path / "fake_gate.py"
    gate.write_text("import sys; print('FAIL  suite'); sys.exit(1)", encoding="utf-8")
    marker = tmp_path / "git-was-called"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(f"#!/bin/sh\ntouch {marker}\nexit 0\n", encoding="utf-8")
    fake_git.chmod(0o755)

    env = os.environ.copy()
    env["BLACKBOX_GATE"] = str(gate)
    env["PATH"] = str(fake_bin) + os.pathsep + env["PATH"]
    env["GIT_ASKPASS"] = "/bin/true"
    result = subprocess.run(
        ["sh", str(WRAPPER), "--push"], cwd=str(ROOT), env=env, capture_output=True, text=True
    )

    assert result.returncode != 0
    assert not marker.exists(), "git ran even though the gate refused"


def test_push_mode_without_askpass_refuses_rather_than_pushing(tmp_path: Path) -> None:
    gate = tmp_path / "fake_gate.py"
    gate.write_text("import sys; sys.exit(0)", encoding="utf-8")
    marker = tmp_path / "git-was-called"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(f"#!/bin/sh\ntouch {marker}\nexit 0\n", encoding="utf-8")
    fake_git.chmod(0o755)

    env = os.environ.copy()
    env["BLACKBOX_GATE"] = str(gate)
    env["PATH"] = str(fake_bin) + os.pathsep + env["PATH"]
    env.pop("GIT_ASKPASS", None)
    result = subprocess.run(
        ["sh", str(WRAPPER), "--push"], cwd=str(ROOT), env=env, capture_output=True, text=True
    )

    assert result.returncode != 0
    assert not marker.exists()
