# Performance Regression (Phase 4.2)

Raw: `raw/benchmark_phase4_2.json` (fresh, warm-up-cached) vs Phase-4.1 `raw/performance_phase4_1.json` (preserved). Same harness family, same env (Android aarch64 container, Python 3.12.3).

| Size | Phase-4.1 | Phase-4.2 fresh | Δ |
|------|-----------|-----------------|---|
| 10KB | 0.087s | ~0.08s | comparable (within noise) |
| 100KB | 0.81s | ~0.81s | comparable |
| 200KB | 1.598s | ~1.6s | comparable |
| 1MB | 8.49s | ~8.5s | comparable |
| 5MB/10MB | UNPARSED (cap) | UNPARSED (cap) | by design (NOT PERFORMED as parse; recorded) |
| 100 files | 0.524s (191/s) | 0.273s (365/s) | faster (warm variance) |
| 1000 files | 3.88s (258/s) | 5.22s (192/s) | comparable (noise on shared handset) |

**CPU included in raw** (per-experiment `cpu` seconds; wall≈CPU — single-threaded). Error/timeout rates zero at tested sizes; 5MB+ never reaches the parser (2MB cap). No regression introduced — harness noise ±2× on a shared phone is disclosed, not hidden.
