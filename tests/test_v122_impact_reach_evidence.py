"""A screen is not evidence that it reaches itself.

The impact layer used to count a screen that was itself one of the affected
files as "reaching these files", which turns the file being a screen into proof
that a screen reaches it. These tests hold the corrected rule: reach needs a path
to a different file, the path is printed so it can be checked, and a screen that
is itself affected is named as excluded rather than quietly dropped.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.scanner import analyse_project

SECRET = "sk_live_9f3a1b7c2d8e4f6a5b4c3d2e"

PAGE = """<!doctype html>
<html><head><title>{title}</title></head>
<body><p>api_key = "{secret}"</p></body></html>
"""

PAGE_WITH_SCRIPT = """<!doctype html>
<html><head><title>{title}</title>
<script src="/static/app.js"></script>
</head><body>detail</body></html>
"""


def _screen_risk(report: dict) -> dict:
    risks = [risk for risk in report["risks"] if risk.get("affected_components")]
    assert risks, "the project produced no risk with an affected file"
    return max(risks, key=lambda risk: len(risk.get("affected_components") or []))


def _proven(risk: dict) -> str:
    return " ".join(entry["statement"] for entry in risk["business_impact"]["proven"])


def test_a_screen_that_is_itself_affected_is_not_counted_as_reaching_it(tmp_path: Path):
    project = tmp_path / "proj"
    (project / "templates").mkdir(parents=True)
    (project / "templates" / "index.html").write_text(
        PAGE.format(title="Index", secret=SECRET), encoding="utf-8"
    )
    (project / "templates" / "spare.html").write_text(
        "<!doctype html><html><head><title>Spare</title></head></html>",
        encoding="utf-8",
    )

    report = analyse_project(project)
    risk = _screen_risk(report)
    proven = _proven(risk)

    assert "templates/index.html" in (risk.get("affected_components") or [])
    assert "screens that reach a file other than themselves: 0 of 2" in proven, proven
    assert "not counted as reaching them: templates/index.html" in proven, proven
    assert risk["business_impact"]["level"] == "low", risk["business_impact"]["level_basis"]


def test_a_real_path_is_counted_and_printed(tmp_path: Path):
    project = tmp_path / "proj"
    (project / "templates").mkdir(parents=True)
    (project / "static").mkdir(parents=True)
    (project / "templates" / "index.html").write_text(
        PAGE.format(title="Index", secret=SECRET), encoding="utf-8"
    )
    (project / "templates" / "detail.html").write_text(
        PAGE_WITH_SCRIPT.format(title="Detail"), encoding="utf-8"
    )
    (project / "static" / "app.js").write_text(
        'const apiKey = "%s";\n' % SECRET, encoding="utf-8"
    )

    report = analyse_project(project)
    risk = _screen_risk(report)
    proven = _proven(risk)

    assert "screens that reach a file other than themselves: 1 of 2" in proven, proven
    assert "templates/detail.html reaches static/app.js via templates/detail.html -> static/app.js" in proven, proven
    assert "templates/index.html" in proven and "not counted" in proven
    assert risk["business_impact"]["level"] == "medium", risk["business_impact"]["level_basis"]


def test_a_risk_in_the_startup_screen_is_high_and_says_which_fact_it_is(tmp_path: Path):
    project = tmp_path / "proj"
    (project / "Forms").mkdir(parents=True)
    (project / "Inventory.vbp").write_text(
        'Type=Exe\nForm=Forms\\frmMain.frm\nStartup="frmMain"\n', encoding="utf-8"
    )
    (project / "Forms" / "frmMain.frm").write_text(
        'VERSION 5.00\n'
        "Begin VB.Form frmMain\n"
        '   Caption         =   "Main"\n'
        "End\n"
        'Attribute VB_Name = "frmMain"\n'
        "Option Explicit\n"
        "Private Sub Form_Load()\n"
        '    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"\n'
        "End Sub\n",
        encoding="utf-8",
    )

    report = analyse_project(project)
    risk = next(
        risk
        for risk in report["risks"]
        if "Forms/frmMain.frm" in (risk.get("affected_components") or [])
    )
    proven = _proven(risk)
    impact = risk["business_impact"]

    assert impact["level"] == "high", impact["level_basis"]
    assert "include the startup screen Forms/frmMain.frm itself" in proven, proven
    assert "this is the file being the entry point, not a path reaching it" in proven
    assert impact["startup_path"] is False, (
        "the startup screen is not a destination reached by a path from itself"
    )


def test_a_level_that_rests_on_unanswered_owner_facts_is_conditional(tmp_path: Path):
    """A medium that nobody can justify yet says so instead of looking settled."""

    project = tmp_path / "proj"
    (project / "templates").mkdir(parents=True)
    (project / "static").mkdir(parents=True)
    (project / "templates" / "index.html").write_text(
        PAGE.format(title="Index", secret=SECRET), encoding="utf-8"
    )
    (project / "templates" / "detail.html").write_text(
        PAGE_WITH_SCRIPT.format(title="Detail"), encoding="utf-8"
    )
    (project / "static" / "app.js").write_text(
        'const apiKey = "%s";\n' % SECRET, encoding="utf-8"
    )

    report = analyse_project(project)
    risk = _screen_risk(report)
    impact = risk["business_impact"]

    assert impact["level"] == "medium"
    assert impact["level_status"] == "conditional"
    assert "NOT PROVIDED" in impact["level_condition"]
    assert any(
        row["status"] == "NOT PROVIDED" for row in impact["owner"]
    )
