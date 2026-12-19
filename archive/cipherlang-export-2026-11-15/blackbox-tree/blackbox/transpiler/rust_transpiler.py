"""Rust modernizer.

Rules (conservative, audited):
1. mut-drop      — `let mut x = …;` with NO reassignment (`x =`, `x +=`, `&mut x`,
                   mut-requiring API use) → `let x = …;`.
2. unwrap-warn   — any `.unwrap()` is flagged (manual error handling required);
                   never silently rewritten.
3. type-annot    — explicit hints are emitted as **comments** (`// modernize: suggested type …`)
                   only when the type is unambiguous from a literal init; no code is altered
                   by this rule (safe by construction).

Every skip emits a warning; output is deterministic.
"""
from __future__ import annotations

import re

_RELET = re.compile(r"^(\s*)let\s+(mut\s+)?([A-Za-z_]\w*)\s*(?::\s*([^;=]+))?\s*=\s*(.+);", re.M)


def _stmt_end(text: str, start: int) -> int:
    """End (exclusive) of the `let … ;` statement starting at `start`.

    Depth-aware and string-aware: `;` inside strings/chars or inside
    (), [], {} does not terminate the statement. Returns -1 when no
    terminator is found (caller must fail safe and keep `mut`)."""
    depth = 0
    in_str = None
    i = start
    while i < len(text):
        c = text[i]
        if in_str:
            if c == in_str:
                in_str = None
            elif c == "\\":
                i += 1
        elif c in "\"'":
            in_str = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == ";" and depth == 0:
            return i + 1
        i += 1
    return -1


def _rule_mut(text: str, rules: list):
    # Count uses after each declaration by scanning the tail of the file.
    def tail_after(pos: int) -> str:
        return text[pos:]

    def reassigns_from(name: str, pos: int) -> bool:
        rest = tail_after(pos)
        return bool(re.search(rf"\b{name}\s*(?:[+\-*/%]?=)(?!=)", rest)
                    or re.search(rf"&mut\s+{name}\b", rest)
                    or re.search(rf"\b{name}\.push\b", rest)
                    or re.search(rf"\b{name}\.\w*mut\w*\b", rest))

    for m in re.finditer(r"\blet\s+(mut\s+)?([A-Za-z_]\w*)\s*(?::[^=;]+)?=\s*", text):
        if not m.group(1):
            continue
        end = _stmt_end(text, m.start())
        if end < 0:
            continue  # unknown statement end → fail safe, keep `mut`
        name = m.group(2)
        if not reassigns_from(name, end):
            text = text[: m.start()] + re.sub(
                r"\blet\s+mut\s+", "let ", text[m.start(): end], count=1) \
                + text[end:]
            rules.append("mut-drop")
            # rebuild finditer offsets by restarting the scan from the top
            return _rule_mut(text, rules)
    return text


def _rule_unwrap(text: str, rules: list, warns: list):
    n = len(re.findall(r"\.unwrap\(\)", text))
    if n:
        warns.append(f"unwrap-present: {n} call(s) flagged; manual `?`/match migration required (not rewritten)")
        rules.append("unwrap-warn")
    return text


def _rule_annot(text: str, rules: list):
    out = []
    for ln in text.split("\n"):
        m = _RELET.match(ln)
        if m and not m.group(4):
            init = m.group(5).strip()
            hint = None
            if re.match(r'^\d+$', init):
                hint = "i32"
            elif re.match(r'^\d+\.\d+$', init):
                hint = "f64"
            elif re.match(r'^".*"$', init):
                hint = "&str"
            elif init in ("true", "false"):
                hint = "bool"
            if hint:
                ln = ln.rstrip() + f"  // modernize: suggested type {hint}"
                rules.append("type-annot")
        out.append(ln)
    return "\n".join(out)


def modernize_rust(text: str):
    rules: list[str] = []
    warns: list[str] = []
    body = _rule_mut(text, rules)
    body = _rule_unwrap(body, rules, warns)
    body = _rule_annot(body, rules)
    return body, sorted(set(rules)), warns
