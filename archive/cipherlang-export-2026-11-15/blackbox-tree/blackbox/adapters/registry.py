"""Registry resolving which adapter serves a language, transparently.

AST when grammar exists; legacy regex tables otherwise — always honest,
always tagged with source + confidence.
"""
from __future__ import annotations

import logging

from .base import (SRC_HEUR, FileFacts, Symbol, grammar_id, parse_with_ts,
                   ts_available)
from .. import languages as legacy

log = logging.getLogger("blackbox.adapters")

# C6 + resource defaults (configurable via collect_facts kwargs; see security review)
MAX_FILE_BYTES = 2_000_000        # per-file read/parse cap bytes
MAX_TEXT_CHARS = 2_000_000        # per-file chars handed to parsers


def collect_facts(rel_path: str, lid: str, text: str, strict: bool = False,
                  allow_fallback: bool = True, max_chars: int = MAX_TEXT_CHARS) -> FileFacts:
    """Facts for one file from whichever engine applies. Never throws.

    C6 policy:
    - ABI/parse failure logs WARNING (grammar, version, cause) and records a
      parser_error; it is NEVER converted into a silent Regex success.
    - strict=True ALWAYS blocks fallback: file stays with parser_status
      STRICT_BLOCKED, zero symbols, but is RETAINED (not dropped).
    - allow_fallback=False behaves like strict for failure paths.
    - Fallback (when allowed) is always visible: parser_status=FALLBACK + note.
    """
    facts = FileFacts(path=rel_path, lang=lid, strict=strict)
    # Resolve CLI "js" alias: .ts -> typescript, .tsx -> tsx (JSX grammar, plan item 2).
    if lid == "js":
        low = str(rel_path).lower()
        lid = "tsx" if low.endswith(".tsx") else ("typescript" if low.endswith(".ts") else "javascript")
        facts.lang = lid
    if len(text) > max_chars:
        facts.parser_status = "UNPARSED"
        facts.parser_errors.append({"grammar": lid, "version": grammar_id(lid),
                                    "cause": f"text length {len(text)} exceeds cap {max_chars}",
                                    "kind": "resource_limit"})
        facts.notes.append(f"Resource limit: text {len(text)} chars > {max_chars}; file retained unparsed")
        facts.unparsed = True
        facts.adapter_id = grammar_id(lid)
        log.warning("resource-limit %s lang=%s chars=%d", rel_path, lid, len(text))
        return facts
    if ts_available(lid):
        try:
            res = parse_with_ts(lid, text)
            facts.symbols = res["symbols"]
            facts.imports = res["imports"]
            facts.globals_ = res.get("globals", [])
            facts.parser_status = "OK"
            facts.adapter_id = grammar_id(lid)
            # Syntax errors are surfaced (not hidden behind fallback): warn + record.
            n_syn = int(res.get("errors", 0))
            if n_syn > 0:
                facts.parser_errors.append(
                    {"grammar": lid, "version": grammar_id(lid),
                     "cause": f"{n_syn} ERROR/MISSING syntax nodes",
                     "kind": "syntax_error"})
                facts.notes.append(f"Syntax errors: {n_syn} (symbols still extracted)")
                log.warning("syntax errors %s lang=%s n=%d", rel_path, lid, n_syn)
            if not res["symbols"]:
                facts.notes.append("AST parsed but 0 symbols found")
        except Exception as exc:                       # ABI / parse failure (C6)
            cause = f"{type(exc).__name__}: {exc}"
            facts.parser_errors.append({"grammar": lid, "version": grammar_id(lid),
                                        "cause": cause, "kind": "abi_or_parse_error"})
            log.warning("abi/parse failure %s lang=%s grammar=%s cause=%s",
                        rel_path, lid, facts.adapter_id or grammar_id(lid), cause)
            # NOTE: do NOT silently retry regex as if AST succeeded. Fallback is explicit:
            if strict or not allow_fallback:
                facts.parser_status = "STRICT_BLOCKED"
                facts.unparsed = True
                facts.notes.append(f"Strict mode: fallback blocked after AST failure ({cause})")
                facts.adapter_id = grammar_id(lid)
                return facts
            facts.parser_status = "FALLBACK"
            if lst := _regex_facts(rel_path, lid, text, facts):
                facts.symbols, facts.imports = lst[0], lst[1]
                facts.notes.append(f"Regex fallback after AST failure: {cause}")
                facts.adapter_id = grammar_id(lid)
                facts.unparsed = False
            else:
                facts.unparsed = True
    else:
        # No grammar installed => NO failure to hide; fallback policy still applies.
        if strict or not allow_fallback:
            facts.parser_status = "STRICT_BLOCKED"
            facts.unparsed = True
            facts.notes.append("Strict mode: no tree-sitter grammar installed; Regex fallback blocked")
            facts.parser_errors.append({"grammar": lid, "version": grammar_id(lid),
                                        "cause": "grammar_missing_strict", "kind": "missing_grammar"})
            facts.adapter_id = grammar_id(lid)
            return facts
        facts.parser_status = "FALLBACK"
        _regex_facts(rel_path, lid, text, facts)
        facts.notes.append("No tree-sitter grammar installed for this legacy language → regex fallback")
        facts.adapter_id = grammar_id(lid)
    return facts


