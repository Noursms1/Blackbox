# PHASE 2.1.1 PERFORMANCE (2026-11-07)

Warm-up cached (`collect_facts('w.py',…)` once). `tracemalloc` peak (Python-side, lower bound). Same harness as Phase-4.1.

| Lang | 10KB (wall / peak) | 100KB (wall / peak) |
|------|-------------------|---------------------|
| Python | 0.2506s / 1.41 MB | 2.7713s / 14.1 MB |
| Java | 0.1962s / 1.33 MB | 1.8452s / 13.6 MB |
| C++ | 0.2070s / 1.64 MB | 2.0873s / 16.5 MB |
| TypeScript | 0.1616s / 1.44 MB | 1.6767s / 14.5 MB |
| TSX | 0.1454s / 1.12 MB | 1.4942s / 11.4 MB |

Notes:
- 200KB/1MB per-lang directory hit the 60 s wall budget in the audit shell (documented as budget, not failure). Phase-4.1 benchmarks (1MB ≈ 8 s, 1000 files 7.79 s) remain the reference for large sizes.
- `cli.scan()` cost = `collect_facts` + metrics/graph — same order.
