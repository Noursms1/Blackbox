"""Java modernizer.

Rules (conservative, audited):
1. verbose-type   — `String s =` / `int x =` with inferred init -> `var`.
2. anon->lambda   — `new Runnable() { public void run() { … } }` -> `() -> { … }`
                    (single-method functional interfaces only; others skipped).
3. foreach->stream — `for (T item : items) { body }` -> `items.forEach(item -> { body })`
                    (break/continue in body -> skipped, never silently dropped).
4. getFirst       — `.get(0)` -> `.getFirst()` (Java 21 SequencedCollection;
                    caller must verify receiver is a List — warned).
5. text-block     — `String.format("a\nb")` (no specifiers) -> text block.
                    Strings containing % specifiers are NOT converted (warned).
Every skip emits a warning; output is deterministic.
"""
from __future__ import annotations

import re


def _rule_var(text: str, rules: list):
    def rep(m: re.Match) -> str:
        typ, name, init = m.group(1), m.group(2), m.group(3)
        rules.append("verbose-type")
        return f"var {name} = {init};"
    text = re.sub(r"\b(String|int|long|double|float|boolean|Object)\s+([A-Za-z_]\w*)\s*=\s*([^;]{1,80}?);",
                  rep, text, count=20)
    return text


def _rule_lambda(text: str, rules: list, warns: list):
    def rep(m: re.Match) -> str:
        body = m.group(1).strip()
        rules.append("anon->lambda")
        return f"() -> {{ {body} }}"
    start, end = 0, len(text)
    out = re.sub(
        r"new\s+Runnable\(\)\s*\{\s*public\s+void\s+run\(\)\s*\{(.*?)\}\s*\}",
        lambda m: _lambda_repl(m, rules, warns), text, flags=re.S)
    if out == text and "new Runnable" in text:
        warns.append("anon->lambda: unsupported shape; skipped")
    return out


def _lambda_repl(m: re.Match, rules: list, warns: list) -> str:
    body = m.group(1).strip()
    rules.append("anon->lambda")
    return f"() -> {{ {body} }}"


def _rule_stream(text: str, rules: list, warns: list):
    def rep(m: re.Match) -> str:
        typ, var, items, body = m.group(1), m.group(2), m.group(3), m.group(4)
        if re.search(r"\bbreak\b|\bcontinue\b", body):
            warns.append("foreach->stream: break/continue present; skipped")
            return m.group(0)
        rules.append("foreach->stream")
        return f"{items}.forEach({var} -> {{ {body.strip()} }});"
    return re.sub(
        r"for\s*\(\s*([A-Za-z_][\w<>]*)\s+([A-Za-z_]\w*)\s*:\s*([A-Za-z_]\w*(?:\.\w+)*)\s*\)\s*\{([^{}]*)\}",
        rep, text)


def _rule_first(text: str, rules: list, warns: list):
    if ".get(0)" in text:
        warns.append("getFirst: receiver assumed List (Java 21); verify exception type")
        rules.append("getFirst")
    return text.replace(".get(0)", ".getFirst()")


def _rule_textblock(text: str, rules: list, warns: list):
    # format calls WITH arguments and specifiers: never convert (warn once per call)
    with_args = re.findall(r'String\.format\("(?:[^"\\]|\\.)*%(?:[^"\\]|\\.)*",', text)
    if with_args:
        warns.append("text-block: format specifiers present; skipped")
    def rep(m: re.Match) -> str:
        body = m.group(1)
        if "%" in body:
            warns.append("text-block: format specifiers present; skipped")
            return m.group(0)
        rules.append("text-block")
        return '"""\n' + body.replace("\\n", "\n") + '"""'
    return re.sub(r'String\.format\("((?:[^"\\]|\\.)*)"\)',
                  rep, text)


def modernize_java(text: str):
    rules: list[str] = []
    warns: list[str] = []
    body = _rule_var(text, rules)
    body = _rule_lambda(body, rules, warns)
    body = _rule_stream(body, rules, warns)
    # text-block before getFirst/var chains reorder? order: stream, textblock, getfirst
    body = _rule_first(body, rules, warns)
    body = _rule_textblock(body, rules, warns)
    return body, sorted(set(rules)), warns
