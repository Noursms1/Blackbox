# RESEARCH_ROADMAP — BLACKBOX (dated 2026-11-06)

## Sequencing principle
Research precedes major architectural change (per directive §5/§7). Small bug fixes and routine tests are NOT blocked on papers. Sequence below optimises: (1) correctness of understanding before modernization claims, (2) behavioral safety before any transpilation, (3) security before any web upload.

## Order & rationale
| Order | Paper | Status | Gates |
|-------|-------|--------|-------|
| 1 | 01 Multi-Language Intelligence | **CLOSED** (Paper complete; Audit; Phase-3 C1–C6; ADR-0001 **Accepted**) | — |
| 4.2a | 03 Edge Provenance (paper) | **Paper complete** (3 designs → A-minimal); Graph deferred | — |
| 4.2b | 02 Legacy Understanding | **Gap report** (cannot prove yet) | — |
| 4.3 | A-minimal evidence (IR fields) | **Delivered** (10 fields additive, tests 54/54) | — |
| 4.4 | Termux acceptance | **Tool built + hardened**; no real device run yet (NOT PERFORMED honestly). Real run = next action | ADR-0006 |
| 2 | 07 Secure Local-First Analysis | partly done in P1 limits; ZIP/upload still gated | ADR-0006 |
| 3 | 03 Dependency Graph Intelligence | queued (IR now frozen as input) | ADR-0003 |
| 4–7 | 02/05/04/06 | queued (order per sequencing principle) | — |

## Per-paper exit criteria (all must hold before ADR flips to Accepted)
1. Comparison table filled for 3–5 alternatives across the 12 fixed criteria.
2. At least one [Project-Experiment] reproduced with command + output.
3. Rejected alternatives recorded with reasons.
4. Affected modules, minimal change plan, and verification tests listed.
5. Open questions explicitly listed (never hidden).

## Rejected-paths log (append-only)
| Date | Rejected option | Reason | Paper |
|------|-----------------|--------|-------|
| 2026-11-06 | Pure Regex for all languages | Cannot reliably scope nested defs/calls; over-claims accuracy for modern langs | 01 |
| 2026-11-06 | LSP-as-analysis-engine (now) | Requires per-language servers; heavy on Termux; workspace-bound, not file-batch | 01 |
| 2026-11-06 | Compiler-AST per language (now) | Strongest accuracy but 15+ toolchains; violates local-first/Termux cost budget | 01 |
