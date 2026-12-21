from __future__ import annotations

from abc import ABC, abstractmethod

from typing import Any

from blackbox.models import BusinessRule, Dependency, Symbol


class LanguageAdapter(ABC):
    """Contract for language-specific analysis adapters."""

    id: str = "base"
    name: str = "Base Adapter"
    maturity: str = "heuristic"

    @abstractmethod
    def supports(self, language: str) -> bool:
        """Return True when this adapter handles the given language."""

    @abstractmethod
    def extract_dependencies(
        self,
        relative_path: str,
        language: str,
        text: str,
    ) -> list[Dependency]:
        """Extract dependency evidence from source text."""

    @abstractmethod
    def extract_symbols(
        self,
        relative_path: str,
        language: str,
        text: str,
    ) -> list[Symbol]:
        """Extract symbol declarations from source text."""

    @abstractmethod
    def extract_business_rules(
        self,
        relative_path: str,
        language: str,
        text: str,
    ) -> list[BusinessRule]:
        """Extract business-rule candidates from source text."""

    def extract_findings(
        self,
        relative_path: str,
        language: str,
        text: str,
    ) -> list[dict[str, Any]]:
        """Findings this adapter can prove about the text, if it proves any.

        A language adapter is not only a source of structure. An adapter that
        follows a value across statements can report what that value reaches,
        which no dependency edge or symbol table expresses. The default is empty,
        so an adapter that answers only the structural questions is unchanged.
        """

        return []
