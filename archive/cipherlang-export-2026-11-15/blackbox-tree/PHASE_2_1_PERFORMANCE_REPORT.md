# PHASE 2.1 PERFORMANCE REPORT (2026-11-07)

Warm-up cached (`collect_facts('w.py',…)` once). `tracemalloc` peak (Python-side, lower bound).

| Lang | 10KB (wall / peak / syms) | 100KB (wall / peak / syms) |
|------|---------------------------|----------------------------|
| Python | 0.2506s / 1.41 MB / 445 | 2.7713s / 14.1 MB / 4452 |
| Java | 0.1962s / 1.33 MB / 444 | 1.8452s / 13.6 MB / 4452 |
| C++ | 0.2070s / 1.64 MB / 393 | 2.0873s / 16.5 MB / 3938 |
| TypeScript | 0.1616s / 1.44 MB / 238 | 1.6767s / 14.5 MB / 2381 |
| TSX | 0.1454s / 1.12 MB / 353 | 1.4942s / 11.4 MB / 3531 |

Notes:
- 200KB/1MB directory-per-lang hit the 60 s wall budget in the audit shell (documented as budget, not as failure). Phase-4.1 benchmarks (1MB ≈ 8 s, 1000 files 7.79 s in Phase-4.1) stand as the reference for large sizes.
- All measurements capped by `MAX_FILE_BYTES 2 MB` + `MAX_PROJECT_FILES 5k` + subprocess timeout (see `adapters/timeout.py`).
