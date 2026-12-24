from __future__ import annotations

import pytest
from blackbox.adapters.java_adapter import _TS_AVAILABLE

pytestmark = pytest.mark.skipif(not _TS_AVAILABLE, reason="tree-sitter-java not available")

from pathlib import Path

from blackbox.adapters.java_adapter import JavaAdapter


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "java"


def _text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_detect_and_supports() -> None:
    a = JavaAdapter()
    assert a.detect(Path("Foo.java")) is True
    assert a.detect(Path("Foo.py")) is False
    assert a.detect(Path("Foo.txt")) is False
    assert a.supports("java") is True
    assert a.supports("Java") is True
    assert a.supports("python") is False


def test_parse_returns_parsed_file() -> None:
    a = JavaAdapter()
    pf = a.parse(FIXTURES / "classes.java", _text("classes.java").encode("utf-8"))
    assert pf.path.endswith("classes.java")
    assert pf.language == "java"
    assert "java.util.List" in pf.imports
    assert "java.util.Map" in pf.imports
    class_names = {s.name for s in pf.classes}
    assert "Alpha" in class_names
    assert "Beta" in class_names
    method_names = {s.name for s in pf.methods}
    assert "one" in method_names
    assert "two" in method_names


def test_extract_symbols_maps_classes_and_methods() -> None:
    a = JavaAdapter()
    symbols = a.extract_symbols("classes.java", "java", _text("classes.java"))
    kinds = {(s.symbol_type, s.name) for s in symbols}
    assert ("class", "Alpha") in kinds
    assert ("class", "Beta") in kinds
    assert ("method", "one") in kinds
    assert ("method", "two") in kinds
    assert all(s.language == "java" for s in symbols)


def test_extract_dependencies_returns_imports() -> None:
    a = JavaAdapter()
    deps = a.extract_dependencies("classes.java", "java", _text("classes.java"))
    targets = {d.target for d in deps}
    assert "java.util.List" in targets
    assert "java.util.Map" in targets
    assert all(d.language == "java" for d in deps)


def test_extract_business_rules_empty() -> None:
    # v0.7: no Java business rules (only security findings via ledger engine path).
    a = JavaAdapter()
    assert a.extract_business_rules("classes.java", "java", _text("classes.java")) == []


def test_exec_rule_fires_on_runtime_exec() -> None:
    a = JavaAdapter()
    findings = a.extract_findings("exec.java", "Java", _text("exec.java"))
    execs = [f for f in findings if f["rule_id"] == "SEC-JAVA-EXEC"]
    assert len(execs) >= 1
    assert execs[0]["line"] > 0


def test_exec_const_not_flagged() -> None:
    a = JavaAdapter()
    findings = a.extract_findings("exec_const.java", "Java", _text("exec_const.java"))
    execs = [f for f in findings if f["rule_id"] == "SEC-JAVA-EXEC"]
    assert execs == []


def test_sqli_rule_fires_on_concatenation() -> None:
    a = JavaAdapter()
    findings = a.extract_findings("sqli.java", "Java", _text("sqli.java"))
    sqli = [f for f in findings if f["rule_id"] == "SEC-JAVA-SQLI"]
    assert len(sqli) >= 1


def test_sqli_safe_not_flagged() -> None:
    a = JavaAdapter()
    findings = a.extract_findings("sqli_safe.java", "Java", _text("sqli_safe.java"))
    sqli = [f for f in findings if f["rule_id"] == "SEC-JAVA-SQLI"]
    assert sqli == []


def test_secret_rule_fires_and_redacts() -> None:
    a = JavaAdapter()
    findings = a.extract_findings("secret.java", "Java", _text("secret.java"))
    secs = [f for f in findings if f["rule_id"] == "SEC-JAVA-SECRET"]
    assert len(secs) >= 1
    assert "sk_live_abc123" not in secs[0]["excerpt"]
    assert "REDACTED" in secs[0]["excerpt"]


def test_secret_safe_indirection_not_flagged() -> None:
    a = JavaAdapter()
    findings = a.extract_findings("secret_safe.java", "Java", _text("secret_safe.java"))
    secs = [f for f in findings if f["rule_id"] == "SEC-JAVA-SECRET"]
    assert secs == []
