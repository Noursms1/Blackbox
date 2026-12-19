# Architecture Decisions — BLACKBOX (summary index, 2026-11-06)

Full ADRs live in `docs/adr/`. This file is an index + rejected-paths log.

| ADR | Title | Status | Paper |
|-----|-------|--------|-------|
| ADR-0001 | Hybrid Tree-sitter + Regex Fallback + IR | **Proposed** (awaiting review) | 01 |
| ADR-0002–0007 | (planned per RESEARCH_ROADMAP) | — | 02–07 |

## Decisions summary
- **ADR-0001:** Adopt hybrid (E) per Paper 01 §7/§15. Tree-sitter for 8 grammar wheels (14 language ids; `TIER_A / TREE_SITTER`, unmeasured provenance label), labelled Regex fallback for 7 legacy ids (`TIER_B / REGEX`, unmeasured), unified IR contract. **C1 (Phase 3): legacy `confidence` digits relabelled as unmeasured provenance tiers — not accuracy; no Ground Truth / Precision / Recall study.** LSP and compiler-AST deferred with reasons.

## Rejected / deferred (append-only, mirrors RESEARCH_ROADMAP)
1. Pure Regex for all languages — rejected: over-claims accuracy, no provenance.
2. Tree-sitter only — rejected: abandons legacy market.
3. LSP as now-engine — deferred: editor-oriented, heavy.
4. Compiler-AST now — deferred: toolchain matrix undeployable on Termux.
5. Unvetted community grammars for legacy without rubric — rejected: silent quality risk.

## How to flip an ADR to Accepted
Reviewer checks: paper's §15.4 plan P1–P3 is resourced, tests in §15.5 are written, no engine change preceded review. Then edit ADR status + date + reviewer.
