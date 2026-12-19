"""The summary and the body must agree, and one secret must be one finding."""

from __future__ import annotations

from pathlib import Path

from blackbox.ledger.mapping import iter_secret_findings
from blackbox.reports import write_html
from blackbox.scanner import analyse_project

MANIFEST = '{"manifest_version": 3, "name": "Helper", "version": "1.0", "background": {"service_worker": "background.js"}}'

BACKGROUND = '''const apiKey = "sk_live_9f8e7d6c5b4a3210";
const other = 1;
const more = 2;
const a = 3;
const b = 4;
const c = 5;
const d = 6;
const e = 7;
const f = 8;
const g = 9;
const authHeaders = { token: apiKey };
'''


def _project(root: Path) -> Path:
    (root / "content").mkdir(parents=True)
    (root / "manifest.json").write_text(MANIFEST, encoding="utf-8")
    (root / "background.js").write_text(BACKGROUND, encoding="utf-8")
    (root / "content" / "index.iife.js").write_text("(function(){})();\n", encoding="utf-8")
    (root / "popup.html").write_text(
        '<!doctype html><html><head><title>Popup</title></head>'
        '<body><form><input name="q" id="q"></form>'
        '<script src="content/index.iife.js"></script></body></html>\n',
        encoding="utf-8",
    )
    (root / "popup.css").write_text("body{margin:0}\n", encoding="utf-8")
    return root


def _vb6(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(
        'Type=Exe\nForm=Forms\\frmMain.frm\nStartup="frmMain"\n', encoding="utf-8"
    )
    (root / "Forms" / "frmMain.frm").write_text(
        "VERSION 5.00\nBegin VB.Form frmMain\nEnd\nAttribute VB_Name = \"frmMain\"\n"
        "Private Sub Form_Load()\n    OpenDatabase\nEnd Sub\n",
        encoding="utf-8",
    )
    (root / "Modules" / "modDatabase.bas").write_text(
        'Attribute VB_Name = "modDatabase"\nPublic Sub OpenDatabase()\n'
        '    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"\n'
        "End Sub\n",
        encoding="utf-8",
    )
    return root


def _assert_summary_matches_body(report: dict) -> None:
    summary = report["summary"]
    assert summary["dependencies"] == len(report["dependencies"])
    assert summary["symbols"] == len(report["symbols"])
    assert summary["compatibility_findings"] == len(report["compatibility"])
    assert summary["risks"] == len(report["risks"])
    assert summary["graph_edges"] == len(report["dependency_graph"]["edges"])
    assert summary["evidence_items"] == len(report["evidence_index"]["items"])
    assert summary["priority_items"] == len(report["priorities"]["items"])
    assert summary["total_files"] == len(report["files"])
    for key, (count, source) in report["summary_check"].items():
        assert summary[key] == count, f"{key} disagrees with {source}"


def test_the_summary_matches_the_body_on_the_extension(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    _assert_summary_matches_body(report)
    # The body really has something to count: a ranked row, a risk, evidence.
    assert report["priorities"]["items"]
    assert report["risks"]
    assert report["evidence_index"]["items"]


def test_the_summary_matches_the_body_on_his_vb6_project(tmp_path: Path):
    report = analyse_project(_vb6(tmp_path / "proj"))
    _assert_summary_matches_body(report)
    assert report["summary"]["priority_items"] > 0


def test_the_summary_is_what_the_page_prints(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    body = out.read_text(encoding="utf-8")
    assert f">{report['summary']['priority_items']}<" in body
    assert "Priority list" in body


def test_one_secret_with_a_reference_is_one_finding(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    secrets = [
        finding
        for finding in report["findings"]
        if finding["title"] == "Hardcoded credential in source"
    ]
    assert len(secrets) == 1
    risk = next(item for item in report["risks"] if item["category"] == "secret")
    uses = risk["evidence"][0]["uses"]
    assert [use["line"] for use in uses] == [11]
    assert "reads the variable apiKey" in uses[0]["kind"]
    # The use site keeps its code: the variable name is not a secret.
    assert "token: apiKey" in uses[0]["excerpt"]


def test_a_repeated_literal_is_one_finding_with_a_use_site():
    text = 'config.token = "abcd1234secret";\nconfig2.token = "abcd1234secret";\n'
    findings = iter_secret_findings(text, "JavaScript")
    assert len(findings) == 1
    assert findings[0]["line"] == 1
    assert [use["line"] for use in findings[0]["uses"]] == [2]
    assert findings[0]["uses"][0]["kind"] == "the same literal repeated"


def test_two_different_secrets_are_two_findings():
    text = (
        'const apiKey = "sk_live_9f8e7d6c5b4a3210";\n'
        'const token = "abcd1234secret";\n'
    )
    findings = iter_secret_findings(text, "JavaScript")
    assert len(findings) == 2
    assert {finding["line"] for finding in findings} == {1, 2}


def _data_rows(html: str, headers: tuple[str, ...]) -> int:
    """Count data rows in the first table whose header row is exactly `headers`."""
    import re

    head = "".join(f"<th>{item}</th>" for item in headers)
    index = html.find(head)
    assert index != -1, f"no table with header {headers}"
    body = html[index : html.find("</table>", index)]
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    return sum(1 for row in rows if "<td colspan=" not in row)


def _assert_page_rows_equal_summary(report: dict, html: str) -> None:
    """Every counter must equal the rows the page prints for that collection."""
    summary = report["summary"]
    assert _data_rows(
        html, ("Source", "Target", "Type", "Language", "Confidence")
    ) == summary["dependencies"]
    assert _data_rows(
        html, ("Rank", "Score", "Band", "Finding", "File", "Line")
    ) == summary["priority_items"]
    assert _data_rows(
        html,
        (
            "Finding",
            "Technology",
            "Severity",
            "File",
            "Line",
            "Occurrences",
            "Recommendation",
        ),
    ) == summary["compatibility_findings"]
    assert _data_rows(
        html,
        ("ID", "Risk", "Category", "Priority", "Business impact", "Severity"),
    ) == summary["risks"]
    # And the strip prints each count.
    for key in ("dependencies", "priority_items", "risks", "evidence_items"):
        assert f">{summary[key]}<" in html, key


def test_the_page_rows_equal_the_summary_on_the_extension(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")
    assert report["summary"]["priority_items"] > 0
    _assert_page_rows_equal_summary(report, html)


def test_the_page_rows_equal_the_summary_on_his_vb6_project(tmp_path: Path):
    report = analyse_project(_vb6(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")
    assert report["summary"]["dependencies"] > 0
    _assert_page_rows_equal_summary(report, html)
