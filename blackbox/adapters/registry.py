from __future__ import annotations

from blackbox.adapters.base import LanguageAdapter
from blackbox.adapters.generic import GenericAdapter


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
        self._adapters.append(adapter)

    def resolve(self, language: str) -> LanguageAdapter:
        for adapter in self._adapters:
            if adapter.supports(language):
                return adapter
        return self._fallback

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
        from blackbox.adapters.java_adapter import JavaAdapter, _TS_AVAILABLE
        if _TS_AVAILABLE:
            registry.register(JavaAdapter())
    except Exception:
        # tree-sitter-java may be unavailable on some platforms; keep core working.
        pass
    return registry
