"""CSS: understood, and nothing to analyse.

A stylesheet is a file type this tool can read and account for. It carries no
dependency, no symbol and no business rule that the analysis can act on, so the
adapter returns nothing and says why. That is different from a gap: a gap is a
file the tool cannot read at all.
"""

from __future__ import annotations

import re

from blackbox.adapters.base import LanguageAdapter
from blackbox.models import BusinessRule, Dependency, Symbol

_RULE = re.compile(r"([^{}]+)\{", re.S)
_VAR = re.compile(r"--[A-Za-z0-9-]+\s*:", re.S)


class CssAdapter(LanguageAdapter):
    id = "css"
    name = "CSS Stylesheet Adapter"
    maturity = "understood, nothing to analyse"

    def supports(self, language: str) -> bool:
        return language == "CSS"

    def extract_dependencies(
        self, relative_path: str, language: str, text: str
    ) -> list[Dependency]:
        return []

    def extract_symbols(
        self, relative_path: str, language: str, text: str
    ) -> list[Symbol]:
        return []

    def extract_business_rules(
        self, relative_path: str, language: str, text: str
    ) -> list[BusinessRule]:
        return []

    def describe(self, text: str) -> dict:
        """Counted so a reader can see the file was read, not skipped."""

        return {
            "rules": len(_RULE.findall(text or "")),
            "custom_properties": len(_VAR.findall(text or "")),
        }
