from __future__ import annotations

from blackbox.adapters.base import LanguageAdapter
from blackbox.business_rules import extract_business_rules as _extract_business_rules
from blackbox.dependencies import extract_dependencies as _extract_dependencies
from blackbox.models import BusinessRule, Dependency, Symbol
from blackbox.symbols import extract_symbols as _extract_symbols


class GenericAdapter(LanguageAdapter):
    """Default heuristic adapter preserving v0.1 extraction behavior."""

    id = "generic"
    name = "Generic Heuristic Adapter"
    maturity = "heuristic"

    def supports(self, language: str) -> bool:
        # Fallback adapter: registry uses this when no specific adapter matches.
        return True

    def extract_dependencies(
        self,
        relative_path: str,
        language: str,
        text: str,
    ) -> list[Dependency]:
        if language == "Markdown":
            return []
        return _extract_dependencies(relative_path, language, text)

    def extract_symbols(
        self,
        relative_path: str,
        language: str,
        text: str,
    ) -> list[Symbol]:
        if language == "Markdown":
            return []
        return _extract_symbols(relative_path, language, text)

    def extract_business_rules(
        self,
        relative_path: str,
        language: str,
        text: str,
    ) -> list[BusinessRule]:
        return _extract_business_rules(relative_path, language, text)
