# Regression Report (Phase 4.4.2)

- **Baseline (pre-hardening):** 54/54 OK.
- **During:** 2 harness-only bugs in the new test file (missing `mock` import; unpacking `tuple` instead of `status`) — fixed by correcting the *tests*, not the engine.
- **After:** **64/64 OK** (54 + 10 new). No engine change, no test weakening. Demo scan still `REGEX:8/FALLBACK:8` + 19 symbols (unchanged).
- **For reference:** `test_phase43_edge` 8/8, `test_phase4_*` 13/13, `test_phase3` 15/15, `test_blackbox` 6/6.
