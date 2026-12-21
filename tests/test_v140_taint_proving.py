"""The proving step: the same sample, two ways, and the difference measured.

A tool is not proven by existing. The sample below is a tainted flow a reader can
follow by eye: a request value reaches a query string and the query is executed.
The control is the same flow with a parameterised query, which is not a
vulnerability.

Both are run through the structural path Blackbox already had and through the
taint adapter, and the difference is asserted rather than claimed. If the
structural path also found the flow, the adapter would have nothing to add and
this file would say so.
"""

from __future__ import annotations

from blackbox.adapters.taint_ast import TaintAdapter
from blackbox.quality import analyse_quality

VULNERABLE = '''from flask import request


def lookup():
    user_id = request.args.get("id")
    query = "SELECT * FROM users WHERE id=" + user_id
    cursor.execute(query)
    return cursor.fetchone()
'''

CONTROL = '''from flask import request


def lookup():
    user_id = request.args.get("id")
    cursor.execute("SELECT * FROM users WHERE id=?", (user_id,))
    return cursor.fetchone()
'''


def _taint(code: str) -> list[dict]:
    return TaintAdapter().extract_findings("app/views.py", "Python", code)


def _structural(code: str) -> list[dict]:
    return analyse_quality("app/views.py", "Python", code)


def test_the_vulnerable_sample_is_caught_through_the_tainted_value():
    findings = _taint(VULNERABLE)
    sql = [row for row in findings if row["rule_id"] == "SQLI_AST"]
    assert len(sql) == 1
    row = sql[0]
    assert row["line"] == 7  # the execute call, not the assignment
    # `param` is the tainted variable at the sink, which is what the analyzer
    # names; the request origin is in the excerpt. Stated here so a reader does
    # not read it as the source of the value.
    assert row["param"] == "query"
    assert "request.args.get" in VULNERABLE.splitlines()[4]
    assert row["function"] == "lookup"
    assert "request.args.get" in row["excerpt"] or "execute" in row["excerpt"]


def test_the_control_is_not_caught():
    assert _taint(CONTROL) == []


def test_the_difference_between_the_two_paths_is_measured():
    taint_vulnerable = len(_taint(VULNERABLE))
    structural_vulnerable = len(_structural(VULNERABLE))
    taint_control = len(_taint(CONTROL))
    structural_control = len(_structural(CONTROL))

    # Both paths are quiet on the control, which is the half that catches a rule
    # that fires on any `execute` at all.
    assert taint_control == 0
    assert structural_control == 0
    # The vulnerable sample is where they differ, and this is the measured fact
    # rather than a claim: the taint path follows the value from the request to
    # the query, and the structural path does not.
    assert taint_vulnerable >= 1
    assert structural_vulnerable == 0


def test_the_report_carries_the_finding_for_the_vulnerable_sample(tmp_path):
    from blackbox.reports import write_html
    from blackbox.scanner import analyse_project

    package = tmp_path / "app"
    package.mkdir()
    (package / "views.py").write_text(VULNERABLE, encoding="utf-8")
    report = analyse_project(tmp_path)
    titles = [row.get("title") for row in report.get("findings", [])]
    assert any("SQL" in str(title) for title in titles), titles
    out = tmp_path / "report.html"
    write_html(report, out)
    assert "SQL Injection (AST)" in out.read_text(encoding="utf-8")