def _regex_facts(rel_path, lid, text, facts: FileFacts):
    """Fill facts using the legacy regex tables. Returns (symbols, imports)."""
    spec = legacy.spec(lid)
    syms, lines = legacy_iter_symbol_ranges(lid, text)
    names = {s.name for s in syms}
    call_regs = spec["calls"].finditer(text)
    external, internal = [], []
    sym_by_line = [(s.line, s.end_line, s) for s in syms]
    for m in call_regs:
        g = next((grp for grp in (m.group(1), m.group(2) if (m.lastindex or 0) >= 2 and m.group(2) else None) if grp), None)
        if not g or g.lower() in ("until", "varying", "goto", "go", "to", "if", "for", "while"):
            continue
        lineno = text.count("\n", 0, m.start()) + 1
        owner = next((s for a, b, s in sym_by_line if a <= lineno <= b), None)
        if owner is not None:
            if g in names:
                internal.append((owner.name, g))
            else:
                external.append(g)
    imports = []
    for m in spec["imports"].finditer(text):
        g = next((grp for grp in (m.group(1),) if grp), None) or (m.group(2) if (m.lastindex or 0) >= 2 and m.group(2) else None)
        if g:
            imports.append({"target": g, "source": SRC_HEUR, "confidence": 0.6})
    for s in syms:
        s.calls = sorted({g for a, b in internal for g in (b,) if a == s.name} |
                         {g for g, ln in _external_per_symbol(text, spec, sym_by_line) if ln == s.line})
    facts.external_calls = sorted(set(external))
    metrics_add = None
    facts.symbols = syms
    facts.imports = imports
    return syms, imports


def legacy_iter_symbol_ranges(lid, text):
    """Symbols with heuristic ranges (next definition = boundary)."""
    spec = legacy.spec(lid)
    lines = text.splitlines()
    found = []
    for i, line in enumerate(lines, 1):
        m = spec["defs"].search(line)
        if not m:
            continue
        g1 = m.group(1) if m.lastindex and m.lastindex >= 1 else None
        g2 = m.group(2) if (m.lastindex or 0) >= 2 else None
        sym = next((g for g in (g1, g2) if g), None)
        if not sym:
            continue
        found.append(Symbol(name=sym, kind="procedure", line=i, end_line=len(lines),
                            lang=lid, source=SRC_HEUR, confidence=0.6))
    for idx, s in enumerate(found):
        end = found[idx + 1].line - 1 if idx + 1 < len(found) else len(lines)
        s.end_line = max(s.line, end)
    seen = set(); out = []
    for s in found:
        # Legacy languages here are single-implementation; a repeated name
        # (e.g. Delphi interface + implementation F) is one logical symbol.
        # Keep the FIRST occurrence (interface) and drop later duplicates.
        # AST paths keep overloads (they bypass this function).
        k = s.name
        if k in seen:
            continue
        seen.add(k); out.append(s)
    return out, lines


def _external_per_symbol(text, spec, sym_by_line):
    """(name, definition_line) of calls inside that symbol's range."""
    out = []
    for m in spec["calls"].finditer(text):
        g = next((grp for grp in (m.group(1), m.group(2) if (m.lastindex or 0) >= 2 and m.group(2) else None) if grp), None)
        if not g:
            continue
        ln = text.count("\n", 0, m.start()) + 1
        out.append((g, ln))
    return out
