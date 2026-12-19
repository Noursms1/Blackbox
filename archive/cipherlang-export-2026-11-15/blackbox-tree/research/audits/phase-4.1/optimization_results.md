# Optimization Results (Phase 4.1 — re-measured)

| Change | Before (measured) | After (measured) | Regression guard |
|--------|-------------------|------------------|------------------|
| Comment blanking (python) | B group raw parse 2.4695s; 15000-comment 22.35s; 200KB 24s | B full 0.0396s; 15000 0.24s; 200KB <2s | `test_comment_heavy_fast_after_fix` + quality 12/12 |
| TS cls list (abstract/interface) | TS recall 0.60 | **1.00** | `test_quality_scores_written` |
| Fortran PROGRAM regex | FORTRAN recall 0.50 (miss GRID) | **1.00** | same |
| C++ field_identifier declarator | `k` names | `go/step` | same |
| Delphi dedup-by-name | duplicates | unique | `test_regression_demo` (19 documented) |
| grammar_id cache + bisect indexes | 100KB 4.6s (multipart) | warm per-file 0.006s (profiled) | `test_phase3` |
| `js` alias (CLI → javascript/typescript) | JS/TS via CLI wrongly REGEX silently | TREE_SITTER via CLI (verified in Termux B/C) | Termux B: 5 JS TREE_SITTER |

**Total: 34/34 tests OK**, quality: 12/12 F1=1.0 on tuned fixtures (small-fixture optimism still disclosed in `quality_improvements.md`).
