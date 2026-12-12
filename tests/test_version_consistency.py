from __future__ import annotations

import tomllib
from pathlib import Path

import blackbox
from blackbox.cli import main


def test_version_consistency() -> None:
    project = tomllib.loads(
        (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(
            encoding="utf-8"
        )
    )
    assert blackbox.__version__ == project["project"]["version"] == "0.8.6"


def test_cli_reports_package_version(capsys) -> None:
    assert main(["--version"]) == 0
    assert capsys.readouterr().out == f"BLACKBOX v{blackbox.__version__}\n"
