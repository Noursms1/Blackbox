# Hardening Report (Phase 4.4.2)

**Scope:** `scripts/termux_validate.py` only. Engine untouched (54/64 suite green before → 64 green after).

## What changed
- `is_termux()` → `_environment_evidence()` (4-signal corroboration: `PREFIX` + `sys.prefix` + `sys.executable` + `/data/data/com.termux` + android `uname`). PREFIX alone never suffices; aarch64 alone never suffices.
- `RESULT` dict schema per test (`test_id/status/timestamp/duration/fingerprint/evidence/failure_reason/command/resource`), statuses `{PASS,FAIL,NOT PERFORMED,ENVIRONMENT_UNVERIFIED,BLOCKED}`.
- `TemporaryDirectory` with `finally: cleanup()`; caps `MAX_FILE_BUFS=1_000_000`, `MAX_PROJECT_FILES=1000`; per-test subprocess `PER_TEST_TIMEOUT=120` (kills hung child, records timeout as evidence); warm-up separated; `_safe_write` → `0o600`.
- Output unified under `research/audits/phase-4.4/raw/`.

## Regression
64/64 (54 old + 10 new `test_phase442_validator.py`) with no test edits to hide failures beyond fixing two tool-test harness bugs (mock import, unpacking).

## Limits (honest)
No sandbox/RLIMIT claimed (Termux `setrlimit` unavailable in container). RSS is `NOT_MEASURED` (tracemalloc not proven).
