from __future__ import annotations

from abc import ABC, abstractmethod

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
