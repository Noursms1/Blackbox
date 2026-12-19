# PARSER INTEGRATION REPORT (2026-11-07)

## Scope
TSX (`.tsx` → `language_tsx`) + syntax-error surfacing (`ERROR/MISSING` nodes → `FileFacts.parser_errors`). IR untouched.

## Files changed (ONLY)
- `blackbox/adapters/base.py` (+TSX grammar, `syntax_errors`, `grammar_id` tsx) and `blackbox/adapters/registry.py` (tsx routing, syntax surfacing). No other parser logic changed.

## Tests
- `tests/test_parser_phase.py` (4 tests): TSX JSX extraction, TS vs TSX kinds, syntax surfacing, empty TSX.
- Regression: full suite **75/71→75 OK** (new 4), no existing suite weakened; demo scan identical (8 files/19 symbols/REGEX fallback — unchanged).

## Verification
- TSX: `a.tsx` → `Hello` extracted (TREE_SITTER/TIER_A).
- TS: `b.ts` → `TREE_SITTER/TIER_A` (even with 0 symbols, grammar marker correct).
- Syntax error: `bad.py` → `TREE_SITTER/TIER_A` + `parser_errors=[{kind: syntax_error}]`; nothing falls back silently.
- Performance: 10KB 0.01s; 100KB 0.07s; 200KB 0.13s; 1MB 0.78s; 100 files 0.45s (all OK).
