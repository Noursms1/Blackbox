"""Routing and placeholder classification: the negative cases.

The positive cases live in the conformance fixtures. These tests pin what must
*not* happen, because each of them did happen on the OldSupply fixture:

* `db_config.inc` was read by no analyser and the report did not say why;
* `INVOICE.f90` was listed as an unknown format although it is Fortran;
* `VERSION 5.00` became a compatibility finding and, from it, a risk;
* `NOT-A-REAL-PASSWORD` was reported as a hardcoded credential to rotate.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.detector import detect_file
from blackbox.scanner import analyse_project


def _project(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


def _file(report: dict, name: str) -> dict:
    return next(item for item in report["files"] if item["path"] == name)


def test_fortran_source_is_routed_not_dropped(tmp_path: Path):
    report = analyse_project(
        _project(tmp_path / "p", {"INVOICE.f90": "program invoice\nend program\n"})
    )
    record = _file(report, "INVOICE.f90")
    assert record["language"] == "Fortran"
    assert record["category"] == "source"
    assert record["maturity"] == "discovery-only"


def test_an_include_is_read_and_identified_by_its_content(tmp_path: Path):
    assert detect_file(
        _project(tmp_path / "a", {"db.inc": "<% option explicit %>\n"}) / "db.inc"
    )["language"] == "Classic ASP"
    assert detect_file(
        _project(tmp_path / "b", {"h.inc": "#include <stdio.h>\n"}) / "h.inc"
    )["language"] == "C/C++ Header"
    assert detect_file(
        _project(tmp_path / "c", {"p.inc": "<?php echo 1;\n"}) / "p.inc"
    )["language"] == "PHP"


def test_an_include_with_no_marker_stays_unknown_with_its_reason(tmp_path: Path):
    report = analyse_project(
        _project(tmp_path / "p", {"mystery.inc": "alpha beta gamma\n"})
    )
    record = _file(report, "mystery.inc")
    assert record["language"] == "Unknown"
    assert record["maturity"] == "unsupported"
    coverage = report["coverage"]
    assert coverage["not_analysed_by_extension"][".inc"] == 1
    reason = coverage["not_analysed_reasons"][".inc"]
    assert "no PHP, C/C++ or Classic ASP marker" in reason


def test_an_unknown_extension_is_counted_and_explained(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "p", {"x.weird": "hello\n"}))
    assert _file(report, "x.weird")["language"] == "Unknown"
    assert report["coverage"]["files_not_analysed"] == 1
    assert report["coverage"]["not_analysed_reasons"][".weird"] == (
        "no analyser is registered for this extension"
    )


def test_a_placeholder_is_reported_without_becoming_a_credential(tmp_path: Path):
    report = analyse_project(
        _project(
            tmp_path / "p",
            {
                "db_config.inc": (
                    "<%\n"
                    "Option Explicit\n"
                    'Const DEMO_DB_PASSWORD = "NOT-A-REAL-PASSWORD"\n'
                    "%>\n"
                )
            },
        )
    )
    assert len(report["findings"]) == 1
    finding = report["findings"][0]
    assert finding["severity"] == "low"
    assert finding["title"] == "Sample configuration value in source"
    assert "NOT-A-REAL-PASSWORD" not in str(finding)

    categories = [risk["category"] for risk in report["risks"]]
    assert categories == ["secret-sample"]
    risk = report["risks"][0]
    assert risk["severity"] == "low"
    assert "No rotation is needed" in risk["owner_action"]
    assert "Rotate this credential" not in risk["owner_action"]


def test_a_real_looking_secret_still_raises_the_credential_risk(tmp_path: Path):
    report = analyse_project(
        _project(
            tmp_path / "p",
            {
                "modDb.bas": (
                    'Attribute VB_Name = "modDb"\n'
                    "Option Explicit\n"
                    "Public Sub Open()\n"
                    '    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;'
                    'Password=Qz7#Lm2vRt"\n'
                    "End Sub\n"
                ),
                "Inventory.vbp": "Type=Exe\n",
            },
        )
    )
    secrets = [risk for risk in report["risks"] if risk["category"] == "secret"]
    assert len(secrets) == 1
    assert secrets[0]["severity"] == "high"
    assert "Rotate this credential" in secrets[0]["owner_action"]
    # The same file also carries a COM/ADO dependency, which is its own risk and
    # must not be mistaken for the credential.
    assert "secret-sample" not in [risk["category"] for risk in report["risks"]]


def test_a_file_format_is_never_a_finding_or_a_risk(tmp_path: Path):
    report = analyse_project(
        _project(
            tmp_path / "p",
            {
                "frmMain.frm": "VERSION 5.00\nBegin VB.Form frmMain\nEnd\n",
                "Project1.vbp": "Type=Exe\n",
            },
        )
    )
    titles = {item["title"] for item in report["compatibility"]}
    assert "VB6 form definition (.frm)" not in titles
    assert "VB6 project file (.vbp)" not in titles
    for risk in report["risks"]:
        assert "format" not in risk["title"].lower()
