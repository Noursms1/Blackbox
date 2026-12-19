# ADR-0001 — Hybrid Tree-sitter + Regex Fallback + Intermediate Representation (IR)

**Status:** Accepted (Phase-3 verified; conditions C1–C6 closed with tests — see `research/audits/paper-01/phase-3-execution-report.md` §5–§8)  
**Date:** 2026-11-06; **Phase-3 amendment:** 2026-11-06 (C1: provenance-tier language; C2: requirements pinning; C4: IR freeze; C6: ABI strict/fallback policy)
**Paper:** `research/01_multi_language_intelligence.md`
**Reviewer:** Phase-3 execution (Principal Architect team), 2026-11-06. Conditions verified by 21/21 unittest + CLI smokes (`/tmp/bb-p1`, `/tmp/bb-p1s`).

## Context
BLACKBOX analyzes mixed codebases (8 modern languages with mature Tree-sitter grammars; 7 legacy languages — COBOL, VB6, Classic ASP, Delphi/Pascal, PowerBuilder, FoxPro, Fortran — with no installed official grammar) in a single local-first engine on Python 3.12 / Termux. The MVP used Regex tables for all languages (`blackbox/languages.py`). Phase 1 added `blackbox/adapters/base.py` (Tree-sitter) + `registry.py` (fallback) with per-fact `source`/`confidence`, but the architectural rationale was undocumented and the CLI (`blackbox/cli.py`) still bypasses adapters.

## Problem
Choose a parsing architecture that is (a) accurate where possible, (b) honest where not, (c) extensible per language, (d) deployable on a low-spec Android phone, (e) leak-proof against over-claiming in reports/UI.

## Alternatives
| Alt | Summary | Verdict |
|-----|---------|---------|
| A. Pure Regex | Keep MVP tables for all 15 | Rejected — no scoping, no provenance |
| B. Tree-sitter only | AST everywhere, legacy unparsed | Rejected — abandons 7/7 legacy targets |
| C. Compiler-AST per lang | Native AST toolchains | Deferred — toolchain matrix undeployable on Termux |
| D. LSP engine | Language servers + JSON-RPC | Deferred — editor-oriented, heavyweight |
| **E. Hybrid TS + Regex + IR** | AST where grammar exists, labelled fallback, unified IR | **Proposed** |

## Decision
Adopt (E):
1. `blackbox/adapters/base.py` remains the Tree-sitter layer (8 grammar wheels / 14 language ids; `extraction_method=TREE_SITTER`, `provenance_tier=TIER_A` — unmeasured provenance label; legacy field `confidence=0.95` is that tier marker, **not** 95% accuracy).
2. `blackbox/adapters/registry.py` remains the fallback (`extraction_method=REGEX`, `provenance_tier=TIER_B` — unmeasured; legacy field `confidence` 0.55–0.60 is that tier marker, **not** measured precision/recall) with explicit notes + `parser_status` in IR.
3. Formalize an IR contract (`blackbox/ir.py`) as the single output type for all adapters; consumers (`graph`, `score`, `report`) depend only on IR.
4. Integrate adapters into `cli.py` (P1) and surface `extraction_method` + `provenance_tier` in all reports/UI (distinct axes; never blend tiers).
5. Pin `tree-sitter==0.26.0` + 8 grammar wheels in `requirements.txt`; ABI check at startup (C6 policy: log grammar/version/cause; Strict mode prevents fallback; fallback always visible).
6. Grammar onboarding rubric required before any legacy grammar adoption.
7. **C1 correction (Phase 3):** No Ground Truth exists; no Precision/Recall/F1 study has been performed. `extraction_method` (how) and `provenance_tier` (trust category) are separate fields; a numeric `confidence` is **not** shipped for unmeasured values (see `docs/architecture/provenance-policy.md`).

## Evidence
- [Project-Experiment] E1–E5 in Paper 01 §8.2: 8 TS languages verified, 7 legacy fallback verified, tests 6/6 OK, demo scan 8 files/164 LOC/21 symbols.
- [Official-Docs] Tree-sitter intro/using-parsers/py-tree-sitter (incremental, error-tolerant, C11, Python binding 0.26.0, ABI constraint).
- [Official-Docs] LSP overview/spec v3.18 (editor-oriented scope).
- No peer-reviewed head-to-head claimed; no DOI invented.

## Consequences
- Positive: honest two-tier quality, Termux-viable, extensible, provenance in every fact.
- Negative: legacy tier stays low-confidence until vetted grammars land; two-tier UI burden; ABI pin maintenance; CLI/adapters drift until P1.
- Risks: regex tier over-read if UI blends tiers; community-grammar quality temptation.

## Verification (tests)
- Must stay green: `python -m unittest tests.test_blackbox` (6/6).
- To add at P1/P2: per-language fixture asserting source/confidence; fallback-note assertion; ABI-mismatch explicit-error test.

## Status note
Flips to **Accepted** only after human review of Paper 01 + this ADR. Until then, treat as proposal.
