# Research Paper 03 — Edge Provenance (Design Study)

**Title:** Edge Provenance for Multi-Language Code Graphs: Inline, Sidecar, and Content-Addressed Designs  
**Date:** 2026-11-06  
**Status:** DESIGN ONLY (this iteration). **No Graph was implemented.** This paper recommends a small provenance-enrichment on the frozen IR (`blackbox/ir.py`) and explicitly defers the graph engine itself to a later implementation phase gated by this paper's acceptance.  
**Tooling disclosure:** `Paper-Lantern explore_approaches` was requested but **is not available** in this environment. It was NOT used. Comparison below uses [Official-Docs] (tree-sitter) and [Project-Experiment] only.  
**Classification scheme:** [Official-Docs] / [Project-Experiment] / [Agent-Inference].

## 1. Abstract
BLACKBOX's frozen IR (`Symbol`/`Dependency`, `IR_VERSION=1.0.0-phase3`) already carries per-fact provenance at symbol/file level (`extraction_method`, `provenance_tier`, `parser_status`, `adapter_id`, line spans). What is missing at edge level is a **traceable, stable, checkable** identity: not just "this edge exists", but *which source bytes, which syntax node, under which parser, with what errors, and how it survives an edit*. This paper compares three designs — **A. Inline enriched Dependency**, **B. Sidecar evidence store**, **C. Content-addressed location identity** — across source identity, offsets, node identity, parent-child, parser errors, mapping, traceability, stability under edits, duplicate/overlap handling, and validation. [Project-Experiment] Current chain (`adapter → IR → CLI → JSON/Markdown`) is verified end-to-end for symbols/imports at file granularity; per-edge identity beyond from/to names is the gap. [Agent-Inference] **Recommendation: Design A-minimal** (additive, IR-compatible, no Graph). Design B is deferred; C is rejected for this iteration.

## 2. Problem Statement
A modernisation product must answer, per dependency: *from which file/bytes/node, via which engine, with what errors, at which lines/columns, and is it the same claim after a source edit?* Without this, `graph.py`'s current name-matching (first hit by symbol name) cannot be audited, dedup cannot be trusted, and UI claims cannot be cited. Requirements derived from IR: `source_file` identity, byte offsets (`start/end` in both row/col and byte kinds), node identity, parent→child direction, `parser_errors`, source map, traceability, edit-stability, duplicate/overlap resolution, schema validation.

## 3. Related Work ([Official-Docs] only)
Tree-sitter builds a concrete syntax tree and incrementally updates it on edits ([Official-Docs] → tree-sitter.github.io/tree-sitter/). The Python binding exposes `Node.id`/`Tree` identity and `Range` (bytes + rows/cols) ([Official-Docs] → py-tree-sitter 0.26.0: `Node`, `Tree`, `QueryCursor`, `Range`). The `LSP` protocol + LSIF stores the same navigation information as a graph ([Official-Docs] → Microsoft LSP site, v3.18). No peer-reviewed BLACKBOX-specific head-to-head exists; no DOI is invented.

## 4. Methodology ([Project-Experiment])
Read `blackbox/ir.py` (`Symbol`/`Dependency`/`validate_*`/serializers) and `blackbox/graph.py` (produces name-matched edges without provenance). Verified chain preservation at file/symbol level (`tests/test_phase4_security.py::ProvenanceTests`). Located the gap precisely: `Dependency` carries `source_file`, `target_file`, line span, `from_symbol`/`to_symbol` strings, but **no byte offsets, no node id, no parent/child direction, no content hash, no error linkage beyond file-level list**. Experiments below are the project's own (no external benchmarks claimed).

## 5. Architecture Comparison (3 designs × 10 criteria)

| # | Criterion | A. Inline enriched Dependency (RECOMMENDED) | B. Sidecar evidence store | C. Content-addressed location |
|---|-----------|----------------------------------------------|---------------------------|-------------------------------|
| 1 | Source identity | `source_file` + `content_hash(path bytes, sha256)` + `adapter_id` | external store keyed by edge id → file row | hash is identity (file+bytes) |
| 2 | Offsets | line/col **+** byte offsets (both) | offsets in store row | byte offsets only |
| 3 | Node identity | `syntax_node_id` (tree-sitter node port), `parent_symbol_id` | node id in store | recomputed (no stored id) |
| 4 | Direction | explicit `parent_symbol_id`/`child_symbol_id` or `from`/`to` ids (not display names) | store links | derived by re-parse |
| 5 | Errors | `parser_errors[]` inline (grammar, version, cause, kind) | shared error table in store | error not addressed → field always null/empty |
| 6 | Mapping | `SourceSpan` json per edge | store holds span table | hash+offset map |
| 7 | Traceability | stable_id `file::name::start::end#seq` rev (`ir.to_ir_symbol` style) | edge id → store join | hash lookup |
| 8 | Edit stability | span shifts by deltas (re-parse keeps identity if symbol greedy) | store row updates on re-parse | **breaks** on every edit (hash changes) — invalid for incremental |
| 9 | Dup/overlap | dedup by `(source_file, byte_range, callee)`; overlap flagged `overlap: true` | store-level dedup/merge UI | hash collisions treated as distinct even when overlapping |
| 10 | Validation | `validate_dependency()` extension (all fields present + offsets sane) | validator + store integrity check | validator verifies hash matches file (good for verification, poor for stability) |

