# Tree-sitter Real Usage Report (Phase 4.2)

## What `REGEX:8/FALLBACK:8` actually means (demo scan, re-run 2026-11-06)
`samples/demo` contains **8 files, all legacy** (COBOL, VB6, ASP×2, Delphi×2, FoxPro, Fortran). There is **no modern-language file in the demo**. So `REGEX:8/FALLBACK:8` is **correct behaviour**, not a failure: legacy languages have no installed grammar (`regex-<lang>@v3`), provenance `TIER_B`, status `FALLBACK`. The per-file ledger:

| File | Lang | Adapter | Method | Tier | Status | Symbols |
|------|------|---------|--------|------|--------|---------|
| `cobol/PAYROLL.cbl` | cobol | regex-cobol@v3 | REGEX | TIER_B | FALLBACK | 4 |
| `asp/portal/login.asp` | asp | regex-asp@v3 | REGEX | TIER_B | FALLBACK | 2 |
| `asp/lib/foot.asp` | asp | regex-asp@v3 | REGEX | TIER_B | FALLBACK | 1 |
| `vb6/CustomerMgr.bas` | vb6 | regex-vb6@v3 | REGEX | TIER_B | FALLBACK | 3 |
| `delphi/MathUtils.pas` | delphi | regex-delphi@v3 | REGEX | TIER_B | FALLBACK | 2 |
| `delphi/OrderUnit.pas` | delphi | regex-delphi@v3 | REGEX | TIER_B | FALLBACK | 2 |
| `foxpro/Warehouse.prg` | foxpro | regex-foxpro@v3 | REGEX | TIER_B | FALLBACK | 3 |
| `fortran/GRID.f` | fortran | regex-fortran@v3 | REGEX | TIER_B | FALLBACK | 1 |
| **Total** | | | | | | **18 unique** (Phase-4 dedup; old 21 double-counted Delphi interface+impl) |

## Proof Tree-sitter is used when available (8 languages)
Quality fixtures (`tests/fixtures/quality/<lang>/sample.*`, one per language) were run through `collect_facts`. Per-file ledger (from `raw/quality.json`):

| Language | File | Adapter | Method | Tier | Status | Symbols |
|----------|------|---------|--------|------|--------|---------|
| Python | sample.py | ts-python@0.25.0/TSTree@0.26.0 | TREE_SITTER | TIER_A | OK | 6 |
| JavaScript | sample.js | ts-javascript@0.25.0/TSTree@0.26.0 | TREE_SITTER | TIER_A | OK | 6 |
| TypeScript | sample.ts | ts-typescript@0.23.2/TSTree@0.26.0 | TREE_SITTER | TIER_A | OK | 3 |
| PHP | sample.php | ts-php@0.25.1/TSTree@0.26.0 | TREE_SITTER | TIER_A | OK | 3 |
| Java | sample.java | ts-java@0.23.5/TSTree@0.26.0 | TREE_SITTER | TIER_A | OK | 3 |
| C | sample.c | ts-c@0.24.2/TSTree@0.26.0 | TREE_SITTER | TIER_A | OK | 2 |
| C++ | sample.cpp | ts-cpp@0.23.4/TSTree@0.26.0 | TREE_SITTER | TIER_A | OK | 4 |
| C# | sample.cs | ts-csharp@0.23.5/TSTree@0.26.0 | TREE_SITTER | TIER_A | OK | 3 |
| COBOL | sample.cbl | regex-cobol@v3 | REGEX | TIER_B | FALLBACK | 2 |
| VB6 | sample.bas | regex-vb6@v3 | REGEX | TIER_B | FALLBACK | 2 |
| Delphi | sample.pas | regex-delphi@v3 | REGEX | TIER_B | FALLBACK | 1 |
| Fortran | sample.f | regex-fortran@v3 | REGEX | TIER_B | FALLBACK | 1 |

Enforcement: `test_ts_actually_used_for_8` fails if any modern language returns FALLBACK/REGEX; `test_regex_fallback_visible_for_legacy` fails if legacy returns TREE_SITTER/OK. Grammar *presence* alone is not the assertion — *extraction method per file* is (8/8 TS, 4/4 Regex, verified).

## Fallback reasons (explicit, never silent)
- Legacy: `parser_status=FALLBACK`, note "No tree-sitter grammar installed for this legacy language → regex fallback", `adapter_id=regex-<lang>@v3`.
- AST failure (ABI/parse): `parser_errors=[{grammar, version, cause, kind}]` + WARNING log + `parser_status=FALLBACK` (or `STRICT_BLOCKED` in strict mode).
- Resource cap / timeout: `PARSE_ERROR` with `kind=resource_limit|timeout`.

## Bugs found & fixed during verification
1. **C++ methods named `k`** (parameter instead of method name). Root cause: `field_identifier` declarator not recognised. Fixed in `parse_with_ts` (declarator descent + `field_identifier`/`type_identifier` recognition). Verified: `Engine, go, step, main`.
2. **Delphi duplicate `F`** (interface + implementation counted twice; demo 21 vs 18). Fixed with dedup-by-name in `legacy_iter_symbol_ranges` (legacy languages here are single-implementation; AST overloads unaffected). Regression test updated 21→18 with note.
