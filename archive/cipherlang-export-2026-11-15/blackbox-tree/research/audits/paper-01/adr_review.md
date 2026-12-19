# ADR Review — ADR-0001 (Hybrid Tree-sitter + Regex + IR)

**ADR current text:** `docs/adr/0001-hybrid-tree-sitter-regex-ir.md` — Status: *Proposed (pending human review)*  
**Audit date:** 2026-11-06  
**Decision of this audit:** **B. APPROVE WITH CONDITIONS** (does NOT auto-accept; human flip still required).

## Template compliance check (vs `0000-template.md`)
- Context ✓ · Problem ✓ · Alternatives ✓ · Decision ✓ · Evidence ✓ · Consequences ✓ · Verification ✓. All sections present.
- Status discipline ✓ — explicitly "Proposed (NO engine change until accepted)"; no contradiction found.

## What survives audit
- The five-way comparison and rejections (A pure Regex, B TS-only) are well-grounded in docs + re-runnable experiments. Re-evaluation (Architecture Scorecard) preserves ranking.
- Decision items 1–2 (keep base+registry tiers) and 5–6 (pin + onboarding rubric) are sound and, in the case of pinning, *overdue* (no requirements file).
- Evidence section correctly disclaims peer-reviewed head-to-head and invented DOI.
- Consequences name the real risks (tier blending, ABI, drift).

## What must change (conditions for acceptance)

| ID | Condition | Where | Verification |
|----|-----------|-------|--------------|
| C1 | Relabel `0.95` / `0.55–0.60` as **unmeasured provenance tiers** in ADR Decision, Paper §1/§7.2/§9, and `architecture_decisions.md`. Add: "No Precision/Recall/F1 study has been performed." | paper + ADR + index | text search for bare accuracy reading |
| C2 | Commit `requirements.txt` (or lock) pinning runtime + 8 grammars + API deps; document Termux install. | repo root | file exists; fresh-venv install reproduces E1 |
| C3 | At P1, every report row/edge carries `source`+tier; tiers rendered distinctly; schema test T11 green. | `cli.py`+`report*` | T11 |
| C4 | Freeze `ir.py` per `ir_contract_proposal.md` (4 `ExtractionMethod` values) before P1 wiring. | `blackbox/ir.py` | design review sign-off |
| C5 | Land T1–T5, T8, T9, T11 (Test Strategy) green before cli merges. | `tests/` | unittest discover green |
| C6 | ABI failure logs WARNING + report note (fail-loud, not fail-open silently) in `adapters/`. | `base.py`/`registry.py` | T10 |

## Rejected-paths confirmation
Registry of rejected/deferred paths (Paper + ROADMAP) is consistent across paper §15.2, ADR Alternatives, `architecture_decisions.md`, and `RESEARCH_ROADMAP.md`. No path silently dropped.

## Final gate mapping

| Option | Applies? | Rationale |
|--------|----------|-----------|
| A. APPROVE (unconditional) | **No** | Accuracy digits unmeasured; pinning absent; cli still bypasses adapters (provenance not in reports). |
| **B. APPROVE WITH CONDITIONS** | **YES** | Direction is correct; conditions are small, mechanical, and testable (C1–C6). |
| C. REVISE | Fallback | If any C fails, drop to C. |
| D. REJECT | **No** | No evidence contradicts Hybrid; evidence is incomplete, not adverse. |

## Sign-off steps (human)
1. Accept C1–C6 as P1 entry criteria.
2. Reviewer flips ADR Status: `Proposed` → `Accepted`, adds name/date.
3. Only then may P1 implementation start (IR + cli wiring + tests). This audit authorizes **no implementation** itself.
