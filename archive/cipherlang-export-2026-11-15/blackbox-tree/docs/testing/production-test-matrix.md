# Production Test Matrix (Phase 4)

| ID | Category | Test file | Command | Expected | Gate |
|----|----------|-----------|---------|----------|------|
| P1 | Unit (legacy) | `test_blackbox.py` | `python -m unittest tests.test_blackbox` | 6 OK | must |
| P2 | Unit (phase3) | `test_phase3.py` | `python -m unittest tests.test_phase3` | 15 OK | must |
| P3 | Quality (phase4) | `test_phase4_quality.py` | `python -m unittest tests.test_phase4_quality` | 3 OK + `raw/quality.json` written | must |
| P4 | Security+Timeout | `test_phase4_security.py` | `python -m unittest tests.test_phase4_security` | 9 OK (incl. timeout-kill 5s) | must |
| P5 | Integration (CLI) | Phase-3/4 CLI tests | forms part of `discover` | JSON/MD provenance asserted | must |
| P6 | Regression (demo) | `test_regression_demo` | part of `discover` | 8 files, 164 LOC, 18 symbols | must |
| P7 | Smoke (manual) | CLI | `scan samples/demo` + `--strict` + `--timeout 15` | outputs as in release_readiness.md | must |
| P8 | Benchmark (manual) | harness | `tests/bench_tmp.py` | `raw/benchmark.json` (1000/10000 NOT PERFORMED) | info |
| P9 | Termux field | manual | Termux procedure in `termux_validation.md` | outputs on Android matrix | pilot-gate |

**Full gate:** `python -m unittest discover -s tests -v` → 33 OK.
