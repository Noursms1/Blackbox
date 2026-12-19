# Release Notes (rc1 → current HEAD)

## rc1 (Phase-4.5 RC)
- IR frozen (`blackbox/ir.py`, 1.0.0-phase3) + edge provenance A-minimal (10 additive evidence fields).
- Adapters: tree-sitter (8 langs) + Regex fallback (7 legacy) with per-fact provenance + ABI-strict/timeout isolation.
- Comment-blanking perf fix (Python quadratic parse → linear); TS abstract/interface + Fortran PROGRAM quality fixes (Phase-4.1).
- P1 CLI integration: strict/timeout; provenance in JSON/Markdown.
- Tests: 64/64 (legacy + Phase-3 + Phase-4.x + edge + validator suites).

## Current production-readiness work (post-rc1)
- Parser integration tests (`test_parser_integration.py`) through real `cli.scan()`.
- Evidence-audit reports (`research/audits/production-readiness/EVIDENCE_REPORT.md`, `FINAL_ACCEPTANCE.md`).

**Gate (current): CONDITIONALLY READY** — real-device Termux matrix still NOT VERIFIED (no Termux app in this container). No new features added, no engine logic changed, no historical evidence modified.
