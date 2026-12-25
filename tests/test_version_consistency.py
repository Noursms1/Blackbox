from __future__ import annotations

import importlib.metadata
import sys
from pathlib import Path

import pytest

import blackbox
from blackbox.reports import write_html
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).parent / "fixtures" / "legacy_sample"


def test_version_consistency() -> None:
    """The package's own version is the version it is distributed under.

    This needs the distribution installed. `pyproject.toml` requires Python 3.11 or
    later, so an interpreter below that cannot install it and has no metadata to
    compare against - and a bare failure there reads as a code defect rather than as
    the interpreter mismatch it is. Named rather than silenced: the skip says which
    interpreter it needs, and `docs/SKIP_INVENTORY.md` carries the same reason.
    """
    try:
        installed = importlib.metadata.version("blackbox-engineering")
    except importlib.metadata.PackageNotFoundError:
        if sys.version_info < (3, 11):
            pytest.skip("the distribution is not installed and this interpreter is below 3.11")
        raise
    assert blackbox.__version__ == installed
    assert blackbox.__version__.startswith("0.8.")


def test_report_uses_the_package_version(tmp_path: Path) -> None:
    """The footer and the limitations must not carry a stale version string."""
    report = analyse_project(FIXTURE)
    limitations = " ".join(report["limitations"])

    assert f"v{blackbox.__version__}" in limitations
    assert "v0.2 " not in limitations

    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")

    assert f"BLACKBOX v{blackbox.__version__}" in html
    assert "v0.1.0" not in html
    assert "v0.2" not in html
