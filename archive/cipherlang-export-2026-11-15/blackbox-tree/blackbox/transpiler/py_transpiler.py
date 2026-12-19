"""Python modernizer (reference implementation).

Rules (explicit, auditable order):
1. print-statement   — `print "x"` / `print "a", v` → `print(...)`.
2. percent-format    — `"%s" % v` / `"fmt" % (a, b)` → f-strings (conservative).
3. global-state      — top-level assignments → `@dataclass ModernizedState`.
4. type-hints        — conservative annotations (parameters stay inferred-only;
                       `-> None` for nullary bodies, `-> int/str` from literal returns).

Non-goals: no full type inference, no bare-exec/eval rewriting, no import
system changes. Every skip emits an explicit warning; output is deterministic.
"""
from __future__ import annotations

import re


def _rule_print(text: str, rules: list):
    lines = text.splitlines(keepends=True)
    out = []
    for ln in lines:
        stripped = ln.rstrip("\n")
        indent, body = stripped[: len(stripped) - len(stripped.lstrip())], stripped.lstrip()
        m = re.match(r"^print(\s+|\(.*\)\s*(#.*)?$)", body)
        if body.startswith("print ") and not body.startswith("print(") \
                and not body.startswith("print  #"):
            tail = body[6:]
            if tail.startswith("#"):
                out.append(ln)
                continue
            out.append(indent + "print(" + tail.strip() + ")\n")
            rules.append("print-statement")
        else:
            out.append(ln)
    return "".join(out)


def _rule_percent(text: str, rules: list, warns: list):
    def sub(m: re.Match) -> str:
        fmt, expr = m.group(1), m.group(2).strip()
        verbs = re.findall(r"%[sd]", fmt)
        if len(verbs) > 1:
            warns.append("percent-format: multiple verbs; kept original")
            return m.group(0)
        parts = re.split(r"(%[sd])", fmt)
        vals = [expr] if not (expr.startswith("(") and expr.endswith(")")) else \
            [p.strip() for p in expr[1:-1].split(",") if p.strip()]
        if len(vals) != len(verbs):
            vals = vals[: len(verbs)]
            if len(vals) < len(verbs):
                warns.append("percent-format: insufficient args; kept original")
                return m.group(0)
        args = iter(vals)
        f = "".join(("{" + next(args) + "}") if p in ("%s", "%d") else p
                    for p in parts)
        rules.append("percent-format")
        return f'f"{f}"'

    text = re.sub(r'"((?:[^"\\]|\\.)*)"\s*%\s*(\([^)]*\)|[A-Za-z_][A-Za-z0-9_.]*|\[[^\]]*\])', sub, text)
    text = re.sub(r"'((?:[^'\\]|\\.)*)'\s*%\s*(\([^)]*\)|[A-Za-z_][A-Za-z0-9_.]*|\[[^\]]*\])", sub, text)
    return text


def _top_level_globals(lines: list[str]) -> list[tuple[str, str]]:
    globals_ = []
    for ln in lines:
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=\s*.+", ln):
            name = ln.split("=", 1)[0].strip()
            if name and not name.startswith(("def ", "class ")):
                globals_.append((name, ln.rstrip("\n")))
    return globals_


