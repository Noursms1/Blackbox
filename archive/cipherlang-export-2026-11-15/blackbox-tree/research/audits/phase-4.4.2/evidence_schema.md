# Evidence Schema (Phase 4.4.2)

Every result is a dict with exactly these keys: **`test_id`, `status`, `timestamp_utc`, `duration_seconds`, `environment_fingerprint`, `evidence`, `failure_reason`, `command_or_operation`, `resource_usage`**.

Statuses: `PASS | FAIL | NOT PERFORMED | ENVIRONMENT_UNVERIFIED | BLOCKED`.

Rules enforced by `tests/test_phase442_validator.py::SchemaTests`:
- PASS must carry `evidence` non-null (schema validator); otherwise it is a schema FAIL.
- Unverified/sfalsified runs write `failure_reason` with the contradicting evidence.
- Files written `0o600` (fallback when fs denies chmod).
- Output dir unified: `research/audits/phase-4.4/raw/` (device_environment/benchmark/quality/security) — no phase-4.4/4.4.2 path split.

Cross-check (`tool_audit.json` from Phase 4.4.1 is superseded by `raw/tool_hardening.json`).
