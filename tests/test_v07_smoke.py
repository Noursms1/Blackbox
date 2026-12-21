from __future__ import annotations

import pytest

from blackbox.adapters.java_adapter import JavaAdapter, _TS_AVAILABLE
from blackbox.adapters.registry import default_registry

pytestmark = pytest.mark.skipif(not _TS_AVAILABLE, reason="tree-sitter-java not available")


def test_registry_resolves_java_and_python() -> None:
    reg = default_registry()
    adapters = reg.adapters
    # Java + generic fallback are registered (no dedicated Python adapter in v0.7).
    assert len(adapters) >= 2
    ids = [a.id for a in adapters]
    assert "java" in ids
    assert "generic" in ids

    java = reg.resolve("Java")
    assert isinstance(java, JavaAdapter)
    assert java.id == "java"
    assert java.maturity == "experimental"
    assert java.detect(__import__("pathlib").Path("Example.java")) is True

    py = reg.resolve("Python")
    # Python resolves to the behavioural adapter, which delegates the structural
    # questions to the generic one so nothing Python already had is lost.
    assert py.id == "python-taint-ast"
    assert py.maturity == "behavioural"
    targets = [edge.target for edge in py.extract_dependencies("app.py", "Python", "import os\n")]
    assert "os" in targets
