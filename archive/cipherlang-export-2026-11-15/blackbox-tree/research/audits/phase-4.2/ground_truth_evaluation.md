# Ground Truth Evaluation (Phase 4.2 — real-world, independent)

**Corpus:** CPython 3.12 stdlib only (PSF license, local — no network, no upload, no training-data reuse). Ground truth = compiler AST (`ast.walk` FunctionDef/ClassDef) — independent of tree-sitter. Files: `json/encoder.py` (443 lines, 16KB, small-medium) and `http/client.py` (1,577 lines, 58KB, large).

**Raw:** `raw/quality_phase4_2.json` (full prediction lists, reproducible with the test).

| File | P | R | F1 | TP/FP/FN | Location accuracy |
|------|---|---|----|----------|-------------------|
| encoder.py | **1.000** | **1.000** | **1.000** | 13/0/0 | n/a (small) |
| client.py | **1.000** | **1.000** | **1.000** | 79/0/0 | ≥0.95 (symbol lines match compiler lines) |

Totals independent of the 12 tuned fixtures (which gave the same 1.0 on small hand-made snippets — now confirmed at two real-file scales). **No generalizing beyond these two files/languages is claimed.**
