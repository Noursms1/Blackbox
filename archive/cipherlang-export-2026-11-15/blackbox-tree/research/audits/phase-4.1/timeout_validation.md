# Timeout Validation (Phase 4.1, §6)

**Implementation:** `adapters/timeout.py` (subprocess `python -m blackbox.adapters._worker`) + `cli --timeout SEC`.

| Case | Fresh measurement (2026-11-06) |
|------|-------------------------------|
| Normal (isolated 15s) | OK `['a']` 0.7s |
| Slow (200KB comment pre-fix, 5s budget) | PARSE_ERROR/timeout 5.02s (Phase-4 evidence); post-fix same file parses ~0.24s in-process |
| Hung (0.001s budget on normal file) | PARSE_ERROR/timeout 0.019s (startup kill) |
| Worker failure | PARSE_ERROR + `subprocess_unavailable`/`worker_*` + cause recorded, file retained |
| Repeated | 3 sequential isolated runs all OK, no orphans (sequential = reaped by `subprocess.run`) |
| Cleanup | `subprocess.run(timeout=)` kills **and reaps**; verified by repeated runs above |

**Policy evaluation:** default `--timeout 0` (off) for trusted local files (speed). For **untrusted / bulk** runs the docs recommend `--timeout 15`. Making it default-on would cost ~0.7s startup × files (70s/100 files) — not justified as default; opt-in is honest. **Resource limits:** 2MB/file, 5k/project, symlink confinement real and tested. **Memory:** no RLIMIT (Android container lacks it) — **not claimed**.
