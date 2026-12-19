"""A JavaScript extension: no false credential, coverage stated, a real plan.

His two lines, verbatim: a comparison against an empty string and a chained
assignment of empty strings inside a URL-parsing function. Neither holds a
secret, and neither may be rewritten by the redactor.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from blackbox.ledger.mapping import iter_secret_findings
from blackbox.redact import redact_text
from blackbox.reports import write_html
from blackbox.scanner import analyse_project

COMPARISON = 'function isBlank(g) { return g.username === "" && g.password === "" && g.host === ""; }'
CHAINED = 'function reset(n) { return n.username = n.password = n.hash = "", n.protocol === "http:" ? n : n; }'
REAL = 'const apiKey = "sk_live_9f8e7d6c5b4a3210";'

MANIFEST = """{
  "manifest_version": 3,
  "name": "Helper",
  "version": "1.2.0",
  "permissions": ["storage", "tabs"],
  "background": {"service_worker": "background.js"}
}
"""


def _project(root: Path, background: str = "") -> Path:
    (root / "content").mkdir(parents=True)
    (root / "icons").mkdir(parents=True)
    (root / "manifest.json").write_text(MANIFEST, encoding="utf-8")
    (root / "background.js").write_text(
        background or (COMPARISON + "\n" + CHAINED + "\n"), encoding="utf-8"
    )
    (root / "content" / "index.iife.js").write_text("(function(){})();\n", encoding="utf-8")
    (root / "popup.html").write_text("<!doctype html><html></html>\n", encoding="utf-8")
    (root / "popup.css").write_text("body{margin:0}\n", encoding="utf-8")
    (root / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
    return root


@pytest.mark.parametrize("line", [COMPARISON, CHAINED])
def test_a_comparison_and_a_chained_assignment_are_not_credentials(line: str):
    assert iter_secret_findings(line, "JavaScript") == []
    assert redact_text(line, "JavaScript") == line


@pytest.mark.parametrize("line", [COMPARISON, CHAINED])
def test_the_report_does_not_mention_either_line_as_a_finding(
    tmp_path: Path, line: str
):
    report = analyse_project(_project(tmp_path / "proj", line + "\n"))
    titles = [finding["title"] for finding in report["findings"]]
    assert "Hardcoded credential in source" not in titles
    out = tmp_path / "report.html"
    write_html(report, out)
    body = out.read_text(encoding="utf-8")
    assert line.split("{", 1)[1][:20] not in body or "REDACTED" not in body


def test_a_real_literal_is_still_found_and_only_the_value_is_replaced(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj", REAL + "\n"))
    findings = [
        finding
        for finding in report["findings"]
        if finding["title"] == "Hardcoded credential in source"
    ]
    assert len(findings) == 1
    assert findings[0]["file"] == "background.js"
    assert findings[0]["line"] == 1

    out = tmp_path / "report.html"
    write_html(report, out)
    body = out.read_text(encoding="utf-8")
    assert "sk_live_9f8e7d6c5b4a3210" not in body
    assert "apiKey = &quot;[REDACTED]&quot;" in body


def test_the_redactor_keeps_the_code_around_the_value(tmp_path: Path):
    line = 'if (db.password === "" ) { db.password = "hunter2"; }'
    out = redact_text(line, "JavaScript")
    assert 'db.password === ""' in out
    assert "hunter2" not in out
    assert out.count("[REDACTED]") == 1


def test_coverage_is_stated_next_to_the_detection_result(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    coverage = report["coverage"]
    assert coverage["coverage_percent"] < 100
    assert coverage["not_analysed_by_extension"]

    out = tmp_path / "report.html"
    write_html(report, out)
    body = out.read_text(encoding="utf-8")
    assert "files were not analysed" in body
    assert "is not supported by this coverage" in body
    assert "By extension" in body


def test_the_plan_covers_what_the_project_actually_is(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    families = {
        plan["technology_family"] for plan in report["modernization"]["plans"]
    }
    assert {"JavaScript", "JSON configuration", "Browser extension"} <= families


def test_the_three_tables_share_one_order(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj", REAL + "\n"))
    priority_ids = [item["id"] for item in report["priorities"]["items"]]
    assert priority_ids == [finding["id"] for finding in report["findings"]]
    # The priority list is never empty while a risk exists.
    assert report["risks"]
    assert priority_ids


def test_likelihood_follows_the_execution_evidence(tmp_path: Path):
    """The manifest is the entry point, so its background script does run."""

    report = analyse_project(_project(tmp_path / "proj", REAL + "\n"))
    risk = next(item for item in report["risks"] if item["category"] == "secret")
    assert risk["presence_likelihood"] == "confirmed"
    assert risk["likelihood"] == "confirmed"
    assert "startup path" in risk["likelihood_basis"]
    assert report["system"]["entry_point"]["startup"] == "background.js"
    assert report["system"]["extension"]["manifest_version"] == 3


def test_a_module_with_no_path_is_not_confirmed(tmp_path: Path):
    """The same rule, on a file nothing reaches: possible, never confirmed."""

    root = tmp_path / "proj"
    _project(root, REAL + "\n")
    (root / "orphan.js").write_text('const token = "abcd1234secretvalue";\n', encoding="utf-8")
    report = analyse_project(root)
    # The risk's likelihood follows its strongest member, so the check belongs
    # on the orphan's own row: that is where its evidence is stated.
    row = next(
        item for item in report["probability"]["items"] if item["file"] == "orphan.js"
    )
    assert row["claim"] in {"structure", "none"}
    assert row["execution_kind"] == ""
    assert "unproven" in " ".join(row["basis"])
    assert row["probability"] <= row["reachability"]
