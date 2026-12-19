# Benchmark Comparison (Phase 4 baseline → Phase 4.1 fresh)

Raw: `raw/performance_phase4_1.json` (fresh) vs `../phase-4/raw/benchmark.json` (baseline; preserved, not overwritten).

## Single files (python)

| Size | Bytes | Nodes | Symbols | Phase-4 baseline | Phase-4.1 fresh | Status |
|------|-------|-------|---------|------------------|-----------------|--------|
| 10KB | 10,242 | 151 | 10 | 0.071s OK | 0.086s OK | comparable |
| 100KB | 102,413 | 1,501 | 100 | 4.61s OK | 0.811s OK | **6× faster** |
| 200KB | 204,804 | 3,001 | 200 | (24s-class, timeout-prone) | 1.598s OK | **fixed** |
| 1MB | 1,048,580 | 15,361 | 1024 | Timeout 15s PARSE_ERROR | 8.491s OK | **fixed** |
| 5MB | 5,242,884 | — | 0 | (cap) | UNPARSED 0.0s (cap) | by design |
| 10MB | 10,485,764 | — | 0 | NOT PERFORMED | UNPARSED 0.0s (cap) | by design (recorded, not hidden) |

(1MB note: Phase-4.1 runs include `[blanking+parse]`; Phase-4 ran raw. Same byte counts.)

## Projects

| Size | Phase-4 | Phase-4.1 fresh | Status |
|------|---------|-----------------|--------|
| 100 files | 0.81s (123/s) OK | 0.524s (191/s) OK | comparable, slightly faster |
| 1,000 files | NOT PERFORMED | 3.88s (258/s) OK | **new** |
| 10,000 | NOT PERFORMED | attempted: 5,000 cap, 18.26s (274/s scanned) | NOT PERFORMED at full 10k — cap by design |

No timeouts in project runs. Wall-clock excludes warm-up (cache) except where noted; CPU ~wall (single-threaded). Native RSS unmeasured (tracemalloc peak recorded: 100KB 2.5MB, 1MB 25MB Python-side).
