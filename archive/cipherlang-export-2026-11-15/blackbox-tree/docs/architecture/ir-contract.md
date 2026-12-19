# IR Contract (frozen, Phase 3) — `blackbox/ir.py`

**IR_VERSION:** `1.0.0-phase3`  
**Status:** Frozen for P1 (ADR-0001 condition C4). Breaking changes require IR_VERSION bump + migration note.

## Axes (never merge)
- `extraction_method` (HOW): `TREE_SITTER | REGEX | COMPILER_AST | LSP` — exactly four values (`blackbox/ir.py: ExtractionMethod`).
- `provenance_tier` (trust category): `TIER_A` (tree-derived) / `TIER_B` (regex-derived) / `TIER_C` (heuristic-derived, e.g. inferred range). **Unmeasured provenance labels** — NOT accuracy/precision/recall. No Ground Truth exists.
- `confidence` (legacy numeric, kept only for schema compat): target bound when set, else `None` ("no numeric claim"). New code must treat it as unmeasured. See `provenance-policy.md`.
- `parser_status`: `OK | FALLBACK | STRICT_BLOCKED | PARSE_ERROR | UNPARSED`. Failed files remain in reports with this status — never dropped.

## Symbol (required by schema)
`stable_id, name, kind, source_file, start_line, end_line, extraction_method, provenance_tier, confidence, parser_status` + optional `qualified_name, start_col, end_col, complexity, calls, parser_errors, adapter_id`. Validated by `ir.validate_symbol()`.

## Dependency
`stable_id, name, kind(file|symbol|module|import|external), source_file, target_file, start_line, end_line, extraction_method, provenance_tier, confidence, parser_status` + optional `from_symbol, to_symbol, parser_errors, adapter_id`. Validated by `ir.validate_dependency()`.

## Legacy path (migration window)
`adapters.Symbol`/`FileFacts` remain as serializers: `ir.to_ir_symbol(old, source_file)` maps `source=="ast"` → `TREE_SITTER/TIER_A`, otherwise → `REGEX/TIER_B`. Old `source`/`confidence` are preserved as tier markers, never promoted to measured scores.

## Versioning
`IR_VERSION` is emitted in every scan result (`result["ir_version"]`) and in `ir.to_ir_dict()`.
