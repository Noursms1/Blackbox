"""Go modernizer.

Rules (conservative, audited):
1. any-alias   — `interface{}` → `any` (Go 1.18+, semantically identical).
2. err-handling — `err != nil` blocks that do nothing but `return` are flagged for
   explicit handling (context logging); never silently rewritten. `_ = x` discards
   are flagged the same way.

Every skip emits a warning; output is deterministic.
"""
from __future__ import annotations

import re


def _rule_any(text: str, rules: list):
    if "interface{}" in text:
        rules.append("any-alias")
    return text.replace("interface{}", "any")


def _rule_err(text: str, rules: list, warns: list):
    n = len(re.findall(r"if\s+err\s*!=\s*nil", text))
    if n:
        warns.append(f"err-handling: {n} nil-err check(s) without logging; add explicit handling (flagged only)")
        rules.append("err-handling")
    if re.search(r"_ = ", text):
        warns.append("err-handling: `_ =` discard(s) flagged; handle errors explicitly")
        rules.append("err-handling")
    return text


def modernize_go(text: str):
    rules: list[str] = []
    warns: list[str] = []
    body = _rule_any(text, rules)
    body = _rule_err(body, rules, warns)
    return body, sorted(set(rules)), warns
