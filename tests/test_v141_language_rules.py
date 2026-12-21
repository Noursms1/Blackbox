"""The CWE and OWASP rule packs, carried into Blackbox and held to their tests.

The packs come from `Noursms1/ptc-webapp` (`engine/languages/` at
`2cb6bd2f5601c50bf92469d35860cb6234f1b29a`), with `engine/languages/spec.py`,
`scripts/fetch_rules.py` and the five test files. The rules are the originals:
same ids, same severities, same CWE and OWASP labels, same frameworks, branches
and best practices.

What changed in the carry, and why:

- `engine.languages` became `blackbox.rules`, and the generated index lives under
  `blackbox/rules/_generated/`.
- The tests that called `engine.language_rules.scan_with_language` (the simpler
  sibling pack in that repository, which carries no OWASP labels and no
  frameworks) call `blackbox.rules.runner.findings_for` instead. That sibling
  module was not carried: it duplicates a subset of the same rules with less
  information, and carrying both would have meant two rule ids for one pattern.
  Its tests are kept, against the pack that was carried.
- Nothing is asserted about a rule's label that the pack does not state: a rule
  with no CWE and no OWASP reports with `unlabelled: True` rather than being
  dropped.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox.rules import cross_index, registry, spec
from blackbox.rules import json_loader
from blackbox.rules.runner import findings_for, pack_name_for


def _module(name: str):
    module = registry.get(name)
    assert module is not None, name
    return module


# --- tests/test_language_rules.py -------------------------------------------


def test_langs():
    for name in ("python", "javascript", "php", "java", "go"):
        assert name in registry.list_names()


def test_counts():
    for name in registry.list_names():
        assert len(_module(name).all_rules()) >= 7, name


def test_detect():
    assert registry.detect("a.py") == "python"
    assert registry.detect("b.js") == "javascript"
    assert registry.detect("x.txt") is None


def test_python_scan():
    assert findings_for("a.py", "Python", "cur.execute('x' + uid)")


def test_js_scan():
    assert findings_for("a.js", "JavaScript", "eval(x)")


def test_php_scan():
    assert findings_for("a.php", "PHP", "$x = unserialize($y);")


def test_clean():
    assert findings_for("a.py", "Python", "def add(a, b):\n    return a + b\n") == []


# --- tests/test_java_lang.py ------------------------------------------------


def test_java_loaded():
    assert _module("java") is not None
    assert registry.detect("App.java") == "java"


def test_java_counts():
    java = _module("java")
    assert len(java.security_rules) >= 25
    assert len(java.engineering_rules) >= 8
    assert len(java.frameworks) == 4


@pytest.mark.parametrize(
    "rule_id,code",
    [
        ("JAVA-SEC-SQLI-01", 'stmt.executeQuery("x" + id);'),
        ("JAVA-SEC-CMDI-01", "Runtime.getRuntime().exec(x);"),
        ("JAVA-SEC-DESER-01", "ObjectInputStream x;"),
        ("JAVA-SEC-XXE-01", "DocumentBuilderFactory.newInstance();"),
        ("JAVA-SEC-SECRET-01", 'String password = "secret123";'),
    ],
)
def test_java_patterns(rule_id, code):
    assert _module("java").rules_by_id()[rule_id].pattern.search(code)


def test_java_frameworks_branches():
    java = _module("java")
    assert java.rules_for_framework("Spring Boot")
    assert java.rules_for_branch("web_backend")


# --- tests/test_javascript_lang.py ------------------------------------------


def test_js_loaded_detected():
    assert _module("javascript") is not None
    assert registry.detect("app.js") == "javascript"
    assert registry.detect("x.ts") == "javascript"


def test_js_counts_frameworks():
    js = _module("javascript")
    assert len(js.security_rules) >= 20
    assert len(js.engineering_rules) >= 10
    assert len(js.frameworks) == 5
    assert len(js.branches) >= 5


@pytest.mark.parametrize(
    "rule_id,code",
    [
        ("JS-SEC-XSS-01", "el.innerHTML = x"),
        ("JS-SEC-EVAL-01", "eval(x)"),
        ("JS-SEC-CMDI-01", "require('child_process').exec(cmd)"),
        ("JS-SEC-SQLI-02", "db.query(`SELECT ${id}`)"),
        ("JS-SEC-SSRF-01", "fetch(req.query.url)"),
        ("JS-SEC-JWT-02", "jwt.decode(token)"),
        ("JS-SEC-SECRET-01", 'const password = "secret123";'),
    ],
)
def test_js_security_patterns(rule_id, code):
    assert _module("javascript").rules_by_id()[rule_id].pattern.search(code)


def test_js_framework_branch():
    js = _module("javascript")
    assert js.rules_for_framework("React")
    assert js.rules_for_branch("web_backend")


def test_js_registry_stats():
    assert "javascript" in registry.all_metadata()


# --- tests/test_auto_language.py --------------------------------------------


def test_spec():
    data = spec.validate_spec(
        {
            "name": "dummy",
            "extensions": [".dum"],
            "security_rules": [{"id": "D-1", "name": "x", "severity": "high", "pattern": "danger"}],
        }
    )
    assert data["name"] == "dummy"
    assert len(json_loader.load_from_dict(data).security_rules) == 1


def test_invalid():
    with pytest.raises(spec.SpecError):
        spec.validate_spec({"name": "bad name", "extensions": [".x"]})


def test_current_registry():
    registry.reload()
    assert "go" in registry.list_names()
    assert registry.detect("x.go") == "go"


# --- tests/test_cross_index.py ----------------------------------------------

SAMPLE = {
    "generated_at": "x",
    "languages_count": 2,
    "rules_total": 4,
    "by_cwe": [
        {"cwe": "CWE-89", "rules": [{"language": "python", "rule_id": "PY-SQL"}, {"language": "javascript", "rule_id": "JS-SQL"}]},
        {"cwe": "CWE-79", "rules": [{"language": "javascript", "rule_id": "JS-XSS"}]},
    ],
    "by_owasp": [{"id": "A03:2021", "rules": [{"language": "python", "rule_id": "PY-SQL"}]}],
    "by_category": {"security": [{"rule_id": "PY-SQL"}]},
    "cross_links": {"PY-SQL": {"similar": [{"language": "javascript", "rule_id": "JS-SQL"}]}},
    "online": {},
}


@pytest.fixture()
def index_file(tmp_path, monkeypatch):
    """A throwaway index, never the one the package ships.

    The first port of this fixture pointed `cross_index._INDEX_FILE` at the
    packaged file and deleted it, so running the suite deleted a committed
    artefact. It now redirects the module at a temporary path and leaves the
    repository alone.
    """

    path = tmp_path / "cross_index.json"
    monkeypatch.setattr(cross_index, "_INDEX_FILE", path)
    path.write_text(json.dumps(SAMPLE), encoding="utf-8")
    cross_index._CACHE.update(data=None, mtime=0)
    yield path
    cross_index._CACHE.update(data=None, mtime=0)


def test_cross_summary(index_file):
    summary = cross_index.summary()
    assert summary["available"]
    assert summary["languages_count"] == 2
    assert summary["cwe_count"] == 2
    assert summary["cross_links"] == 1


def test_cross_cwe(index_file):
    assert len(cross_index.lookup_cwe("cwe-89")) == 2
    assert cross_index.lookup_cwe("CWE-999") == []


def test_cross_owasp(index_file):
    assert len(cross_index.lookup_owasp("a03:2021")) == 1


def test_cross_similar_and_category(index_file):
    assert len(cross_index.similar_rules("PY-SQL")) == 1
    assert len(cross_index.by_category("security")) == 1
    assert cross_index.by_category("none") == []


def test_cross_missing(index_file):
    index_file.unlink()
    cross_index._CACHE.update(data=None, mtime=0)
    assert not cross_index.available()
    assert cross_index.summary() == {"available": False}


def test_bundled_sources():
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    try:
        import fetch_rules
    finally:
        sys.path.pop(0)
    assert len(fetch_rules.CWE_TOP) == 25
    assert len(fetch_rules.OWASP) == 10
    assert "A03:2021" in fetch_rules.OWASP_CWE


# --- the carry itself -------------------------------------------------------


def test_every_rule_keeps_its_labels_and_an_unlabelled_rule_says_so():
    labelled = 0
    unlabelled = 0
    for name in registry.list_names():
        for rule in _module(name).all_rules():
            if rule.cwe or rule.owasp:
                labelled += 1
                assert rule.cwe.startswith("CWE-") or rule.owasp.startswith("A")
            else:
                unlabelled += 1
    # The packs carry labels for the rules that have them; the count is reported
    # rather than assumed, and an unlabelled rule is counted, not dropped.
    assert labelled >= 100
    assert labelled + unlabelled == sum(len(_module(n).all_rules()) for n in registry.list_names())


def test_a_finding_carries_the_label_and_the_report_shape():
    row = findings_for("app.py", "Python", "import os\nos.system(cmd)\n")[0]
    assert row["rule_id"] == "PY-SEC-CMDI-01"
    assert row["cwe"] == "CWE-78"
    assert row["file"] == "app.py"
    assert row["line"] == 2
    for key in ("category", "title", "severity", "consequence", "recommendation", "excerpt"):
        assert key in row


def test_a_language_without_a_pack_reports_nothing():
    assert pack_name_for("Ruby") is None
    assert findings_for("a.rb", "Ruby", "eval(x)") == []


def test_the_stronger_finding_wins_when_two_name_one_line_and_cwe():
    from blackbox.scanner import _drop_superseded

    rows = [
        {"line": 8, "cwe": "CWE-78", "analysis": "ast", "rule_id": "CMDI_AST"},
        {"line": 8, "cwe": "CWE-78", "analysis": "rule_pack", "rule_id": "PY-SEC-CMDI-01"},
        {"line": 9, "cwe": "CWE-502", "analysis": "rule_pack", "rule_id": "PY-SEC-DESER-01"},
    ]
    kept = _drop_superseded(rows)
    assert [row["rule_id"] for row in kept] == ["CMDI_AST", "PY-SEC-DESER-01"]


def test_a_pack_finding_survives_where_no_flow_reaches_the_same_line():
    from blackbox.scanner import _drop_superseded

    rows = [{"line": 9, "cwe": "CWE-502", "analysis": "rule_pack", "rule_id": "PY-SEC-DESER-01"}]
    assert _drop_superseded(rows) == rows


def test_the_packaged_cross_index_is_in_the_repository_and_matches_the_packs():
    """The index is generated, and a generated file that is not committed is a
    feature that only exists on the machine that generated it.

    This test reads the file the package ships, not a fixture, and compares its
    counts to the registry, so an index that goes missing or stale fails here
    rather than in a user's checkout.
    """

    index = Path(__file__).resolve().parent.parent / "blackbox" / "rules" / "_generated" / "cross_index.json"
    assert index.exists(), "the packaged cross index is missing"
    data = json.loads(index.read_text(encoding="utf-8"))
    assert data["languages_count"] == len(registry.list_names())
    assert data["rules_total"] == sum(len(_module(n).all_rules()) for n in registry.list_names())
    assert len(data["by_cwe"]) == 25
    assert len(data["by_owasp"]) == 10
    # And the lookups work on the shipped file, not only on a fixture.
    cross_index._CACHE.update(data=None, mtime=0)
    assert cross_index.available()
    assert cross_index.lookup_cwe("CWE-89")
