from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from blackbox.cli import main
from tests.test_v08_helpers import seed_ready_apply


def _head(src: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True).stdout.strip()


def _branch(src: Path) -> str:
    return subprocess.run(["git", "branch", "--show-current"], cwd=src, capture_output=True, text=True, check=True).stdout.strip()


def test_apply_rollback_roundtrip_cli(tmp_path: Path, monkeypatch, capsys) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    base_sha = _head(ctx["src"])

    # Apply via CLI
    res = main(
        [
            "repo",
            "apply",
            "--applied-by",
            "test-applier",
            ctx["name"],
            "--proposal",
            str(ctx["proposal_id"]),
            "--yes",
            "--db",
            str(ctx["db"]),
        ]
    )
    assert res == 0
    captured = capsys.readouterr()
    m = re.search(r"applied_id:\s*(\d+)", captured.out)
    assert m is not None
    applied_id = int(m.group(1))
    applied_branch = _branch(ctx["src"])
    assert applied_branch.startswith("blackbox/apply/")
    assert _head(ctx["src"]) != base_sha

    # Rollback via CLI using captured applied_id
    capsys.readouterr()  # clear
    res = main(
        [
            "repo",
            "rollback",
            ctx["name"],
            "--rollback",
            str(applied_id),
            "--yes",
            "--db",
            str(ctx["db"]),
        ]
    )
    assert res == 0
    captured = capsys.readouterr()
    assert res == 0

    # HEAD restored to base, still on apply branch
    assert _head(ctx["src"]) == base_sha
    assert _branch(ctx["src"]) == applied_branch
