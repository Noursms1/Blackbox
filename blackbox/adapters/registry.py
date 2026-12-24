from __future__ import annotations

import inspect

from blackbox.adapters.base import LanguageAdapter
from blackbox.adapters.generic import GenericAdapter

# The one method an adapter may use to report a finding. Anything else that
# looks like a findings method is refused at registration: an adapter that runs
# under a name no consumer reads is an adapter that runs and stays invisible,
# which is exactly how the Java findings were lost before.
FINDINGS_METHOD = "extract_findings"


def _findings_methods(adapter: LanguageAdapter) -> list[str]:
    return [
        name
        for name, member in inspect.getmembers(type(adapter), predicate=callable)
        if name.startswith("extract_") and "findings" in name
    ]


class AdapterRegistry:
    """Deterministic adapter selection registry.

    Specific adapters are checked in registration order. The generic adapter
    is always used as the fallback when no specific adapter supports a language.
    """

    def __init__(self) -> None:
        self._adapters: list[LanguageAdapter] = []
        self._fallback = GenericAdapter()

    def register(self, adapter: LanguageAdapter) -> None:
        if any(existing.id == adapter.id for existing in self._adapters):
            raise ValueError(f"Adapter already registered: {adapter.id}")
        unexpected = [
            name
            for name in _findings_methods(adapter)
            if name != FINDINGS_METHOD
        ]
        if unexpected:
            raise ValueError(
                f"Adapter {adapter.id} declares {unexpected}; a finding is reported "
                f"through {FINDINGS_METHOD}(relative_path, language, text) and "
                "nowhere else, so every consumer reads it"
            )
        self._adapters.append(adapter)

    def resolve(self, language: str) -> LanguageAdapter:
        for adapter in self._adapters:
            if adapter.supports(language):
                return adapter
        return self._fallback

    def finding_adapters(self, language: str) -> list[LanguageAdapter]:
        """Every adapter that can report a finding for this language.

        Resolution answers "which adapter speaks for this language" and returns
        one. A finding is different: the taint analyzer and the rule packs answer
        different questions about the same Python file, and returning only the
        first would silently drop the other.
        """

        return [adapter for adapter in self._adapters if adapter.supports(language)]

    @property
    def adapters(self) -> tuple[LanguageAdapter, ...]:
        return tuple([*self._adapters, self._fallback])


def default_registry() -> AdapterRegistry:
    # v0.2 ships with the generic heuristic adapter as the stable baseline.
    # Language-specific adapters are added in later versions without changing
    # the registry contract.
    registry = AdapterRegistry()
    from blackbox.adapters.css_adapter import CssAdapter
    from blackbox.adapters.html_adapter import HtmlAdapter

    from blackbox.adapters.taint_ast import TaintAdapter

    registry.register(TaintAdapter())
    registry.register(HtmlAdapter())
    registry.register(CssAdapter())
    try:
        from blackbox.adapters.js_adapter import JavaScriptAdapter, _TS_AVAILABLE as _JS_TS
        if _JS_TS:
            registry.register(JavaScriptAdapter())
    except Exception:
        # The grammars are optional at import time; the generic adapter still
        # answers, and `adapter_limits` says which one read the file.
        pass
    try:
        from blackbox.adapters.java_adapter import JavaAdapter, _TS_AVAILABLE
        if _TS_AVAILABLE:
            registry.register(JavaAdapter())
    except Exception:
        # tree-sitter-java may be unavailable on some platforms; keep core working.
        pass
    # Registered last on purpose: the rule packs delegate the structural
    # questions to the generic adapter, so a language that has its own
    # structural adapter (Java) must still resolve to it.
    from blackbox.adapters.rule_packs import RulePackAdapter

    registry.register(RulePackAdapter())
    return registry
