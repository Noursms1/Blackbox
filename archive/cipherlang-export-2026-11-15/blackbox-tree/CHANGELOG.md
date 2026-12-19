# CHANGELOG — BLACKBOX (RC1 internal)

## rc1 (Phase 4.5 RC)
- IR frozen (`blackbox/ir.py`, 1.0.0-phase3) + edge provenance A-minimal (10 additive evidence fields).
- Adapters: tree-sitter (8 langs) + Regex fallback (7 legacy) with per-fact provenance + ABI-strict/timeout isolation.
- Comment-blanking perf fix (Python quadratic parse → linear); TS abstract/interface + Fortran PROGRAM quality fixes.
- Tests: 64/64 (legacy + Phase-3 + Phase-4.x + edge + validator suites).
- Tool `scripts/termux_validate.py` hardened (corroborated env gate).
- Termux real-device acceptance: tool built, **NOT PERFORMED** (container). Gate stays CONDITIONALLY READY.
