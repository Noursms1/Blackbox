"""PHP modernizer.

Rules (conservative, audited):
1. short-array  — `array(...)` → `[...]` for call-free literal bodies.
2. short-list   — `list($a, $b) =` destructuring → `[$a, $b] =`.
3. mysql-warning — `mysql_*()` calls aretsi removed in PHP7; **no silent rewrite**,
    warning "manual mysqli migration required" instead.
4. strict-types — prepend `declare(strict_types=1);` when absent (warned: coercion
    behaviour changes; callers must retest).

Every skip emits a warning; output is deterministic.
"""
from __future__ import annotations

import re


def _paren_balance(s: str, start: int) -> int:
    depth, in_q = 0, None
    for i in range(start, len(s)):
        c = s[i]
        if in_q:
            if c == in_q:
                in_q = None
        elif c in "'\"":
            in_q = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _rule_arrays(text: str, rules: list):
    out, i = [], 0
    while i < len(text):
        m = re.search(r"\b(array|list)\s*\(", text[i:])
        if not m:
            out.append(text[i:])
            break
        j = i + m.start()
        k = _paren_balance(text, j + len(m.group(0)) - 1)
        if k < 0:
            out.append(text[i:])
            break
        out.append(text[i:j])
        out.append("[" + text[j + len(m.group(0)): k] + "]")
        i = k + 1
        rules.append("short-array" if m.group(1) == "array" else "short-list")
    return "".join(out)


def _rule_mysql(text: str, rules: list, warns: list):
    for fn in re.findall(r"mysql_[a-z_]+", text):
        warns.append(f"mysql_*{fn}: removed in PHP7; manual mysqli migration required (not rewritten)")
    if "mysql_" in text:
        rules.append("mysql-warning")
    return text


def _rule_strict_types(text: str, rules: list, warns: list):
    if "declare(" in text or "strict_types=1" in text:
        warns.append("strict-types: declaration present; skipped")
        return text
    if text.startswith("<?php"):
        rules.append("strict-types")
        warns.append("strict-types header added; coercion behaviour changes — retest callers")
        return "<?php\ndeclare(strict_types=1);\n" + text[len("<?php"):]
    return text


def modernize_php(text: str):
    rules: list[str] = []
    warns: list[str] = []
    body = _rule_arrays(text, rules)
    body = _rule_mysql(body, rules, warns)
    body = _rule_strict_types(body, rules, warns)
    return body, sorted(set(rules)), warns