### Per-design summary ([Agent-Inference])
- **A. Inline (additive, recommended):** Advantages — smallest change (add 6 optional fields to `Dependency`, no new service), keeps strict static-only/IR-frozen principle, per-edge audit in JSON/Markdown with no joins, performance-neutral (few hundred bytes/edge). Disadvantages — larger JSON for 10k-edge projects (accepted; `imports_ir` precedent shows this is tolerable); parent link needs symbol-level parent ids (lightweight). Cost Low, memory Low, scalability Good for Phase-5 graph sizes.
- **B. Sidecar store:** Advantages — clean dedup/overlap UI, shared error tables. Disadvantages — new storage subsystem (SQLite schema + cache + staleness + joins), higher complexity/cost, heavier on Termux, failure domain larger than benefit for the coming pilot size. Cost High, scalability Good *after* build, risk High (must build before value).
- **C. Content-addressed:** Advantages — verifiable without trusting BLACKBOX. Disadvantages — any edit invalidates identity (defeats incremental parsing's purpose), cannot carry errors/parents, hash lookup cost per edge. **Rejected this iteration** (stability failure is disqualifying).

**Decision: Adopt A-minimal now (design, not Graph), defer B, reject C.**

## 6. Experiments (current system, [Project-Experiment])
- **Chain preservation:** `test_end_to_end_provenance` — JSON per-file method/tier/status/adapter + per-symbol method/tier + Markdown `TIER_A`/`TIER_B`/fallback section — PASS.
- **Location accuracy:** stdlib `http/client.py` — compiler-AST vs tree-sitter line match ≥0.95 (see `ground_truth_evaluation.md` in phase-4.2 audits) — PASS as file-level groundwork for edge-level spans.
- **Gap demonstration:** current `sym_edges`/`Dependency` carry no byte offsets/node ids/parents — a review of `blackbox/ir.py` and `graph.build()` confirms; **this is the gap Paper 03 designs the fix for** (no Graph built yet).

## 7. Limitations
- No implementation (by design — this iteration must not build Graph).
- No peer-reviewed evidence; official docs + project experiments only.
- Node ids are version-scoped (tree-sitter node port); cross-run identity needs `(grammar_version, content_hash, span)` tuple — proposed in A but not yet implemented.
- Regex tier cannot produce node ids; its edges will have `syntax_node_id=null` with `TIER_B` and an explanatory note (honest degradation, not fabrication).

## 8. References (verified, accessed 2026-11-06)
- [Official-Docs] Tree-sitter docs: https://tree-sitter.github.io/tree-sitter/ ([`treesitter-docs`] in `references.bib`).
- [Official-Docs] py-tree-sitter 0.26.0 (`Node`/`Tree`/`Range`/`QueryCursor`, `__version__='0.26.0'`).
- [Official-Docs] LSP/LSIF v3.18: https://microsoft.github.io/language-server-protocol/.
- [Project-Experiment] `tests/test_phase4_security.py::ProvenanceTests`, `tests/test_phase42_blanking_quality.py::RealWorldGroundTruth`.

## 9. Engineering Decision Linkage
1. **Proposed:** adopt Design A-minimal — add `content_hash`, byte offsets, `syntax_node_id`, `parent_symbol_id`/`child_symbol_id`, and aligned `parser_errors` to `Dependency` (additive, version-bumped IR). No Graph code yet.
2. **Rejected:** B (deferred — overbuilt for pilot), C (rejected — edit-stability failure).
3. **Affected modules (plan only):** `blackbox/ir.py`, `adapters/base.py`+`registry.py` (emit ids/offsets), `cli.py` (serialize), report renderers. None modified in this iteration.
4. **Tests that would prove it (planned, not written):** per-edge field presence, span sanity vs source bytes, id stability across a 1-line insert, dup/overlap flags.
5. **Residual risk:** node-id persistence across grammar upgrades; byte offsets vs char offsets for non-ASCII (document UTF-8 byte convention).
6. **Decision:** PROPOSED (pending acceptance; no Graph implemented).

## 10. Conclusion
Inline provenance is the only design that is additive, stable, and auditable on Termux without new infrastructure. It is the correct first step before any Graph construction — and the Graph itself remains out of scope for this iteration.
