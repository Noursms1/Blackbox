# Extraction Quality Report (Phase 4.3)

**Fixtures:** `tests/fixtures/quality/<lang>/sample.*` (12 languages, hand-reviewed `expected.json` with negatives).  
**Harness:** `tests/test_phase4_quality.py` → `research/audits/phase-4/raw/quality.json` (raw results, re-computable). Matching is exact-name; duplicates count once for TP but are flagged as `dup` (both were 0 after fixes).

## Per-language results (P/R/F1)

| Language | Method | P | R | F1 | Notes |
|----------|--------|---|---|----|-------|
| C | TREE_SITTER | 1.00 | 1.00 | 1.00 | helper, main ✓ |
| C++ | TREE_SITTER | 1.00 | 1.00 | 1.00 | after `field_identifier` fix (was `k`) |
| C# | TREE_SITTER | 1.00 | 1.00 | 1.00 | |
| Java | TREE_SITTER | 1.00 | 1.00 | 1.00 | |
| JavaScript | TREE_SITTER | 1.00 | 1.00 | 1.00 | negatives (string `ghost`) respected |
| PHP | TREE_SITTER | 1.00 | 1.00 | 1.00 | comment `ghost` respected |
| Python | TREE_SITTER | 1.00 | 1.00 | 1.00 | string `fake` + comment `Child` respected; nested `inner` ✓ |
| TypeScript | TREE_SITTER | 1.00 | 0.60 | 0.75 | **misses `Base` (abstract class) + `Shape` (interface)** — grammar node types not in `kinds.cls`; known gap |
| COBOL | REGEX | 1.00 | 1.00 | 1.00 | tuned fixture; small sample |
| VB6 | REGEX | 1.00 | 1.00 | 1.00 | tuned fixture |
| Delphi | REGEX | 1.00 | 1.00 | 1.00 | after dedup fix (was F,F) |
| Fortran | REGEX | 1.00 | 0.50 | 0.67 | **misses `GRID` (PROGRAM id)** — `defs` only matches SUBROUTINE/FUNCTION |

**Grouped (never pooled into one accuracy number):**
- TREE_SITTER (8 langs): mean F1 = 0.97 on these fixtures (7×1.00 + 0.75 TS).
- REGEX (4 langs): mean F1 = 0.92 (3×1.00 + 0.67 Fortran).

## Interpretation & limits (mandatory reading)
- Fixtures are **small, hand-tuned (~15 lines each)**. F1 ≈ 1.0 means "extractor does what the tuner expected on these snippets", **not** "1.0 on real-world code". No claim of production accuracy is made.
- Symbol types are collapsed (`method_or_function`); class-vs-function / namespace / inheritance extraction is covered by fixtures + negative checks but is not scored per sub-type in this round (TypeScript misses are the inheritance/namespace evidence).
- Comments/strings negatives pass in Python/JS/PHP (tree-sitter); Regex tier does not lex strings/comments — a `"PERFORM X"` in a comment would still match (known limitation, tier-labelled TIER_B, never hidden).
- Fortran PROGRAM + TS abstract/interface are **open gaps** with owners: extend `kinds.cls` for TS, add PROGRAM pattern for Fortran (Phase 5, not done here — no feature expansion per stop condition).

## Reproduce
```bash
.venv/bin/python -m unittest tests.test_phase4_quality
cat research/audits/phase-4/raw/quality.json
```
