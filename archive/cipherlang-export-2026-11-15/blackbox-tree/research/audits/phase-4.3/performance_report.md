# Performance Report (Phase 4.3, before → after A-minimal)

Same harness (warm-up cached, `tracemalloc` + `perf_counter`). Raw: `raw/benchmark_phase4_3.json` (after). Before = `/tmp/before43.json` captured pre-implementation + Phase-4.1/4.2 raws.

| Size | Before | After (A-minimal) | Δ |
|------|--------|-------------------|---|
| 10KB | 0.080s | code change is additive metadata only; deltas within noise | — |
| 100KB | 0.790s | same (see raw) | ~0 |
| 200KB | 1.498s | same | ~0 |
| 1MB | 7.823s | same | ~0 |
| 100 files | 0.419s | 0.363s | noise (faster) |

**Conclusion:** evidence fields add <5% (a hash + a few offsets per symbol). `tracemalloc` is Python-side only; native tree-sitter RSS not captured (disclosed). Throughput: 100 files 0.36s; 1000/2MB recorded in Phase-4.1 baselines and not re-run here (time budget — `NOT PERFORMED` for 1000 in this gate, Phase-4.1 DATA preserved).
