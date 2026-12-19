"""Structure extraction: symbols, calls, imports per file."""
import re
from . import languages

_COBOL_NOISE = {"until", "varying", "goto", "go", "to"}


def _clean_call(lid, name):
    n = (name or "").strip()
    if lid == "cobol" and n.lower() in _COBOL_NOISE:
        return None
    return n or None


def iter_symbols(lid, text):
    """Yield symbol dicts (name, line, end_line) using term pattern: ends at next
    non-indented boundary heuristic; refine with tree-sitter later."""
    defs_rx = languages.spec(lid)["defs"]
    lines = text.splitlines()
    found = []
    for i, line in enumerate(lines, 1):
        m = defs_rx.search(line)
        if not m:
            continue
        sym = next((g for g in (m.group(1), m.group(2) if (m.lastindex or 0) >= 2 and m.group(2) else None) if g), None)
        if sym:
            found.append({"name": sym, "line": i})
    # close ranges
    for idx, s in enumerate(found):
        end = found[idx + 1]["line"] - 1 if idx + 1 < len(found) else len(lines)
        s["end_line"] = max(s["line"], end)
    # drop nested dup names at same start
    seen = set(); out = []
    for s in found:
        key = (s["name"], s["line"])
        if key in seen: continue
        seen.add(key); out.append(s)
    return out, lines


def call_sites(lid, text, syms):
    """Map each symbol's line range to call expressions inside it."""
    s = languages.spec(lid)
    lines = text.splitlines()
    out = {x["name"]: [] for x in syms}
    ranges = [(x["line"], x["end_line"], x["name"]) for x in syms]
    for i, line in enumerate(lines, 1):
        owner = next((n for a, b, n in ranges if a <= i <= b), None)
        if not owner:
            continue
        for m in s["calls"].finditer(line):
            g = next((g for g in (m.group(1), m.group(2) if (m.lastindex or 0) >= 2 else None) if g), None)
            g = _clean_call(lid, g)
            if g:
                out[owner].append(g)
    return {k: v for k, v in out.items() if v}


def extract(lid, text):
    """Return file-level facts: symbols, calls, imports."""
    s = languages.spec(lid)
    syms, lines = iter_symbols(lid, text)
    sym_names = {x["name"] for x in syms}

    def find_all(rx):
        out = []
        for m in rx.finditer(text):
            g = next((g for g in (m.group(1), m.group(2) if (m.lastindex or 0) >= 2 else None) if g), None)
            if g:
                out.append(g)
        return out

    calls_raw = [c for c in find_all(s["calls"]) if _clean_call(lid, c)]
    imports_raw = find_all(s["imports"])
    # keep calls that refer to known local symbols = *internal* edges
    internal = [c for c in calls_raw if c in sym_names and c not in ("if", "for", "while", "switch")]
    externals = [c for c in calls_raw if c not in sym_names]
    return {
        "symbols": syms,
        "n_symbols": len(syms),
        "internal_calls": sorted(set(internal)),
        "n_internal_calls": len(internal),
        "external_calls": sorted(set(externals))[:30],
        "imports": sorted(set(imports_raw))[:40],
        "call_sites": call_sites(lid, text, syms),
    }
