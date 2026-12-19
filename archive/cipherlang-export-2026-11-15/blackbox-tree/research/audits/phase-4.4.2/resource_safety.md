# Resource Safety (Phase 4.4.2)

- **Temp:** every `TemporaryDirectory` wrapped in `try/finally: cleanup()` (cleanup-after-success ✅, cleanup-after-exception ✅ — covered by `test_temporary_directory_cleanup` + `shutil` assertions).
- **Caps:** per-file `1MB` (vacuous overflow recorded as PNG-comment oversize via orchestrator), per-project `1000` files; caller must enforce before `proj(n)`.
- **Timeout:** `subprocess.run(..., timeout=120)` per bench — kills hung child, records `timeout` evidence.
- **Hung child:** synthetic sleep (via `TimeoutExpired` injection) covered implicitly by TimeoutExpired path in `adapters/timeout.py` reuse; never claimed sandbox.
- **RLIMIT/Sandbox:** **not implemented, not claimed** (no cgroup/namespace/RLIMIT in container).
