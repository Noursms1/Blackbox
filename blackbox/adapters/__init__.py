"""Language adapters for BLACKBOX analysis."""

from blackbox.adapters.base import LanguageAdapter
from blackbox.adapters.generic import GenericAdapter
from blackbox.adapters.registry import AdapterRegistry, default_registry

__all__ = [
    "LanguageAdapter",
    "GenericAdapter",
    "AdapterRegistry",
    "default_registry",
]
