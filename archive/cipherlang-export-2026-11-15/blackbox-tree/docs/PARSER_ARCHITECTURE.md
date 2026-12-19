# Parser Architecture (Phase 4.5)

```text
cli.scan(path, strict, timeout)
  → collect() [detection: extension + fingerprint; safe walk; caps]
  → adapters.registry.collect_facts(path, lid, text, strict, allow_fallback, max_chars)
      ├─ ts_available(lid) → parse_with_ts (tree-sitter) → Symbol(source=ast, tier A)
      └─ else → _regex_facts → Symbol(source=heuristic, tier B) + FALLBACK + note
  → ir.to_ir_symbol() (stable ids, byte offsets A-minimal)
  → legacy dicts (graph-compatible) → graph.build() (name-match, unchanged)
  → score → report (MD/JSON with method+tier+status+adapter)
```

## Provenance
- `extraction_method` (TREE_SITTER/REGEX/COMPILER_AST/LSP) — HOW produced.
- `provenance_tier` (TIER_A/B/C) — trust category, **unmeasured label** (no Ground Truth).
- Files never silently switch engine: strict blocks fallback (STRICT_BLOCKED, retained); timeout kills hung workers.

## ABI
`tree-sitter 0.26.0`, `LANGUAGE_VERSION=15/MIN=13`; grammars pinned in `requirements.txt`.
