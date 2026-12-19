# Anti-Spoofing Report (Phase 4.4.2)

**Cases (6, in `tests/test_phase442_validator.py::AntiSpoofTests`):**

| # | Env | Result |
|---|-----|--------|
| 1 Fake PREFIX (`/data/data/com.termux/files/usr` via env ONLY) | **SPOOF** (executable+prefix mismatch) — matrix blocked, file `device_environment.json` status FAIL, exit 2 |
| 2 Fake HOME (PREFIX ≠ HOME) | **SPOOF** |
| 3 Fake ANDROID_ROOT with no Termux files | **SPOOF** (`executable_under_prefix=False`) |
| 4 Linux with Android-like vars (container: android uname, no Termux files) | **UNVERIFIED** (contradiction, matrix blocked, exit 0) |
| 5 Genuine fixture (PREFIX+sys.prefix+executable+termux path+android all true) | **VERIFIED shape** — asserts matrix *would* run (never claims a real phone) |
| 6 Contradictory (PREFIX claims, fs denies) | **SPOOF** (exit 2) |

Off-Termux desktop today: `Environment_unverified` virtue — **NOT PERFORMED, not PASS** (verified just now by re-running the tool: `environment_unverified` written with contradictory-evidence detail).

**Fix verified:** spoof → non-zero exit (2) + file `device_environment.json` status `FAIL` + `failure_reason`; never a bare PASS; matrix never starts. No fixture is used as proof of a real device.
