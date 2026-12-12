from __future__ import annotations

from pathlib import Path

import pytest

from blackbox.cli import main
from tests.test_v08_helpers import seed_project_and_item, seed_workspace


def _run_verify(home: Path, db: Path, name: str, patch: Path, item_id: int | None = None) -> int:
    import os

    os.environ["BLACKBOX_HOME"] = str(home)
    args = ["repo", "verify", name, "--patch", str(patch), "--db", str(db)]
    if item_id is not None:
        args += ["--item", str(item_id)]
    return main(args)


def _write_patch(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def test_verify_cli_fixed_exit_0(tmp_path: Path) -> None:
    home, db, src = seed_workspace(tmp_path)
    project_id, item_id = seed_project_and_item(home, db, "demo", src)
    patch = tmp_path / "fix.patch"
    _write_patch(
        patch,
        "--- a/config.ini\n+++ b/config.ini\n@@ -1 +1 @@\n-password=SuperSecret123\n+password=\n",
    )
    res = _run_verify(home, db, "demo", patch, item_id)
    assert res == 0


def test_verify_cli_not_fixed_exit_2(tmp_path: Path) -> None:
    home, db, src = seed_workspace(tmp_path)
    project_id, item_id = seed_project_and_item(home, db, "demo", src)
    patch = tmp_path / "noop.patch"
    _write_patch(
        patch,
        "--- a/config.ini\n+++ b/config.ini\n@@ -1 +1,2 @@\n password=SuperSecret123\n+# comment\n",
    )
    res = _run_verify(home, db, "demo", patch, item_id)
    assert res == 2


def test_verify_cli_regressed_exit_3(tmp_path: Path) -> None:
    home, db, src = seed_workspace(tmp_path)
    project_id, item_id = seed_project_and_item(home, db, "demo", src)
    patch = tmp_path / "bad.patch"
    _write_patch(
        patch,
        "--- a/config.ini\n+++ b/config.ini\n@@ -1 +1,2 @@\n password=SuperSecret123\n+api_key=AnotherSecret999\n",
    )
    res = _run_verify(home, db, "demo", patch, item_id)
    assert res == 3
