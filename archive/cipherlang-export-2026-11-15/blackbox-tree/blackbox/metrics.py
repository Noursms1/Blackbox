"""Line metrics + lightweight complexity."""
import re
from . import languages


def _comment_prefixes(lid):
    return [p for p in languages.spec(lid)["comment"] if p.strip()]  # keep real markers


def count_lines(text, lid):
    """code / comment / blank counts."""
    prefixes = _comment_prefixes(lid)
    in_block = False
    code = comment = blank = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            blank += 1
            continue
        if in_block:
            comment += 1
            if "*/" in line:
                in_block = False
            continue
        hit = None
        for p in prefixes:
            if p == "/*" or (p.endswith("*") and not p.endswith("/*")):
                if line.startswith(p):
                    hit = p
                    break
            elif line.startswith(p):
                hit = p
                break
        if hit == "/*":
            comment += 1
            if "*/" not in line:
                in_block = True
        elif hit:
            comment += 1
        else:
            code += 1
    return {"code": code, "comment": comment, "blank": blank, "total": code + comment + blank}


def complexity(lid, text):
    """Cheap cyclomatic-like score = 1 + branching keyword occurrences."""
    kws = languages.spec(lid)["branch_kws"]
    low_all = text.lower()
    score = 1
    for kw in kws:
        # word-boundary match to avoid counting "iffy" etc.
        score += sum(1 for _ in re.finditer(r"(?<![a-z0-9_])" + re.escape(kw) + r"(?![a-z0-9_])", low_all))
    return score


def summarize(metrics, n_symbols, cplx):
    return {
        "loc_code": metrics["code"],
        "loc_total": metrics["total"],
        "comment_ratio": round(metrics["comment"] / max(1, metrics["code"]), 2),
        "n_symbols": n_symbols,
        "complexity": cplx,
        "avg_cyclomatic_per_symbol": round(cplx / max(1, n_symbols), 2),
    }
