from __future__ import annotations

import importlib.metadata
from pathlib import Path

import blackbox
from blackbox.reports import write_html
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).parent / "fixtures" / "legacy_sample"


def test_version_consistency() -> None:
    assert blackbox.__version__ == importlib.metadata.version("blackbox-engineering")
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
