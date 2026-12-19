# ENGINEERING DECISION — BLACKBOX AI Agent (2026-11-07)

**Status: ACCEPTED** — standalone `blackbox/agent/` package; IR 1.0.0-phase3 frozen; Engine untouched.

## Roles (all local-first, no external code upload without consent)
1. **Orchestrator** — receives IR (`Symbol`/`Dependency`/`FileFacts`), AST nodes, `parser_errors`, `provenance_tier`; routes to the four agents.
2. **Grammar Agent** — diagnoses missing/incompatible grammars (e.g. `tree_sitter_php` MISSING) and reports `UNAVAILABLE` with cause.
3. **Code Analysis Agent** — summarises relations/functions/dependencies from IR (reads only).
4. **Security Agent** — flags traversal/symlink/secret paths (static findings from reports).
5. **Repair Advisor** — proposes the *next* commands + tests (never auto-applies; human approval gate).
6. **Evidence Validator** — rejects any report that promotes `FALLBACK→OK` or invents evidence; blocks summaries without source citation.
7. **BLACKBOX Report** — merges results/errors/recommendations/confidence + repair plan into one document.

## Enforced rules
- Engine/IR untouched by the agent (read-only).
- No `OK` claimed without `Evidence` (IR fields present).
- Every repair suggestion ends with **Regression Tests to run** (not auto-apply).
- No code upload to external AI without explicit user consent (per-stage).

## What is NOT built now
- No brain LLM (external or embedded).
- No autonomous repair (manual approval gate).
- No Graph engine (separate Paper-03 roadmap).

## Why now
Grammar gaps are deployment facts the *reasoning* layer must surface honestly; bundling them into the parser reproduces the exact conflation (parser vs interpreter) this design avoids.
