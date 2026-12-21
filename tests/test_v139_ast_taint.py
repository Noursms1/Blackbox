"""The taint analyzer, carried into Blackbox and held to its own tests.

The analyzer comes from `Noursms1/ptc-webapp` (`engine/code_analyzer.py` at
`2cb6bd2f5601c50bf92469d35860cb6234f1b29a`), with its `taint_patterns.json` and
its two test files. These tests are that suite, ported one method at a time and
kept under the same names, plus the checks the carry itself needs.

What changed in the port, and why:

- `code_reviewer.scan_code_text` does not exist here. The three integration tests
  that used it now call `TaintAdapter.extract_findings`, which is the same
  boundary the scanner uses, and assert the same three properties: the file is
  named on every row, the SQL flow is found once, and a clean function yields
  nothing. The original's severity *sort* is not asserted, because sorting is the
  register's job and the adapter does not sort; determinism is asserted instead.
- The config is read from beside the adapter module rather than the repository
  root, so `taint_patterns.json` still extends the defaults after the move.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from blackbox.adapters.base import LanguageAdapter
from blackbox.adapters.taint_ast import (
    SUSPICIOUS_PARAM_NAMES,
    SUSPICIOUS_SUFFIXES,
    TAINT_SOURCES,
    TaintAdapter,
    _is_suspicious_param,
    analyze_ast,
)


def _rules(code: str) -> list[str]:
    return [item["rule_id"] for item in analyze_ast(code)]


def _adapter() -> TaintAdapter:
    return TaintAdapter()


# --- engine/tests/test_code_analyzer.py -------------------------------------


def test_sql_flow():
    code = "def f(user_id):\n q = 'SELECT * FROM t WHERE id=' + user_id\n cur.execute(q)\n"
    assert "SQLI_AST" in _rules(code)


def test_parameterized_sql():
    code = "def f(user_id):\n cur.execute('SELECT * FROM t WHERE id=?', (user_id,))\n"
    assert "SQLI_AST" not in _rules(code)


def test_command_flow():
    assert "CMDI_AST" in _rules("def f(host):\n cmd = 'ping ' + host\n os.system(cmd)\n")
    assert "CMDI_AST" in _rules("def f(cmd):\n subprocess.run(cmd, shell=True)\n")


def test_path_flow():
    assert "PATH_AST" in _rules("def f(name):\n return open('/data/' + name).read()\n")
    assert "PATH_AST" not in _rules("open('/etc/hostname')")


def test_eval_deserialization_and_ssrf():
    assert "EVAL_AST" in _rules("def f(payload):\n code = payload\n eval(code)\n")
    assert "DESER_AST" in _rules("def f(data):\n return pickle.loads(data)\n")
    assert "DESER_AST" in _rules("def f(data):\n return yaml.load(data)\n")
    assert "DESER_AST" not in _rules("yaml.safe_load(data)")
    assert "SSRF_AST" in _rules("def f(url):\n return requests.get(url)\n")


def test_malformed_and_empty():
    assert analyze_ast("def broken(:") == []
    assert analyze_ast("") == []


def test_hidden_flow_is_merged():
    code = "def f(user_id):\n q = 'SELECT * FROM t WHERE id=' + user_id\n cur.execute(q)\n"
    findings = _adapter().extract_findings("t.py", "Python", code)
    assert any("SQL" in row["rule_id"] for row in findings)
    assert all(row["file"] == "t.py" for row in findings)


def test_sorting_and_no_duplicate():
    code = 'def f(user_id):\n cur.execute("SELECT * FROM t WHERE id=" + user_id)\n'
    first = _adapter().extract_findings("t.py", "Python", code)
    second = _adapter().extract_findings("t.py", "Python", code)
    # Deterministic, and one row per tainted flow: the analyzer keys a finding by
    # function, line, rule and column, so the same call twice is two rows and the
    # same call once is one.
    assert first == second
    assert len([row for row in first if "SQL" in row["rule_id"]]) == 1


def test_clean():
    assert _adapter().extract_findings("t.py", "Python", "def add(a, b):\n return a + b\n") == []


# --- engine/tests/test_code_analyzer_regression.py --------------------------


def test_defaults_and_json():
    assert "user_id" in SUSPICIOUS_PARAM_NAMES
    assert "body" in SUSPICIOUS_PARAM_NAMES
    assert "_id" in SUSPICIOUS_SUFFIXES
    assert "_payload" in SUSPICIOUS_SUFFIXES
    assert "request.args.get" in TAINT_SOURCES
    assert "sys.stdin" in TAINT_SOURCES


def test_param_heuristic():
    for name in ("user_id", "USER_ID", "my_input", "file_path", "cmd"):
        assert _is_suspicious_param(name)
    for name in ("a", "count", ""):
        assert not _is_suspicious_param(name)


def test_no_leak():
    code = "def first(user_id):\n pass\ndef second():\n os.system(user_id)\n"
    assert "CMDI_AST" not in _rules(code)


def test_suspicious_param_and_function():
    result = analyze_ast("def dangerous(host):\n os.system('ping ' + host)\n")
    assert result
    assert result[0]["function"] == "dangerous"


def test_safe_params_not_tainted():
    assert "CMDI_AST" not in _rules("def add(a, b):\n os.system(str(a))\n")


def test_walrus():
    code = "def f():\n if (u := input()):\n  eval(u)\n"
    assert "EVAL_AST" in _rules(code)


def test_two_same_line_calls():
    code = "def f(cmd):\n os.system(cmd); os.system(cmd)\n"
    findings = [item for item in analyze_ast(code) if item["rule_id"] == "CMDI_AST"]
    assert len(findings) == 2
    assert findings[0]["col"] != findings[1]["col"]


@pytest.mark.parametrize(
    "code,expected",
    [
        ("yaml.load(stream)", True),
        ("yaml.load(stream, Loader=SafeLoader)", False),
        ("yaml.load(stream, Loader=yaml.SafeLoader)", False),
        ("yaml.load(stream, Loader=Loader)", True),
        ("yaml.safe_load(stream)", False),
    ],
)
def test_loader_variants(code, expected):
    source = "def f(stream):\n return " + code + "\n"
    assert ("DESER_AST" in _rules(source)) is expected


def test_sql_path_and_clean():
    sql = "def f(user_id):\n q = 'SELECT * FROM t WHERE id=' + user_id\n cur.execute(q)\n"
    assert "SQLI_AST" in _rules(sql)
    path = "def f(name):\n return open('/data/' + name).read()\n"
    assert "PATH_AST" in _rules(path)
    assert analyze_ast("def add(a, b):\n return a + b\n") == []


def test_malformed_empty_regression():
    assert analyze_ast("def broken(:") == []
    assert analyze_ast("") == []


# --- the carry itself -------------------------------------------------------


def test_the_adapter_is_a_language_adapter():
    adapter = _adapter()
    assert isinstance(adapter, LanguageAdapter)
    assert adapter.id == "python-taint-ast"
    assert adapter.supports("Python")
    assert not adapter.supports("Ruby")


def test_the_adapter_keeps_pythons_structural_answers():
    # A taint adapter that returned no dependency edge would delete Python's
    # imports rather than add anything to them.
    adapter = _adapter()
    targets = [edge.target for edge in adapter.extract_dependencies("app.py", "Python", "import os\n")]
    assert "os" in targets


def test_a_finding_carries_the_report_shape_and_its_rule():
    code = "def f(user_id):\n q = 'SELECT * FROM t WHERE id=' + user_id\n cur.execute(q)\n"
    row = _adapter().extract_findings("app.py", "Python", code)[0]
    for key in (
        "category",
        "title",
        "severity",
        "impact",
        "likelihood",
        "confidence",
        "consequence",
        "recommendation",
        "file",
        "line",
        "excerpt",
    ):
        assert key in row
    assert row["category"] == "security"
    assert row["rule_id"] == "SQLI_AST"
    assert row["cwe"] == "CWE-89"
    assert row["param"] == "user_id"
    assert row["function"] == "f"


def test_the_config_file_still_extends_the_defaults():
    # The extension point survives the move: the packaged file adds names the
    # defaults do not carry.
    assert "form_data" in SUSPICIOUS_PARAM_NAMES
    assert "request.get_data" in TAINT_SOURCES
    packaged = Path("blackbox/adapters/taint_patterns.json")
    assert packaged.exists()


def test_the_analyzer_never_raises_on_odd_input():
    for text in ("", "def f(:", "x = ", "\x00", "def f():\n    return " + "(" * 200):
        assert isinstance(analyze_ast(text), list)
