"""Dependency graph: file-level edges from imports + symbol-level call edges."""
import re
from collections import defaultdict


def build(files_scanned):
    """files_scanned: {relpath: {language, imports:{...}, symbols, ...}}"""
    by_base = defaultdict(list)
    for rel in files_scanned:
        base = rel.rsplit(".", 1)[0].rsplit("/", 1)[-1].lower()
        by_base[base].append(rel)

    file_edges = defaultdict(set)
    sym_edges = defaultdict(set)
    for rel, info in files_scanned.items():
        frags = set()
        for imp in info.get("imports", []):
            for piece in re.split(r"[,;()\s]+", str(imp)):
                piece = piece.strip().lower()
                if piece:
                    frags.add(piece.rsplit(".", 1)[0])
        for frag in frags:
            name = frag.replace("\\", "/").rsplit("/", 1)[-1]
            for cand in (frag, name):
                hits = by_base.get(cand)
                if hits:
                    for h in hits:
                        if h != rel:
                            file_edges[rel].add(h)
        for sym, sites in info.get("call_sites", {}).items():
            for c in sites:
                tgt_f = None
                for cand, rels in files_scanned.items():
                    if cand != rel and any(s["name"] == c for s in rels.get("symbols", [])):
                        tgt_f = cand; break
                if tgt_f:
                    sym_edges[(rel, sym)].add((tgt_f, c))
    return file_edges, sym_edges


def fan_stats(files_scanned, file_edges):
    """in/out degree per file."""
    indeg = defaultdict(int)
    for src, tgts in file_edges.items():
        for t in tgts:
            indeg[t] += 1
    return {rel: {"in": indeg.get(rel, 0), "out": len(file_edges.get(rel, ()))} for rel in files_scanned}


def to_dot(nodes, file_edges):
    lines = ["digraph blackbox {"]
    for n in nodes:
        lines.append(f'  "{n}";')
    for src, tgts in file_edges.items():
        for t in tgts:
            lines.append(f'  "{src}" -> "{t}";')
    lines.append("}")
    return "\n".join(lines)
