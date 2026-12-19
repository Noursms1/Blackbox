# Performance Root Cause (Phase 4.1 — re-measured 2026-11-06)

## Baseline preserved
Phase-4 `research/audits/phase-4/raw/benchmark.json` is **untouched** (10KB 0.07s, 100KB 4.61s, 1MB timeout). This report adds a **fresh profiler** only.

## Fresh profiler (re-run, warm server)
Direct `Parser.parse` (python grammar) vs our pipeline:

| Group | Bytes | Parser.parse | _walk | full parse_with_ts | Nodes | Comments | Syms |
|-------|-------|--------------|-------|--------------------|-------|----------|------|
| A ordinary (100 fns) | 3,079 | 0.0012s | 0.0008s | 0.0064s | 1,501 | 0 | 100 |
| B comments (A + 5000 `#`) | 68,079 | **2.4695s** | 0.0030s | 0.0396s | 6,501 | 5,000 | 100 |
| C many fns (1000) | 22,889 | 0.0074s | 0.0051s | 0.0456s | 12,001 | 0 | 1000 |
| D many classes (50) | 2,529 | 0.0007s | 0.0004s | 0.0040s | 951 | 0 | 100 |
| E nested (100) | 6,769 | 0.0022s | 0.0013s | 0.0117s | 2,901 | 0 | 200 |
| F malformed | 3,103 | 0.0012s | 0.0006s | 0.0089s | 1,511 | 0 | 100 |

**Conclusion proven:** only B is slow, and **all of it is in raw `Parser.parse`**, not in our traversal (walk 3ms) or symbol extraction (full 39ms with blanking). Doubling test: 0→1k 0.000s? actually 1000 comments 0.097s, 2000 0.396s (4.08×), 4000 1.595s (4.03×) = **O(N²) in the python grammar's comment extras**. Java/C on 4000 comments: 0.008/0.006s (linear) — grammar-specific, not generic tree-sitter.

## Fix (in place)
`_blank_python_comments()` (tokenize string-aware blanking, offsets preserved) inside `parse_with_ts` for python only: 15000-comment file parse-side 22.35s → total 0.24s. Tokenize itself is fast (5000 comments 0.027s). Identity preserved: file locations unchanged (line numbers identical; verified via Calculator line spans).
