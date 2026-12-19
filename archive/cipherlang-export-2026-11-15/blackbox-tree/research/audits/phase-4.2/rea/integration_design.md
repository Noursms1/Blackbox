# Integration Design (Phase 4.2 — NO CODE CHANGED)

## Three options compared

| Criterion | A. Library (import REA) | B. Service (separate process) | C. Plugin / Adapter (RECOMMENDED) |
|-----------|-------------------------|-------------------------------|-----------------------------------|
| LOC to integrate | 0 (vendored copy) + glue | HTTP/subprocess client + server deploy | ~80-line adapter behind IR/evidence interface |
| Isolation | in-process (same uid) | strongest (separate uid/memory) | subprocess-capable (reuse `adapters/timeout.py` pattern) |
| Extensibility | import-brittle (version skew) | versioned API (sturdiest) | `Adapter` Protocol: new analyzers (ELF/PE/APK…) are one plugin each |
| Maintenance | copy drift from NEXUS_REFORGE | contract drift | versioned `requirements`/entry points; REA stays upstream-owned |
| Deps | forces `lief/pefile/capstone/androguard` on everyone | service owns them | lazy (`if available else NOT_SUPPORTED`) — same shape as IR tiers |
| Termux cost | heavy wheels upfront | service needs ARM deps | detection-only on Termux precedent: no new native needed for MVP |

## Recommendation: **C. Plugin/Adapter**

Design (review-ready, **not implemented** — needs design approval):
- New `blackbox/adapters/rea/` package with an `Adapter` Protocol (`analyze(path) -> EvidenceReport`). First plugin ships stdlib-only (identification + hash + strings + sections-as-bytes).
- Heavy analyzers (`lief`/`pefile`/`androguard`) lazy-imported per plugin; absent ⇒ `NOT_SUPPORTED` evidence (same honesty rule as TIER_B).
- All findings flow through `ir.py`'s `Dependency`+`parser_errors` model (provenance per fact, `adapter_id=rea-file_detector@…`).
- Stays read-only; uses the existing timeout/size/symlink confinement path.

## Go/No-Go trigger
**GO requires design approval of this document.** No copy, no import, no vendoring until approved — per the prompt's explicit gate.
