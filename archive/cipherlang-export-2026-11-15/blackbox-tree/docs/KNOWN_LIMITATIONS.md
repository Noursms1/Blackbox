# Known Limitations (Phase 4.5 RC)

1. **No real Termux run yet** — harness built + hardened (anti-spoof); device evidence pending.
2. **No sandbox/RLIMIT** — static-only + caps (2MB/file, 5k/project) + subprocess timeout only.
3. **Accuracy past fixtures** — tuned + stdlib fixtures only.
4. **Legacy TIER_B** — Regex/tuned labels (not confidence scores).
5. **Perf**: comment-heavy 1MB ~8s; 1000 files ~8s; 5MB+ caps.
6. **Graph provenance partial** — file/symbol level only; edge-level is A-minimal (symbols/imports), graph engine not yet built.
7. **REA design only** — not integrated.
8. **Tracemalloc ≠ RSS** — peak memory is lower bound.
9. **TS abstract/interface + Fortran PROGRAM** — fixed in Phase-4.1; verify periodically.
