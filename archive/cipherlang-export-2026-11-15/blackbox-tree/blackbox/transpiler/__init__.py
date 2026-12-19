"""blackbox.transpiler — consume IR facts, emit modernized source.

Version 0.1.0 (reference): Python + JavaScript. Other languages return
NOT_SUPPORTED (never a fake conversion). Every successful transformation
declares the rule set applied (auditable, never silent).
"""
from dataclasses import dataclass, field
import re
from typing import Optional

SUPPORTED = {"python", "js", "java", "php", "rust", "go"}


@dataclass
class ModernizeResult:
    output: str
    language: str
    rules_applied: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    ok: bool = True
    skipped: bool = False  # True when language unsupported (output == input)


def can_modernize(language: str) -> bool:
    return (language or "").lower() in SUPPORTED


def _transform_python(text: str, allow_global_rewrite: bool = False):
    from .py_transpiler import modernize_python
    return modernize_python(text, allow_global_rewrite=allow_global_rewrite)


def _transform_js(text: str):
    from .js_transpiler import modernize_js
    return modernize_js(text)


def _transform_java(text: str):
    from .java_transpiler import modernize_java
    return modernize_java(text)


def _transform_php(text: str):
    from .php_transpiler import modernize_php
    return modernize_php(text)


def _transform_rust(text: str):
    from .rust_transpiler import modernize_rust
    return modernize_rust(text)


def _transform_go(text: str):
    from .go_transpiler import modernize_go
    return modernize_go(text)


def modernize(text: str, language: str, facts=None, allow_global_rewrite: bool = False) -> ModernizeResult:
    """Consume IR facts (optional) + source text, return modernized source.

    Never raises on unsupported input: unknown languages yield skipped=True with
    output==input (caller must not claim a conversion in that case).
    """
    lid = (language or "").lower()
    if facts is not None and getattr(facts, "parser_status", "OK") not in ("OK",):
        # analyze failed for this file -> do not modernize unparseable code
        return ModernizeResult(output=text, language=lid, warnings=["parser not OK; skipped"],
                               ok=False)
    if lid == "python":
        out, rules, warns = _transform_python(text, allow_global_rewrite)
        return ModernizeResult(output=out, language=lid, rules_applied=rules,
                               warnings=warns, ok=True)
    if lid == "js":
        out, rules, warns = _transform_js(text)
        return ModernizeResult(output=out, language=lid, rules_applied=rules,
                               warnings=warns, ok=True)
    if lid in ("java", "php", "rust", "go"):
        fn = {"java": _transform_java, "php": _transform_php,
              "rust": _transform_rust, "go": _transform_go}[lid]
        out, rules, warns = fn(text)
        return ModernizeResult(output=out, language=lid, rules_applied=rules,
                               warnings=warns, ok=True)
    return ModernizeResult(output=text, language=lid,
                           warnings=[f"modernization NOT SUPPORTED for {lid}"],
                           ok=True, skipped=True)
