# PHASE 2.1 RESEARCH REPORT (2026-11-07)

## Question → Answer
- **Q1 Error recovery:** S1 docs: tree-sitter "robust enough to provide useful results even in the presence of syntax errors." Local test (Java) confirms: invalid brace → **0 ERROR nodes** (tolerant). C++/TS/TSX surface `ERROR` (1–2). → Surface, don't hide.
- **Q2 TS vs TSX:** same org hosts two grammars (`language_typescript` + `language_tsx`). Package dir lists both. → separate AST entry.
- **Q3 Normalization:** node IDs are per-parser strings; symbol normalization stays `kind/name` (not node ids) — current IR approach is correct.
- **Q4 Locations:** `Point/Range` in binding API but adapters emit line-spans only. IR byte helpers compute offsets downstream (already shipped).
- **Q5 Incremental/memory:** equal-size comment experiments show python-grammar O(N²) (now mitigated per Phase-4.1) while Java/C++ stay far cheaper — matches docs' keystroke ambition in spirit only.

## Tooling
- `paper-lantern explore_approaches`: **NOT available** (no binary in PATH or /opt/*lantern*). Using official docs + project experiments instead (disclosed, not invented).
- Sources: [S1] tree-sitter.github.io/tree-sitter/ · [S2] using-parsers/ · [S3] py-tree-sitter 0.26.0 `__version__=‘0.26.0’`, `LANGUAGE_VERSION=15/MIN=13` · [S4] 5 underlying-research leads listed (treated as leads only, not cited as numbers).
