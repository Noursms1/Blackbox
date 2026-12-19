"""JavaScript modernizer (port of the Python reference design).

Rules (explicit order):
1. var → let   — `var x` → `let x` (word-boundary; `var` in comments skipped best-effort).
2. bind → arrow — `function(a, b) { ... }.bind(this)` → `(a, b) => { ... }` (simple bodies).
3. callback → async/await where applicable — `.then(function(){…})` / `setTimeout(function(){…})`
   arrow conversion; full async/await control-flow rewriting is NOT attempted (documented).
4. require → import — `var x = require('mod')` / `const x = require('mod')` → `import x from 'mod';`
   (only for bare-word requires, not paths).

Non-goals: no control-flow restructuring, no JSX/bundler steps. Output verified with
`node --check` by tests (syntax only; module imports are not loaded).
"""
from __future__ import annotations

import re

_REVAR = re.compile(r"\bvar\s+")
_REBIND = re.compile(
    r"function\s*\(([^)]*)\)\s*\{([^{}]*)\}\s*\.bind\s*\(\s*this\s*\)")
_REREQUIRE_STAT = re.compile(
    r"(?:var|let|const)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*require\(\s*['\"]([A-Za-z][A-Za-z0-9_\-/]*)['\"]\s*\);?")
_REREQUIRE = re.compile(
    r"require\(\s*['\"]([A-Za-z][A-Za-z0-9_\-/]*)['\"]\s*\)")
_RECALLBACK = re.compile(
    r"(setTimeout|setInterval)\(\s*function\s*\(([^)]*)\)\s*\{([^{}]*)\}\s*,")


def _excl_block_comments(text: str, rules: list, warns: list) -> str:
    """Apply rules only outside // and /* */ comments (best-effort line scanner)."""
    out_lines = []
    in_block = False
    for ln in text.splitlines(keepends=True):
        code, comment = ln, ""
        if in_block:
            if "*/" in ln:
                in_block = False
                code, comment = ln.split("*/", 1)
                code += "*/"
            else:
                out_lines.append(ln)
                continue
        if "/*" in code:
            in_block = True
        # split trailing //
        if "//" in code:
            i = code.index("//")
            comment = code[i:]
            code = code[:i]
        code = _REVAR.sub("let ", code)
        if code != ln.replace(comment, ""):
            rules.append("var->let")
        # bind -> arrow
        m = _REBIND.search(code)
        if m:
            code = _REBIND.sub(lambda mm: f"({mm.group(1)}) => {{{mm.group(2)}}}", code)
            rules.append("bind->arrow")
        # callbacks (setTimeout/setInterval with function) -> arrow
        m = _RECALLBACK.search(code)
        if m:
            fn, args, body, _sep = m.group(1), m.group(2), m.group(3), m.group(4) if False else ""
            code = _RECALLBACK.sub(
                lambda mm: f"{mm.group(1)}(({mm.group(2)}) => {{{mm.group(3)}}},",
                code)
            rules.append("callback->arrow")
        else:
            code = code
        out_lines.append(code + comment)
    return "".join(out_lines)


def modernize_js(text: str):
    rules: list[str] = []
    warns: list[str] = []
    body = _excl_block_comments(text, rules, warns)

    # require -> import (statement level first; inline require warns)
    if _REREQUIRE_STAT.search(body):
        body = _REREQUIRE_STAT.sub(lambda m: f"import {m.group(1)} from '{m.group(2)}';", body)
        rules.append("require->import")
    if _REREQUIRE.search(body):
        body = _REREQUIRE.sub(lambda m: f"import('{m.group(1)}')", body)
        rules.append("require->import-dynamic")
        warns.append("bare require() lowered to dynamic import(); verify module resolution")

    # async/await where applicable: only the arrow-converted callback stubs are
    # marked; full async rewriting is out of scope and kept unclaimed.
    if "async" not in body and "await" in body:
        warns.append("await present without async wrapper; async/await rewriting not attempted")
    return body, sorted(set(rules)), warns