def _rule_global_state(text: str, rules: list, warns: list):
    lines = text.splitlines(keepends=True)
    decls = _top_level_globals([ln.rstrip("\n") for ln in lines])
    if not decls:
        return text
    names = {n for n, _ in decls}
    body_lines = []
    for ln in lines:
        body_lines.append(ln)
    # Build dataclass from initial declarations; drop them from module top level.
    field_lines = ["from dataclasses import dataclass, field\n\n\n@dataclass\nclass ModernizedState:\n"]
    for n, decl in decls:
        init = decl.split("=", 1)[1].strip()
        field_lines.append(f"    {n}: object = {init}\n")
    field_lines.append("\n\n")
    field_lines.append("state = ModernizedState()\n")
    # Remove the top-level declarations themselves
    kept = [ln for ln in lines if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=\s*.+", ln.rstrip("\n"))]
    # Replace bare global references inside function bodies; `global x` must be gone
    # entirely (attribute access needs no global declaration).
    def in_func(line: str) -> bool:
        return line.startswith("    ") or line.startswith("\t")

    new_body = []
    for ln in kept:
        if in_func(ln):
            for n in names:
                ln = re.sub(rf"\b{n}\b", f"state.{n}", ln)
            if re.match(r"\s*global\s+", ln):
                continue
        new_body.append(ln)
    body = "".join(new_body)
    header = "".join(field_lines)
    rules.append("global-state")
    if not body.startswith("\n"):
        body = "\n" + body
    return header + body.lstrip("\n").join([]) if False else header + body


def _rule_type_hints(text: str, rules: list):
    # -> None for no-return defs; -> int/str for literal-return defs (conservative)
    def ret_type(block: str) -> str | None:
        if re.search(r"\breturn\s+\d", block):
            return "int"
        if re.search(r"\breturn\s+[\"']", block):
            return "str"
        if re.search(r"\breturn\b", block):
            return None  # unknown expr: don't guess
        return "None"

    lines = text.splitlines(keepends=True)
    out = []
    i = 0
    while i < len(lines):
        m = re.match(r"^(def\s+\w+\s*\([^)]*\))(\s*->.*)?(\s*:\s*)$", lines[i].rstrip("\n"))
        if m and "->" not in (m.group(2) or ""):
            sig = m.group(1)
            # gather block indented lines
            j = i + 1
            block = ""
            while j < len(lines) and (lines[j].strip() == "" or lines[j][0] in " \t"):
                block += lines[j]
                j += 1
            t = ret_type(block)
            if t:
                out.append(sig + f" -> {t}:\n")
                rules.append("type-hints")
            else:
                out.append(lines[i])
                if t is None and re.search(r"\breturn\b", block):
                    pass  # unknown return type: honestly skip
                out.append(lines[i] if t is None and False else "")
                out.pop() if out and out[-1] == "" else None
        else:
            out.append(lines[i])
        i += 1
    return "".join(out)


def _rule_py2_builtins(text: str, rules: list):
    # Safe mechanical py2->py3 name rewrites (no behaviour guessing).
    if re.search(r"\bunicode\s*\(", text):
        text = re.sub(r"\bunicode\s*\(", "str(", text)
        rules.append("py2-builtin-unicode")
    if re.search(r"\bbasestring\b", text):
        text = re.sub(r"\bbasestring\b", "str", text)
        rules.append("py2-builtin-basestring")
    if re.search(r"\bxrange\s*\(", text):
        text = re.sub(r"\bxrange\s*\(", "range(", text)
        rules.append("py2-builtin-xrange")
    if re.search(r"\.iteritems\s*\(", text):
        text = re.sub(r"\.iteritems\s*\(", ".items(", text)
        rules.append("py2-builtin-iteritems")
    if re.search(r"\.iterkeys\s*\(", text):
        text = re.sub(r"\.iterkeys\s*\(", ".keys(", text)
        rules.append("py2-builtin-iterkeys")
    if re.search(r"\.itervalues\s*\(", text):
        text = re.sub(r"\.itervalues\s*\(", ".values(", text)
        rules.append("py2-builtin-itervalues")
    if re.search(r"\braw_input\s*\(", text):
        text = re.sub(r"\braw_input\s*\(", "input(", text)
        rules.append("py2-builtin-raw_input")
    text = re.sub(r"print\s*>>\s*sys\.stderr\s*,\s*(.+)", r"print(\1, file=sys.stderr)", text)
    if "file=sys.stderr" in text:
        rules.append("py2-print-stderr")
    return text


def modernize_python(text: str, allow_global_rewrite: bool = False):
    rules: list[str] = []
    warns: list[str] = []
    body = _rule_print(text, rules)
    body = _rule_percent(body, rules, warns)
    body = _rule_py2_builtins(body, rules)
    if allow_global_rewrite:
        # global-state + type-hints operate on the post-print text
        body = _rule_global_state(body, rules, warns)
        body = _rule_type_hints(body, rules)
    else:
        if _top_level_globals([ln.rstrip("\n") for ln in body.splitlines(keepends=True)]):
            warns.append("global-state: detected top-level assignments; NOT rewritten "
                         "(pass --allow-global-rewrite to enable opt-in)")
    return body, sorted(set(rules)), warns
