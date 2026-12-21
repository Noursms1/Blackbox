"""The language rule packs, as an adapter.

The packs are rule content: CWE and OWASP labelled patterns for Python,
JavaScript, Java, Go and PHP. They answer the same question the taint adapter
answers - what can this text be shown to do - with a different instrument: a
labelled rule rather than a flow.

The structural questions are delegated to the generic adapter. A rule pack that
returned no dependency edge would replace a language's imports with nothing.
"""

from __future__ import annotations

from typing import Any

from blackbox.adapters.base import LanguageAdapter
from blackbox.adapters.generic import GenericAdapter
from blackbox.models import BusinessRule, Dependency, Symbol
from blackbox.rules.runner import findings_for, pack_name_for


class RulePackAdapter(LanguageAdapter):
    id = "language-rule-packs"
    name = "Language rule packs (CWE and OWASP)"
    maturity = "heuristic"

    def __init__(self) -> None:
        self._structural = GenericAdapter()

    def supports(self, language: str) -> bool:
        return pack_name_for(language) is not None

    def extract_dependencies(
        self, relative_path: str, language: str, text: str
    ) -> list[Dependency]:
        return self._structural.extract_dependencies(relative_path, language, text)

    def extract_symbols(
        self, relative_path: str, language: str, text: str
    ) -> list[Symbol]:
        return self._structural.extract_symbols(relative_path, language, text)

    def extract_business_rules(
        self, relative_path: str, language: str, text: str
    ) -> list[BusinessRule]:
        return self._structural.extract_business_rules(relative_path, language, text)

    def extract_findings(
        self, relative_path: str, language: str, text: str
    ) -> list[dict[str, Any]]:
        return findings_for(relative_path, language, text)
