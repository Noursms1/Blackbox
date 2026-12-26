from __future__ import annotations

from pathlib import Path

import pytest

from blackbox.cli import main
from tests.test_v08_helpers import fixed_patch, seed_project_and_item, seed_workspace


def _run_propose(home: Path, db: Path, name: str, item_id: int, out: Path | None = None) -> int:
    import os

    os.environ["BLACKBOX_HOME"] = str(home)
    args = [
        "repo", "propose", name, "--item", str(item_id),
        "--requested-by", "blackbox", "--db", str(db),
    ]
    if out is not None:
        args += ["--out", str(out)]
    return main(args)


def test_propose_cli_happy_path(tmp_path: Path) -> None:
    home, db, src = seed_workspace(tmp_path)
    project_id, item_id = seed_project_and_item(home, db, "demo", src)
    res = _run_propose(home, db, "demo", item_id)
    assert res == 0
    # A secret proposal is an intent: nothing is written, so nothing can leak. The
    # masked view is printed, not stored.
    proposals_dir = home / "workspaces" / "demo" / "proposals"
    assert not proposals_dir.exists() or list(proposals_dir.glob("*.patch")) == []


def test_propose_cli_refuses_unknown_item(tmp_path: Path) -> None:
    home, db, src = seed_workspace(tmp_path)
    seed_project_and_item(home, db, "demo", src)
    res = _run_propose(home, db, "demo", 999999)
    assert res == 2


def test_propose_cli_out_honored(tmp_path: Path) -> None:
    home, db, src = seed_workspace(tmp_path)
    project_id, item_id = seed_project_and_item(home, db, "demo", src)
    out = tmp_path / "custom.patch"
    res = _run_propose(home, db, "demo", item_id, out=out)
    assert res == 0
    assert out.exists()
    # What `--out` writes for an intent is the masked view: the change, without the value.
    text = out.read_text(encoding="utf-8")
    assert text.startswith("--- a/")
    assert "SuperSecret123" not in text
