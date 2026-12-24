"""Three statements about language coverage, each held by a test.

1. JavaScript and TypeScript are read from a parse tree, not a pattern: the
   shapes a line scan cannot see (a re-export, a `require`, a function bound to
   a `const`, a class method, an interface) are found.
2. An adapter that reports a finding does so through the one entry point every
   consumer reads, and an adapter that declares a findings method under another
   name is refused at registration rather than running invisibly.
3. A discovery-only label is counted and not analysed, named in the coverage
   block, and outside the analysed total, whether its files are text or binary.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from blackbox.adapters.base import LanguageAdapter
from blackbox.adapters.registry import AdapterRegistry, default_registry
from blackbox.scanner import analyse_project


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _javascript_project(root: Path) -> Path:
    project = root / "js"
    _write(
        project / "app.js",
        'import {\n  alpha,\n  beta,\n} from "./lib/util.js";\n'
        'const fs = require("fs");\n'
        'const later = import("./lazy.js");\n'
        'export { gamma } from "./gamma.js";\n'
        "export const handler = (event) => event;\n"
        "class Service {\n  run() { return alpha(); }\n}\n",
    )
    _write(
        project / "types.ts",
        'import type { Order } from "./types/order";\n'
        "export interface Ticket { id: string; }\n"
        'export type Status = "open" | "closed";\n'
        "export enum Level { Low, High }\n"
        "export function close(t: Ticket): void {}\n",
    )
    return project


def test_javascript_and_typescript_are_read_from_a_parse_tree(tmp_path: Path) -> None:
    report = analyse_project(_javascript_project(tmp_path))
    kinds = {dep["dependency_type"] for dep in report["dependencies"]}
    # A re-export, a require and a dynamic import are shapes a line scan does
    # not produce: the old adapter found only `import ... from`.
    assert "module-export" in kinds
    assert "require" in kinds
    assert "dynamic-import" in kinds

    symbols = {
        (symbol["name"], symbol["symbol_type"]) for symbol in report["symbols"]
    }
    assert ("handler", "function") in symbols  # a const bound to an arrow
    assert ("run", "method") in symbols  # a class method
    assert ("Ticket", "interface") in symbols  # TypeScript only
    assert ("Level", "enum") in symbols

    rows = {row["language"]: row for row in report["adapter_limits"]}
    assert rows["JavaScript"]["parser"] == "tree-sitter-javascript"
    assert rows["TypeScript"]["parser"] == "tree-sitter-typescript"
    assert "parse tree" in rows["JavaScript"]["what_a_zero_means"]


class _LegacyFindingsAdapter(LanguageAdapter):
    """An adapter that reports findings under the name the scanner never read."""

    id = "legacy-findings"
    name = "Legacy findings adapter"

    def supports(self, language: str) -> bool:
        return language == "Python"

    def extract_dependencies(self, relative_path, language, text):
        return []

    def extract_symbols(self, relative_path, language, text):
        return []

    def extract_business_rules(self, relative_path, language, text):
        return []

    def extract_security_findings(self, relative_path, text):  # the old split
        return []


def test_an_adapter_cannot_report_findings_under_a_second_name() -> None:
    registry = AdapterRegistry()
    with pytest.raises(ValueError) as error:
        registry.register(_LegacyFindingsAdapter())
    assert "extract_findings" in str(error.value)


def test_a_java_security_finding_reaches_the_report(tmp_path: Path) -> None:
    project = tmp_path / "java"
    _write(
        project / "A.java",
        "public class A {\n"
        "  public void run(String cmd) throws Exception {\n"
        "    Runtime.getRuntime().exec(cmd);\n"
        "  }\n"
        "}\n",
    )
    report = analyse_project(project)
    titles = {finding["title"] for finding in report["findings"]}
    assert "Java command execution with a non-constant argument" in titles


def test_a_discovery_only_label_is_counted_and_named_outside_the_total(
    tmp_path: Path,
) -> None:
    project = tmp_path / "legacy"
    _write(project / "app.py", "print('hi')\n")
    (project / "legacy.dbf").write_bytes(b"\x03\x00binary-ish")
    _write(project / "old.f90", "      PROGRAM MAIN\n      END\n")

    report = analyse_project(project)
    coverage = report["coverage"]
    assert coverage["files_total"] == 3
    assert coverage["files_analysed"] == 1
    assert coverage["files_discovery_only"] == 2
    assert coverage["files_discovery_only_by_label"] == {
        "DBF Database": 1,
        "Fortran": 1,
    }
    assert coverage["files_not_analysed"] == 0
    assert "outside the analysed total" in coverage["discovery_only_note"]

    rows = {row["language"]: row for row in report["adapter_limits"]}
    assert rows["Fortran"]["maturity"] == "discovery-only"
    assert rows["Fortran"]["analysed"] == 0
