# IR Contract Proposal (DESIGN ONLY — frozen in Phase 3 as `blackbox/ir.py`)

**Purpose:** Freeze the contract that Paper 01 §13.1 and ADR-0001 item 3 require (`ir.py`), before any P1 implementation. This is a proposal for review, not an implementation.
**Phase-3 freeze note:** Implementation landed as `blackbox/ir.py` (`IR_VERSION=1.0.0-phase3`) with `ExtractionMethod` exactly `{TREE_SITTER, REGEX, COMPILER_AST, LSP}` per Phase-3 spec (the audit's `AST_DERIVED/TREESITTER_DERIVED/REGEX_DERIVED/HEURISTIC_DERIVED` naming is superseded); `ProvenanceTier` `{TIER_A, TIER_B, TIER_C}` carries the heuristic distinction. Normative doc: `docs/architecture/ir-contract.md` + `provenance-policy.md`.

## 1. Design principles
- Adapters emit IR; consumers (`graph`, `score`, `report`, future `compatibility`/`migration`) depend **only** on IR.
- Every fact carries provenance + location + error, so no consumer ever guesses.
- Four extraction provenances are first-class (contract requirement §7).

## 2. ExtractionMethod enum (must be exactly these four)
```text
AST_DERIVED            // compiler-native AST (e.g., Python ast) — reserved, not yet produced
TREESITTER_DERIVED     // tree-sitter CST (8 modern langs) — maps to current "ast"
REGEX_DERIVED          // legacy regex table hit (targeted pattern)
HEURISTIC_DERIVED      // inferred/fallback (range heuristic, first-hit match, defaults)
```
Mapping note: today's `source="ast"` → `TREESITTER_DERIVED`; `source="heuristic"` splits into `REGEX_DERIVED` vs `HEURISTIC_DERIVED` (range computation is heuristic, pattern hit is regex). Collapsing them (as today) loses auditability — the split is the point.

## 3. Core types (proposed, language-agnostic)

```text
File { id: Path, language: LanguageId, size_bytes, encoding_guess, parse_errors: [...] }
LanguageDef { id, family: legacy|modern, extensions, content_hints }
Module { id, path, language, namespace?, symbols: Symbol[] }
Symbol { id, name, kind, qualified_name?, location: SourceSpan, parent?, ... }
  kind ∈ { Module, Namespace, Class, Function, Method, Procedure, Variable, Constant, Type, Field }
SourceSpan { file, start_line, start_col, end_line, end_col, start_byte, end_byte }
Import / Export { from_module, target, alias?, kind: import|include|use|copy|require, location }
Call { caller: SymbolId, callee_name, callee_resolved: SymbolId?, arguments?, location, resolution: resolved|unresolved|ambiguous }
Reference { symbol, kind: read|write|type|call, location }
Inheritance { child, parent_symbol_or_name, location }
DependencyEdge { from: NodeId, to: NodeId, kind: file|symbol|module|external|import, method: ExtractionMethod, confidence_tier, location }
Variable { name, type_hint?, scope, location, is_global }
Fact { id, subject, method: ExtractionMethod, confidence_tier: provenance_tier|measured, parser_errors: [...] , note }
```

Required by §7 checklist — all 19 concepts are covered: File ✓, Language ✓, Module ✓, Namespace ✓ (nullable), Class ✓, Function ✓, Method ✓, Variable ✓, Import ✓, Export ✓, Call ✓, Reference ✓, Inheritance ✓, Dependency ✓, Source Location ✓, Extraction Method ✓, Confidence ✓ (tier, see §4), Provenance ✓ (method + parser version + adapter id), Parser Errors ✓ (never swallow silently).

## 4. Confidence semantics (audit-corrected)
- Replace the raw `confidence: 0.95/0.60` float with **`provenance_tier`** (`TIER_A` tree-sitter, `TIER_B` regex, `TIER_C` heuristic) + optional `measured: Precision/Recall` (null today; populated only after fixture study).
- If a float must stay for backward-compat during migration, name it `confidence_target` (target bound, not observed accuracy) and document it as such. **Do not ship a field literally named `confidence` for unmeasured values.**
- Every Report/UI surface must render both `method` and `tier`.

## 5. Adapter contract (what `collect_facts` must return)
```text
collect_facts(path, lang, text) -> FileFactsIR {
  file, symbols[], imports[], exports[], calls[], references[], inheritance[], variables[],
  dependencies[], parser_errors[], adapter_id, grammar_version_or_table_version, ir_version
}
```
- Never throws; errors become `parser_errors` entries + `unparsed=True`.
- `adapter_id` e.g. `ts-python@0.25.0/TSTree@0.26.0` or `regex-cobol@lags-v3` — fully reproducible.
- `ir_version` semver (`1.0.0-proposed`) in every JSON report.

## 6. Migration from current dataclasses
`Symbol`/`FileFacts` in `base.py` become **serializers** to IR (not the IR itself). `kind="procedure"` default in `registry.py` must become evidence-based per language (COBOL SECTION vs VB6 Sub vs Fortran SUBROUTIN — each with its own literal; no generic "procedure" for all legacy).

## 7. What this contract explicitly does NOT do
- No type inference, no control/data-flow, no behavior semantics (Papers 02/03/05).
- No cross-file resolution beyond `DependencyEdge` stubs (Paper 03 owns resolution).
- No serialization format lock-in; JSON is one rendering, IR is the truth.
