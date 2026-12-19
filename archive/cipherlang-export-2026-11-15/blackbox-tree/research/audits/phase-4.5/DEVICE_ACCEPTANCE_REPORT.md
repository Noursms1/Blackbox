# DEVICE ACCEPTANCE REPORT (Phase 4.5)

**Environment (honest):** Android kernel `aarch64` (5.15.180-android13), Python 3.12.3, tree-sitter 0.26.0 `LANG 15/MIN 13` OK, 8 grammars OK. **Termux app: NOT detected** (no `/data/data/com.termux`, no `getprop`, no TERMUX/PREFIX) → device is a container, not a phone handset with Termux.

**Validator run (this session):** `python3 scripts/termux_validate.py` → `ENVIRONMENT_UNVERIFIED` (contradictory: Android uname without Termux evidence) → matrix **never started**, `device_environment.json` carries `failure_reason` (correct fail-safe, not PASS).

**Results table (device-class):**

| Test | Status | Evidence |
|------|--------|----------|
| Android version | NOT PERFORMED | no instrument |
| Device architecture | aarch64 (kernel-level, container) | `uname -m` |
| Termux/Python/tree-sitter/grammars | 3.12.3 / 0.26.0 / 8 grammars | `abi_status()` |
| Benchmark 10KB–2MB + 100/1000 files (on device) | NOT PERFORMED | requires phone run |
| Edge provenance (SHA-256/UTF-8/Unicode/CRLF/byte offsets) | NOT PERFORMED | requires phone run |
| Security (traversal/symlink/hung/cleanup/read-only) | NOT PERFORMED | requires phone run |

**Tooling ready:** `scripts/termux_validate.py` hardened (corroborated env gate, isolated subprocess, temp cleanup, 0o600, schema with `test_id/status/timestamp/duration/fingerprint/evidence/failure_reason`). On-Phone command: `python3 scripts/termux_validate.py` (inside Termux; see `docs/TERMUX_RUNBOOK.md`).

**Raw:** `raw/device_acceptance.json` mirrors this table (NOT PERFORMED rows explicit).
